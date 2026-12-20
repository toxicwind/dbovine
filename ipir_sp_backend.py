#!/usr/bin/env python3
"""Thin Python wrapper around the valargroup/ipir-sp Rust release binary.

Integrates real single-server SimplePIR + InspiRING.Pack (ePrint 2025/1352)
into dbovine alongside the Python 2-server DPF-FSS (dpf.py) and 1-server
NumPy SimplePIR (simple_pir.py) backends.

Binary discovery order (no machine-specific paths hardcoded):
  1. Explicit `bin_path` argument
  2. `DBOVINE_IPIR_SP_BIN` environment variable
  3. Sibling clone `../ipir-sp-eval/target/release/examples/inspiring_e2e`
  4. `inspiring_e2e` on `$PATH`
"""
from __future__ import annotations

import argparse
import json
import os
import re
import resource
import shutil
import subprocess
from pathlib import Path
from typing import Any

PROFILE_BITS = {
    "p14": 14,
    "p16q46": 16,
    "p16q48": 16,
    "p16q49": 16,
}

_RSS_RE = re.compile(r"RSS_KB=(\d+)")


def _pct(vals: list[float], p: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return s[idx]


def find_binary(bin_path: str | Path | None = None) -> Path | None:
    """Locate the compiled ipir-sp `inspiring_e2e` release binary."""
    if bin_path is not None:
        p = Path(bin_path)
        return p if p.is_file() and os.access(p, os.X_OK) else None

    env_bin = os.environ.get("DBOVINE_IPIR_SP_BIN")
    if env_bin:
        p = Path(env_bin)
        if p.is_file() and os.access(p, os.X_OK):
            return p

    repo_root = Path(__file__).resolve().parent
    sibling = repo_root.parent / "ipir-sp-eval" / "target" / "release" / "examples" / "inspiring_e2e"
    if sibling.is_file() and os.access(sibling, os.X_OK):
        return sibling

    on_path = shutil.which("inspiring_e2e")
    if on_path:
        return Path(on_path)

    return None


def find_http_binaries() -> dict[str, Path | None]:
    """Locate optional compiled ipir-sp HTTP server/client release binaries."""
    repo_root = Path(__file__).resolve().parent
    base = repo_root.parent / "ipir-sp-eval" / "target" / "release"
    srv = base / "server"
    cli = base / "client"
    return {
        "server": srv if srv.is_file() and os.access(srv, os.X_OK) else None,
        "client": cli if cli.is_file() and os.access(cli, os.X_OK) else None,
    }


def is_available(bin_path: str | Path | None = None) -> bool:
    return find_binary(bin_path) is not None


def parse_output(stdout: str, stderr: str = "", profile: str = "p14") -> dict[str, Any]:
    """Parse JSONL output from `inspiring_e2e` and optional `/usr/bin/time` RSS."""
    setup: dict[str, Any] | None = None
    samples: list[dict[str, Any]] = []
    for line in stdout.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        obj = json.loads(line)
        if obj.get("kind") == "setup":
            setup = obj
        elif obj.get("kind") == "sample":
            samples.append(obj)

    if setup is None:
        raise ValueError("Missing setup JSON line from ipir-sp output")
    if not samples:
        raise ValueError("Missing sample JSON lines from ipir-sp output")
    if not all(s.get("correct") is True for s in samples):
        raise ValueError("One or more ipir-sp samples failed correctness check")

    rows = int(setup["rows"])
    cols = int(setup["cols"])
    pbits = PROFILE_BITS.get(profile, 14)
    logical_db_bytes = (rows * cols * pbits) / 8.0
    storage_db_bytes = rows * cols * 2  # encoded as u16 matrix
    item_bytes = (cols * pbits) / 8.0

    server_ms = [float(s["server_ms"]) for s in samples]
    matvec_ms = [float(s["matvec_ms"]) for s in samples]
    packing_ms = [float(s["packing_ms"]) for s in samples]
    parse_ms = [float(s["parse_ms"]) for s in samples]
    serialize_ms = [float(s["serialize_ms"]) for s in samples]
    client_ms = [float(s["client_ms"]) for s in samples]
    decode_ms = [float(s["decode_ms"]) for s in samples]
    e2e_ms = [c + srv + dec for c, srv, dec in zip(client_ms, server_ms, decode_ms)]

    srv_p50 = _pct(server_ms, 50)
    matvec_p50 = _pct(matvec_ms, 50)
    upload_bytes = int(samples[0]["upload_bytes"])
    download_bytes = int(samples[0]["download_bytes"])
    published_bytes = int(setup["published_bytes"])

    peak_rss_mb: float | None = None
    m = _RSS_RE.search(stderr + "\n" + stdout)
    if m:
        peak_rss_mb = round(int(m.group(1)) / 1024.0, 1)

    return {
        "route": "ipir-sp",
        "servers": 1,
        "profile": str(setup.get("profile", profile)),
        "rows": rows,
        "cols": cols,
        "n": rows * cols,
        "item_bytes": int(item_bytes) if item_bytes.is_integer() else round(item_bytes, 2),
        "logical_db_mib": round(logical_db_bytes / (1024 * 1024), 2),
        "storage_db_mib": round(storage_db_bytes / (1024 * 1024), 2),
        "rlwe_blocks": cols // 2048,
        "threads": int(setup["threads"]),
        "query_bits": int(setup["query_bits"]),
        "offline_s": round(float(setup["offline_s"]), 3),
        "published_bytes": published_bytes,
        "upload_bytes": upload_bytes,
        "download_bytes": download_bytes,
        "wire_b": upload_bytes + download_bytes,
        "hint_kb": 0.0,
        "client_p50_ms": round(_pct(client_ms, 50), 2),
        "decode_p50_ms": round(_pct(decode_ms, 50), 2),
        "parse_p50_ms": round(_pct(parse_ms, 50), 3),
        "matvec_p50_ms": round(matvec_p50, 2),
        "packing_p50_ms": round(_pct(packing_ms, 50), 2),
        "serialize_p50_ms": round(_pct(serialize_ms, 50), 3),
        "server_p50_ms": round(srv_p50, 2),
        "server_p95_ms": round(_pct(server_ms, 95), 2),
        "p50_ms": round(_pct(e2e_ms, 50), 2),
        "p95_ms": round(_pct(e2e_ms, 95), 2),
        "matvec_gib_s": round((storage_db_bytes / (1024**3)) / max(matvec_p50 / 1000.0, 1e-9), 2),
        "peak_rss_mb": peak_rss_mb,
        "correct": True,
    }


def run_once(
    rows: int = 2048,
    cols: int = 2048,
    profile: str = "p14",
    samples: int = 5,
    bin_path: str | Path | None = None,
    threads: int | None = None,
) -> dict[str, Any]:
    """Execute the real Rust `ipir-sp` binary and return measured metrics."""
    binary = find_binary(bin_path)
    if binary is None:
        raise FileNotFoundError(
            "Could not locate compiled ipir-sp binary. Build valargroup/ipir-sp "
            "with `cargo build --release -p ipir-sp --example inspiring_e2e` and "
            "set DBOVINE_IPIR_SP_BIN or place the clone at ../ipir-sp-eval."
        )

    cmd = [str(binary), str(rows), str(cols), profile, str(samples)]
    time_bin = shutil.which("time")
    if time_bin == "/usr/bin/time" or Path("/usr/bin/time").is_file():
        cmd = ["/usr/bin/time", "-f", "RSS_KB=%M", *cmd]

    env = os.environ.copy()
    if threads is not None:
        env["BENCH_THREADS"] = str(threads)

    proc = subprocess.run(cmd, capture_output=True, text=True, check=True, env=env)
    result = parse_output(proc.stdout, proc.stderr, profile=profile)
    if result["peak_rss_mb"] is None:
        result["peak_rss_mb"] = round(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024.0, 1)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Run valargroup/ipir-sp single-server PIR benchmark.")
    parser.add_argument("--rows", type=int, default=2048)
    parser.add_argument("--cols", type=int, default=2048)
    parser.add_argument("--profile", default="p14", choices=sorted(PROFILE_BITS))
    parser.add_argument("--samples", type=int, default=5)
    parser.add_argument("--threads", type=int, default=None)
    parser.add_argument("--bin", dest="bin_path", default=None)
    args = parser.parse_args()
    print(json.dumps(run_once(args.rows, args.cols, args.profile, args.samples, args.bin_path, args.threads), indent=2))


if __name__ == "__main__":
    main()
