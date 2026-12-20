# Proofs (live, reproducible)
- pir.py: n=100k 663ms comm200128B ok; dpf comm160B 533ms ok (cell 2026-12-17)
- pir_np.py pens: 100k 5ms, 1M/64MB 596ms, comm160B ok
- pir_matrix.py pens: 1M 108ms comm130KB, 16M/1GB 2137ms comm520KB ok
- ast_index.py pens 2026-12-19: this repo 9 files, 1247 entries (def32 class1 call269 ref904 import41) build5ms, PIR lookup ok comm416B; ../forge 31 files, 9936 entries build102ms lookup96ms ok; whole control-plane/product 22461 files, 7040496 entries (def213417 class42964 call1200964 ref5341550 import241601, 54 syntax-skipped) build52s — lookup at that scale needs the numpy/matrix route, pure-Python DPF scan is the next slice, not claimed here.
- Paper claim unverified: 16TB 952ms 914KB 32srv no code linked. Ours: code+bench in repo, run race.py.
Routes contrast: xor-mask comm O(n); dpf-seed comm O(1) scan O(n); matrix comm O(sqrt n) scan matvec; folding = next.
