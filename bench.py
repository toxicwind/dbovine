#!/usr/bin/env python3
"""Reproducible single-command benchmark suite for dbovine.

Reports real measured p50/p95 latency, wire bytes (up/down), hint bytes,
and scan throughput across:
  1. dpf-sha256 (2-server BGI 2016 DPF-FSS, SHA-256 reference PRG)
  2. dpf-aes    (2-server BGI 2016 DPF-FSS, hardware AES-NI batched PRG)
  3. simple-pir (1-server LWE/SimplePIR, NumPy mod 2^32, ZERO non-collusion)
  4. ipir-sp    (1-server SimplePIR + InspiRING.Pack Rust backend, ZERO hints,
                 included automatically when valargroup/ipir-sp release binary
                 is available)
"""
from __future__ import annotations

import argparse
import json
import resource
import time

import numpy as np

import dpf
import ipir_sp_backend
import pir
import pir_server
import simple_pir


def _pct(vals: list[float], p: float) -> float:
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return s[idx]


def _parse_int_list(raw: str) -> list[int]:
    return [int(x.strip()) for x in raw.split(",") if x.strip()]


def bench_dpf(n: int, prg: str, iters: int = 5, rec: int = 64) -> dict:
    db = pir_server.make_db(n, rec)
    times = []
    wire = 0
    for i in range(iters):
        alpha = (i * 97 + 13) % n
        t0 = time.perf_counter()
        k0, k1 = dpf.gen(n, alpha, prg=prg)
        m0 = dpf.eval_all(k0, n)
        m1 = dpf.eval_all(k1, n)
        a0 = pir._answer_mask(db, m0)
        a1 = pir._answer_mask(db, m1)
        got = bytes(x ^ y for x, y in zip(a0, a1))
        t1 = time.perf_counter()
        assert got == db[alpha]
        times.append((t1 - t0) * 1000.0)
        wire = len(k0) + len(k1) + len(a0) + len(a1)
    p50 = _pct(times, 50)
    p95 = _pct(times, 95)
    mb_per_iter = (n * rec) / (1024 * 1024)
    return {
        "route": f"dpf-{prg}",
        "servers": 2,
        "n": n,
        "rec_b": rec,
        "p50_ms": round(p50, 2),
        "p95_ms": round(p95, 2),
        "wire_b": wire,
        "hint_kb": 0.0,
        "mb_s": round(mb_per_iter / max(p50 / 1000.0, 1e-9), 2),
    }


def bench_simple_pir(n: int, d: int = 128, iters: int = 5) -> dict:
    params = simple_pir.make_params(n=n, d=d, p=256)
    rng = np.random.default_rng(99)
    db = rng.integers(0, 256, size=n, dtype=np.uint8)
    padded = np.zeros(params.rows * params.cols, dtype=np.uint32)
    padded[:n] = db
    D = padded.reshape(params.rows, params.cols)
    _, A = simple_pir.gen_matrix_a(params, b"\x55" * 32)
    H = simple_pir.preprocess(db, params, A)

    server_times = []
    online_times = []
    wire = 0
    for i in range(iters):
        idx = (i * 131 + 7) % n
        t0 = time.perf_counter()
        q, s, r = simple_pir.query(params, A, idx)
        t1 = time.perf_counter()
        ans = simple_pir.answer(D, q)
        t2 = time.perf_counter()
        got = simple_pir.recover(params, H, ans, s, r)
        t3 = time.perf_counter()
        assert got == int(db[idx])
        server_times.append((t2 - t1) * 1000.0)
        online_times.append((t3 - t0) * 1000.0)
        wire = int(q.nbytes + ans.nbytes)
    p50 = _pct(online_times, 50)
    p95 = _pct(online_times, 95)
    srv_p50 = _pct(server_times, 50)
    mb_matrix = D.nbytes / (1024 * 1024)
    return {
        "route": "simple-pir",
        "servers": 1,
        "n": n,
        "rec_b": 1,
        "p50_ms": round(p50, 2),
        "p95_ms": round(p95, 2),
        "server_p50_ms": round(srv_p50, 2),
        "wire_b": wire,
        "hint_kb": round(H.nbytes / 1024, 1),
        "mb_s": round(mb_matrix / max(srv_p50 / 1000.0, 1e-9), 1),
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="dbovine reproducible benchmark suite")
    parser.add_argument("--skip-ipir-sp", action="store_true", help="Skip Rust ipir-sp backend even if present")
    parser.add_argument("--quick", action="store_true", help="Run only the smallest ipir-sp shape")
    parser.add_argument(
        "--dpf-sizes",
        default=None,
        help="Comma-separated DPF database sizes (default: 256,1024,4096 plus 16384,65536 for dpf-aes)",
    )
    parser.add_argument(
        "--simple-sizes",
        default=None,
        help="Comma-separated SimplePIR database sizes (default: 65536,1048576)",
    )
    parser.add_argument(
        "--samples",
        type=int,
        default=5,
        help="Number of measured iterations per configuration (default: 5)",
    )
    args = parser.parse_args(argv)

    iters = max(1, args.samples)
    rows = []

    if args.dpf_sizes is not None:
        dpf_sizes = _parse_int_list(args.dpf_sizes)
        for n in dpf_sizes:
            rows.append(bench_dpf(n, "sha256", iters=iters))
            rows.append(bench_dpf(n, "aes", iters=iters))
    else:
        for n in [256, 1024, 4096]:
            rows.append(bench_dpf(n, "sha256", iters=iters))
            rows.append(bench_dpf(n, "aes", iters=iters))
        rows.append(bench_dpf(16384, "aes", iters=iters))
        rows.append(bench_dpf(65536, "aes", iters=min(iters, 3)))

    simple_sizes = _parse_int_list(args.simple_sizes) if args.simple_sizes is not None else [1 << 16, 1 << 20]
    for n in simple_sizes:
        rows.append(bench_simple_pir(n, d=128, iters=iters))

    if not args.skip_ipir_sp and ipir_sp_backend.is_available():
        shapes = [(2048, 2048)] if args.quick else [(2048, 2048), (4096, 8192), (8192, 8192), (16384, 8192)]
        for r, c in shapes:
            rows.append(ipir_sp_backend.run_once(rows=r, cols=c, profile="p14", samples=iters))

    rss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
    print(f"Peak RSS (python): {rss_mb:.1f} MB")
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
