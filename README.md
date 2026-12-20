# DBovine

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)
[![Tests](https://img.shields.io/badge/pytest-13%20passed-brightgreen.svg)](tests/)

**Hintless 2-server DPF-FSS Private Information Retrieval, single-server LWE SimplePIR, and private AST symbol lookup — real runnable code with honest wire-byte accounting.**

Named with a nod to UT Austin's **Bevo** (Longhorn) and inspired by [**BevoDB**: *Subsecond Private Information Retrieval on Multi-Terabyte Databases Without GPUs or Client Hints*](https://arxiv.org/abs/2612.27817) (Mathai, Chen, Wu, Chidambaram, Dec 2026), **DBovine** ships two complementary PIR backends you can actually run and benchmark today:

1. **2-Server DPF-FSS (`dpf.py`, `pir.py`, `pir_server.py`)** — real [Boyle–Gilboa–Ishai (2016)](https://doi.org/10.1145/2976749.2978429) GGM-tree Distributed Point Function with **hardware AES-128-ECB Davies-Meyer/MMO PRG** (plus pure-stdlib SHA-256 reference mode), **zero client hints**, and **`O(log N)` key size**.
2. **1-Server Computational PIR (`simple_pir.py`)** — real [SimplePIR](https://eprint.iacr.org/2023/1733) / LWE matrix-vector scan mod `2^32`, **zero non-collusion assumption**, reaching **7.22 GB/s** scan throughput in NumPy on a single commodity desktop core.

> **Why this matters vs. BevoDB (`arXiv:2612.27817`):** BevoDB targets a 16 TB database across 32 CPU shards in Rust (`952 ms`, `914 KB` comm, zero hints, single logical server), but links no public code. DBovine does **not** claim BevoDB's 16 TB scale — instead it publishes reproducible, zero-mock Python code covering both trust models (2-server non-colluding DPF-FSS and 1-server LWE) with measured p50/p95 latencies and honest wire bytes.

---

## Architecture

### 2-Server DPF-FSS (`dpf.py`, `pir_server.py`)

```text
                alpha (target index in [0, N))
                              |
                      [ Client: dpf.gen ]
                       /               \
           k0 (O(log N) B)           k1 (O(log N) B)
                     /                   \
          POST /eval (HTTP)         POST /eval (HTTP)
                   v                       v
         +------------------+    +------------------+
         |  Server 0 (DB)   |    |  Server 1 (DB)   |   (non-colluding,
         |  dpf.eval_all()  |    |  dpf.eval_all()  |    zero shared memory)
         +------------------+    +------------------+
                   \                       /
               a0 (rec B)              a1 (rec B)
                     \                   /
                      [ Client: a0 ^ a1 ]
                               |
                           DB[alpha]
```

**Exact wire-byte scaling (`68 B` per `4x` domain jump):**
Each GGM tree level stores one correction word (`16 B` seed + `1 B` packed control bits = `17 B`). Quadrupling `N` adds `log2(4) = 2` levels across `2` keys: `2 × 2 × 17 B = 68 B`.

### 1-Server SimplePIR (`simple_pir.py`)

```text
  Offline (once):   H = D @ A  (mod 2^32)          [client hint: ell * d * 4 B]
  Online Query:     q = A @ s + e + Delta * u_c    [upload:  m * 4 B]
  Single Server:    ans = D @ q  (mod 2^32)        [download: ell * 4 B]
  Client Recover:   round((ans[r] - H[r] @ s) / Delta) mod p
```

No non-collusion assumption is required; privacy rests on LWE hardness mod `2^32`.

---

## Measured Benchmarks (Local & Cross-Host)

Measured via `python3 bench.py` (`AMD Ryzen 7 8700F 8-Core`, Python 3.14, NumPy 2.5, `cryptography` 50 / OpenSSL AES-NI, peak RSS `64.1 MB`). See [PROOFS.md](PROOFS.md) for full methodology.

### Isolated `dpf.eval_all` Speedup (AES-NI Batched vs SHA-256 Reference)

| Domain `N` | `sha256` (ref) | `aes` (AES-NI batched) | Speedup |
| --- | --- | --- | --- |
| `1,024` | `2.36 ms` | `0.43 ms` | **5.5x** |
| `4,096` | `7.03 ms` | `0.66 ms` | **10.6x** |
| `16,384` | `31.09 ms` | `2.15 ms` | **14.5x** |

### End-to-End Suite (`python3 bench.py`)

| Backend | Servers | `N` | `rec` | p50 | p95 | Wire (up+down) | Hint | Scan Throughput |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `dpf-sha256` | 2 | `256` | `64 B` | `1.44 ms` | `2.12 ms` | `442 B` | `0 KB` | `10.9 MB/s` |
| `dpf-aes` | 2 | `256` | `64 B` | `1.12 ms` | `2.01 ms` | `442 B` | `0 KB` | `13.9 MB/s` |
| `dpf-sha256` | 2 | `1,024` | `64 B` | `5.53 ms` | `5.61 ms` | `510 B` | `0 KB` | `11.3 MB/s` |
| `dpf-aes` | 2 | `1,024` | `64 B` | `3.30 ms` | `3.43 ms` | `510 B` | `0 KB` | `18.9 MB/s` |
| `dpf-sha256` | 2 | `4,096` | `64 B` | `21.69 ms` | `23.98 ms` | `578 B` | `0 KB` | `11.5 MB/s` |
| `dpf-aes` | 2 | `4,096` | `64 B` | `11.59 ms` | `13.16 ms` | `578 B` | `0 KB` | `21.6 MB/s` |
| `dpf-aes` | 2 | `16,384` | `64 B` | `47.55 ms` | `49.67 ms` | `646 B` | `0 KB` | `21.0 MB/s` |
| `dpf-aes` | 2 | `65,536` | `64 B` | `185.03 ms` | `186.22 ms` | `714 B` | `0 KB` | `21.6 MB/s` |
| `simple-pir` | **1** | `65,536` | `1 B` | `0.10 ms` (`0.04 ms` srv) | `0.23 ms` | `2,048 B` | `128 KB` | **6.89 GB/s** |
| `simple-pir` | **1** | `1,048,576` | `1 B` | `0.70 ms` (`0.55 ms` srv) | `0.78 ms` | `8,192 B` | `512 KB` | **7.22 GB/s** |

- **2-process loopback HTTP (`pir_server.py`, `N=4,096`, `rec=64 B`):** `ok: true`, `38.37 ms`, `578 B` total wire (`450 B` keys + `128 B` answers).
- **Cross-host 2-server verification (2 distinct Linux hosts, `N=4,096`, `rec=64 B`, stdlib SHA-256):** `ok: true`, `12.53 ms` host A compute, `31.09 ms` host B compute (Python 3.6), `180.99 ms` remote RTT+compute, `578 B` total wire.

### Comparison vs. Published Literature

| System | Trust Model | Hints | Scale / Latency / Comm | Public Code |
| --- | --- | --- | --- | --- |
| **DBovine** (this repo) | 2-server DPF-FSS **or** 1-server SimplePIR | `0 KB` (DPF) / `O(sqrt(N))` (SimplePIR) | `0.70 ms` / `8 KB` at `1M` (`simple-pir`); `11.59 ms` / `578 B` at `4,096` (`dpf-aes`) | **Yes (MIT)** |
| **BevoDB** ([arXiv:2612.27817](https://arxiv.org/abs/2612.27817)) | Single logical server (32 CPU shards, Rust) | None | 16 TB, `952 ms`, `914 KB` comm | None linked |

---

## Quickstart

```bash
git clone https://github.com/toxicwind/dbovine.git
cd dbovine

python3 -m pytest -q    # 13 unit & protocol tests
python3 bench.py        # reproducible p50/p95 + throughput suite
python3 pir_server.py   # real 2-process loopback HTTP DPF-FSS query
python3 simple_pir.py   # single-server LWE SimplePIR query (1M records)
```

---

## Repository Layout

| File | Role |
| --- | --- |
| `dpf.py` | BGI 2016 2-party DPF-FSS (`prg="aes"` AES-NI batched default + `prg="sha256"` reference) |
| `simple_pir.py` | Single-server computational PIR (SimplePIR / LWE mod `2^32`, vectorized NumPy) |
| `pir.py` | Honest `O(N)` XOR-mask baseline + 2-server DPF-FSS query/answer |
| `pir_server.py` | 2-process loopback HTTP DPF-FSS server + client (zero shared memory) |
| `pir_matrix.py` | Square-root `O(sqrt(N))` matrix PIR route |
| `ast_index.py` | Python AST symbol indexer with DPF-FSS lookup |
| `bench.py` | Single-command benchmark suite (`p50`/`p95`, wire bytes, hint size, MB/s, peak RSS) |
| `race.py` | Quick route runner |
| `mcp_server.py` | Stdio JSON-RPC MCP server (`pir_2proc`, `ast_index`, `race`) |
| `tests/` | Unit tests for DPF-FSS, 2-process HTTP, AST lookup, SimplePIR, and MCP errors |

---

## MCP Server Usage

`mcp_server.py` speaks stdio JSON-RPC 2.0 and resolves sibling modules relative to `__file__`:

```json
{ "jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": { "name": "pir_2proc", "arguments": { "n": 4096, "rec": 64 } } }
{ "jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": { "name": "ast_index", "arguments": { "root": ".", "symbol": "eval_all" } } }
{ "jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": { "name": "race", "arguments": {} } }
```

---

## Security Assumptions & Honest Limitations

- **2-server DPF-FSS (`dpf.py`):** Privacy requires that Server 0 and Server 1 do **not** collude. Keys are not verifiable against malicious clients. End-to-end Python throughput (`~21.6 MB/s`) is capped by the row-XOR loop in `pir._answer_mask()`, not by AES-NI PRG expansion.
- **1-server SimplePIR (`simple_pir.py`):** Default benchmark dimension `d=128` is chosen for fast local experimentation, **not** 128-bit post-quantum LWE production security (increase `d` and noise parameters accordingly for production). Requires an offline client hint `H = D @ A`.
- **AST lookup (`ast_index.py`):** Parses Python (`.py`) only and resolves index `idx` locally for demonstration; a full client/server split needs a keyword-PIR layer or client-side index map.

---

## References (Verified)

1. **BevoDB** — Nitin Mathai, Talia Q. Chen, David J. Wu, Vijay Chidambaram. *BevoDB: Subsecond Private Information Retrieval on Multi-Terabyte Databases Without GPUs or Client Hints*. arXiv:2612.27817v1 [cs.DC; cs.CR], Dec 17, 2026. [https://arxiv.org/abs/2612.27817](https://arxiv.org/abs/2612.27817)
2. **BGI 2016** — Elette Boyle, Niv Gilboa, Yuval Ishai. *Function Secret Sharing: Improvements and Extensions*. Proc. ACM CCS 2016, pp. 1292–1303, Oct 2016. [https://doi.org/10.1145/2976749.2978429](https://doi.org/10.1145/2976749.2978429) ([Author PDF](https://cs.idc.ac.il/~elette/FSS-CCS.pdf))
3. **CGKS 1995/1998** — Benny Chor, Oded Goldreich, Eyal Kushilevitz, Madhu Sudan. *Private Information Retrieval*. Proc. 36th IEEE FOCS (1995), pp. 41–50; *Journal of the ACM* 45(6), pp. 965–982, Nov 1998. [https://doi.org/10.1145/293347.293350](https://doi.org/10.1145/293347.293350)
4. **HintlessPIR** — Baiyu Li, Daniele Micciancio, Mariana Raykova, Mark Schultz-Wu. *Hintless Single-Server Private Information Retrieval*. Proc. CRYPTO 2024, pp. 183–217; IACR ePrint 2023/1733. [https://eprint.iacr.org/2023/1733](https://eprint.iacr.org/2023/1733)
5. **SimplePIR** — Alexandra Henzinger, Matthew M. Hong, Henry Corrigan-Gibbs, Sarah Meiklejohn, Vinod Vaikuntanathan. *One Server for the Price of Two: Simple and Fast Single-Server Private Information Retrieval*. Proc. 32nd USENIX Security Symposium (2023), pp. 3889–3905.
6. **Sublinear Online PIR** — Henry Corrigan-Gibbs, Dmitry Kogan. *Private Information Retrieval with Sublinear Online Time*. Proc. EUROCRYPT 2020, pp. 44–75; IACR ePrint 2019/1075. [https://eprint.iacr.org/2019/1075](https://eprint.iacr.org/2019/1075)

## Contributing & License

See [CONTRIBUTING.md](CONTRIBUTING.md) and [LICENSE](LICENSE) (MIT).
