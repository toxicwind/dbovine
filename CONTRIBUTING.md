# Contributing to DBovine

Thanks for contributing. DBovine keeps one rule above everything else: **measured, runnable code only — zero vaporware.**

Before opening a pull request, please read [SECURITY.md](SECURITY.md) and [PROOFS.md](PROOFS.md) for the threat boundaries and exact correctness invariants each backend must preserve.

## Local Setup

```bash
pip install -e ".[dev]"
dbovine info
```

## Required Checks Before Opening a PR

1. **Test suite passes** (including pure-Python CPU checks):
   ```bash
   python3 -m pytest -q
   ```
2. **Reproducible benchmark smoke check** (include exact host specs and command in your PR description if you change performance numbers):
   ```bash
   python3 bench.py --skip-ipir-sp --dpf-sizes 256 --simple-sizes 65536 --samples 1
   ```
3. **Privacy hygiene check** (verify zero private LAN IPs, VPN hostnames, or local home paths leak into tracked files — must return 0 matches):
   ```bash
   git grep -nE '10\.0\.0\.|192\.168\.|100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])\.|/Users/'
   ```
4. **Relative Markdown links** resolve cleanly inside the repository.

## Optional Backends

- **Rust `ipir-sp`:** Build `valargroup/ipir-sp` and point `DBOVINE_IPIR_SP_BIN` at `inspiring_e2e` (see [README.md](README.md#optional-build--run-the-real-rust-ipir-sp-backend)).
- **CUDA RTX 3090 (`gpu/`):** Run `python3 gpu/bench_pir.py` on a CUDA host and commit updated JSON only when verified with 0-bit recovery error (see [gpu/README.md](gpu/README.md)).

## Style & Scope

- Keep changes small, focused, and easy to verify.
- Never commit generated caches (`__pycache__/`, `*.egg-info/`), machine-specific paths, or unmeasured paper claims.
