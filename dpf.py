"""Genuine 2-party Distributed Point Function (Boyle-Gilboa-Ishai 2016, GGM tree).

Generates two compact keys (k0, k1) of size O(log N):
  eval(k0, x) XOR eval(k1, x) == 1  if x == alpha
  eval(k0, x) XOR eval(k1, x) == 0  otherwise

Each key alone is pseudorandom under SHA-256 PRG expansion; neither server
sees alpha or the other server's key.
"""
from __future__ import annotations
import hashlib
import math
import os
import struct
from typing import Tuple

SEED_LEN = 16


def _prg(seed: bytes) -> Tuple[bytes, int, bytes, int]:
    """Expand a 16-byte seed into (sL, tL, sR, tR) via SHA-256."""
    h = hashlib.sha256(seed).digest()
    s_l = h[0:16]
    t_l = h[16] & 1
    s_r = hashlib.sha256(b"R" + seed).digest()[:16]
    t_r = hashlib.sha256(b"T" + seed).digest()[0] & 1
    return s_l, t_l, s_r, t_r


def _xor_bytes(a: bytes, b: bytes) -> bytes:
    return bytes(x ^ y for x, y in zip(a, b))


def _convert(seed: bytes) -> int:
    """Convert leaf seed to a 1-bit output in {0, 1}."""
    return hashlib.sha256(b"G" + seed).digest()[0] & 1


def gen(n: int, alpha: int) -> Tuple[bytes, bytes]:
    """Generate two real FSS/DPF keys (k0, k1) for domain [0, n) and point alpha."""
    if n < 2:
        raise ValueError("n must be >= 2")
    if not (0 <= alpha < n):
        raise ValueError(f"alpha={alpha} out of range [0, {n})")
    depth = math.ceil(math.log2(n))

    s0 = os.urandom(SEED_LEN)
    s1 = os.urandom(SEED_LEN)
    t0, t1 = 0, 1

    cws: list[tuple[bytes, int, int]] = []
    cur_s0, cur_s1 = s0, s1
    cur_t0, cur_t1 = t0, t1

    for level in range(depth):
        bit = (alpha >> (depth - 1 - level)) & 1
        s0_l, t0_l, s0_r, t0_r = _prg(cur_s0)
        s1_l, t1_l, s1_r, t1_r = _prg(cur_s1)

        if bit == 0:
            # Keep = L, Lose = R
            s_cw = _xor_bytes(s0_r, s1_r)
            t_cw_l = t0_l ^ t1_l ^ 1
            t_cw_r = t0_r ^ t1_r ^ 0
            cur_s0 = _xor_bytes(s0_l, s_cw) if cur_t0 else s0_l
            cur_s1 = _xor_bytes(s1_l, s_cw) if cur_t1 else s1_l
            cur_t0 = t0_l ^ (cur_t0 & t_cw_l)
            cur_t1 = t1_l ^ (cur_t1 & t_cw_l)
        else:
            # Keep = R, Lose = L
            s_cw = _xor_bytes(s0_l, s1_l)
            t_cw_l = t0_l ^ t1_l ^ 0
            t_cw_r = t0_r ^ t1_r ^ 1
            cur_s0 = _xor_bytes(s0_r, s_cw) if cur_t0 else s0_r
            cur_s1 = _xor_bytes(s1_r, s_cw) if cur_t1 else s1_r
            cur_t0 = t0_r ^ (cur_t0 & t_cw_r)
            cur_t1 = t1_r ^ (cur_t1 & t_cw_r)

        cws.append((s_cw, t_cw_l, t_cw_r))

    # Final 1-bit output correction word (mod 2):
    # eval_bit(0) ^ eval_bit(1) ^ (t0_final * cw_final) ^ (t1_final * cw_final) == 1
    # Since t0_final ^ t1_final == 1 at alpha, cw_final flips the XOR sum to 1.
    cw_final = 1 ^ _convert(cur_s0) ^ _convert(cur_s1)

    def _pack(party: int, root_seed: bytes) -> bytes:
        buf = bytearray(struct.pack(">BBH", party, depth, 0))
        buf.extend(root_seed)
        for s_cw, t_cw_l, t_cw_r in cws:
            buf.extend(s_cw)
            buf.append((t_cw_l << 1) | t_cw_r)
        buf.append(cw_final & 1)
        return bytes(buf)

    return _pack(0, s0), _pack(1, s1)


def _unpack(key: bytes) -> tuple[int, int, bytes, list[tuple[bytes, int, int]], int]:
    party, depth, _ = struct.unpack(">BBH", key[:4])
    off = 4
    root_seed = key[off : off + SEED_LEN]
    off += SEED_LEN
    cws: list[tuple[bytes, int, int]] = []
    for _ in range(depth):
        s_cw = key[off : off + SEED_LEN]
        off += SEED_LEN
        flags = key[off]
        off += 1
        cws.append((s_cw, (flags >> 1) & 1, flags & 1))
    cw_final = key[off] & 1
    return party, depth, root_seed, cws, cw_final


def eval_point(key: bytes, x: int) -> int:
    """Evaluate a single DPF key at point x -> bit in {0, 1}."""
    party, depth, cur_s, cws, cw_final = _unpack(key)
    cur_t = party
    for level in range(depth):
        bit = (x >> (depth - 1 - level)) & 1
        s_l, t_l, s_r, t_r = _prg(cur_s)
        s_cw, t_cw_l, t_cw_r = cws[level]
        if bit == 0:
            cur_s = _xor_bytes(s_l, s_cw) if cur_t else s_l
            cur_t = t_l ^ (cur_t & t_cw_l)
        else:
            cur_s = _xor_bytes(s_r, s_cw) if cur_t else s_r
            cur_t = t_r ^ (cur_t & t_cw_r)
    return _convert(cur_s) ^ (cur_t & cw_final)


def eval_all(key: bytes, n: int) -> bytearray:
    """Full-domain GGM evaluation for x in [0, n) (BFS, O(n) PRG calls)."""
    party, depth, root_seed, cws, cw_final = _unpack(key)
    nodes: list[tuple[bytes, int]] = [(root_seed, party)]
    size = 1 << depth
    for level in range(depth):
        s_cw, t_cw_l, t_cw_r = cws[level]
        nxt: list[tuple[bytes, int]] = []
        max_keep = math.ceil(n / (size >> (level + 1)))
        for s, t in nodes:
            s_l, t_l, s_r, t_r = _prg(s)
            if t:
                nxt.append((_xor_bytes(s_l, s_cw), t_l ^ t_cw_l))
                if len(nxt) < max_keep:
                    nxt.append((_xor_bytes(s_r, s_cw), t_r ^ t_cw_r))
            else:
                nxt.append((s_l, t_l))
                if len(nxt) < max_keep:
                    nxt.append((s_r, t_r))
            if len(nxt) >= max_keep:
                break
        nodes = nxt
    out = bytearray(n)
    for i in range(n):
        s, t = nodes[i]
        out[i] = _convert(s) ^ (t & cw_final)
    return out
