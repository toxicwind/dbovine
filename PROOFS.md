# Proofs (live, reproducible)
- pir.py: n=100k 663ms comm200128B ok; dpf comm160B 533ms ok (cell 2026-12-17)
- pir_np.py pens: 100k 5ms, 1M/64MB 596ms, comm160B ok
- pir_matrix.py pens: 1M 108ms comm130KB, 16M/1GB 2137ms comm520KB ok
- Paper claim unverified: 16TB 952ms 914KB 32srv no code linked. Ours: code+bench in repo, run race.py.
Routes contrast: xor-mask comm O(n); dpf-seed comm O(1) scan O(n); matrix comm O(sqrt n) scan matvec; folding = next.
