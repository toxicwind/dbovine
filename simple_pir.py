"""Real single-server computational PIR (SimplePIR, LWE mod 2^32).

No non-collusion assumption: a SINGLE server holds the database matrix D
in Z_p^{ell x m} and answers a single LWE-encrypted unit-vector query with
one vectorized matrix-vector multiply (D @ q mod 2^32).

Reference:
  Alexandra Henzinger, Matthew M. Hong, Henry Corrigan-Gibbs,
  Sarah Meiklejohn, Vinod Vaikuntanathan,
  "One Server for the Price of Two: Simple and Fast Single-Server
  Private Information Retrieval", USENIX Security 2023.

Trade-off vs 2-server DPF-FSS (dpf.py):
  - Trust: SINGLE server (no non-collusion assumption required).
  - Speed: BLAS/SIMD matrix-vector scan over Z_{2^32}.
  - Cost: Client requires a one-time offline hint H = D @ A (mod 2^32)
    of size ell * d * 4 bytes (vs zero hints in 2-server DPF-FSS and
    BevoDB's single-server BevoPIR).
"""
from __future__ import annotations

import math
import os
import time
from dataclasses import dataclass

import numpy as np

Q = 1 << 32


@dataclass
class SimplePIRParams:
    n: int          # number of scalar records (each in [0, p))
    rows: int       # ell = ceil(n / cols)
    cols: int       # m   ~= ceil(sqrt(n))
    d: int          # LWE secret dimension (demo/bench default: 128)
    p: int          # plaintext modulus (default: 256 -> 1 byte per cell)
    delta: int      # scaling factor floor(2^32 / p)
    noise_bound: int = 3  # centered discrete noise in [-noise_bound, +noise_bound]


def make_params(n: int, d: int = 128, p: int = 256, noise_bound: int = 3) -> SimplePIRParams:
    cols = math.ceil(math.sqrt(n))
    rows = math.ceil(n / cols)
    delta = Q // p
    return SimplePIRParams(n=n, rows=rows, cols=cols, d=d, p=p, delta=delta, noise_bound=noise_bound)


def gen_matrix_a(params: SimplePIRParams, seed: bytes | None = None) -> tuple[bytes, np.ndarray]:
    """Generate reproducible public matrix A in Z_{2^32}^{cols x d} from a 32-byte seed."""
    if seed is None:
        seed = os.urandom(32)
    rng = np.random.default_rng(int.from_bytes(seed, "little"))
    A = rng.integers(0, Q, size=(params.cols, params.d), dtype=np.uint32)
    return seed, A


def preprocess(db: np.ndarray, params: SimplePIRParams, A: np.ndarray) -> np.ndarray:
    """Offline preprocessing: compute hint H = D @ A (mod 2^32), shape (rows, d)."""
    padded = np.zeros(params.rows * params.cols, dtype=np.uint32)
    padded[: db.size] = db.astype(np.uint32)
    D = padded.reshape(params.rows, params.cols)
    # uint32 arithmetic in NumPy wraps naturally mod 2^32.
    with np.errstate(over="ignore"):
        H = D @ A
    return H.astype(np.uint32)


def query(params: SimplePIRParams, A: np.ndarray, idx: int) -> tuple[np.ndarray, np.ndarray, int]:
    """Client query: returns (q_vec [cols, uint32], secret s [d, uint32], row_idx)."""
    if not (0 <= idx < params.n):
        raise ValueError(f"idx={idx} out of range [0, {params.n})")
    r = idx // params.cols
    c = idx % params.cols
    rng = np.random.default_rng(int.from_bytes(os.urandom(32), "little"))
    s = rng.integers(0, Q, size=params.d, dtype=np.uint32)
    e = rng.integers(-params.noise_bound, params.noise_bound + 1, size=params.cols, dtype=np.int64).astype(np.uint32)
    with np.errstate(over="ignore"):
        q = (A @ s + e).astype(np.uint32)
        q[c] = np.uint32((int(q[c]) + params.delta) % Q)
    return q, s, r


def answer(db_matrix: np.ndarray, q: np.ndarray) -> np.ndarray:
    """Single-server online answer: ans = D @ q (mod 2^32)."""
    with np.errstate(over="ignore"):
        return (db_matrix @ q).astype(np.uint32)


def recover(params: SimplePIRParams, H: np.ndarray, ans: np.ndarray, s: np.ndarray, r: int) -> int:
    """Client recover: round((ans[r] - H[r] @ s) / delta) mod p."""
    with np.errstate(over="ignore"):
        hs = np.uint32(np.sum(H[r] * s, dtype=np.uint32))
        noisy = (int(ans[r]) - int(hs)) % Q
    return int(round(noisy / params.delta)) % params.p


def run_once(n: int = 1 << 20, d: int = 128, p: int = 256) -> dict:
    """End-to-end single-server SimplePIR demo & measured timing."""
    params = make_params(n=n, d=d, p=p)
    rng = np.random.default_rng(42)
    db = rng.integers(0, p, size=n, dtype=np.uint8)
    padded = np.zeros(params.rows * params.cols, dtype=np.uint32)
    padded[:n] = db
    D = padded.reshape(params.rows, params.cols)

    seed, A = gen_matrix_a(params, b"\x42" * 32)
    t_pre = time.perf_counter()
    H = preprocess(db, params, A)
    pre_ms = (time.perf_counter() - t_pre) * 1000.0

    idx = int(rng.integers(0, n))
    t0 = time.perf_counter()
    q, s, r = query(params, A, idx)
    t1 = time.perf_counter()
    ans = answer(D, q)
    t2 = time.perf_counter()
    got = recover(params, H, ans, s, r)
    t3 = time.perf_counter()

    expected = int(db[idx])
    return {
        "ok": got == expected,
        "n": n,
        "db_mb": round(n / (1024 * 1024), 2),
        "hint_kb": round(H.nbytes / 1024, 2),
        "upload_bytes": int(q.nbytes),
        "download_bytes": int(ans.nbytes),
        "wire_bytes": int(q.nbytes + ans.nbytes),
        "preproc_ms": round(pre_ms, 2),
        "query_ms": round((t1 - t0) * 1000.0, 3),
        "server_ms": round((t2 - t1) * 1000.0, 3),
        "recover_ms": round((t3 - t2) * 1000.0, 3),
        "online_ms": round((t3 - t0) * 1000.0, 3),
        "scan_mb_s": round((D.nbytes / (1024 * 1024)) / max(t2 - t1, 1e-9), 1),
    }


if __name__ == "__main__":
    import json
    print(json.dumps(run_once(1 << 20), indent=2))
