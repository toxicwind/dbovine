# Architecture

DBovine provides a single benchmark and integration harness over three distinct PIR trust/performance architectures, plus a private Python AST symbol lookup demo and an MCP JSON-RPC wrapper.

## Module Layout

| Path | Role | Language / Runtime |
| --- | --- | --- |
| `dpf.py` | BGI 2016 2-party DPF-FSS (`prg="aes"` AES-NI batched default + `prg="sha256"` stdlib ref) | Python + `cryptography` (optional for `sha256`) |
| `pir.py` | Honest `O(N)` XOR-mask baseline + 2-server DPF-FSS query/answer helpers | Python |
| `pir_server.py` | 2-process loopback HTTP DPF-FSS server + client (zero shared memory) | Python stdlib `http.server` |
| `pir_matrix.py` | Square-root `O(sqrt(N))` matrix PIR route | Python |
| `simple_pir.py` | Single-server LWE SimplePIR (`D @ q mod 2^32`, vectorized NumPy) | Python + NumPy |
| `ipir_sp_backend.py` | Thin CLI/Python wrapper invoking the real `valargroup/ipir-sp` Rust release binary | Python subprocess wrapper -> Rust binary |
| `ast_index.py` | Python AST symbol indexer with DPF-FSS lookup + private where-used refs (--refs) | Python `ast` |
| `bench.py` | Reproducible single-command benchmark suite (`p50`/`p95`, wire, hint, throughput, RSS) | Python |
| `race.py` | Quick route comparison runner | Python |
| `mcp_server.py` | Stdio JSON-RPC 2.0 MCP server exposing `pir_2proc`, `ast_index`, `race` | Python |
| `tests/` | Unit & integration tests (`test_pir.py`, `test_simple_pir.py`, `test_ast_index.py`, `test_ipir_sp_backend.py`) | `pytest` |

## Backend Dispatch (`ipir_sp_backend.py`)

`ipir_sp_backend.find_binary()` discovers the compiled `inspiring_e2e` release binary without hardcoding machine-specific paths:

1. Explicit `bin_path` argument (or `--bin` CLI flag).
2. `DBOVINE_IPIR_SP_BIN` environment variable.
3. Sibling clone `../ipir-sp-eval/target/release/examples/inspiring_e2e`.
4. `inspiring_e2e` on `$PATH`.

`find_http_binaries()` likewise locates optional compiled `server` and `client` HTTP binaries under `../ipir-sp-eval/target/release/`.

`bench.py` automatically includes the `ipir-sp` backend when `ipir_sp_backend.is_available()` is `True`. Pass `--skip-ipir-sp` to run Python-only backends, or `--quick` to run only the smallest `2,048 × 2,048` `ipir-sp` shape.

## Wire-Byte Breakdown

| Backend | Upload | Download | One-Time Offline / Public Params |
| --- | --- | --- | --- |
| `dpf-aes` / `dpf-sha256` | `k_0 + k_1` (`2 × (16 + 1 + 17·log2(N))` B) | `2 × rec_b` (XOR shares) | `0 B` hint, `0 B` public params |
| `simple-pir` | `4 × ceil(sqrt(N))` B (`uint32` vector) | `4 × ceil(N / cols)` B (`uint32` vector) | Hint `H = D @ A`: `4 × rows × d` B |
| `ipir-sp` (`simplepir-p14-v1`) | Packing keys `(K_g, K_h)` + mod-switched 1st-dim query (`40`–`41` bits/row) | `5,120 B` per RLWE output block (`cols / 2048` blocks) | `0 B` client hint; `c1` public row fetched once (`14,336 B` for 1 block, `57,344 B` for 4 blocks) |

## Networked 2-Server Flow (`pir_server.py`)

```mermaid
sequenceDiagram
    participant C as Client (pir_server.py)
    participant S0 as Server 0 (127.0.0.1:p0)
    participant S1 as Server 1 (127.0.0.1:p1)

    Note over C: dpf.gen(N, alpha) -> (k0, k1)
    par Independent Evaluation (Zero Shared Memory)
        C->>S0: POST /eval {key: k0, n: N}
        S0-->>C: a0 (XOR share 0)
    and
        C->>S1: POST /eval {key: k1, n: N}
        S1-->>C: a1 (XOR share 1)
    end
    Note over C: Recover DB[alpha] = a0 XOR a1
```

Each server runs as a separate OS process with zero shared memory.

## MCP Server (`mcp_server.py`)

Speaks stdio JSON-RPC 2.0 and resolves sibling modules relative to `__file__`:

```json
{ "jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": { "name": "pir_2proc", "arguments": { "n": 4096, "rec": 64 } } }
{ "jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": { "name": "ast_index", "arguments": { "root": ".", "symbol": "eval_all" } } }
{ "jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": { "name": "race", "arguments": {} } }
```
