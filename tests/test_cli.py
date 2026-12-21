"""Smoke tests for the dbovine CLI entrypoint."""
from __future__ import annotations

import json

import dbovine_cli


def test_cli_info(capsys) -> None:
    rc = dbovine_cli.main(["info"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["name"] == "dbovine"
    assert out["backends"]["dpf-aes"] is True
    assert out["backends"]["dpf-sha256"] is True
    assert out["backends"]["simple-pir"] is True


def test_cli_query_backends(capsys) -> None:
    for backend, n in [("dpf-aes", 64), ("dpf-sha256", 64), ("simple-pir", 256)]:
        rc = dbovine_cli.main(["query", "--backend", backend, "--n", str(n), "--idx", "7"])
        assert rc == 0
        out = json.loads(capsys.readouterr().out)
        assert out["backend"] == backend
        assert out["ok"] is True
