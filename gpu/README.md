# dbovine-gpu — RTX 3090 INT8 Tensor-Core PIR Kernel

A runnable, single-server **4-slice signed-INT8 `mod 2^32` tensor-core matrix-scan PIR kernel** built on stock `torch._int_mm` (Ampere SM86 INT8 tensor cores), inspired by [VIPIR (arXiv:2606.11536)](https://arxiv.org/abs/2606.11536) and [SandwichPIR (ePrint 2026/1816)](https://eprint.iacr.org/2026/1816).

No custom CUDA compilation is required: all matrix scans dispatch cuBLASLt TN INT8 tensor-core kernels directly through PyTorch while keeping exact `mod 2^32` wrap-around semantics with **zero `.satfinite` overflow**.

## Files

- `pir_kernel.py` — `Int8TensorCorePIR` engine, chunked column-major layout, `M=32` tile packing (1 query in rows `0..3`, or up to 8 independent queries in rows `0..31`), and exactness verification suite against a CPU reference.
- `bench_pir.py` — End-to-end and pre-packed latency/throughput benchmark harness (enforces a 2.0 GiB free VRAM headroom).
- `bench_results.json` — Raw measured benchmark output and metadata.

## How Exact `mod 2^32` Arithmetic Works

Ampere `mma.sync.aligned.m16n8k32.row.col.satfinite.s32.s8.s8.s32` multiplies signed `int8` values in `[-128, 127]` and accumulates into saturating `int32`. To compute the exact `uint32` inner product `y = q^T D_u (mod 2^32)` over an unsigned byte database `D_u ∈ {0..255}^(R×C)`:

1. **Shift database to signed INT8**: `D_s = D_u - 128 ∈ [-128, 127]`, stored offline in column-major layout `(C, R_chunk)` so `chunk.t()` is a zero-copy transpose view matching cuBLASLt TN tensor-core requirements.
2. **Decompose `uint32` query into 4 signed INT8 slices**: for `k ∈ {0, 1, 2, 3}`, extract `u_k = (q >> 8k) & 0xFF` and shift `s_k = u_k - 128 ∈ [-128, 127]`.
3. **Chunk to prevent `.satfinite` saturation**: each elementwise product satisfies `|s_k[r] · D_s[r, c]| ≤ 16,384`. With `R_chunk ≤ 65,536`:
   ```
   |Σ_r s_k[r] · D_s[r, c]| ≤ 65,536 × 16,384 = 2^30 < INT32_MAX (2^31 - 1)
   ```
   so saturation is mathematically impossible for any input (2× safety margin).
4. **Pack into one `M=32` tile**: `torch._int_mm` requires `M > 16` and multiples of 8 on CUDA. All 4 byte slices of a single query occupy rows `0..3` of one `M=32` tile (or 8 independent queries fill rows `0..31`), so the database is read from VRAM **once per chunk**.
5. **Exact offset recombination (`mod 2^32`)**:
   ```
   y[c] ≡ Σ_k 2^(8k) · (Σ_chunks acc_{chunk,k}[c])
        + Σ_k 2^(8k) · (128 · Σ_r s_k[r] + 16,384 · R)
        + 0x01010101 · 128 · Σ_r D_s[r, c]    (mod 2^32)
   ```
   The column-sum bias vector is precomputed once offline; the query-sum term is one scalar per query.

### Layout Performance Note (RTX 3090)

| `D_s` Layout (`256 MiB`, `K=65536, N=4096`) | Time (ms) | Effective Scan Bandwidth |
|---|---:|---:|
| Row-major `(K, N)` | 2.515 ms | 106.7 GB/s |
| **Column-major `(N, K).t()`** | **0.368 ms** | **730.3 GB/s** |

## Exactness Verification (Measured)

All checks run on GPU against an exact `uint64` CPU reference (`python pir_kernel.py`):

- `random_multichunk_diff_words`: **0** (`R = 69,632 × C = 512`, crosses the `65,536` chunk boundary)
- `adversarial_saturation_diff_words`: **0** (all-`0xFFFFFFFF` query × all-`0xFF`/`0x00` database, `R = 65,536 × C = 256`)
- `simplepir_recovery_bit_errors`: **0** (`512` recovered bytes, `Δ = 2^24`, `p = 2^8`)
- `batch8_diff_words`: **0** (8 independent queries packed in all 32 rows of one `M=32` tile)

## Measured Benchmarks (Single RTX 3090)

- **GPU**: NVIDIA GeForce RTX 3090 (24 GB GDDR6X, SM 8.6, 936.2 GB/s theoretical peak)
- **Software**: Python 3.12.11, PyTorch `2.9.0.dev20250705+cu129` (CUDA 12.9)
- **Free VRAM headroom**: 2.0 GiB reserved (peak free VRAM remaining at 16 GiB DB was 3,147.5 MiB)
- **Units**: `GB/s = 10^9 bytes / s` (decimal, matching GDDR6X specs). Wire bytes reflect raw SimplePIR query/response vectors (`4·R + 4·C` bytes, excluding offline hint or ring packing).

| DB Size | Shape (`R × C`) | Chunks | E2E B=1 (ms) | E2E B=1 (GB/s) | Pre-packed B=1 (ms) | Pre-packed B=1 (GB/s) | E2E B=8 (ms) | E2E B=8 Eff. (GB/s) | Peak VRAM (MiB) | Raw Wire B=1 (KB) |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 256 MiB | `8,192 × 32,768` | 1 | 0.757 | 354.5 | 0.389 | 690.8 | 0.769 | 2,794.3 | 328.4 | 160.0 |
| 1 GiB | `32,768 × 32,768` | 1 | 1.847 | 581.3 | 1.443 | 744.2 | 1.948 | 4,409.3 | 1,288.4 | 256.0 |
| 4 GiB | `131,072 × 32,768` | 2 | 6.502 | 660.5 | 5.718 | 751.1 | 6.542 | 5,251.9 | 4,616.4 | 640.0 |
| 8 GiB | `262,144 × 32,768` | 4 | 12.453 | 689.8 | 11.420 | 752.2 | 12.702 | 5,410.0 | 8,712.4 | 1,152.0 |
| 12 GiB | `393,216 × 32,768` | 6 | 18.367 | 701.5 | 17.069 | 754.9 | 18.906 | 5,452.2 | 12,808.4 | 1,664.0 |
| **16 GiB** | **`524,288 × 32,768`** | **8** | **24.324** | **706.3** | **22.570** | **761.2** | **25.033** | **5,490.4** | **16,904.4** | **2,176.0** |

At 16 GiB:
- **Pre-packed B=1 scan**: `761.2 GB/s` (**81.3%** of RTX 3090 theoretical GDDR6X peak).
- **End-to-end B=1 scan**: `706.3 GB/s` (**75.4%** of peak; ~1.75 ms spent on query byte-slice packing and recombination).
- **End-to-end B=8 batch scan** (same `M=32` tile): `5,490.4 GB/s` (**5.49 TB/s** effective) in `25.033 ms` total (`3.13 ms` amortized per query).

## Measured vs. Extrapolated Comparison

Numbers below clearly separate **measured single-GPU runs** from **linearly extrapolated** multi-terabyte estimates and **published literature baselines**.

| System | Hardware | DB Size | Latency | Throughput | Communication | Type |
|---|---|---:|---:|---:|---:|---|
| **dbovine-gpu (this work)** | 1× RTX 3090 (24 GB) | 4 GiB | 6.50 ms | 660.5 GB/s | 640 KB raw* | **Measured** (E2E B=1) |
| **dbovine-gpu (this work)** | 1× RTX 3090 (24 GB) | 16 GiB | 24.32 ms | 706.3 GB/s | 2,176 KB raw* | **Measured** (E2E B=1) |
| [SandwichPIR (ePrint 2026/1816)](https://eprint.iacr.org/2026/1816) | 1× NVIDIA L40S | 4 GB | 8 ms | 488 GB/s | 688 KB (no offline hint) | Published |
| [BevoDB (arXiv:2612.27817)](https://arxiv.org/abs/2612.27817) | 32× commodity CPU servers | 16 TB | 952 ms | — | 914 KB (no offline hint) | Published |
| **dbovine-gpu (linear extrap.)** | 1× RTX 3090 (streaming) | 16 TB | ~22,654 ms | 706.3 GB/s | — | **Extrapolated**† |
| **dbovine-gpu (linear extrap.)** | 32× RTX 3090 (sharded) | 16 TB | ~707.9 ms | 22.6 TB/s | — | **Extrapolated**† |
| **dbovine-gpu (linear extrap.)** | 32× RTX 3090 (B=8 tile) | 16 TB | ~91.1 ms/q | 175.7 TB/s | — | **Extrapolated**† |

\* Raw SimplePIR matrix-scan wire bytes (`4·R + 4·C`). Does not yet include SandwichPIR-style hint compression / ring packing or offline hint transfer.  
† Linear bandwidth extrapolation from the measured 16 GiB single-GPU end-to-end rate (`706.29 GB/s` B=1, `5,490.38 GB/s` B=8 effective). Excludes inter-GPU network aggregation, PCIe/NVMe streaming latency, and ring-packing/decryption overhead.

Note on VRAM capacity at 16 TB: sharding 16 TB across 32× 24 GB GPUs is `500 GB/GPU` (exceeds VRAM), so real 16 TB deployment on RTX 3090s requires either host-RAM/NVMe streaming (PCIe-bound) or higher-capacity/more GPUs. The `32× RTX 3090` row reflects pure GDDR6X scan compute/bandwidth parity against BevoDB's 32-server CPU baseline.

## Reproduce

```bash
python pir_kernel.py   # exactness verification (0-bit error check)
python bench_pir.py    # benchmark sweep -> writes bench_results.json
```
