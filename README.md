# DBovine

Named after UT Austin's **Bevo** (Longhorn) and inspired by [**BevoDB**: *Subsecond Private Information Retrieval on Multi-Terabyte Databases Without GPUs or Client Hints*](https://arxiv.org/abs/2612.27817) (Mathai, Chen, Wu, Chidambaram, Dec 2026), **DBovine** is a lightweight, reproducible Python implementation of hintless 2-server Private Information Retrieval (PIR) and private AST symbol lookup.

It implements a real [Boyle-Gilboa-Ishai (2016)](https://doi.org/10.1145/2976749.2978429) GGM/FSS Distributed Point Function (`dpf.py`), a 2-process loopback HTTP server (`pir_server.py`) with zero shared memory, honest wire-byte accounting, and unit tests.

> **Scope honesty:** `dbovine` is a 2-server non-colluding DPF-FSS prototype in pure Python (~40 ms at `n = 4096`). It is **not** a reproduction of BevoDB's single-server Rust `BevoPIR` system (which targets 16 TB across 32 CPU servers in 952 ms / 914 KB). See [PROOFS.md](PROOFS.md) for the exact separation between local measured numbers and published paper results.

## Architecture & Wire-Byte Breakdown

```text
               alpha (target index)
                       |
                 [ Client: dpf.gen ]
                  /               \
            k0 (O(log n))     k1 (O(log n))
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

**Why each `4x` domain jump adds exactly `68 B`:**
Each level of the GGM binary tree stores one correction word (`16 B` seed + `1 B` packed control bits = `17 B`). Increasing `n` by `4x` adds `log2(4) = 2` tree levels across `2` keys: `2 keys x 2 levels x 17 B = 68 B`.

## Security Assumptions & Trade-offs

- **Two non-colluding servers:** Privacy holds only if Server 0 and Server 1 do not collude or share received DPF keys (`k0`, `k1`). Each key alone is pseudorandom.
- **PRG heuristic:** `dpf.py` uses SHA-256 as its length-doubling PRG (`h = sha256(seed)` for left branch, `sha256(b"R" + seed)` for right branch) for zero-dependency portability in Python. Production systems typically replace SHA-256 with hardware-accelerated fixed-key AES-NI (Davies-Meyer / MMO) for orders-of-magnitude higher throughput.
- **No malicious-client verification:** Does not implement verifiable FSS against malformed keys.
- **No client-side hints:** Both servers hold the database replica; the client stores zero persistent state.

## Requirements

- Python 3.11+
- `numpy` (only for `pir_matrix.py`)
- `pytest` (for unit tests)

## Quickstart

```bash
git clone https://github.com/toxicwind/dbovine.git
cd dbovine
python3 pir.py          # local XOR-mask vs DPF-FSS comparison
python3 pir_server.py   # real 2-process loopback HTTP DPF-FSS query
python3 -m pytest -q    # unit & protocol test suite
```

## Components

| File | Purpose |
| --- | --- |
| `dpf.py` | Genuine 2-party GGM/FSS DPF (`O(log n)` keys, SHA-256 PRG, `eval_point`, `eval_all`) |
| `pir.py` | Honest `O(n)` XOR-mask baseline (`query_xor`) and real DPF-FSS PIR (`query_dpf`) with actual wire-byte accounting |
| `pir_server.py` | Real 2-process loopback HTTP server (`POST /eval` with raw DPF key bytes, zero shared memory) |
| `pir_matrix.py` | Square-root `O(sqrt(n))` matrix-based PIR route |
| `ast_index.py` | Python AST indexer (`def`, `class`, `call`, `ref`, `import`) with DPF-FSS lookup |
| `race.py` | Benchmark runner (`pir.py` and `pir_matrix.py`) |
| `mcp_server.py` | Stdio MCP server exposing `race`, `ast_index`, and `pir_2proc` |

Legacy scripts `pir_np.py` and `bench_real.py` were archived on 2026-12-20 to `/mnt/nvme0n1/archive/dbovine-legacy-20261220/`.

## Measured Benchmarks (Local, Honest Wire Bytes)

From `python3 pir.py` (`rec = 64 B`):

| Route | `n` | Time | Wire Bytes | Scaling |
| --- | --- | --- | --- | --- |
| `xor-mask` | 256 | `0.6 ms` | `640 B` | `O(n)` |
| `xor-mask` | 1024 | `2.4 ms` | `2176 B` | `O(n)` |
| `xor-mask` | 4096 | `9.7 ms` | `8320 B` | `O(n)` |
| `dpf-fss` | 256 | `1.7 ms` | `442 B` | `O(log n)` |
| `dpf-fss` | 1024 | `6.1 ms` | `510 B` | `O(log n)` |
| `dpf-fss` | 4096 | `24.4 ms` | `578 B` | `O(log n)` |
| `dpf-fss` | 16384 | `101.6 ms` | `646 B` | `O(log n)` |

From `python3 pir_server.py` (2 independent HTTP server processes, `n = 4096`, `rec = 64 B`):
`ok: true`, `time_ms: 38.37`, `key_bytes: 450`, `answer_bytes: 128`, `wire_bytes: 578`.

## MCP Server Usage (`mcp_server.py`)

Stdio JSON-RPC MCP server resolving sibling modules relative to `__file__`:

```json
{ "jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": { "name": "pir_2proc", "arguments": { "n": 4096, "rec": 64 } } }
{ "jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": { "name": "ast_index", "arguments": { "root": ".", "symbol": "eval_all" } } }
{ "jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": { "name": "race", "arguments": {} } }
```

## References (Verified)

1. **BevoDB** — Nitin Mathai, Talia Q. Chen, David J. Wu, Vijay Chidambaram. *BevoDB: Subsecond Private Information Retrieval on Multi-Terabyte Databases Without GPUs or Client Hints*. arXiv:2612.27817v1 [cs.DC; cs.CR], Dec 17, 2026. [https://arxiv.org/abs/2612.27817](https://arxiv.org/abs/2612.27817)
2. **BGI 2016** — Elette Boyle, Niv Gilboa, Yuval Ishai. *Function Secret Sharing: Improvements and Extensions*. Proc. ACM CCS 2016, pp. 1292–1303, Oct 2016. [https://doi.org/10.1145/2976749.2978429](https://doi.org/10.1145/2976749.2978429) ([Author PDF](https://cs.idc.ac.il/~elette/FSS-CCS.pdf))
3. **CGKS 1995/1998** — Benny Chor, Oded Goldreich, Eyal Kushilevitz, Madhu Sudan. *Private Information Retrieval*. Proc. 36th IEEE FOCS (1995), pp. 41–50; *Journal of the ACM* 45(6), pp. 965–982, Nov 1998. [https://doi.org/10.1145/293347.293350](https://doi.org/10.1145/293347.293350)
4. **HintlessPIR** — Baiyu Li, Daniele Micciancio, Mariana Raykova, Mark Schultz-Wu. *Hintless Single-Server Private Information Retrieval*. Proc. CRYPTO 2024, pp. 183–217; IACR ePrint 2023/1733. [https://eprint.iacr.org/2023/1733](https://eprint.iacr.org/2023/1733)
5. **Sublinear Online PIR** — Henry Corrigan-Gibbs, Dmitry Kogan. *Private Information Retrieval with Sublinear Online Time*. Proc. EUROCRYPT 2020, pp. 44–75; IACR ePrint 2019/1075. [https://eprint.iacr.org/2019/1075](https://eprint.iacr.org/2019/1075)

## Contributing & License

See [CONTRIBUTING.md](CONTRIBUTING.md) and [LICENSE](LICENSE) (MIT).
