# Security Policy

> **Unaudited Research Software:** DBovine is experimental, unaudited research and benchmarking code. **Do not deploy it as-is in production systems protecting sensitive, regulated, or high-value queries.**

DBovine demonstrates three Private Information Retrieval (PIR) backends with honest wire-byte accounting and reproducible measurements. Each backend carries distinct cryptographic and operational assumptions documented alongside [PROOFS.md](PROOFS.md#4-honest-security-boundaries).

## Threat Boundaries by Backend

### 1. Two-Server DPF-FSS (`dpf.py`, `pir.py`, `pir_server.py`)
- **Non-collusion requirement:** Privacy relies strictly on **Server 0 and Server 1 not colluding** and not sharing logs, keys, or timing transcripts. Anyone holding both keys `(k_0, k_1)` trivially recovers the target index `α`.
- **PRG assumption:** `prg="aes"` uses fixed-key AES-128-ECB MMO via OpenSSL (`cryptography`); `prg="sha256"` uses pure-Python SHA-256.
- **No malicious-client verifiability:** The implementation does not include Verifiable DPF (VDPF) proofs against malformed client keys.
- **Demo HTTP transport:** `pir_server.py` runs unencrypted loopback HTTP for local testing. Production deployments would require TLS, independent operators, and request authentication/rate limiting.

### 2. Single-Server SimplePIR (`simple_pir.py`)
- **Benchmark/demo LWE parameters:** The default secret dimension (`d=128`) and uniform bounded noise (`B=3`) over `mod 2^32` are chosen for fast reproducible benchmarking, **not** as 128-bit post-quantum LWE parameters.
- **Offline hint:** Clients must store the offline hint `H = D @ A mod 2^32` (`O(sqrt(N))`). A stale or mismatched hint breaks recovery correctness.
- **Query privacy only:** SimplePIR hides the queried index from an honest-but-curious server; it does **not** authenticate database contents against a malicious server.

### 3. Single-Server `ipir-sp` (`ipir_sp_backend.py` + `valargroup/ipir-sp`)
- **Upstream parameter caveats:** Per the upstream [`valargroup/ipir-sp`](https://github.com/valargroup/ipir-sp) documentation, the `simplepir-p14-v1` discrete Gaussian CDF approximation aligns with YPIR conventions but **does not itself establish a formal 128-bit security proof** for the single-CRT `InspiRING` construction.
- **Honest-but-curious model:** Assumes the server executes the protocol honestly and returns unmodified database entries.

### 4. Local Keyword Index (`ast_index.py`)
- Resolves Python symbol names to row indices **locally** before invoking DPF-FSS; it is a demonstration helper, not a full server-side keyword-PIR protocol.

## Side-Channel & Operational Caveats

- **Non-constant-time execution:** Python loops, NumPy array operations, garbage collection, and OS scheduling are **not** hardened against cache, branch, or timing side-channel attacks.
- **Memory hygiene:** Query secrets, masks, and seeds reside in normal Python/NumPy heap memory without explicit zeroization (`mlock` / secure wipe).
- **Network metadata:** Query timing, frequency, and response-size patterns are observable by network intermediaries unless padded and transported over encrypted channels.

## Reporting a Vulnerability

Please do **not** open public GitHub issues for security vulnerabilities.

- **Preferred:** Use GitHub Security Advisories (**Security → Report a vulnerability**) on [`toxicwind/dbovine`](https://github.com/toxicwind/dbovine/security/advisories/new).
- **Alternative:** Email the maintainer at [toxicwind@gmail.com](mailto:toxicwind@gmail.com) with a minimal reproduction, affected file/commit, and impact description.

Vulnerabilities in the optional upstream Rust backend should also be coordinated with [`valargroup/ipir-sp`](https://github.com/valargroup/ipir-sp) when applicable.
