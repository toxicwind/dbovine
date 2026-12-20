# Proofs & Measured Benchmarks

All local numbers below are measured directly on this repo with real execution and honest wire-byte accounting (`len(k0) + len(k1) + len(a0) + len(a1)`). Published paper numbers are separated explicitly below and are **not** claimed as results of this Python prototype.

## Local Measured Numbers (This Repo)

- `pir.py` (`rec = 64 B`, pure Python SHA-256 PRG):
  - `xor-mask` (`O(n)` wire): `n=256` -> `0.6 ms` / `640 B`; `n=1024` -> `2.4 ms` / `2176 B`; `n=4096` -> `9.7 ms` / `8320 B`
  - `dpf-fss` (`O(log n)` keys): `n=256` -> `1.7 ms` / `442 B`; `n=1024` -> `6.1 ms` / `510 B`; `n=4096` -> `24.4 ms` / `578 B`; `n=16384` -> `101.6 ms` / `646 B`
  - Key-scaling invariant: each `4x` jump in `n` adds `2` GGM tree levels; across `2` keys at `17 B` per level (`16 B` CW seed + `1 B` control bits), that adds exactly `2 x 2 x 17 = 68 B`.
- `pir_server.py` (2 independent loopback HTTP server processes, zero shared memory, `n=4096`, `rec=64 B`):
  - `ok: true`, `time_ms: 38.37`, `key_bytes: 450`, `answer_bytes: 128`, `wire_bytes: 578`
- `pir_matrix.py` (square-root matrix PIR route, `O(sqrt(n))` comm):
  - `n=1M`: `108 ms`, `comm ~130 KB`; `n=16M / 1 GB`: `2137 ms`, `comm ~520 KB`
- `ast_index.py` (2026-12-19, Python AST symbol index + DPF-FSS lookup):
  - `dbovine` repo: `9` files, `1,247` entries (`def: 32, class: 1, call: 269, ref: 904, import: 41`), build `5 ms`, PIR lookup ok (`comm 416 B`)
  - `../forge`: `31` files, `9,936` entries, build `102 ms`, lookup `96 ms`, ok
  - `control-plane/product`: `22,461` files, `7,040,496` entries (`def: 213,417, class: 42,964, call: 1,200,964, ref: 5,341,550, import: 241,601`, `54` syntax-skipped), build `52 s` (lookup at this scale requires numpy/matrix or Rust/AES-NI PRG, not claimed for pure-Python DPF scan)
- Legacy archive (2026-12-20): `pir_np.py` and `bench_real.py` moved to `/mnt/nvme0n1/archive/dbovine-legacy-20261220/` and removed from the repo root. Their historical measurements (`pir_np.py: 100k 5ms, 1M/64MB 596ms`) are superseded by `dpf.py` / `pir.py` / `pir_server.py`.

## Published Paper Reference Numbers (External Work, Not This Repo)

| Paper | Model | Trust Assumption | Client Hints | Reported Headline |
| --- | --- | --- | --- | --- |
| **BevoDB** (Mathai, Chen, Wu, Chidambaram, UT Austin, Dec 2026, [arXiv:2612.27817](https://arxiv.org/abs/2612.27817)) | Single logical server sharded across commodity Linux CPU servers (Rust, `BevoPIR`: scan-pack-fold) | Computational (no non-collusion needed) | None | 16 TB across 32 CPU servers: `952 ms` end-to-end latency, `914 KB` client-server comm (selector optimization reduces 800 KB -> 400 KB) |
| **Boyle, Gilboa, Ishai (2016)** ([ACM CCS 2016, doi:10.1145/2976749.2978429](https://doi.org/10.1145/2976749.2978429)) | 2-party DPF / FSS (`Gen`, `Eval`, GGM tree) | 2 non-colluding servers + PRG | None | ~4x smaller DPF keys than BGI 2015 (~1 AES key per input bit with AES-based PRG) |
| **Chor, Goldreich, Kushilevitz, Sudan (1995/1998)** (FOCS 1995 / [JACM 1998, doi:10.1145/293347.293350](https://doi.org/10.1145/293347.293350)) | Multi-server IT-PIR | 2+ non-colluding replicated servers | None | Single-server IT-PIR requires `O(n)` comm; 2-server IT-PIR achieves `O(n^(1/3))` comm |
| **Li, Micciancio, Raykova, Schultz-Wu (2024)** (*HintlessPIR*, CRYPTO 2024, [ePrint 2023/1733](https://eprint.iacr.org/2023/1733)) | Single-server RLWE/LWE PIR | Computational (lattice) | None | Removes offline client hints while improving concrete costs over Spiral/TensorPIR |
| **Corrigan-Gibbs & Kogan (2020)** (EUROCRYPT 2020, [ePrint 2019/1075](https://eprint.iacr.org/2019/1075)) | PIR with sublinear online time | 2 non-colluding servers (or offline phase) | Offline preprocessing | Optimal trade-off between communication and sublinear online server time |

## Route Contrast

- `xor-mask`: `O(n)` comm, `O(n)` scan (honest baseline)
- `dpf-fss` (this repo, BGI 2016): `O(log n)` keys + `O(rec)` answers, `O(n)` scan, 2 non-colluding servers, zero hints
- `pir_matrix`: `O(sqrt(n))` comm, matrix-vector scan
- `BevoPIR` (upstream paper target): single-server computational scan-pack-fold, Rust CPU shards, zero hints, zero non-collusion assumption
