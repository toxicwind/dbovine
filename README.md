# DBovine

Hintless Private Information Retrieval (PIR) and private AST symbol lookup in Python, built around runnable implementations, tests, and reproducible benchmarks.

DBovine lets a client retrieve a record or AST symbol row from a server without the server learning which index was queried, and without requiring a preprocessing hint download.

## Requirements

- Python 3.11+
- `numpy`

## Quickstart

```bash
git clone https://github.com/toxicwind/dbovine.git
cd dbovine
python3 race.py
```

## Components

- `pir.py` — baseline XOR-mask and DPF-seed PIR routes
- `pir_matrix.py` — matrix-based `O(√n)` PIR route
- `pir_np.py` — NumPy-accelerated PIR helpers
- `ast_index.py` — AST indexer for definitions, calls, references, and imports with private DPF-share lookup (`416 B` comm in local test)
- `race.py` — side-by-side route benchmark harness
- `bench_real.py` — TF-IDF + PIR benchmark over real local corpus files
- `mcp_server.py` — minimal stdio MCP server exposing `race`, `bench_real`, and `ast_index`

## Recorded Local Benchmarks

From `python3 race.py`:

| Route | Dataset | Time | Communication | Result |
| --- | --- | --- | --- | --- |
| `xor-mask` | baseline | `O(n)` scan | `O(n)` | reference baseline |
| `dpf-seed` | 1M records / 64 MB | `108 ms` | `160 B` | lowest communication |
| `matrix` | 16M records / 1 GB | `1455 ms` | `520 KB` | fastest large scan |

See [PROOFS.md](PROOFS.md) for the underlying notes and verification details.

## Usage

Run the AST index and private lookup against a local directory:

```bash
python3 ast_index.py <root> <symbol>
```

Run the real-corpus TF-IDF + PIR benchmark:

```bash
python3 bench_real.py
```

Run the unit tests:

```bash
python3 -m unittest discover tests
```

## MCP Server (stdio)

`mcp_server.py` exposes three tools over stdio:

- `race` — runs `race.py` (PIR route benchmark)
- `bench_real` — runs `bench_real.py` (real-corpus TF-IDF + PIR benchmark)
- `ast_index` — runs `ast_index.py` (AST def/call/ref/import index + private PIR lookup)

## Roadmap

- Folding-based PIR route
- DNS-over-HTTPS (DoH) transport option

## Contributing & License

See [CONTRIBUTING.md](CONTRIBUTING.md) and [LICENSE](LICENSE) (MIT).
