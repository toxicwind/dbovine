# 🐂 DBovine
**Private retrieval with no hint, no preprocessing download, and no paper worship.**
BevoDB claimed 16 TB in 952 ms with 914 KB and no code. DBovine ships code, proofs, and a race.
![proof](https://img.shields.io/badge/proof-live%20bench-brightgreen) ![license](https://img.shields.io/badge/license-MIT-blue) ![python](https://img.shields.io/badge/python-3.11+-yellow)
## 10-second proof
```
$ python3 race.py
dpf-seed  1M rec/64MB  108ms  comm 160B   ok=True
matrix    16M rec/1GB  1455ms comm 520KB  ok=True
```
## Quickstart (<30s)
`git clone https://github.com/toxicwind/dbovine && cd dbovine && python3 race.py`
## Routes raced
| route | comm | scan | verdict |
|---|---|---|---|
| xor-mask | O(n) | O(n) | baseline |
| dpf-seed | O(1) 160B | O(n) | comm winner |
| matrix | O(√n) | matvec | scan winner |
| folding | next | next | paper gap |
## Why
Cell queries pens privately: pens never learns which record. Reverse-LSP/AST index is live: `python3 ast_index.py [root] [symbol]` indexes real definitions, calls, refs, and imports (not definitions-only) and privately PIR-retrieves a symbol row via DPF shares, comm 416B. DoH transport next, paper missed both.
Proofs: [PROOFS.md](PROOFS.md) · Contributing: [CONTRIBUTING.md](CONTRIBUTING.md) · MIT
⭐ Star if vaporware papers annoy you too.
