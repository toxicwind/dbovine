#!/usr/bin/env python3
"""Real 2-process loopback HTTP PIR server + client (zero shared memory).

Each server process loads its own copy of the flat DB file (or deterministic seed DB),
accepts POST /eval with raw DPF key bytes, evaluates its share independently using
dpf.eval_all(), and returns the XOR-combined record bytes. The client measures true
HTTP request/response payload bytes across both independent sockets.
"""
from __future__ import annotations
import hashlib
import http.server
import json
import subprocess
import sys
import time
import urllib.request
import dpf


def make_db(n: int, rec: int) -> list[bytes]:
    chunks = (rec + 31) // 32
    return [b"".join(hashlib.sha256(i.to_bytes(8, "little") + c.to_bytes(2, "little")).digest() for c in range(chunks))[:rec] for i in range(n)]


def serve(port: int, n: int, rec: int) -> None:
    db = make_db(n, rec)

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            if self.path != "/eval":
                self.send_response(404)
                self.end_headers()
                return
            length = int(self.headers.get("Content-Length", "0"))
            key = self.rfile.read(length)
            mask = dpf.eval_all(key, n)
            out = bytearray(rec)
            for i, row in enumerate(db):
                if mask[i] & 1:
                    for j in range(rec):
                        out[j] ^= row[j]
            payload = bytes(out)
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, fmt, *args):
            return

    http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


def query_two_processes(n: int = 4096, rec: int = 64, idx: int = 1337, p0: int = 25981, p1: int = 25982) -> dict:
    s0 = subprocess.Popen([sys.executable, __file__, "--serve", str(p0), str(n), str(rec)])
    s1 = subprocess.Popen([sys.executable, __file__, "--serve", str(p1), str(n), str(rec)])
    try:
        time.sleep(0.35)
        k0, k1 = dpf.gen(n, idx)

        def call(port: int, key: bytes) -> bytes:
            req = urllib.request.Request(f"http://127.0.0.1:{port}/eval", data=key, method="POST")
            with urllib.request.urlopen(req, timeout=15) as resp:
                return resp.read()

        t0 = time.perf_counter()
        a0 = call(p0, k0)
        a1 = call(p1, k1)
        dt = (time.perf_counter() - t0) * 1000
        got = bytes(x ^ y for x, y in zip(a0, a1))
        expected = make_db(n, rec)[idx]
        return {
            "n": n,
            "rec": rec,
            "idx": idx,
            "ok": got == expected,
            "time_ms": round(dt, 2),
            "key_bytes": len(k0) + len(k1),
            "answer_bytes": len(a0) + len(a1),
            "wire_bytes": len(k0) + len(k1) + len(a0) + len(a1),
        }
    finally:
        s0.terminate()
        s1.terminate()
        s0.wait(timeout=5)
        s1.wait(timeout=5)


if __name__ == "__main__":
    if len(sys.argv) >= 5 and sys.argv[1] == "--serve":
        serve(int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]))
    else:
        print(json.dumps(query_two_processes(), indent=2))
