# DBovine

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)
[![Rust backend: ipir-sp](https://img.shields.io/badge/rust%20backend-ipir--sp-orange.svg)](docs/CREDITS.md#upstream-code-reused)
[![Tests](https://img.shields.io/badge/pytest-16%20passed-brightgreen.svg)](tests/)

**Runnable, zero-vaporware Private Information Retrieval across three trust & performance models — 2-server DPF-FSS, 1-server NumPy SimplePIR, and 1-server Rust `ipir-sp` (`InspiRING.Pack`) — with honest wire-byte accounting and reproducible benchmarks.**

Named with a nod to UT Austin's **Bevo** (Longhorn) and inspired by [**BevoDB**](https://arxiv.org/abs/2612.27817) (Mathai, Chen, Wu, Chidambaram, Dec 2026), **DBovine** puts real, runnable PIR code in your hands today — no GPU required, no hidden mocks, and no unverified claims.

---

## BevoDB Paper Claims vs. What DBovine Ships Right Now

No illusions, no cherry-picking: **published paper numbers** are separated from **measured runnable code** below.

| Dimension | BevoDB ([arXiv:2612.27817](https://arxiv.org/abs/2612.27817)) — Paper Claims | DBovine (This Repo) — Runnable & Measured Today |
| --- | --- | --- |
| **Public runnable code** | **None linked** in `arXiv:2612.27817v1` | **Yes — MIT**, one-command `pytest` + `bench.py` |
| **Hardware used** | **32× AWS `m7a.48xlarge`** (6,144 vCPUs, 24 TB DDR5, 50 Gbit/s); single-thread baseline on `m7i.24xlarge` | **1× desktop CPU**: AMD Ryzen 7 8700F (8 cores / 16 threads, AVX-512, 62 GiB RAM) |
| **Trust model** | 1 logical server (32 shards, same operator, circular RLWE) | **2-server non-colluding** (`dpf-aes`/`dpf-sha256`) **or** **1-server LWE/RLWE** (`simple-pir`, `ipir-sp`) |
| **Client-side DB hints** | `0 KB` (server-side `H = AD` + packing tables) | `0 KB` (`dpf-*`, `ipir-sp`); `O(sqrt(N))` (`simple-pir`: `512 KB` at `1M`) |
| **Headline scale** | `16 TB` (cluster) / `512 GB` (1 server) | `224 MiB` logical / `256 MiB` u16 (`ipir-sp`), `1M` cells (`simple-pir`), `65,536 × 64 B` (`dpf-aes`) |
| **Measured latency** | `952.40 ms` e2e at `16 TB`; `922 ms` at `512 GB`; `7.0 s` 1-thread at `64 GB` | **`13.01 ms` srv / `29.76 ms` e2e** (`ipir-sp` 128 MiB u16); **`0.66 ms` srv** (`simple-pir` 1M); **`19.55 ms`** (`dpf-aes` 4,096) |
| **Wire bytes (up+down)** | `914 KB` at `16 TB` (`904 KB` up + `10 KB` down); `714 KB` at `64 GB` | **`148,480 B`** (`ipir-sp` 128 MiB u16); **`8,192 B`** (`simple-pir` 1M); **`578 B`** (`dpf-aes` 4,096) |
| **Scan throughput** | `645 GB/s` (1 server, 192 vCPUs); `17.1 TB/s` (32 servers) | **`42.12 GiB/s`** (`ipir-sp` AVX-512 matvec); **`6.08 GB/s`** (`simple-pir` NumPy); **`16.58 MB/s`** (`dpf-aes` Python) |
| **Parameter security** | 131-bit classical (Lattice Estimator), `δ ≤ 2^-138` | Demo/bench defaults — see honest boundaries in [PROOFS.md](PROOFS.md#4-honest-security-boundaries) |
| **Status** | Published PDF (Dec 17, 2026) | **Measured live on commodity hardware** — full logs in [docs/BENCHMARKS.md](docs/BENCHMARKS.md) |

For the full 14-row landscape comparison (`dbovine`, BevoDB, `ipir-sp`, `hintless_pir`, `simplepir`, `spiral`, SandwichPIR, VIPIR, Pirouette, IM-PIR), see [docs/COMPARISON.md](docs/COMPARISON.md).

---

## Architecture

```text
                        ┌──────────────────────────────────────────────┐
                        │            DBovine CLI / bench.py            │
                        └──────┬────────────────┬───────────────┬──────┘
                               │                │               │
         ┌─────────────────────▼──┐    ┌────────▼───────┐  ┌────▼──────────────────────────┐
         │  2-Server DPF-FSS      │    │ 1-Server LWE   │  │ 1-Server Rust ipir-sp         │
         │  dpf.py + pir_server   │    │ simple_pir.py  │  │ ipir_sp_backend.py            │
         ├────────────────────────┤    ├────────────────┤  ├───────────────────────────────┤
         │ • BGI 2016 GGM tree    │    │ • D @ q mod    │  │ • valargroup/ipir-sp (AVX-512)│
         │ • AES-NI MMO / SHA-256 │    │   2^32 (NumPy) │  │ • SimplePIR + InspiRING.Pack  │
         │ • 0 KB client hint     │    │ • O(sqrt(N))   │  │ • 0 KB client hint (c1 once)  │
         │ • 2 non-colluding srvs │    │   client hint  │  │ • 1 logical server (RLWE)     │
         └────────────────────────┘    └────────────────┘  └───────────────────────────────┘
```

Deep dive into module layout, wire-byte formulas, and backend dispatch: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Headline Measured Benchmarks

Measured on `AMD Ryzen 7 8700F 8-Core` (16 threads, AVX-512, 62 GiB RAM), Python `3.14.7`, Rust `1.89.0` (release). Every figure below is directly reproduced by `python3 bench.py` — full tables, per-stage breakdowns, peak RSS, and cross-host runs live in [docs/BENCHMARKS.md](docs/BENCHMARKS.md).

| Backend | Servers | DB Shape / Size | Client Hint | p50 Server | p50 E2E | Wire (up+down) | Scan Speed |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `dpf-sha256` | 2 | `4,096 × 64 B` (`256 KiB`) | `0 KB` | — | `31.36 ms` | `578 B` | `7.97 MB/s` |
| `dpf-aes` | 2 | `4,096 × 64 B` (`256 KiB`) | `0 KB` | — | `19.55 ms` | `578 B` | `12.79 MB/s` |
| `dpf-aes` | 2 | `65,536 × 64 B` (`4 MiB`) | `0 KB` | — | `241.20 ms` | `714 B` | `16.58 MB/s` |
| `simple-pir` | **1** | `1,048,576 × 1 B` (`1 MiB`) | `512.0 KB` | `0.66 ms` | `0.87 ms` | `8,192 B` | **`6.08 GB/s`** |
| `ipir-sp` (`p14`) | **1** | `2,048 × 2,048` (`8 MiB` u16) | `0 KB` | `3.22 ms` | `16.40 ms` | `101,376 B` | `30.73 GiB/s` |
| `ipir-sp` (`p14`) | **1** | `8,192 × 8,192` (`128 MiB` u16) | `0 KB` | `13.01 ms` | `29.76 ms` | `148,480 B` | **`42.12 GiB/s`** |
| `ipir-sp` (`p14`) | **1** | `16,384 × 8,192` (`256 MiB` u16) | `0 KB` | `18.55 ms` | `41.74 ms` | `190,464 B` | `41.26 GiB/s` |

- Jump to [DPF PRG speedup & full `bench.py` output](docs/BENCHMARKS.md#end-to-end-suite-python3-benchpy)
- Jump to [`ipir-sp` stage breakdown (parse / matvec / pack / serialize / RSS)](docs/BENCHMARKS.md#ipir-sp-single-server-rust-backend)
- Jump to [2-process loopback HTTP & cross-host verification](docs/BENCHMARKS.md#networked-2-server-verification)

---

## Quickstart

```bash
git clone https://github.com/toxicwind/dbovine.git
cd dbovine

python3 -m pytest -q      # 16 unit & integration tests (skips live ipir-sp if unbuilt)
python3 bench.py          # full reproducible suite (JSON + peak RSS)
python3 pir_server.py     # 2-process loopback HTTP DPF-FSS query
python3 simple_pir.py     # single-server NumPy SimplePIR query (1M records)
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

---

## Documentation Map

| File | Contents |
| --- | --- |
| [PROOFS.md](PROOFS.md) | Formal math, correctness invariants, PRG & LWE/RLWE assumptions, honest security boundaries |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Module layout, wire-byte breakdown, backend dispatch, HTTP & MCP interfaces |
| [docs/BENCHMARKS.md](docs/BENCHMARKS.md) | Exact host specs, reproducible commands, full measured tables & BevoDB comparison |
| [docs/COMPARISON.md](docs/COMPARISON.md) | Full PIR landscape matrix (public code, trust model, hardware, measured vs. paper claims) |
| [docs/CREDITS.md](docs/CREDITS.md) | Upstream repos, verified paper deep links (arXiv/ePrint/DOI), licenses, built-here vs. reused |

---

## Credits & License

DBovine's Python PIR engines (`dpf.py`, `simple_pir.py`, `pir.py`, `pir_server.py`, `ast_index.py`, `bench.py`, `mcp_server.py`) and integration wrapper (`ipir_sp_backend.py`) are MIT-licensed — see [LICENSE](LICENSE). The optional single-server Rust backend reuses [`valargroup/ipir-sp`](https://github.com/valargroup/ipir-sp) (`MIT OR Apache-2.0`). Full academic citations, verified deep links, and attribution breakdown are in [docs/CREDITS.md](docs/CREDITS.md).
