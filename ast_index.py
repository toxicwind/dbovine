"""Reverse-LSP/AST index: definitions + calls + refs + imports, queried privately.

Rows are real symbol occurrences from real Python source (ast.parse, no
synthetic DB). Each occurrence is one fixed-width record; a client looks a
symbol up by row via DPF-seed PIR shares (pir.query_dpf), so the server
holding the index learns no which symbol/row was queried. This is the slice
pir_matrix.py only sketched as "rows = symbols, record = definition
location": definitions are now one kind among call/ref/import occurrences.
"""
import ast, json, os, sys, time, warnings
from collections import Counter

REC = 192  # fixed record width, bytes; longer fields truncate, never overflow


def _dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr); node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id); return ".".join(reversed(parts))
    return parts[-1] if parts else None


class _Visitor(ast.NodeVisitor):
    def __init__(self, path, out):
        self.path, self.out, self.scope = path, out, []

    def _add(self, kind, symbol, node):
        if symbol:
            self.out.append({"kind": kind, "symbol": symbol, "path": self.path,
                             "line": node.lineno, "col": node.col_offset,
                             "scope": ".".join(self.scope)})

    def _scoped(self, node, kind):
        self._add(kind, ".".join(self.scope + [node.name]), node)
        self.scope.append(node.name); self.generic_visit(node); self.scope.pop()

    def visit_FunctionDef(self, node): self._scoped(node, "def")
    def visit_AsyncFunctionDef(self, node): self._scoped(node, "def")
    def visit_ClassDef(self, node): self._scoped(node, "class")

    def visit_Call(self, node):
        self._add("call", _dotted(node.func), node); self.generic_visit(node)

    def visit_Name(self, node):
        if isinstance(node.ctx, ast.Load):
            self._add("ref", node.id, node)

    def visit_Attribute(self, node):
        if isinstance(node.ctx, ast.Load):
            self._add("ref", _dotted(node), node)
        self.generic_visit(node)

    def visit_Import(self, node):
        for a in node.names: self._add("import", a.name, node)

    def visit_ImportFrom(self, node):
        for a in node.names:
            self._add("import", f"{node.module}.{a.name}" if node.module else a.name, node)


def build_index(root):
    """Walk root for .py files; return (entries, files, skipped_syntax_errors)."""
    entries, files, skipped = [], 0, 0
    for dirpath, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", ".venv", "node_modules")]
        for name in sorted(names):
            if not name.endswith(".py"):
                continue
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root)
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", SyntaxWarning)
                    tree = ast.parse(open(full, encoding="utf-8", errors="ignore").read())
            except SyntaxError:
                skipped += 1; continue
            files += 1
            _Visitor(rel, entries).visit(tree)
    entries.sort(key=lambda e: (e["symbol"], e["kind"], e["path"], e["line"], e["col"]))
    return entries, files, skipped


def encode(entry):
    e = dict(entry)
    raw = json.dumps(e, separators=(",", ":"), sort_keys=True).encode()
    while len(raw) > REC and (e["path"] or e["scope"]):  # shrink locators, keep valid JSON
        if len(e["path"]) >= len(e["scope"]) and e["path"]:
            e["path"] = e["path"][8:]
        else:
            e["scope"] = e["scope"][8:]
        raw = json.dumps(e, separators=(",", ":"), sort_keys=True).encode()
    while len(raw) > REC and len(e["symbol"]) > 16:  # keep the specific tail, mark truncation
        e["symbol"] = "~" + e["symbol"][9:]
        raw = json.dumps(e, separators=(",", ":"), sort_keys=True).encode()
    if len(raw) > REC:
        raise ValueError(f"entry too long for {REC}B record: {e['symbol']!r}")
    return raw.ljust(REC, b"\0")


def private_lookup(entries, symbol, kind=None):
    """PIR-retrieve the first row matching symbol[/kind]; None if absent.

    The row choice stays client-side: servers see only DPF seed shares.
    Returns (entry, comm_bytes)."""
    from pir import query_dpf
    rows = [encode(e) for e in entries]
    idx = next((i for i, e in enumerate(entries)
                if e["symbol"] == symbol and (kind is None or e["kind"] == kind)), None)
    if idx is None or not rows:
        return None, 0
    got, comm = query_dpf(rows, idx)
    return json.loads(got.rstrip(b"\0")), comm


if __name__ == "__main__":
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    symbol = sys.argv[2] if len(sys.argv) > 2 else None
    t = time.time(); entries, files, skipped = build_index(root); dt = time.time() - t
    kinds = Counter(e["kind"] for e in entries)
    print(f"ast-index root={root} files={files} skipped={skipped} entries={len(entries)} "
          f"kinds={dict(sorted(kinds.items()))} build={dt*1000:.0f}ms rec={REC}B")
    plain = None
    if symbol is None and entries:  # default proof: privately fetch a real def row
        plain = next((e for e in entries if e["kind"] in ("def", "class")), entries[0])
        symbol = plain["symbol"]
    if symbol:
        t = time.time()
        got, comm = private_lookup(entries, symbol, kind=plain["kind"] if plain else None)
        dt = time.time() - t
        plain = plain or next((e for e in entries if e["symbol"] == symbol), None)
        ok = bool(got) and all(got[k] == plain[k] for k in ("kind", "line", "col")) and (
            got["symbol"] == plain["symbol"] or plain["symbol"].endswith(got["symbol"][1:]))
        print(f"pir lookup symbol={symbol} time={dt*1000:.0f}ms comm={comm}B "
              f"ok={ok} entry={got}")
