# Benchmarks

Every DBovine figure below is **measured directly on real hardware** with zero mocked paths. Extrapolations and published literature numbers are separated explicitly below.

## Test Host Specifications

- **CPU:** AMD Ryzen 7 8700F 8-Core Processor (8 cores / 16 threads, AVX-512F/DQ/BW/VL/VNNI/VBMI, VAES, AES-NI, SHA-NI)
- **Cache:** L1d 256 KiB (×8), L1i 256 KiB (×8), L2 8 MiB (×8), L3 16 MiB
- **Memory:** 62 GiB RAM
- **GPU:** NVIDIA GeForce RTX 3090 (compute capability `8.6`, `24,122.5 MiB` total VRAM, `936.2 GB/s` theoretical GDDR6X bandwidth)
- **Runtimes:** CPU: Python `3.14.7`, `pytest 9.2.0`, NumPy `2.5`, `cryptography 50` (OpenSSL AES-NI), Rust `1.89.0` (release, `opt-level = 3, lto = "thin", codegen-units = 1`); GPU: Python `3.12.11`, PyTorch `2.9.0.dev20250705+cu129`, CUDA `12.9`
- **Upstream `valargroup/ipir-sp` commit:** `791b528` (`simplepir-p14-v1`)

## Reproducible Commands

```bash
pip install -r requirements.txt
python3 -m pytest -q            # 16 passed (skips live ipir-sp if unbuilt)
python3 bench.py --skip-ipir-sp # CPU JSON suite + peak RSS
python3 gpu/bench_pir.py        # RTX 3090 CUDA benchmark (requires CUDA GPU + PyTorch)
```

---

## End-to-End Suite (`python3 bench.py`)

Python process peak RSS: **`63.5 MB`** (each `ipir-sp` run spawns a separate release binary whose own peak RSS is measured via `/usr/bin/time -f "RSS_KB=%M"`).

### 2-Server DPF-FSS & 1-Server NumPy SimplePIR

| Backend | Servers | `N` | `rec_b` | p50 E2E | p95 E2E | p50 Server | Wire (up+down) | Hint | Throughput |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `dpf-sha256` | 2 | `256` | `64 B` | `1.45 ms` | `5.22 ms` | — | `442 B` | `0 KB` | `10.81 MB/s` |
| `dpf-aes` | 2 | `256` | `64 B` | `1.37 ms` | `2.24 ms` | — | `442 B` | `0 KB` | `11.38 MB/s` |
| `dpf-sha256` | 2 | `1,024` | `64 B` | `6.44 ms` | `7.85 ms` | — | `510 B` | `0 KB` | `9.70 MB/s` |
| `dpf-aes` | 2 | `1,024` | `64 B` | `3.82 ms` | `4.91 ms` | — | `510 B` | `0 KB` | `16.34 MB/s` |
| `dpf-sha256` | 2 | `4,096` | `64 B` | `31.36 ms` | `41.48 ms` | — | `578 B` | `0 KB` | `7.97 MB/s` |
| `dpf-aes` | 2 | `4,096` | `64 B` | `19.55 ms` | `22.62 ms` | — | `578 B` | `0 KB` | `12.79 MB/s` |
| `dpf-aes` | 2 | `16,384` | `64 B` | `93.27 ms` | `103.80 ms` | — | `646 B` | `0 KB` | `10.72 MB/s` |
| `dpf-aes` | 2 | `65,536` | `64 B` | `241.20 ms` | `263.20 ms` | — | `714 B` | `0 KB` | `16.58 MB/s` |
| `simple-pir` | **1** | `65,536` | `1 B` | `0.13 ms` | `0.27 ms` | `0.05 ms` | `2,048 B` | `128.0 KB` | **`5,436.1 MB/s`** |
| `simple-pir` | **1** | `1,048,576` | `1 B` | `0.87 ms` | `0.91 ms` | `0.66 ms` | `8,192 B` | `512.0 KB` | **`6,083.6 MB/s`** |

### Isolated `dpf.eval_all` Speedup (AES-NI Batched vs SHA-256 Reference)

Prior isolated microbenchmark on the same CPU (`dpf.py`):

| Domain `N` | `sha256` (ref) | `aes` (AES-NI batched) | Speedup |
| --- | --- | --- | --- |
| `1,024` | `2.36 ms` | `0.43 ms` | **5.5×** |
| `4,096` | `7.03 ms` | `0.66 ms` | **10.6×** |
| `16,384` | `31.09 ms` | `2.15 ms` | **14.5×** |

