# Python vs Bun Benchmark & Main Runtime Decision

Measured on Linux x64 comparing `bun 1.4.6-canary.1` against `python 3.14.7` (NumPy + OpenSSL/cryptography) with identical DPF wire format (`450 B` at `n=4096`, `518 B` at `n=16384`, `382 B` at `n=1024`) and 0-bit recovery error on every run. Raw JSON: [`docs/PY_VS_BUN.json`](./PY_VS_BUN.json). Repro: `bun run bench/py-vs-bun.ts`.

## Results (P50 median, ms)

| Workload | Python 3.14.7 | Bun 1.4.6 | Winner |
| --- | ---: | ---: | --- |
| `dpf-aes` (`n=4096`, 20 reps) | 1.494 ms | **1.096 ms** | Bun **1.36x** |
| `dpf-aes` (`n=16384`, 10 reps) | 3.261 ms | **2.095 ms** | Bun **1.56x** |
| `dpf-sha256` (`n=1024`, 10 reps) | **2.669 ms** | 2.776 ms | Python 1.04x (tie) |
| `simple-pir` (`n=16384, d=64`, 15 reps) | **0.035 ms** | 0.131 ms | Python **3.74x** (NumPy BLAS) |
| `simple-pir` preprocess (`n=16384, d=64`) | **0.552 ms** | 2.657 ms | Python **4.81x** (NumPy BLAS) |
| Cold CLI (`selftest` vs `simple_pir.py`) | 189.285 ms | **14.356 ms** | Bun **13.19x** |
| Cold start vs `import ast_index` only | 17.148 ms | **14.356 ms** | Bun **1.19x** |

## Decided Main Split

- **Main front door, CLI, and DPF-FSS library -> Bun (`src/`)**: Bun wins `dpf-aes` by `1.36x-1.56x` with `0.536 ms` best-case latency at `n=4096`, keeps wire compatibility with `dpf.py`, and starts `13.19x` faster than Python+NumPy for CLI/MCP invocations.
- **Matrix / GPU / Python-AST backends -> Python (`simple_pir.py`, `gpu/`, `ast_index.py`)**: Keep behind `src/bridges.ts`. NumPy BLAS outperforms pure JS typed-array loops by `3.74x` online (`4.81x` preprocessing), PyTorch INT8 tensor-core kernels require CUDA/Python, and `ast_index.py` uses Python's stdlib `ast` module directly.
- **Rust single-server backend (`ipir-sp`)**: Stays native behind `ipir_sp_backend.py` / future direct `bun:ffi` or `Bun.spawn` bridge.

## Follow-up Path to All-Bun Matrix

If single-server `simple-pir` needs to move off Python later, compile a tiny SIMD C/Rust shared library loaded via `bun:ffi` rather than keeping a pure JS double loop.
