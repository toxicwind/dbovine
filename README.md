# DBovine
DBovine: BevoDB, but bovine and BS-checked. Private retrieval cell <-> pens, no hint, no preprocessing download, no paper worship.
Paper claim: 16 TB, 952 ms, 914 KB, 32 servers, no hint. Ours live: DPF PIR 1M rec/64MB pens 596ms comm 160B; matrix PIR 16M rec/1GB pens 2137ms comm 520KB.
Missed by paper: live reverse-LSP/AST symbol index as the DB, DoH-shaped transport, folding.
## Run
python3 pir_np.py; python3 pir_matrix.py
