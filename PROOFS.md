# Proofs, Assumptions & Honest Security Boundaries

This document states the mathematical invariants implemented in **DBovine**, separates **measured local results** from **published external literature**, and explicitly documents where benchmark/demo parameters fall short of production cryptographic security.

---

## 1. Two-Server DPF-FSS (`dpf.py`, `pir.py`, `pir_server.py`)

Implements the 2-party Distributed Point Function / Function Secret Sharing construction of Boyle, Gilboa, and Ishai ([ACM CCS 2016](https://doi.org/10.1145/2976749.2978429)).

### Correctness Invariant

For target index $\alpha \in \{0, 1\}^n$ ($N = 2^n$) and payload $1 \in \mathbb{F}_2$:

- `Gen(1^λ, α, 1) -> (k_0, k_1)` constructs two GGM binary trees of depth $n$ from independent root seeds $s_0^{(0)}, s_1^{(0)} \in \{0,1\}^{128}$ with initial control bits $t_0^{(0)} = 0, t_1^{(0)} = 1$.
- At each level $i \in [0, n)$, both trees share the same correction word $CW^{(i)} = (s_{CW}^{(i)}, t_{CW,L}^{(i)}, t_{CW,R}^{(i)})$.
- **Invariant:** On every off-path node $v$, $(s_0(v), t_0(v)) = (s_1(v), t_1(v))$, so their outputs cancel under XOR. On the unique target path node $v^*$, $t_0(v^*) \oplus t_1(v^*) = 1$, forcing the final outputs to satisfy:
  $$\mathrm{Eval}(0, k_0, x) \oplus \mathrm{Eval}(1, k_1, x) = \begin{cases} 1 & \text{if } x = \alpha \\ 0 & \text{otherwise} \end{cases}$$
- **Exact wire-byte scaling:** Each level stores `16 B` ($s_{CW}$) + `1 B` (packed control bits) = `17 B` per key. Across 2 keys, quadrupling $N$ ($\Delta n = 2$) adds exactly $2 \times 2 \times 17 = 68\text{ B}$. This matches our measured wire bytes identically:
  - $N = 256 \to 442\text{ B}$
  - $N = 1{,}024 \to 510\text{ B}$ ($+68\text{ B}$)
  - $N = 4{,}096 \to 578\text{ B}$ ($+68\text{ B}$)
  - $N = 16{,}384 \to 646\text{ B}$ ($+68\text{ B}$)
  - $N = 65{,}536 \to 714\text{ B}$ ($+68\text{ B}$)

### PRG Instantiations

1. **`prg="aes"` (default):** Fixed-key AES-128-ECB Matyas–Meyer–Oseas (MMO) / Davies–Meyer construction via OpenSSL AES-NI (`cryptography` package), computing:
   $$G(s) = \mathrm{AES}_k(s \oplus 0) \oplus (s \oplus 0) \;\|\; \mathrm{AES}_k(s \oplus 1) \oplus (s \oplus 1)$$
   Batched level-by-level across all active tree nodes for up to **14.5×** faster `eval_all()` than the SHA-256 reference.
2. **`prg="sha256"` (reference):** Pure Python stdlib SHA-256 domain-separated PRG — zero external crypto dependencies, useful for auditing and legacy hosts.

### Privacy Assumption

A single key $k_b$ is computationally indistinguishable from random under PRG security. **Crucial requirement:** Server 0 and Server 1 must **not** collude. If both keys are combined, $\alpha$ is trivially recovered.

---

## 2. Single-Server SimplePIR (`simple_pir.py`)

Implements the matrix-vector LWE PIR protocol of Henzinger et al. ([USENIX Security 2023](https://www.usenix.org/conference/usenixsecurity23/presentation/henzinger)) modulo $q = 2^{32}$.

### Algebraic Correctness

Let $D \in \mathbb{Z}_p^{\ell \times m}$ ($p = 256$, $\Delta = \lfloor 2^{32} / p \rfloor = 2^{24}$), public matrix $A \in \mathbb{Z}_q^{m \times d}$, and offline hint $H = D A \bmod q \in \mathbb{Z}_q^{\ell \times d}$.

For target $(r, c)$ with secret $s \leftarrow \mathbb{Z}_q^d$ and small centered noise $e \in [-B, B]^m$:

- Query: $q_{\text{vec}} = A s + e + \Delta \cdot u_c \bmod q$ (upload: $4m$ bytes)
- Server answer: $\mathrm{ans} = D q_{\text{vec}} \bmod q$ (download: $4\ell$ bytes)
- Client recovery:
  $$\mathrm{ans}[r] - H[r] \cdot s = \Delta \cdot D[r, c] + \langle D[r], e \rangle \pmod{q}$$
  Exact recovery succeeds whenever $|\langle D[r], e \rangle| < \Delta / 2 = 2^{23}$. With default $B = 3$, $p = 256$, and $m \le 1024$, the worst-case noise bound is $m \cdot p \cdot B \le 786{,}432 \ll 2^{23}$.

---

## 3. Single-Server `ipir-sp` (`ipir_sp_backend.py` + `valargroup/ipir-sp`)

Integrates the Rust release binary from [`valargroup/ipir-sp`](https://github.com/valargroup/ipir-sp) (commit `791b528`), combining:

- **First dimension:** SimplePIR-style parallel AVX-512 matrix-vector product over a `u16`-encoded database.
- **Ring packing:** `InspiRING.Pack` (Algorithm 1 of [InsPIRe, ePrint 2025/1352](https://eprint.iacr.org/2025/1352)), uploading **two** key-switching matrices $(K_g, K_h)$ per query instead of CDKS's $\log d$ expansion matrices.
- **Offline CRS preprocessing:** Shifts the snapshot-constant `c1` row and `digits_ntt` aggregate into a one-shot offline phase; clients fetch `c1` once (`14 KiB`–`56 KiB` for the benchmarked shapes) rather than per query.
- **Measured correctness:** Every sample executed via `ipir_sp_backend.py` asserts exact equality (`decoded == expected[target]`) against the source database (`correct: true` across all 4 benchmarked shapes).

---

## 4. Honest Security Boundaries

| Backend | Assumption | Known Limitations (Not Claimed as Production-Hardened) |
| --- | --- | --- |
| `dpf-aes`, `dpf-sha256` | 2 non-colluding servers + PRG | No malicious-client key verifiability (no verifiable DPF / VDPF). Python row-XOR loop caps throughput at `~12–21 MB/s`. |
| `simple-pir` | 1 server + LWE mod $2^{32}$ | Default `d=128` and uniform bounded noise `B=3` are **benchmark/demo settings**, not 128-bit post-quantum LWE parameters. Requires offline client hint `H = D @ A` (`O(sqrt(N))`). |
| `ipir-sp` (`simplepir-p14-v1`) | 1 server + RLWE ($d=2048, q\approx 2^{56}, \sigma=6.4$) | Per upstream [`valargroup/ipir-sp`](https://github.com/valargroup/ipir-sp) README: the discrete Gaussian CDF approximation aligns with YPIR conventions, **but does not itself establish a formal 128-bit security proof** for the single-CRT `InspiRING` construction. PIR provides query privacy, not authenticated database contents. |
| `ast_index.py` | Local index + DPF-FSS | Parses Python (`.py`) only; resolves symbol name to `idx` locally for demonstration rather than full keyword-PIR. |

---

## 5. Measured Local Results vs. Published Literature

All numbers under **DBovine** are measured directly on this repo via `python3 bench.py` (`AMD Ryzen 7 8700F`, 8C/16T AVX-512, CachyOS Linux 7.3.8). External paper numbers are cited verbatim from their primary publications and are **not** claimed as results of this repository. See [docs/BENCHMARKS.md](docs/BENCHMARKS.md) for the full breakdown and [docs/CREDITS.md](docs/CREDITS.md) for verified links.