---

## `ipir-sp` Single-Server Rust Backend

Measured via `python3 bench.py` invoking `valargroup/ipir-sp` (`target/release/examples/inspiring_e2e`, `profile=simplepir-p14-v1`, `threads=16`, `samples=5` after 3 untimed warmups, `correct=true` on every sample).

| Shape (`rows × cols`) | Logical DB (14-bit) | u16 DB Storage | Item Size | Blocks | Offline | Public Params (`c1`) | Upload | Download | Total Wire | Client p50 | Server p50 (p95) | Decode p50 | E2E p50 (p95) | Matvec Scan | Peak RSS |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `2,048 × 2,048` | `7.0 MiB` | `8.0 MiB` | `3,584 B` | `1` | `1.131 s` | `14,336 B` | `96,256 B` | `5,120 B` | `101,376 B` | `11.74 ms` | `3.22 ms` (`6.35`) | `1.46 ms` | `16.40 ms` (`19.93`) | `30.73 GiB/s` | `382.4 MB` |
| `4,096 × 8,192` | `56.0 MiB` | `64.0 MiB` | `14,336 B` | `4` | `1.611 s` | `57,344 B` | `106,496 B` | `20,480 B` | `126,976 B` | `12.51 ms` | `11.73 ms` (`12.55`) | `1.94 ms` | `26.45 ms` (`27.47`) | `41.49 GiB/s` | `1,541.5 MB` |
| `8,192 × 8,192` | `112.0 MiB` | `128.0 MiB` | `14,336 B` | `4` | `1.723 s` | `57,344 B` | `128,000 B` | `20,480 B` | `148,480 B` | `14.98 ms` | `13.01 ms` (`14.35`) | `1.99 ms` | `29.76 ms` (`32.01`) | **`42.12 GiB/s`** | `1,599.6 MB` |
| `16,384 × 8,192` | `224.0 MiB` | `256.0 MiB` | `14,336 B` | `4` | `1.852 s` | `57,344 B` | `169,984 B` | `20,480 B` | `190,464 B` | `21.48 ms` | `18.55 ms` (`19.98`) | `2.03 ms` | `41.74 ms` (`43.84`) | `41.26 GiB/s` | `1,730.4 MB` |

### Server-Side Stage Breakdown (`p50`)

| Shape (`rows × cols`) | `parse_ms` | `matvec_ms` | `packing_ms` | `serialize_ms` | `query_bits` |
| --- | --- | --- | --- | --- | --- |
| `2,048 × 2,048` | `0.016 ms` | `0.25 ms` | `2.73 ms` | `0.148 ms` | `40` |
| `4,096 × 8,192` | `0.031 ms` | `1.51 ms` | `9.30 ms` | `0.544 ms` | `40` |
| `8,192 × 8,192` | `0.070 ms` | `2.97 ms` | `9.13 ms` | `0.675 ms` | `41` |
| `16,384 × 8,192` | `0.145 ms` | `6.06 ms` | `11.32 ms` | `0.541 ms` | `41` |

