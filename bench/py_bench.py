import json
import sys
import time
import numpy as np

sys.path.insert(0, ".")
import dpf
import simple_pir


def stats(vals):
    s = sorted(vals)
    n = len(s)
    def pct(p):
        idx = min(n - 1, max(0, int(round(p * (n - 1)))))
        return round(s[idx], 3)
    return {
        "n": n,
        "min_ms": round(s[0], 3),
        "p50_ms": pct(0.50),
        "p95_ms": pct(0.95),
        "max_ms": round(s[-1], 3),
        "mean_ms": round(sum(s) / n, 3),
    }


def bench_dpf(n, mode, reps):
    alpha = min(1337, n - 1)
    # warmup
    k0, k1 = dpf.gen(n, alpha, mode)
    _ = dpf.eval_all(k0, n)
    _ = dpf.eval_all(k1, n)

    times = []
    comm = len(k0) + len(k1)
    bad = 0
    for _ in range(reps):
        t0 = time.perf_counter()
        k0, k1 = dpf.gen(n, alpha, mode)
        v0 = dpf.eval_all(k0, n)
        v1 = dpf.eval_all(k1, n)
        t1 = time.perf_counter()
        times.append((t1 - t0) * 1000.0)
        if bad == 0:
            for i in range(n):
                if (v0[i] ^ v1[i]) != (1 if i == alpha else 0):
                    bad += 1
                    break
    return {"n": n, "prg": mode, "comm_bytes": comm, "ok": bad == 0, **stats(times)}


def bench_simple_pir(n, d, reps):
    params = simple_pir.make_params(n=n, d=d, p=256)
    rng = np.random.default_rng(42)
    db = rng.integers(0, 256, size=n, dtype=np.uint8)
    padded = np.zeros(params.rows * params.cols, dtype=np.uint32)
    padded[:n] = db
    D = padded.reshape(params.rows, params.cols)
    _, A = simple_pir.gen_matrix_a(params, b"\x42" * 32)
    t_pre0 = time.perf_counter()
    H = simple_pir.preprocess(db, params, A)
    pre_ms = (time.perf_counter() - t_pre0) * 1000.0

    idx = min(4321, n - 1)
    # warmup
    q, s, r = simple_pir.query(params, A, idx)
    ans = simple_pir.answer(D, q)
    _ = simple_pir.recover(params, H, ans, s, r)

    times = []
    ok = True
    for _ in range(reps):
        t0 = time.perf_counter()
        q, s, r = simple_pir.query(params, A, idx)
        ans = simple_pir.answer(D, q)
        got = simple_pir.recover(params, H, ans, s, r)
        t1 = time.perf_counter()
        times.append((t1 - t0) * 1000.0)
        if got != int(db[idx]):
            ok = False
    return {
        "n": n,
        "d": d,
        "preproc_ms": round(pre_ms, 3),
        "ok": ok,
        **stats(times),
    }


def main():
    out = {
        "runtime": f"python {sys.version.split()[0]}",
        "dpf_aes_4096": bench_dpf(4096, "aes", 20),
        "dpf_aes_16384": bench_dpf(16384, "aes", 10),
        "dpf_sha256_1024": bench_dpf(1024, "sha256", 10),
        "simple_pir_16384_d64": bench_simple_pir(16384, 64, 15),
    }
    print(json.dumps(out))


if __name__ == "__main__":
    main()
