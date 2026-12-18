"""Code race: every PIR route, same DB, first-valid + table. No vaporware."""
import time, subprocess, sys
routes=[("xor-mask","pir.py"),("dpf-seed","pir_np.py"),("matrix","pir_matrix.py")]
for name,f in routes:
    t=time.time(); r=subprocess.run([sys.executable,f],capture_output=True,text=True); dt=time.time()-t
    print(f"== {name} wall={dt*1000:.0f}ms rc={r.returncode}\n{r.stdout.strip()}")
