"""2-server PIR over a flat database: honest XOR-mask baseline + real GGM/FSS DPF.

Uses dpf.py (Boyle-Gilboa-Ishai 2016) so both servers hold compact O(log n) keys
instead of n-byte masks. Wire bytes reported are the actual serialized lengths
len(k0) + len(k1) + len(a0) + len(a1).
"""
from __future__ import annotations
import hashlib
import os
import time
import dpf


def _answer_mask(db: list[bytes], mask: bytes | bytearray) -> bytes:
    rec = len(db[0])
    out = bytearray(rec)
    for i, row in enumerate(db):
        if mask[i] & 1:
            for j in range(rec):
                out[j] ^= row[j]
    return bytes(out)


def query_xor(db: list[bytes], idx: int) -> tuple[bytes, int]:
    """Honest O(n) 2-server XOR-mask baseline. Wire = 2*n mask bytes + 2*rec answer bytes."""
    n = len(db)
    s0 = os.urandom(n)
    s1 = bytearray(s0)
    s1[idx] ^= 1
    m0 = bytes(b & 1 for b in s0)
    m1 = bytes(b & 1 for b in s1)
    a0 = _answer_mask(db, m0)
    a1 = _answer_mask(db, m1)
    wire = len(s0) + len(s1) + len(a0) + len(a1)
    return bytes(x ^ y for x, y in zip(a0, a1)), wire


def query(db: list[bytes], idx: int) -> bytes:
    got, _ = query_xor(db, idx)
    return got


def query_dpf(db: list[bytes], idx: int) -> tuple[bytes, int]:
    """Real 2-party GGM/FSS DPF PIR. Wire = len(k0)+len(k1)+len(a0)+len(a1)."""
    n = len(db)
    k0, k1 = dpf.gen(n, idx)
    m0 = dpf.eval_all(k0, n)
    m1 = dpf.eval_all(k1, n)
    a0 = _answer_mask(db, m0)
    a1 = _answer_mask(db, m1)
    wire = len(k0) + len(k1) + len(a0) + len(a1)
    return bytes(x ^ y for x, y in zip(a0, a1)), wire


if __name__ == "__main__":
    for n, rec in [(256, 64), (1024, 64), (4096, 64)]:
        db = [hashlib.sha256(i.to_bytes(8, "little")).digest() * 2 for i in range(n)]
        t0 = time.perf_counter()
        got, wire = query_xor(db, n // 2)
        dt = (time.perf_counter() - t0) * 1000
        print(f"xor-mask n={n} rec={rec} time={dt:.1f}ms wire={wire}B ok={got == db[n // 2]}")

    for n, rec in [(256, 64), (1024, 64), (4096, 64), (16384, 64)]:
        db = [hashlib.sha256(i.to_bytes(8, "little")).digest() * 2 for i in range(n)]
        t0 = time.perf_counter()
        got, wire = query_dpf(db, n // 2)
        dt = (time.perf_counter() - t0) * 1000
        print(f"dpf-fss  n={n} rec={rec} time={dt:.1f}ms wire={wire}B ok={got == db[n // 2]}")
