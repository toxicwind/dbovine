"""
Benchmark harness for the RTX 3090 4-slice signed-INT8 mod-2^32 tensor-core PIR kernel.

Measures across safe DB sizes respecting free VRAM headroom (>= 2.0 GiB reserved):
  - Exactness verification (0-bit error vs CPU reference & SimplePIR decryption)
  - End-to-end query latency (ms): includes query byte-slice packing + _int_mm + shift/bias recombine
  - Pre-packed kernel latency (ms): isolates pure _int_mm + shift/bias recombine
  - Effective scan throughput (GB/s = bytes / 1e9 / s) for single query (B=1) and batched (B=8)
  - Query / response wire bytes (raw SimplePIR matrix-scan vector sizes)
  - Peak GPU VRAM usage (MiB)

Writes bench_results.json in the same directory.
"""

from __future__ import annotations

import json
import os
import platform
import time
from pathlib import Path

import numpy as np
import torch

from pir_kernel import Int8TensorCorePIR, MAX_CHUNK_ROWS, verify_exactness


VRAM_HEADROOM_GIB = 2.0
BYTES_PER_GB = 1e9  # Decimal GB/s for direct comparison with GDDR6X 936.2 GB/s & literature
BYTES_PER_GIB = 1024 ** 3


def _bench_cuda_fn(fn, warmup: int = 5, iters: int = 20) -> tuple[float, float]:
    """Return (median_ms, mean_ms) using CUDA events."""
    for _ in range(warmup):
        fn()
    torch.cuda.synchronize()

    times = []
    start = torch.cuda.Event(enable_timing=True)
    end = torch.cuda.Event(enable_timing=True)
    for _ in range(iters):
        start.record()
        fn()
        end.record()
        torch.cuda.synchronize()
        times.append(start.elapsed_time(end))
    arr = np.array(times, dtype=np.float64)
    return float(np.median(arr)), float(np.mean(arr))


