# DBovine

Hintless 2-server Private Information Retrieval (PIR) and private AST symbol lookup in Python, with a real Boyle-Gilboa-Ishai (2016) GGM/FSS Distributed Point Function (`dpf.py`), a 2-process loopback HTTP server (`pir_server.py`), honest wire-byte accounting, and unit tests.

A client retrieves a record or AST symbol row from two non-colluding servers without either server learning which index was queried, and without requiring a preprocessing hint download.

## Requirements

- Python 3.11+
- `numpy` (for `pir_matrix.py` / `pir_np.py`)

## Quickstart

```bash
git clone https://github.com/toxicwind/dbovine.git
cd dbovine
python3 pir.py
python3 pir_server.py
```

## Components

- `dpf.py` — genuine 2-party GGM/FSS DPF (`O(log n)` keys, SHA-256 PRG expansion, `eval_point` and `eval_all`)
- `pir.py` — honest `O(n)` XOR-mask baseline (`query_xor`) and real DPF-FSS PIR (`query_dpf`), reporting actual `len(k0) + len(k1) + len(a0) + len(a1)` wire bytes
- `pir_server.py` — real 2-process loopback HTTP server (`POST /eval` with raw DPF key bytes, zero shared memory)
- `pir_matrix.py` — matrix-based `O(√n)` PIR route
- `ast_index.py` — Python AST indexer (`def`, `class`, `call`, `ref`, `import`) with DPF-FSS lookup
- `race.py` — route runner (`pir.py` and `pir_matrix.py`)
- `mcp_server.py` — stdio MCP server exposing `race`, `ast_index`, and `pir_2proc` with `__file__`-relative resolution and proper JSON-RPC error responses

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

From `python3 pir_server.py` (two independent HTTP server processes, `n = 4096`, `rec = 64 B`):
`ok: true`, `time_ms: 38.37`, `key_bytes: 450`, `answer_bytes: 128`, `wire_bytes: 578`.

Each 4× jump in `n` adds exactly `68 B` across both DPF keys (`2 × 2 levels × 17 B`).

## Tests

```bash
python3 -m pytest -q
```

Covers DPF point correctness across arbitrary/edge domains, `O(log n)` key scaling, honest `xor-mask` vs `dpf-fss` wire accounting, real 2-process loopback HTTP retrieval, `ast_index` lookup, and `mcp_server.py` JSON-RPC protocol/error handling from an external working directory.

## MCP Server (stdio)

`mcp_server.py` exposes:

- `race` — runs `race.py`
- `ast_index` — indexes `root` (optional) and runs DPF-FSS lookup for `symbol` (optional)
- `pir_2proc` — runs a real 2-process loopback HTTP DPF query and returns JSON metrics

## Known Limitations & Next Steps

- `ast_index.py` still only parses Python (`.py`), uses fixed `192 B` JSON rows, and resolves `idx` locally for demonstration; a full client/server split needs a client-side symbol-to-index map or keyword-PIR layer.
- Multi-core/SIMD PRG evaluation (or AES-NI / Rust extension) to speed up `dpf.eval_all` for `n >= 10^6`.
- `pir_np.py` and `bench_real.py` remain legacy scripts pending full migration to `dpf.py`.
- Folding-based PIR and DoH transport remain roadmap items.

## Contributing & License

See [CONTRIBUTING.md](CONTRIBUTING.md) and [LICENSE](LICENSE) (MIT).
