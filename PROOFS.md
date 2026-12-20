# Proofs & Measured Benchmarks

All local numbers below are measured directly on this host (`AMD Ryzen 7 8700F 8-Core`, Python 3.14.7, NumPy 2.5.4, `cryptography` 50.0.2 / OpenSSL AES-NI) via `python3 bench.py` and `python3 -m pytest -q` (13 passed in 0.50s, peak RSS `64.1 MB`). Published paper numbers are separated explicitly below and are **not** claimed as results of this repo.

## 1. Isolated PRG / `dpf.eval_all` Speedup (AES-128-ECB MMO vs SHA-256)

| Domain `n` | `dpf.eval_all` (`sha256` ref) | `dpf.eval_all` (`aes` AES-NI batched) | Speedup |
| --- | --- | --- | --- |
| `1,024` | `2.36 ms` | `0.43 ms` | **5.5x** |
| `4,096` | `7.03 ms` | `0.66 ms` | **10.6x** |
| `16,384` | `31.09 ms` | `2.15 ms` | **14.5x** |

## 2. End-to-End Measured Suite (`python3 bench.py`)

| Route | Servers | `n` | `rec_b` | p50 Latency | p95 Latency | Wire Bytes (up+down) | Hint Size | Scan Throughput |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `dpf-sha256` | 2 (non-colluding) | `256` | `64 B` | `1.44 ms` | `2.12 ms` | `442 B` | `0 KB` | `10.88 MB/s` |
| `dpf-aes` | 2 (non-colluding) | `256` | `64 B` | `1.12 ms` | `2.01 ms` | `442 B` | `0 KB` | `13.93 MB/s` |
| `dpf-sha256` | 2 (non-colluding) | `1,024` | `64 B` | `5.53 ms` | `5.61 ms` | `510 B` | `0 KB` | `11.30 MB/s` |
| `dpf-aes` | 2 (non-colluding) | `1,024` | `64 B` | `3.30 ms` | `3.43 ms` | `510 B` | `0 KB` | `18.94 MB/s` |
| `dpf-sha256` | 2 (non-colluding) | `4,096` | `64 B` | `21.69 ms` | `23.98 ms` | `578 B` | `0 KB` | `11.53 MB/s` |
| `dpf-aes` | 2 (non-colluding) | `4,096` | `64 B` | `11.59 ms` | `13.16 ms` | `578 B` | `0 KB` | `21.57 MB/s` |
| `dpf-aes` | 2 (non-colluding) | `16,384` | `64 B` | `47.55 ms` | `49.67 ms` | `646 B` | `0 KB` | `21.03 MB/s` |
| `dpf-aes` | 2 (non-colluding) | `65,536` | `64 B` | `185.03 ms` | `186.22 ms` | `714 B` | `0 KB` | `21.62 MB/s` |
| `simple-pir` | **1** (no non-collusion) | `65,536` | `1 B` | `0.10 ms` (`0.04 ms` srv) | `0.23 ms` | `2,048 B` | `128.0 KB` | **6,892.9 MB/s** |
| `simple-pir` | **1** (no non-collusion) | `1,048,576` | `1 B` | `0.70 ms` (`0.55 ms` srv) | `0.78 ms` | `8,192 B` | `512.0 KB` | **7,222.9 MB/s** |

