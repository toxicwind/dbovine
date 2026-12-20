# Credits, Attribution & Verified References

## Built Here vs. Reused Upstream

| Component | Origin | License | Notes |
| --- | --- | --- | --- |
| `dpf.py`, `pir.py`, `pir_server.py`, `pir_matrix.py` | **Built in this repo** | MIT | BGI 2016 GGM-tree DPF-FSS (`aes` MMO batched + `sha256` stdlib ref) and 2-process HTTP harness |
| `simple_pir.py` | **Built in this repo** | MIT | Vectorized NumPy implementation of SimplePIR (`D @ q mod 2^32`) |
| `ast_index.py`, `mcp_server.py`, `bench.py`, `race.py` | **Built in this repo** | MIT | Python AST symbol lookup, MCP JSON-RPC wrapper, reproducible benchmark runner |
| `ipir_sp_backend.py` | **Built in this repo** | MIT | Thin discovery/execution/RSS-parsing wrapper around upstream `ipir-sp` release binaries |
| `ipir-sp` / `inspiring` / `reinspiring` / `simplepir-kernel` | **Reused upstream** (not vendored) | `MIT OR Apache-2.0` | Cloned & built from [`valargroup/ipir-sp`](https://github.com/valargroup/ipir-sp) (evaluated at commit `791b528`) |

## Upstream Code Reused

- **[`valargroup/ipir-sp`](https://github.com/valargroup/ipir-sp)** — *IPIR+SP: YPIR+SP Private Information Retrieval (PIR) with InspiRING packing algorithm* (`ipir-sp v0.1.0-rc.8`, `MIT OR Apache-2.0`). Built externally as a sibling clone (`../ipir-sp-eval`) and invoked as a release binary by `ipir_sp_backend.py`. No upstream source files are vendored into `dbovine`.

## Academic Papers (Verified Deep Links)

1. **BevoDB** — Nitin Mathai, Talia Q. Chen, David J. Wu, Vijay Chidambaram. *BevoDB: Subsecond Private Information Retrieval on Multi-Terabyte Databases Without GPUs or Client Hints*. arXiv:2612.27817v1 [cs.DC], Dec 17, 2026. [arXiv](https://arxiv.org/abs/2612.27817) · [HTML](https://arxiv.org/html/2612.27817)
2. **BGI 2016** — Elette Boyle, Niv Gilboa, Yuval Ishai. *Function Secret Sharing: Improvements and Extensions*. Proc. ACM CCS 2016, pp. 1292–1303. [DOI: 10.1145/2976749.2978429](https://doi.org/10.1145/2976749.2978429) · [Author PDF](https://cs.idc.ac.il/~elette/FSS-CCS.pdf)
3. **CGKS 1995/1998** — Benny Chor, Oded Goldreich, Eyal Kushilevitz, Madhu Sudan. *Private Information Retrieval*. Proc. 36th IEEE FOCS (1995); *Journal of the ACM* 45(6), pp. 965–982, Nov 1998. [DOI: 10.1145/293347.293350](https://doi.org/10.1145/293347.293350)
4. **SimplePIR** — Alexandra Henzinger, Matthew M. Hong, Henry Corrigan-Gibbs, Sarah Meiklejohn, Vinod Vaikuntanathan. *One Server for the Price of Two: Simple and Fast Single-Server Private Information Retrieval*. Proc. 32nd USENIX Security Symposium (2023), pp. 3889–3905. [USENIX](https://www.usenix.org/conference/usenixsecurity23/presentation/henzinger)
5. **YPIR** — Samir Jordan Menon, David J. Wu. *YPIR: High-Throughput Single-Server PIR with Silent Preprocessing*. Proc. 33rd USENIX Security Symposium (2024). [ePrint 2024/270](https://eprint.iacr.org/2024/270)
6. **HintlessPIR** — Baiyu Li, Daniele Micciancio, Mariana Raykova, Mark Schultz-Wu. *Hintless Single-Server Private Information Retrieval*. Proc. CRYPTO 2024, pp. 183–217. [ePrint 2023/1733](https://eprint.iacr.org/2023/1733)
7. **InsPIRe** — Rasoul Akhavan Mahdavi, Sarvar Patel, Joon Young Seo, Kevin Yeo. *InsPIRe: Communication-Efficient PIR with Server-side Preprocessing*. Proc. IEEE S&P 2026, pp. 1463–1482. [ePrint 2025/1352](https://eprint.iacr.org/2025/1352) · [DOI: 10.1109/SP63933.2026.00061](https://doi.org/10.1109/SP63933.2026.00061)
8. **ReinsPIRe** — Rasoul Akhavan Mahdavi, Sarvar Patel, Joon Young Seo, Kevin Yeo. *ReinsPIRe: High-Throughput, Low-Communication PIR with Server Preprocessing*. [ePrint 2026/1934](https://eprint.iacr.org/2026/1934)
9. **Sublinear Online PIR** — Henry Corrigan-Gibbs, Dmitry Kogan. *Private Information Retrieval with Sublinear Online Time*. Proc. EUROCRYPT 2020, pp. 44–75. [ePrint 2019/1075](https://eprint.iacr.org/2019/1075)
