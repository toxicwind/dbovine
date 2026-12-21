#!/usr/bin/env python3
"""Command-line interface for DBovine multi-backend PIR."""
from __future__ import annotations

import argparse
import json
import platform
import subprocess
import sys
import time

import numpy as np

import bench
import dpf
import ipir_sp_backend
import pir
import pir_server
import simple_pir


def _detect_torch_cuda() -> dict[str, object]:
    try:
        import torch

        return {
            "torch_installed": True,
            "torch_version": torch.__version__,
            "cuda_available": bool(torch.cuda.is_available()),
            "cuda_device": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
        }
    except Exception:
        return {
            "torch_installed": False,
            "torch_version": None,
            "cuda_available": False,
            "cuda_device": None,
        }


def _cmd_info(_args: argparse.Namespace) -> int:
    info = {
        "name": "dbovine",
        "version": "0.1.0",
        "python": platform.python_version(),
        "backends": {
            "dpf-aes": True,
            "dpf-sha256": True,
            "simple-pir": True,
            "ipir-sp": ipir_sp_backend.is_available(),
            "gpu-cuda": _detect_torch_cuda()["cuda_available"],
        },
        "torch": _detect_torch_cuda(),
    }
    print(json.dumps(info, indent=2))
    return 0


def _cmd_query(args: argparse.Namespace) -> int:
    backend = args.backend
    if backend in ("dpf-aes", "dpf-sha256"):
        prg = "aes" if backend == "dpf-aes" else "sha256"
        n = args.n
        rec = args.rec
        idx = args.idx % n
        db = pir_server.make_db(n, rec)
        t0 = time.perf_counter()
        k0, k1 = dpf.gen(n, idx, prg=prg)
        m0 = dpf.eval_all(k0, n)
        m1 = dpf.eval_all(k1, n)
        a0 = pir._answer_mask(db, m0)
        a1 = pir._answer_mask(db, m1)
        got = bytes(x ^ y for x, y in zip(a0, a1))
        dt_ms = (time.perf_counter() - t0) * 1000.0
        ok = got == db[idx]
        result = {
            "backend": backend,
            "servers": 2,
            "n": n,
            "idx": idx,
            "rec_b": rec,
            "latency_ms": round(dt_ms, 2),
            "wire_b": len(k0) + len(k1) + len(a0) + len(a1),
            "hint_kb": 0.0,
            "ok": ok,
        }
        print(json.dumps(result, indent=2))
        return 0 if ok else 1

    if backend == "simple-pir":
        n = args.n
        idx = args.idx % n
        params = simple_pir.make_params(n=n, d=128, p=256)
        rng = np.random.default_rng(42)
        db = rng.integers(0, 256, size=n, dtype=np.uint8)
        padded = np.zeros(params.rows * params.cols, dtype=np.uint32)
        padded[:n] = db
        D = padded.reshape(params.rows, params.cols)
        _, A = simple_pir.gen_matrix_a(params, b"\x55" * 32)
        H = simple_pir.preprocess(db, params, A)
        t0 = time.perf_counter()
        q, s, r = simple_pir.query(params, A, idx)
        t1 = time.perf_counter()
        ans = simple_pir.answer(D, q)
        t2 = time.perf_counter()
        got = simple_pir.recover(params, H, ans, s, r)
        t3 = time.perf_counter()
        ok = got == int(db[idx])
        result = {
            "backend": backend,
            "servers": 1,
            "n": n,
            "idx": idx,
            "rec_b": 1,
            "server_ms": round((t2 - t1) * 1000.0, 2),
            "latency_ms": round((t3 - t0) * 1000.0, 2),
            "wire_b": int(q.nbytes + ans.nbytes),
            "hint_kb": round(H.nbytes / 1024, 1),
            "ok": ok,
        }
        print(json.dumps(result, indent=2))
        return 0 if ok else 1

    if backend == "ipir-sp":
        if not ipir_sp_backend.is_available():
            print(
                "ipir-sp Rust binary not found. Set DBOVINE_IPIR_SP_BIN or build ../ipir-sp-eval.",
                file=sys.stderr,
            )
            return 2
        res = ipir_sp_backend.run_once(rows=args.rows, cols=args.cols, profile=args.profile, samples=1)
        print(json.dumps(res, indent=2))
        return 0 if res.get("correct") else 1

    print(f"Unsupported backend: {backend}", file=sys.stderr)
    return 2


def _cmd_bench(args: argparse.Namespace) -> int:
    bench_argv: list[str] = []
    if args.skip_ipir_sp:
        bench_argv.append("--skip-ipir-sp")
    if args.quick:
        bench_argv.append("--quick")
    if args.dpf_sizes is not None:
        bench_argv.extend(["--dpf-sizes", args.dpf_sizes])
    if args.simple_sizes is not None:
        bench_argv.extend(["--simple-sizes", args.simple_sizes])
    if args.samples is not None:
        bench_argv.extend(["--samples", str(args.samples)])
    bench.main(bench_argv)
    return 0


def _cmd_test_check(_args: argparse.Namespace) -> int:
    proc = subprocess.run([sys.executable, "-m", "pytest", "-q"])
    return proc.returncode


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dbovine",
        description="Runnable, zero-vaporware multi-backend Private Information Retrieval CLI.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_info = sub.add_parser("info", help="Show available backends and runtime info")
    p_info.set_defaults(func=_cmd_info)

    p_query = sub.add_parser("query", help="Run a single verified PIR query")
    p_query.add_argument(
        "--backend",
        choices=["dpf-aes", "dpf-sha256", "simple-pir", "ipir-sp"],
        default="dpf-aes",
        help="PIR backend to run (default: dpf-aes)",
    )
    p_query.add_argument("--n", type=int, default=1024, help="Number of records (dpf-*, simple-pir)")
    p_query.add_argument("--idx", type=int, default=42, help="Target record index")
    p_query.add_argument("--rec", type=int, default=64, help="Record size in bytes (dpf-*)")
    p_query.add_argument("--rows", type=int, default=2048, help="DB rows (ipir-sp)")
    p_query.add_argument("--cols", type=int, default=2048, help="DB cols (ipir-sp)")
    p_query.add_argument("--profile", default="p14", choices=sorted(ipir_sp_backend.PROFILE_BITS))
    p_query.set_defaults(func=_cmd_query)

    p_bench = sub.add_parser("bench", help="Run reproducible benchmark suite")
    p_bench.add_argument("--skip-ipir-sp", action="store_true")
    p_bench.add_argument("--quick", action="store_true")
    p_bench.add_argument("--dpf-sizes", default=None)
    p_bench.add_argument("--simple-sizes", default=None)
    p_bench.add_argument("--samples", type=int, default=5)
    p_bench.set_defaults(func=_cmd_bench)

    p_test = sub.add_parser("test-check", help="Run pytest suite")
    p_test.set_defaults(func=_cmd_test_check)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
