"""Code race: honest XOR baseline, real GGM/FSS DPF PIR, and O(sqrt(n)) matrix PIR."""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
routes = [("pir-xor-and-dpf-fss", "pir.py"), ("matrix", "pir_matrix.py")]
for name, f in routes:
    t = time.perf_counter()
    r = subprocess.run([sys.executable, os.path.join(HERE, f)], cwd=HERE, capture_output=True, text=True)
    dt = (time.perf_counter() - t) * 1000
    print(f"== {name} wall={dt:.0f}ms rc={r.returncode}\n{r.stdout.strip()}")