def choose_shape(target_bytes: int, chunk_rows: int = MAX_CHUNK_ROWS) -> tuple[int, int]:
    """
    Pick (R, C) close to SandwichPIR / SimplePIR square-ish aspect ratios where
    each chunk has R_i <= 65,536 (multiple of 8) and C is a multiple of 8.
    """
    # Use C = 32768 (32 KB records, matching SandwichPIR ePrint 2026/1816) for >= 256 MB
    if target_bytes >= 256 * 1024 * 1024:
        C = 32768
        R = max(8, (target_bytes // C // 8) * 8)
        # Ensure R divides cleanly into chunks of <= chunk_rows with multiples of 8
        if R > chunk_rows:
            n_chunks = R // chunk_rows
            rem = R - n_chunks * chunk_rows
            if rem != 0 and rem % 8 != 0:
                R = n_chunks * chunk_rows
        return R, C
    C = 4096
    R = max(8, (target_bytes // C // 8) * 8)
    return R, C


def main() -> None:
    assert torch.cuda.is_available(), "CUDA is required"
    device_name = torch.cuda.get_device_name(0)
    cc_major, cc_minor = torch.cuda.get_device_capability(0)
    free_start, total_vram = torch.cuda.mem_get_info()
    max_usable_bytes = free_start - int(VRAM_HEADROOM_GIB * BYTES_PER_GIB)

    print(f"GPU: {device_name} (sm_{cc_major}{cc_minor})")
    print(f"VRAM: {free_start / BYTES_PER_GIB:.2f} GiB free / {total_vram / BYTES_PER_GIB:.2f} GiB total")
    print(f"Safe budget (keeping {VRAM_HEADROOM_GIB:.1f} GiB headroom): {max_usable_bytes / BYTES_PER_GIB:.2f} GiB")

    # 1. Exactness verification
    print("\n[1/2] Verifying 0-bit exactness against CPU reference...")
    verif = verify_exactness()
    for k, v in verif.items():
        print(f"  {k}: {v}")
    torch.cuda.empty_cache()

    # 2. Sweep safe DB sizes: 256 MiB, 1 GiB, 4 GiB, 8 GiB, 12 GiB, 16 GiB (capped by free - 2 GiB)
    candidate_sizes_mib = [256, 1024, 4096, 8192, 12288, 16384]
    bench_entries = []

    print("\n[2/2] Running measured benchmarks...")
    header = (
        f"{'DB Size':>10} {'Shape (R x C)':>18} {'E2E B=1':>10} {'GB/s':>8} "
        f"{'Pre B=1':>10} {'GB/s':>8} {'E2E B=8':>10} {'Eff GB/s':>9} "
        f"{'Peak MiB':>9} {'Wire KB':>9}"
    )
    print(header)
    print("-" * len(header))

    for mib in candidate_sizes_mib:
        target_bytes = mib * 1024 * 1024
        # Leave margin for working buffers (~64 MiB) + headroom
        if target_bytes + 128 * 1024 * 1024 > max_usable_bytes:
            print(f"  Skipping {mib} MiB (exceeds safe free VRAM budget)")
            continue

        R, C = choose_shape(target_bytes)
        actual_bytes = R * C
        iters = 30 if mib <= 1024 else (15 if mib <= 4096 else 8)
        warmup = 5 if mib <= 4096 else 3

        torch.cuda.empty_cache()
        torch.cuda.reset_peak_memory_stats()

        pir = Int8TensorCorePIR.from_random_db(R, C, chunk_rows=MAX_CHUNK_ROWS, device="cuda")

        # Single query B=1
        q1 = torch.randint(-2**31, 2**31 - 1, (R,), dtype=torch.int32, device="cuda")
        q1_tiles, q1_bias, _ = pir.prepack(q1)
        e2e1_med, e2e1_mean = _bench_cuda_fn(lambda: pir.scan(q1), warmup=warmup, iters=iters)
        pre1_med, pre1_mean = _bench_cuda_fn(
            lambda: pir.scan_prepacked(q1_tiles, q1_bias, 1), warmup=warmup, iters=iters
        )

        # Batched query B=8 (fills all 32 rows of the single M=32 tensor-core tile!)
        q8 = torch.randint(-2**31, 2**31 - 1, (8, R), dtype=torch.int32, device="cuda")
        q8_tiles, q8_bias, _ = pir.prepack(q8)
        e2e8_med, e2e8_mean = _bench_cuda_fn(lambda: pir.scan(q8), warmup=warmup, iters=iters)
        pre8_med, pre8_mean = _bench_cuda_fn(
            lambda: pir.scan_prepacked(q8_tiles, q8_bias, 8), warmup=warmup, iters=iters
        )

        peak_vram_bytes = torch.cuda.max_memory_allocated()
        free_during, _ = torch.cuda.mem_get_info()

        e2e1_gbps = (actual_bytes / BYTES_PER_GB) / (e2e1_med / 1e3)
        pre1_gbps = (actual_bytes / BYTES_PER_GB) / (pre1_med / 1e3)
        e2e8_eff_gbps = (8 * actual_bytes / BYTES_PER_GB) / (e2e8_med / 1e3)
        pre8_eff_gbps = (8 * actual_bytes / BYTES_PER_GB) / (pre8_med / 1e3)

        query_bytes = 4 * R
        response_bytes = 4 * C
        total_wire_bytes = query_bytes + response_bytes

        label = f"{mib / 1024:.0f} GiB" if mib >= 1024 else f"{mib} MiB"
        print(
            f"{label:>10} {f'{R}x{C}':>18} {e2e1_med:>8.3f}ms {e2e1_gbps:>8.1f} "
            f"{pre1_med:>8.3f}ms {pre1_gbps:>8.1f} {e2e8_med:>8.3f}ms {e2e8_eff_gbps:>9.1f} "
            f"{peak_vram_bytes / (1024**2):>9.1f} {total_wire_bytes / 1024:>9.1f}"
        )

        bench_entries.append(
            {
                "label": label,
                "db_bytes": actual_bytes,
                "db_gib": round(actual_bytes / BYTES_PER_GIB, 4),
                "rows": R,
                "cols": C,
                "num_chunks": len(pir.chunks_col_major),
                "chunk_rows_max": max(ch.shape[1] for ch in pir.chunks_col_major),
                "iters": iters,
                "e2e_b1_median_ms": round(e2e1_med, 4),
                "e2e_b1_mean_ms": round(e2e1_mean, 4),
                "e2e_b1_gb_s": round(e2e1_gbps, 2),
                "prepacked_b1_median_ms": round(pre1_med, 4),
                "prepacked_b1_mean_ms": round(pre1_mean, 4),
                "prepacked_b1_gb_s": round(pre1_gbps, 2),
                "e2e_b8_median_ms": round(e2e8_med, 4),
                "e2e_b8_mean_ms": round(e2e8_mean, 4),
                "e2e_b8_effective_gb_s": round(e2e8_eff_gbps, 2),
                "prepacked_b8_median_ms": round(pre8_med, 4),
                "prepacked_b8_effective_gb_s": round(pre8_eff_gbps, 2),
                "query_wire_bytes_b1": query_bytes,
                "response_wire_bytes_b1": response_bytes,
                "total_wire_bytes_b1": total_wire_bytes,
                "peak_vram_allocated_mib": round(peak_vram_bytes / (1024**2), 2),
                "free_vram_during_mib": round(free_during / (1024**2), 2),
            }
        )

        del pir, q1, q1_tiles, q1_bias, q8, q8_tiles, q8_bias
        torch.cuda.empty_cache()

    # Extrapolation to 16 TB (16 * 10^12 bytes) purely from the largest measured DB entry
    best = bench_entries[-1]
    tb16_bytes = 16e12
    extrapolated_1x_ms = (tb16_bytes / BYTES_PER_GB) / best["e2e_b1_gb_s"] * 1e3
    extrapolated_32x_ms = extrapolated_1x_ms / 32.0
    extrapolated_32x_b8_eff_ms = (tb16_bytes / BYTES_PER_GB) / (32.0 * best["e2e_b8_effective_gb_s"]) * 1e3

    payload = {
        "schema_version": 1,
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "hardware": {
            "gpu_name": device_name,
            "compute_capability": f"{cc_major}.{cc_minor}",
            "total_vram_mib": round(total_vram / (1024**2), 2),
            "free_vram_start_mib": round(free_start / (1024**2), 2),
            "headroom_reserved_gib": VRAM_HEADROOM_GIB,
            "theoretical_gddr6x_gb_s": 936.2,
            "torch_version": torch.__version__,
            "cuda_version": torch.version.cuda,
            "python_version": platform.python_version(),
        },
        "exactness_verification": verif,
        "measured_benchmarks": bench_entries,
        "extrapolations_16tb_linear_bandwidth": {
            "note": "Extrapolated linearly from measured largest single-GPU e2e bandwidth; excludes network/PCIe/NVMe/ring-packing overhead.",
            "source_db_label": best["label"],
            "source_e2e_b1_gb_s": best["e2e_b1_gb_s"],
            "source_e2e_b8_effective_gb_s": best["e2e_b8_effective_gb_s"],
            "target_db_bytes": int(tb16_bytes),
            "1x_rtx3090_b1_latency_ms": round(extrapolated_1x_ms, 1),
            "32x_rtx3090_b1_latency_ms": round(extrapolated_32x_ms, 1),
            "32x_rtx3090_b8_effective_per_query_ms": round(extrapolated_32x_b8_eff_ms, 1),
        },
    }

    out_path = Path(__file__).parent / "bench_results.json"
    out_path.write_text(json.dumps(payload, indent=2) + "\n")
    print(f"\nSaved measured results to {out_path}")


if __name__ == "__main__":
    main()