- **2-server DPF key-scaling invariant:** each `4x` jump in `n` adds `2` GGM levels across `2` keys at `17 B` per level (`16 B` CW seed + `1 B` packed control bits) = **`68 B`**.
- **2-process loopback HTTP (`pir_server.py`, `n=4096`, `rec=64 B`):** `ok: true`, `time_ms: 38.37`, `key_bytes: 450`, `answer_bytes: 128`, `wire_bytes: 578` (zero shared memory).
- **Note on `dpf-aes` end-to-end ceiling:** `eval_all()` hits **14.5x** speedup (`2.15 ms` at `n=16,384`); end-to-end `bench.py` (`47.55 ms`) is dominated by Python's row-XOR loop in `pir._answer_mask()`.
- **Cross-host note (`almalinux-server`, `100.86.83.77`):** active direct on Tailscale, tested for cross-host 2-server DPF-FSS; passwordless SSH (`toxic@` / `root@`) not authorized from `pens`, so remote cross-host numbers are omitted until key access is configured.
- **AST index (`ast_index.py`, 2026-12-19):** `dbovine` 9 files / 1,247 entries (`5 ms` build, `416 B` PIR lookup ok); `../forge` 31 files / 9,936 entries (`102 ms` build, `96 ms` lookup ok); `control-plane/product` 22,461 files / 7,040,496 entries (`52 s` build).
- **Legacy archive (2026-12-20):** `pir_np.py` and `bench_real.py` moved to `/mnt/nvme0n1/archive/dbovine-legacy-20261220/`.

## 3. Published Paper Reference Numbers (External Work, Not This Repo)

| Paper | Model | Trust Assumption | Client Hints | Reported Headline | Public Code? |
| --- | --- | --- | --- | --- | --- |
| **BevoDB** (Mathai, Chen, Wu, Chidambaram, UT Austin, Dec 2026, [arXiv:2612.27817](https://arxiv.org/abs/2612.27817)) | Single logical server, 32 CPU shards (Rust, `BevoPIR`: scan-pack-fold) | Computational (no non-collusion) | None | 16 TB across 32 CPU servers: `952 ms`, `914 KB` comm (selector opt: `800 KB -> 400 KB`) | None linked |
| **dbovine** (this repo, 2026-12-20) | 2-server BGI 2016 DPF-FSS (`dpf.py`, AES-NI) **+** 1-server SimplePIR (`simple_pir.py`, LWE mod `2^32`) | 2 non-colluding **or** 1 server + LWE | `0 KB` (DPF) / `512 KB` at `1M` (SimplePIR) | `0.70 ms` / `8 KB` wire / **7.22 GB/s** (`simple-pir` 1M); `11.59 ms` / `578 B` wire (`dpf-aes` 4096) | **Yes (this repo)** |
| **Boyle, Gilboa, Ishai (2016)** ([ACM CCS 2016, doi:10.1145/2976749.2978429](https://doi.org/10.1145/2976749.2978429)) | 2-party DPF / FSS (`Gen`, `Eval`, GGM tree) | 2 non-colluding servers + PRG | None | ~4x smaller DPF keys than BGI 2015 (~1 AES key per input bit) | — |
| **Chor, Goldreich, Kushilevitz, Sudan (1995/1998)** (FOCS 1995 / [JACM 1998, doi:10.1145/293347.293350](https://doi.org/10.1145/293347.293350)) | Multi-server IT-PIR | 2+ non-colluding replicated servers | None | Single-server IT-PIR requires `O(n)` comm; 2-server achieves `O(n^(1/3))` | — |
| **SimplePIR** (Henzinger et al., USENIX Security 2023) | Single-server LWE PIR (`D @ q mod 2^32`) | Single server + LWE | Offline hint `H = D @ A` | Sub-GB/s to multi-GB/s per core with `O(sqrt(N))` online comm | — |
| **HintlessPIR** (Li, Micciancio, Raykova, Schultz-Wu, CRYPTO 2024, [ePrint 2023/1733](https://eprint.iacr.org/2023/1733)) | Single-server RLWE/LWE PIR | Computational (lattice) | None | Removes offline client hints while improving over Spiral/TensorPIR | — |
| **Corrigan-Gibbs & Kogan (2020)** (EUROCRYPT 2020, [ePrint 2019/1075](https://eprint.iacr.org/2019/1075)) | PIR with sublinear online time | 2 non-colluding / offline phase | Offline preprocessing | Optimal trade-off between comm and sublinear online server time | — |
