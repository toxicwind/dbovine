import subprocess,sys
def test_race():
    r=subprocess.run([sys.executable,"bench_real.py"],capture_output=True,text=True)
    assert "ok=True" in r.stdout, r.stdout+r.stderr
