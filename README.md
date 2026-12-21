<p align="center">
  <img src="assets/banner-sensorium.png" alt="DBovine — Multi-Backend Private Information Retrieval — Zero Vaporware" width="100%" />
</p>

# DBovine

[![CI](https://github.com/toxicwind/dbovine/actions/workflows/ci.yml/badge.svg)](https://github.com/toxicwind/dbovine/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)
[![Bun 1.4.6+](https://img.shields.io/badge/bun-1.4.6%2B-black.svg?logo=bun)](package.json)
[![Rust backend: ipir-sp](https://img.shields.io/badge/rust%20backend-ipir--sp-orange.svg)](docs/CREDITS.md#upstream-code-reused)
[![CUDA: RTX 3090](https://img.shields.io/badge/CUDA-RTX%203090%20%7C%20706%20GB%2Fs-76b900.svg)](gpu/README.md)
[![Tests](https://img.shields.io/badge/pytest-21%20passed-brightgreen.svg)](tests/)

**Runnable, zero-vaporware Private Information Retrieval across four backends — 2-server DPF-FSS, 1-server NumPy SimplePIR, 1-server Rust `ipir-sp` (`InspiRING.Pack`), and 1-server CUDA RTX 3090 SimplePIR (`gpu/`) — with honest wire-byte accounting and reproducible benchmarks.**

Named with a nod to UT Austin's **Bevo** (Longhorn) and inspired by [**BevoDB**](https://arxiv.org/abs/2612.27817) (Mathai, Chen, Wu, Chidambaram, Dec 2026), **DBovine** puts real, runnable PIR code in your hands today — no hidden mocks, no unverified claims, and **0-bit error** verified on both CPU and RTX 3090 GPU.

## 10-Second Quickstart (Bun Library + Python Backends)

<p align="center">
  <img src="assets/demo-pir.svg" alt="DBovine live Bun selftest and private AST lookup demo" width="100%" />
</p>

```bash
# Bun library & DPF-FSS hot path (1.36x-1.56x faster AES-DPF, 13.19x faster cold CLI)
bun test src/
bun run selftest

# Private AST symbol & where-used lookup (server sees only DPF shares, never the symbol)
python3 ast_index.py . --symbol eval_all --refs --limit 8

# Full Python vs Bun head-to-head benchmark
bun run bench/py-vs-bun.ts
```

Measured runtime split (`docs/PY_VS_BUN.md`, `docs/PY_VS_BUN.json`, 0-bit recovery error, identical wire format):

- **Bun (`src/`) is main** for the library, CLI, and DPF-FSS hot path (`dpf-aes` `1.096 ms` vs `1.494 ms` P50 at `n=4096`, `2.095 ms` vs `3.261 ms` at `n=16384`, cold CLI `14.356 ms` vs `189.285 ms`).
- **Python (`simple_pir.py`, `gpu/`, `ast_index.py`) stays behind `src/bridges.ts`** for NumPy BLAS matrix scans (`0.035 ms` vs `0.131 ms` P50), RTX 3090 INT8 tensor-core kernels (`706.3 GB/s`), and stdlib Python AST indexing.

## BevoDB Paper Claims vs. What DBovine Ships Right Now

No illusions, no cherry-picking: **published paper numbers** are separated from **measured runnable code** below.

| Dimension | BevoDB ([arXiv:2612.27817](https://arxiv.org/abs/2612.27817)) — Paper Claims | DBovine (This Repo) — Runnable & Measured Today |
| --- | --- | --- |
| **Public runnable code** | **None linked** in `arXiv:2612.27817v1` | **Yes — MIT**, one-command `pytest` + `bench.py` + `gpu/bench_pir.py` |
| **Hardware used** | **32× AWS `m7a.48xlarge`** (6,144 vCPUs, 24 TB DDR5, 50 Gbit/s); single-thread baseline on `m7i.24xlarge` | **CPU:** AMD Ryzen 7 8700F (8C/16T AVX-512, 62 GiB RAM) · **GPU:** 1× NVIDIA RTX 3090 (24 GB GDDR6X) |
| **Trust model** | 1 logical server (32 shards, same operator, circular RLWE) | **2-server non-colluding** (`dpf-aes`/`dpf-sha256`) **or** **1-server LWE/RLWE** (`simple-pir`, `ipir-sp`, `gpu/`) |
| **Client-side DB hints** | `0 KB` (server-side `H = AD` + packing tables) | `0 KB` (`dpf-*`, `ipir-sp`); `O(sqrt(N))` (`simple-pir`, `gpu/`) |
| **Headline scale** | `16 TB` (cluster) / `512 GB` (1 server) | **`16 GiB`** VRAM (`gpu/`), `224 MiB` logical / `256 MiB` u16 (`ipir-sp`), `1M` cells (`simple-pir`), `65,536 × 64 B` (`dpf-aes`) |
| **Measured latency** | `952.40 ms` e2e at `16 TB`; `922 ms` at `512 GB`; `7.0 s` 1-thread at `64 GB` | **`24.32 ms` e2e** (`gpu/` 16 GiB, `B=1`); **`6.50 ms` e2e** (`gpu/` 4 GiB); **`13.01 ms` srv / `29.76 ms` e2e** (`ipir-sp` 128 MiB u16); **`0.66 ms` srv** (`simple-pir` 1M); **`19.55 ms`** (`dpf-aes` 4,096) |
| **Wire bytes (up+down)** | `914 KB` at `16 TB` (`904 KB` up + `10 KB` down); `714 KB` at `64 GB` | **`2,228,224 B`** (`gpu/` 16 GiB `B=1`); **`148,480 B`** (`ipir-sp` 128 MiB u16); **`8,192 B`** (`simple-pir` 1M); **`578 B`** (`dpf-aes` 4,096) |
| **Scan throughput** | `645 GB/s` (1 server, 192 vCPUs); `17.1 TB/s` (32 servers) | **`706.3 GB/s` e2e** (`761.2 GB/s` pre-packed, `5,490.4 GB/s` eff. `B=8` on 1× RTX 3090); **`42.12 GiB/s`** (`ipir-sp` AVX-512); **`6.08 GB/s`** (`simple-pir` NumPy); **`16.58 MB/s`** (`dpf-aes` Python) |
| **Parameter security** | 131-bit classical (Lattice Estimator), `δ ≤ 2^-138` | Demo/bench defaults — see honest boundaries in [SECURITY.md](SECURITY.md) & [PROOFS.md](PROOFS.md#4-honest-security-boundaries) |
| **Status** | Published PDF (Dec 17, 2026) | **Measured live on commodity CPU + GPU** — full logs in [docs/BENCHMARKS.md](docs/BENCHMARKS.md) & [gpu/bench_results.json](gpu/bench_results.json) |

For the full landscape comparison (`dbovine`, BevoDB, `ipir-sp`, `hintless_pir`, `simplepir`, `spiral`, SandwichPIR, VIPIR, Pirouette, IM-PIR), see [docs/COMPARISON.md](docs/COMPARISON.md).

## Architecture

```mermaid
flowchart TB
    CLI["DBovine CLI / bench.py"]

    DPF["<b>2-Server DPF-FSS</b><br/>dpf.py + pir_server.py<br/>BGI 2016 GGM tree · AES-NI MMO / SHA-256<br/>0 KB client hint · 2 non-colluding servers"]
    LWE["<b>1-Server LWE SimplePIR</b><br/>simple_pir.py<br/>D @ q mod 2^32 (NumPy)<br/>O(sqrt(N)) client hint"]
    RUST["<b>1-Server Rust ipir-sp</b><br/>ipir_sp_backend.py<br/>AVX-512 · InspiRING.Pack<br/>0 KB client hint · 1-server RLWE"]
    GPU["<b>1-Server CUDA GPU</b><br/>gpu/pir_kernel.py<br/>RTX 3090 (24 GB) · INT8 mod 2^32<br/>16 GiB scan · 706 GB/s (B=1 e2e) · 0-bit error"]

    CLI --> DPF
    CLI --> LWE
    CLI --> RUST
    CLI --> GPU
```

Deep dive into module layout, wire-byte formulas, and backend dispatch: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Headline Measured Benchmarks

CPU figures measured on `AMD Ryzen 7 8700F 8-Core` (16 threads, AVX-512, 62 GiB RAM), Python `3.14.7`, Rust `1.89.0` (release). GPU figures measured on `NVIDIA GeForce RTX 3090` (24 GB GDDR6X, CUDA `12.9`, PyTorch `2.9.0.dev+cu129`, **0-bit error** across all exactness checks). Full tables, stage breakdowns, peak RSS/VRAM, and cross-host runs live in [docs/BENCHMARKS.md](docs/BENCHMARKS.md).

| Backend | Servers | DB Shape / Size | Client Hint | p50 Server / Pre-pack | p50 E2E | Wire (up+down) | Scan Speed |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `dpf-sha256` | 2 | `4,096 × 64 B` (`256 KiB`) | `0 KB` | — | `31.36 ms` | `578 B` | `7.97 MB/s` |
| `dpf-aes` | 2 | `4,096 × 64 B` (`256 KiB`) | `0 KB` | — | `19.55 ms` | `578 B` | `12.79 MB/s` |
| `dpf-aes` | 2 | `65,536 × 64 B` (`4 MiB`) | `0 KB` | — | `241.20 ms` | `714 B` | `16.58 MB/s` |
| `simple-pir` | **1** | `1,048,576 × 1 B` (`1 MiB`) | `512.0 KB` | `0.66 ms` | `0.87 ms` | `8,192 B` | **`6.08 GB/s`** |
| `ipir-sp` (`p14`) | **1** | `2,048 × 2,048` (`8 MiB` u16) | `0 KB` | `3.22 ms` | `16.40 ms` | `101,376 B` | `30.73 GiB/s` |
| `ipir-sp` (`p14`) | **1** | `8,192 × 8,192` (`128 MiB` u16) | `0 KB` | `13.01 ms` | `29.76 ms` | `148,480 B` | **`42.12 GiB/s`** |
| `ipir-sp` (`p14`) | **1** | `16,384 × 8,192` (`256 MiB` u16) | `0 KB` | `18.55 ms` | `41.74 ms` | `190,464 B` | `41.26 GiB/s` |
| `gpu` (RTX 3090, `B=1`) | **1** | `131,072 × 32,768` (`4 GiB`) | `O(sqrt(N))` | `5.72 ms` (`751.1 GB/s`) | **`6.50 ms`** | `655,360 B` | **`660.5 GB/s`** |
| `gpu` (RTX 3090, `B=1`) | **1** | `524,288 × 32,768` (`16 GiB`) | `O(sqrt(N))` | `22.57 ms` (`761.2 GB/s`) | **`24.32 ms`** | `2,228,224 B` | **`706.3 GB/s`** |
| `gpu` (RTX 3090, `B=8`) | **1** | `524,288 × 32,768` (`16 GiB`) | `O(sqrt(N))` | `23.24 ms` (`5,913.3 GB/s` eff.) | **`25.03 ms`** | — | **`5,490.4 GB/s` eff.** |

> **Linear extrapolation (not measured):** Scaling 16 GiB RTX 3090 E2E bandwidth linearly to `16 TB` yields **≈ `707.9 ms` (`B=1`) / `91.1 ms/q` (`B=8` effective)** on 32× RTX 3090 — *excluding* network, PCIe/NVMe streaming, ring packing, and hint compression.

- Jump to [DPF PRG speedup & full `bench.py` output](docs/BENCHMARKS.md#end-to-end-suite-python3-benchpy)
- Jump to [`ipir-sp` stage breakdown (parse / matvec / pack / serialize / RSS)](docs/BENCHMARKS.md#ipir-sp-single-server-rust-backend)
- Jump to [RTX 3090 GPU benchmark table & 16 TB extrapolations](docs/BENCHMARKS.md#rtx-3090-single-server-gpu-backend-gpu)
- Jump to [2-process loopback HTTP & cross-host verification](docs/BENCHMARKS.md#networked-2-server-verification)

## Quickstart

```bash
git clone https://github.com/toxicwind/dbovine.git
cd dbovine

pip install -e ".[dev]"             # installs `dbovine` CLI + pytest
dbovine info                        # shows available backends & CUDA status
dbovine query --backend dpf-aes --n 1024 --idx 42
dbovine query --backend simple-pir --n 65536 --idx 42
python3 -m pytest -q                # 21 unit & integration tests (skips live ipir-sp if unbuilt)
python3 bench.py --skip-ipir-sp     # reproducible CPU suite (JSON + peak RSS)
```

### Reproducible CPU Container (`Dockerfile`)

```bash
docker build -t dbovine .
docker run --rm dbovine             # runs pytest -q + CPU bench smoke check
```

### Optional: Build & Run the Real Rust `ipir-sp` Backend

```bash
git clone --depth 1 https://github.com/valargroup/ipir-sp.git ../ipir-sp-eval
cargo build --release --manifest-path ../ipir-sp-eval/Cargo.toml \
  -p ipir-sp --example inspiring_e2e --bins --features cli,http_server,http_client

python3 ipir_sp_backend.py --rows 8192 --cols 8192 --profile p14 --samples 5
# bench.py auto-discovers ../ipir-sp-eval/target/release/examples/inspiring_e2e
# (or override via DBOVINE_IPIR_SP_BIN=/path/to/inspiring_e2e)
```

### Optional: Run the RTX 3090 CUDA Benchmark (`gpu/`)

```bash
python3 gpu/bench_pir.py            # requires CUDA GPU + PyTorch CUDA build
# measured output committed in gpu/bench_results.json
```

## Documentation Map

| File | Contents |
| --- | --- |
| [SECURITY.md](SECURITY.md) | Unaudited research disclaimer, backend threat boundaries, side-channel caveats, vulnerability reporting |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Local setup, required checks (`pytest`, `bench.py`, privacy grep), and PR guidelines |
| [PROOFS.md](PROOFS.md) | Formal math, correctness invariants, PRG & LWE/RLWE assumptions, honest security boundaries |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Module layout, wire-byte breakdown, backend dispatch, HTTP & MCP interfaces |
| [docs/BENCHMARKS.md](docs/BENCHMARKS.md) | Exact host specs, reproducible commands, full CPU + RTX 3090 GPU tables & BevoDB comparison |
| [docs/COMPARISON.md](docs/COMPARISON.md) | Full PIR landscape matrix (public code, trust model, hardware, measured vs. paper claims) |
| [docs/CREDITS.md](docs/CREDITS.md) | Upstream repos, verified paper deep links (arXiv/ePrint/DOI), licenses, built-here vs. reused |
| [gpu/README.md](gpu/README.md) | RTX 3090 CUDA kernel design, chunking, exactness checks, and reproducible GPU runs |
| [CITATION.cff](CITATION.cff) | Machine-readable citation metadata for GitHub's "Cite this repository" panel |
| [Dockerfile](Dockerfile) | Multi-stage CPU-only container running `pytest -q` and CPU benchmark smoke check |

## Credits & License

DBovine's Python PIR engines (`dpf.py`, `simple_pir.py`, `pir.py`, `pir_server.py`, `ast_index.py`, `bench.py`, `mcp_server.py`), CLI (`dbovine_cli.py`), CUDA backend (`gpu/`), and integration wrapper (`ipir_sp_backend.py`) are MIT-licensed — see [LICENSE](LICENSE). The optional single-server Rust backend reuses [`valargroup/ipir-sp`](https://github.com/valargroup/ipir-sp) (`MIT OR Apache-2.0`). Full academic citations, verified deep links, and attribution breakdown are in [docs/CREDITS.md](docs/CREDITS.md).
