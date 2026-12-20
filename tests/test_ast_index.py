import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from ast_index import build_index, encode, private_lookup, REC

SRC = '''
import os
from collections import Counter

class Widget:
    def render(self, items):
        counts = Counter(items)
        return os.path.join("a", str(counts.most_common(1)))

def main():
    w = Widget()
    print(w.render([1, 1, 2]))
'''


def _tree(tmp_path):
    (tmp_path / "mod.py").write_text(SRC)
    (tmp_path / "bad.py").write_text("def broken(:\n")
    return build_index(str(tmp_path))


def test_index_beyond_definitions(tmp_path):
    entries, files, skipped = _tree(tmp_path)
    assert (files, skipped) == (1, 1)
    by = {(e["kind"], e["symbol"]) for e in entries}
    assert ("class", "Widget") in by
    assert ("def", "Widget.render") in by and ("def", "main") in by
    assert ("call", "Counter") in by and ("call", "os.path.join") in by
    assert ("call", "w.render") in by and ("call", "print") in by
    assert ("ref", "counts") in by and ("ref", "os.path") in by
    assert ("import", "os") in by and ("import", "collections.Counter") in by
    render_call = next(e for e in entries if e["kind"] == "call" and e["symbol"] == "w.render")
    assert render_call["scope"] == "main" and render_call["path"] == "mod.py"


def test_private_lookup_exact_and_absent(tmp_path):
    entries, _, _ = _tree(tmp_path)
    got, comm = private_lookup(entries, "Widget.render", kind="def")
    plain = next(e for e in entries if e["symbol"] == "Widget.render")
    import dpf; k0, k1 = dpf.gen(len(entries), 0); assert got == plain and comm == len(k0) + len(k1) + 2 * REC
    assert private_lookup(entries, "no.such.symbol") == (None, 0)
    assert len(encode(plain)) == REC


def test_encode_long_qualified_symbol():
    # Real Python source trees has 123-char qualified defs; record must not crash.
    import json
    e = {"kind": "def", "line": 1, "col": 0, "scope": "A" * 80,
         "path": "some/deep/" * 12 + "mod.py",
         "symbol": "TestBaseAdapterRunErrors.test_timeout_kills_only_trial_process_tree"
                   "_and_preserves_diagnostics.ScriptClaudeAdapter.build_command"}
    raw = encode(e)
    assert len(raw) == REC
    got = json.loads(raw.rstrip(b"\0"))
    assert got["symbol"].endswith("build_command")
