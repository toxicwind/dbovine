import json
import pytest

import ipir_sp_backend


def test_parse_output_computes_exact_metrics():
    setup = {
        "kind": "setup",
        "backend": "inspiring",
        "rows": 2048,
        "cols": 2048,
        "profile": "simplepir-p14-v1",
        "threads": 16,
        "offline_s": 0.85,
        "published_bytes": 14336,
        "query_bits": 40,
    }
    sample = {
        "kind": "sample",
        "threads": 16,
        "sample": 0,
        "client_ms": 10.5,
        "server_ms": 3.0,
        "decode_ms": 1.5,
        "parse_ms": 0.015,
        "matvec_ms": 0.25,
        "packing_ms": 2.6,
        "serialize_ms": 0.12,
        "upload_bytes": 96256,
        "download_bytes": 5120,
        "phase_error": 12345,
        "correct": True,
    }
    stdout = "\n".join([json.dumps(setup), json.dumps(sample)])
    res = ipir_sp_backend.parse_output(stdout, stderr="RSS_KB=391916\n", profile="p14")
    assert res["route"] == "ipir-sp"
    assert res["servers"] == 1
    assert res["wire_b"] == 96256 + 5120
    assert res["published_bytes"] == 14336
    assert res["hint_kb"] == 0.0
    assert res["item_bytes"] == 3584
    assert res["peak_rss_mb"] == round(391916 / 1024.0, 1)
    assert res["correct"] is True


def test_find_binary_respects_missing_path():
    assert ipir_sp_backend.find_binary("/nonexistent/path/inspiring_e2e") is None


@pytest.mark.skipif(not ipir_sp_backend.is_available(), reason="ipir-sp release binary not built")
def test_ipir_sp_live_roundtrip():
    res = ipir_sp_backend.run_once(rows=2048, cols=2048, profile="p14", samples=2)
    assert res["correct"] is True
    assert res["servers"] == 1
    assert res["hint_kb"] == 0.0
    assert res["wire_b"] == res["upload_bytes"] + res["download_bytes"]
    assert res["server_p50_ms"] > 0
