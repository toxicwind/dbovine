#!/usr/bin/env python3
"""DBovine MCP stdio server exposing race, ast_index, and pir_2proc."""
from __future__ import annotations
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

TOOLS = [
    {
        "name": "race",
        "description": "Run PIR route comparison (honest XOR baseline, real GGM/FSS DPF, matrix PIR).",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "ast_index",
        "description": "Build Python AST def/call/ref/import index; DPF-FSS private lookup or where-used refs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "root": {"type": "string", "description": "Directory to index (default: dbovine repo)"},
                "symbol": {"type": "string", "description": "Optional symbol name to retrieve"},
                "mode": {"type": "string", "enum": ["lookup", "refs"],
                         "description": "lookup = first exact row; refs = private where-used, all occurrences (leaf-suffix match)"},
                "limit": {"type": "integer", "description": "Max rows for refs mode (default 32)"},
            },
        },
    },
    {
        "name": "pir_2proc",
        "description": "Run a real 2-process loopback HTTP DPF PIR query and return measured wire bytes.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _reply(req_id, result=None, error=None) -> None:
    msg = {"jsonrpc": "2.0", "id": req_id}
    if error is not None:
        msg["error"] = error
    else:
        msg["result"] = result
    print(json.dumps(msg), flush=True)


def _handle_call(name: str, args: dict) -> tuple[dict | None, dict | None]:
    if name == "race":
        cmd = [sys.executable, os.path.join(HERE, "race.py")]
    elif name == "pir_2proc":
        cmd = [sys.executable, os.path.join(HERE, "pir_server.py")]
    elif name == "ast_index":
        cmd = [sys.executable, os.path.join(HERE, "ast_index.py")]
        cmd.append(str(args.get("root") or HERE))
        if args.get("symbol"):
            cmd.append(str(args["symbol"]))
        if args.get("mode") == "refs":
            cmd.append("--refs")
            if args.get("limit"):
                cmd += ["--limit", str(int(args["limit"]))]
    else:
        return None, {"code": -32601, "message": f"Unknown tool: {name}"}

    proc = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True, timeout=120)
    text = proc.stdout.strip()
    if proc.stderr.strip():
        text = f"{text}\n[stderr]\n{proc.stderr.strip()}".strip()
    return {"content": [{"type": "text", "text": text}], "isError": proc.returncode != 0}, None


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            _reply(None, error={"code": -32700, "message": f"Parse error: {exc}"})
            continue

        method = req.get("method")
        req_id = req.get("id")
        if method == "notifications/initialized":
            continue
        if method == "initialize":
            _reply(req_id, {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "dbovine", "version": "0.2.0"},
            })
        elif method == "tools/list":
            _reply(req_id, {"tools": TOOLS})
        elif method == "tools/call":
            params = req.get("params") or {}
            name = params.get("name", "")
            args = params.get("arguments") or {}
            res, err = _handle_call(name, args)
            _reply(req_id, result=res, error=err)
        elif method == "ping":
            _reply(req_id, {})
        elif req_id is not None:
            _reply(req_id, error={"code": -32601, "message": f"Method not found: {method}"})


if __name__ == "__main__":
    main()