**Note on cache residency & scaling:** At `8–256 MiB` (`u16`), `matvec_ms` scales nearly linearly with rows (`0.25 → 1.51 → 2.97 → 6.06 ms`) and sustains **~41–42 GiB/s** on 16 threads. At larger multi-GB databases (like upstream's 1.8 GiB deployed snapshot on Xeon Platinum 8358), DRAM bandwidth dominates rather than L3 cache.

---

## RTX 3090 Single-Server GPU Backend (`gpu/`)

Measured via `python3 gpu/bench_pir.py` on `NVIDIA GeForce RTX 3090` (`24,122.5 MiB` VRAM, CUDA `12.9`, PyTorch `2.9.0.dev20250705+cu129`). Full raw JSON: [`gpu/bench_results.json`](../gpu/bench_results.json).

**Exactness verification:** `random_multichunk_diff_words = 0`, `adversarial_saturation_diff_words = 0`, `simplepir_recovery_bit_errors = 0` (512 bytes recovered), `batch8_diff_words = 0`, **`all_passed = true`**.

| DB Size | Shape (`rows × cols`) | Chunks | E2E `B=1` med (GB/s) | Pre-packed `B=1` med (GB/s) | E2E `B=8` med (eff. GB/s) | Pre-packed `B=8` (eff. GB/s) | Wire `B=1` (up+down) | Peak VRAM |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `256 MiB` | `8,192 × 32,768` | `1` | `0.76 ms` (`354.5`) | `0.39 ms` (`690.8`) | `0.77 ms` (`2,794.3`) | `0.41 ms` (`5,295.8`) | `163,840 B` | `328.4 MiB` |
| `1 GiB` | `32,768 × 32,768` | `1` | `1.85 ms` (`581.3`) | `1.44 ms` (`744.2`) | `1.95 ms` (`4,409.3`) | `1.46 ms` (`5,870.3`) | `262,144 B` | `1,288.4 MiB` |
| **`4 GiB`** | `131,072 × 32,768` | `2` | **`6.50 ms` (`660.5`)** | `5.72 ms` (`751.1`) | `6.54 ms` (`5,251.9`) | `5.80 ms` (`5,922.1`) | `655,360 B` | `4,616.4 MiB` |
| `8 GiB` | `262,144 × 32,768` | `4` | `12.45 ms` (`689.8`) | `11.42 ms` (`752.2`) | `12.70 ms` (`5,410.0`) | `11.52 ms` (`5,966.3`) | `1,179,648 B` | `8,712.4 MiB` |
| `12 GiB` | `393,216 × 32,768` | `6` | `18.37 ms` (`701.5`) | `17.07 ms` (`754.9`) | `18.91 ms` (`5,452.2`) | `17.57 ms` (`5,867.7`) | `1,703,936 B` | `12,808.4 MiB` |
| **`16 GiB`** | `524,288 × 32,768` | `8` | **`24.32 ms` (`706.3`)** | **`22.57 ms` (`761.2`)** | **`25.03 ms` (`5,490.4`)** | **`23.24 ms` (`5,913.3`)** | `2,228,224 B` | `16,904.4 MiB` |

### Extrapolations to 16 TB (Not Measured)

Derived linearly from the measured `16 GiB` RTX 3090 E2E bandwidth (`706.29 GB/s` at `B=1`, `5,490.38 GB/s` effective at `B=8`). **Excludes** inter-node network, PCIe/NVMe streaming, ring packing, and hint compression overhead:

| Target Scale | Topology | Batch | Projected Latency (Linear Extrapolation) |
| --- | --- | --- | --- |
| `16 TB` | 1× RTX 3090 | `B=1` | `~22,653.6 ms` |
| `16 TB` | **32× RTX 3090** | `B=1` | **`~707.9 ms`** |
| `16 TB` | **32× RTX 3090** | `B=8` | **`~91.1 ms / query`** (effective) |

---

## Networked 2-Server Verification

- **2-process loopback HTTP (`pir_server.py`, `N=4,096`, `rec=64 B`):** `ok: true`, `38.37 ms`, `578 B` total wire (`450 B` keys + `128 B` answers), zero shared memory.
- **Cross-host 2-server verification (2 distinct Linux hosts, `N=4,096`, `rec=64 B`, stdlib SHA-256):** `ok: true`, `12.53 ms` host A compute, `31.09 ms` host B compute (Python 3.6), `180.99 ms` remote RTT+compute, `578 B` total wire.

---

## External Reference Numbers (Not Measured in This Repo)

| System | Hardware | Shape / Scale | Server Time / E2E | Total Wire | Client Hint | Public Code |
| --- | --- | --- | --- | --- | --- | --- |
| **BevoDB** ([arXiv:2612.27817](https://arxiv.org/abs/2612.27817)) | 32× AWS `m7a.48xlarge` (192 vCPUs, 768 GB DDR5 each) | `16 TB` (cluster) | `952.40 ± 3.65 ms` e2e (`790.21 ms` scan, `115.78 ms` pack, `10.24 ms` worker fold) | `914 KB` (`904 KB` up + `10 KB` down) | None | None linked |
| **BevoDB** (1 server) | 1× AWS `m7a.48xlarge` | `512 GB` | `922 ms` (`645 GB/s` scan alone) | — | None | None linked |
| **BevoDB** (1 thread) | 1× AWS `m7i.24xlarge` | `64 GB` | `7.0 s` (vs `10.6 s` ReInsPIRe) | `714 KB` | None | None linked |
| **`valargroup/ipir-sp`** (upstream Xeon) | Xeon Platinum 8358 (8 cores, AVX-512) | `28,672 × 32,768` (`16` blocks, `49.9M` records) | `122 ms` server (`52 ms` matvec, `67 ms` pack) | `318,464 B` (`236,544 B` up + `81,920 B` down) | None | [GitHub](https://github.com/valargroup/ipir-sp) |
