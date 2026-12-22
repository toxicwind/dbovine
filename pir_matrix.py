"""2-server square-root matrix PIR over fixed-width records (NumPy).

The database of ``n`` records x ``rec`` bytes is reshaped into a square
``s x s`` grid of records (``s = ceil(sqrt(n))``, zero-padded), stored as
one ``(s, s * rec)`` uint8 matrix. A query for record ``idx = row * s +
col`` is two XOR shares of the row-selection vector ``e_row``: each
server XORs the matrix rows its share selects (one vectorized
``bitwise_xor.reduce`` with ``where=``, no masked copy) and returns the
full ``s * rec`` answer row; the client XORs the two answers and slices
out column ``col``.

Tradeoff vs the DPF route in ``pir.py``: communication is
``2*s`` query bytes + ``2*s*rec`` answer bytes = ``O(sqrt(n) * rec)``
instead of ``O(log n) + rec``, but the server scan is a single NumPy
reduction over the matrix instead of a per-record Python loop. Measured
on pens 2026-12-21 at the AST-index scale (n=7,040,000, rec=192,
s=2654, 1.35 GB matrix): ~0.33 s per server answer, 1,024,444 B wire;
the DPF route measures 471 ms at n=65,536 and extrapolates linearly to
~51 s at 7.04M with ~1 KB wire. Matrix PIR is the fast-scan /
fat-answer route; DPF stays the thin-wire route.

Privacy: each share alone is a uniform random bit vector (the second is
the first XOR ``e_row``), so a single non-colluding server learns
nothing about ``row``; ``col`` never leaves the client.
"""
from __future__ import annotations

import math
import os
import time
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class MatrixDB:
    matrix: np.ndarray  # (s, s * rec) uint8, zero-padded past n records
    n: int
    rec: int

    @property
    def s(self) -> int:
        return self.matrix.shape[0]

    @property
    def wire_bytes(self) -> int:
        """Total wire for one query: 2 shares up, 2 answer rows down."""
        return 2 * self.s + 2 * self.s * self.rec


def build_matrix(db: list[bytes] | np.ndarray) -> MatrixDB:
    """Reshape ``n`` fixed-width records into the padded square matrix."""
    if isinstance(db, np.ndarray):
        if db.dtype != np.uint8 or db.ndim != 2:
            raise ValueError("ndarray db must be 2-D uint8 (n, rec)")
        rows = db
    else:
        if not db:
            raise ValueError("empty database")
        rows = np.frombuffer(b"".join(db), dtype=np.uint8).reshape(len(db), -1)
        if any(len(r) != rows.shape[1] for r in db):
            raise ValueError("records must all have the same width")
    n, rec = rows.shape
    if n == 0 or rec == 0:
        raise ValueError("empty database")
    s = math.ceil(math.sqrt(n))
    matrix = np.zeros((s, s * rec), dtype=np.uint8)
    matrix.reshape(s * s, rec)[:n] = rows
    return MatrixDB(matrix=matrix, n=n, rec=rec)


def gen_shares(mdb: MatrixDB, idx: int) -> tuple[np.ndarray, np.ndarray]:
    """Two XOR shares of ``e_row``; each alone is uniform random bits."""
    if not 0 <= idx < mdb.n:
        raise IndexError(f"idx {idx} out of range for n={mdb.n}")
    row, _ = divmod(idx, mdb.s)
    share0 = np.frombuffer(os.urandom(mdb.s), dtype=np.uint8) & 1
    share1 = share0.copy()
    share1[row] ^= 1
    return share0, share1


def answer(mdb: MatrixDB, share: np.ndarray) -> np.ndarray:
    """Server side: XOR of the matrix rows the share selects.

    ``where=`` reduces in place over the matrix with no masked copy;
    measured ~1.6x faster than ``db[mask]`` fancy-indexing at 7.04M
    records and allocates only the ``s * rec`` answer.
    """
    if share.shape != (mdb.s,):
        raise ValueError(f"share must be length {mdb.s}")
    return np.bitwise_xor.reduce(
        mdb.matrix, axis=0, where=share.astype(bool)[:, None]
    )


def recover(mdb: MatrixDB, idx: int, ans0: np.ndarray, ans1: np.ndarray) -> bytes:
    _, col = divmod(idx, mdb.s)
    row = np.bitwise_xor(ans0, ans1)
    return row[col * mdb.rec : (col + 1) * mdb.rec].tobytes()


def query_matrix(db: list[bytes] | np.ndarray, idx: int) -> tuple[bytes, int]:
    """One-shot query over a record list/array. Returns (record, wire)."""
    mdb = build_matrix(db)
    share0, share1 = gen_shares(mdb, idx)
    got = recover(mdb, idx, answer(mdb, share0), answer(mdb, share1))
    return got, mdb.wire_bytes


def _bench(n: int, rec: int, iters: int = 3) -> None:
    rng = np.random.default_rng(3)
    rows = rng.integers(0, 256, (n, rec), dtype=np.uint8)
    t0 = time.perf_counter()
    mdb = build_matrix(rows)
    build_ms = (time.perf_counter() - t0) * 1000
    idx = n // 3
    times = []
    for _ in range(iters):
        share0, share1 = gen_shares(mdb, idx)
        t0 = time.perf_counter()
        got = recover(mdb, idx, answer(mdb, share0), answer(mdb, share1))
        times.append((time.perf_counter() - t0) * 1000)
        assert got == rows[idx].tobytes()
    times.sort()
    print(
        f"matrix n={n} rec={rec} s={mdb.s} build={build_ms:.0f}ms "
        f"query_p50={times[len(times) // 2]:.0f}ms wire={mdb.wire_bytes}B ok=True"
    )


if __name__ == "__main__":
    for n, rec in [(65_536, 192), (1_048_576, 192), (7_040_000, 192)]:
        _bench(n, rec)
