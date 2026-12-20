import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

import dpf
import pir
import pir_server


def test_dpf_point_correctness_and_key_size():
    for n, alpha in [(2, 0), (2, 1), (13, 9), (256, 0), (256, 255), (1024, 513)]:
        k0, k1 = dpf.gen(n, alpha)
        assert k0 != k1
        v0 = dpf.eval_all(k0, n)
        v1 = dpf.eval_all(k1, n)
        for i in range(n):
            expected = 1 if i == alpha else 0
            assert (v0[i] ^ v1[i]) == expected, f"mismatch n={n} alpha={alpha} i={i}"
        assert dpf.eval_point(k0, alpha) ^ dpf.eval_point(k1, alpha) == 1
        assert dpf.eval_point(k0, (alpha + 1) % n) ^ dpf.eval_point(k1, (alpha + 1) % n) == 0

    k0_small, _ = dpf.gen(64, 17)
    k0_large, _ = dpf.gen(4096, 17)
    # O(log n): 64x larger domain must add far less than 64x key bytes
    assert len(k0_large) < 3 * len(k0_small)


def test_pir_xor_and_dpf_real_wire_bytes():
    db = pir_server.make_db(256, 64)
    got_x, wire_x = pir.query_xor(db, 123)
    got_d, wire_d = pir.query_dpf(db, 123)
    assert got_x == db[123]
    assert got_d == db[123]
    assert wire_x == 2 * 256 + 2 * 64
    assert wire_d < wire_x


def test_two_process_loopback_pir():
    res = pir_server.query_two_processes(n=512, rec=64, idx=271, p0=25983, p1=25984)
    assert res["ok"] is True
    assert res["wire_bytes"] == res["key_bytes"] + res["answer_bytes"]


def test_mcp_server_protocol():
    reqs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "no_such_tool", "arguments": {}}},
    ]
    raw_in = "\n".join(json.dumps(r) for r in reqs) + "\n"
    proc = subprocess.run(
        [sys.executable, os.path.join(HERE, "mcp_server.py")],
        cwd="/tmp",  # verify __file__-relative resolution works from outside repo
        input=raw_in,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert proc.returncode == 0
    lines = [json.loads(x) for x in proc.stdout.strip().splitlines()]
    assert len(lines) == 3
    assert lines[0]["result"]["serverInfo"]["name"] == "dbovine"
    names = {t["name"] for t in lines[1]["result"]["tools"]}
    assert {"race", "ast_index", "pir_2proc"} <= names
    assert lines[2]["error"]["code"] == -32601
