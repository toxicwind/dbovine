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


def find_references(entries, symbol, kind=None):
    """All occurrences of symbol: exact, or leaf-suffix (``render`` matches
    ``Widget.render`` def and ``w.render`` call; ``ast_index.build_index``
    matches ``build_index``). This is the where-used query class a single-row
    lookup cannot answer. Index order preserved (symbol, kind, path, line)."""
    return [e for e in entries
            if (kind is None or e["kind"] == kind)
            and (e["symbol"] == symbol or e["symbol"].endswith("." + symbol))]


def private_references(entries, symbol, kind=None, limit=32):
    """PIR-retrieve every matching occurrence (capped at limit rows).

    One DPF query per row: servers see only seed shares, never which rows;
    comm therefore scales linearly in rows returned -- reported honestly,
    not hidden. Returns (rows, total_comm_bytes, total_matched) so callers
    can see truncation when total_matched > len(rows)."""
    from pir import query_dpf
    matched = find_references(entries, symbol, kind)
    if not matched or not entries:
        return [], 0, 0
    pos = {id(e): i for i, e in enumerate(entries)}
    encoded = [encode(e) for e in entries]
    rows, comm = [], 0
    for e in matched[:limit]:
        got, wire = query_dpf(encoded, pos[id(e)])
        rows.append(json.loads(got.rstrip(b"\0")))
        comm += wire
    return rows, comm, len(matched)


if __name__ == "__main__":
    argv = sys.argv[1:]
    refs = "--refs" in argv
    if refs:
        argv.remove("--refs")
    limit = 32
    if "--limit" in argv:
        i = argv.index("--limit"); limit = int(argv[i + 1]); del argv[i:i + 2]
    root = argv[0] if argv else "."
    symbol = argv[1] if len(argv) > 1 else None
    t = time.time(); entries, files, skipped = build_index(root); dt = time.time() - t
    kinds = Counter(e["kind"] for e in entries)
    print(f"ast-index root={root} files={files} skipped={skipped} entries={len(entries)} "
          f"kinds={dict(sorted(kinds.items()))} build={dt*1000:.0f}ms rec={REC}B")
    plain = None
    if symbol is None and entries:  # default proof: privately fetch a real def row
        plain = next((e for e in entries if e["kind"] in ("def", "class")), entries[0])
        symbol = plain["symbol"]
    if symbol and refs:
        t = time.time()
        rows, comm, matched = private_references(entries, symbol, limit=limit)
        dt = time.time() - t
        plain_rows = find_references(entries, symbol)[:limit]
        ok = len(rows) == len(plain_rows) and all(
            r["kind"] == q["kind"] and r["line"] == q["line"] and r["col"] == q["col"]
            for r, q in zip(rows, plain_rows))
        kinds = Counter(r["kind"] for r in rows)
        print(f"pir refs symbol={symbol} matched={matched} returned={len(rows)} "
              f"kinds={dict(sorted(kinds.items()))} time={dt*1000:.0f}ms comm={comm}B ok={ok}")
        for r in rows:
            print(f"  {r['kind']:6} {r['symbol']} {r['path']}:{r['line']}:{r['col']} scope={r['scope'] or '-'}")
    elif symbol:
        t = time.time()
        got, comm = private_lookup(entries, symbol, kind=plain["kind"] if plain else None)
        dt = time.time() - t
        plain = plain or next((e for e in entries if e["symbol"] == symbol), None)
        ok = bool(got) and all(got[k] == plain[k] for k in ("kind", "line", "col")) and (
            got["symbol"] == plain["symbol"] or plain["symbol"].endswith(got["symbol"][1:]))
        print(f"pir lookup symbol={symbol} time={dt*1000:.0f}ms comm={comm}B "
              f"ok={ok} entry={got}")
