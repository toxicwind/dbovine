"""Genuine 2-party Distributed Point Function (Boyle-Gilboa-Ishai 2016, GGM tree).

Reference:
  Elette Boyle, Niv Gilboa, Yuval Ishai,
  "Function Secret Sharing: Improvements and Extensions",
  ACM CCS 2016, pp. 1292-1303, https://doi.org/10.1145/2976749.2978429

Generates two compact keys (k0, k1) of size O(log N):
  eval(k0, x) XOR eval(k1, x) == 1  if x == alpha
  eval(k0, x) XOR eval(k1, x) == 0  otherwise

Supports two length-doubling PRG backends with identical key wire format:
  - prg="aes" (default, id=0): fixed-key AES-128-ECB Davies-Meyer/MMO via
    OpenSSL/cryptography (hardware AES-NI on x86_64/ARMv8), with batched
    per-level evaluation in eval_all().
  - prg="sha256" (reference, id=1): pure-stdlib SHA-256 PRG for portability
    and baseline benchmarking.

Each key alone is pseudorandom under the selected PRG; neither server sees
alpha or the other server's key.
"""
from __future__ import annotations

import hashlib
import math
import os
import struct
from typing import Tuple

import numpy as np
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

SEED_LEN = 16
PRG_AES = 0
PRG_SHA256 = 1
_PRG_NAME_TO_ID = {"aes": PRG_AES, "sha256": PRG_SHA256}

# Fixed public AES-128 keys for Davies-Meyer / MMO PRG expansion (BGI 2016).
_AES_KEY_L = b"\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f"
_AES_KEY_R = b"\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f"
_AES_KEY_G = b"\x20\x21\x22\x23\x24\x25\x26\x27\x28\x29\x2a\x2b\x2c\x2d\x2e\x2f"

_CIPHER_L = Cipher(algorithms.AES(_AES_KEY_L), modes.ECB())
_CIPHER_R = Cipher(algorithms.AES(_AES_KEY_R), modes.ECB())
_CIPHER_G = Cipher(algorithms.AES(_AES_KEY_G), modes.ECB())


def _aes_mmo_batch(cipher: Cipher, data: bytes) -> bytes:
    """Apply Davies-Meyer/MMO: AES_k(x) ^ x across a contiguous batch of 16B blocks."""
    enc = cipher.encryptor()
    ct = enc.update(data) + enc.finalize()
    arr_x = np.frombuffer(data, dtype=np.uint64)
    arr_c = np.frombuffer(ct, dtype=np.uint64)
    return np.bitwise_xor(arr_x, arr_c).tobytes()


def _prg_aes_single(seed: bytes) -> Tuple[bytes, int, bytes, int]:
    """Expand a 16-byte seed into (sL, tL, sR, tR) via fixed-key AES-128 MMO."""
    raw_l = _aes_mmo_batch(_CIPHER_L, seed)
    raw_r = _aes_mmo_batch(_CIPHER_R, seed)
    t_l = raw_l[15] & 1
    t_r = raw_r[15] & 1
    s_l = raw_l[:15] + bytes([raw_l[15] & 0xFE])
    s_r = raw_r[:15] + bytes([raw_r[15] & 0xFE])
    return s_l, t_l, s_r, t_r


def _convert_aes_single(seed: bytes) -> int:
    return _aes_mmo_batch(_CIPHER_G, seed)[0] & 1


def _prg_sha256_single(seed: bytes) -> Tuple[bytes, int, bytes, int]:
    """Expand a 16-byte seed into (sL, tL, sR, tR) via SHA-256 (reference)."""
    h = hashlib.sha256(seed).digest()
    s_l = h[0:16]
    t_l = h[16] & 1
    s_r = hashlib.sha256(b"R" + seed).digest()[:16]
    t_r = hashlib.sha256(b"T" + seed).digest()[0] & 1
    return s_l, t_l, s_r, t_r


def _convert_sha256_single(seed: bytes) -> int:
    return hashlib.sha256(b"G" + seed).digest()[0] & 1


def _prg(seed: bytes, prg_id: int = PRG_AES) -> Tuple[bytes, int, bytes, int]:
    if prg_id == PRG_AES:
        return _prg_aes_single(seed)
    return _prg_sha256_single(seed)


def _convert(seed: bytes, prg_id: int = PRG_AES) -> int:
    if prg_id == PRG_AES:
        return _convert_aes_single(seed)
    return _convert_sha256_single(seed)


def _xor_bytes(a: bytes, b: bytes) -> bytes:
    return (int.from_bytes(a, "big") ^ int.from_bytes(b, "big")).to_bytes(SEED_LEN, "big")


def gen(n: int, alpha: int, prg: str = "aes") -> Tuple[bytes, bytes]:
    """Generate two real FSS/DPF keys (k0, k1) for domain [0, n) and point alpha."""
    if n < 2:
        raise ValueError("n must be >= 2")
    if not (0 <= alpha < n):
        raise ValueError(f"alpha={alpha} out of range [0, {n})")
    if prg not in _PRG_NAME_TO_ID:
        raise ValueError(f"unknown prg={prg!r}; expected 'aes' or 'sha256'")
    prg_id = _PRG_NAME_TO_ID[prg]
    depth = math.ceil(math.log2(n))

    s0 = os.urandom(SEED_LEN)
    s1 = os.urandom(SEED_LEN)
    t0, t1 = 0, 1

    cws: list[tuple[bytes, int, int]] = []
    cur_s0, cur_s1 = s0, s1
    cur_t0, cur_t1 = t0, t1

    for level in range(depth):
        bit = (alpha >> (depth - 1 - level)) & 1
        s0_l, t0_l, s0_r, t0_r = _prg(cur_s0, prg_id)
        s1_l, t1_l, s1_r, t1_r = _prg(cur_s1, prg_id)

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

    cw_final = 1 ^ _convert(cur_s0, prg_id) ^ _convert(cur_s1, prg_id)

    def _pack(party: int, root_seed: bytes) -> bytes:
        buf = bytearray(struct.pack(">BBH", party, depth, prg_id))
        buf.extend(root_seed)
        for s_cw, t_cw_l, t_cw_r in cws:
            buf.extend(s_cw)
            buf.append((t_cw_l << 1) | t_cw_r)
        buf.append(cw_final & 1)
        return bytes(buf)

    return _pack(0, s0), _pack(1, s1)


def _unpack(key: bytes) -> tuple[int, int, int, bytes, list[tuple[bytes, int, int]], int]:
    party, depth, prg_id = struct.unpack(">BBH", key[:4])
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
    return party, depth, prg_id, root_seed, cws, cw_final


def eval_point(key: bytes, x: int) -> int:
    """Evaluate a single DPF key at point x -> bit in {0, 1}."""
    party, depth, prg_id, cur_s, cws, cw_final = _unpack(key)
    cur_t = party
    for level in range(depth):
        bit = (x >> (depth - 1 - level)) & 1
        s_l, t_l, s_r, t_r = _prg(cur_s, prg_id)
        s_cw, t_cw_l, t_cw_r = cws[level]
        if bit == 0:
            cur_s = _xor_bytes(s_l, s_cw) if cur_t else s_l
            cur_t = t_l ^ (cur_t & t_cw_l)
        else:
            cur_s = _xor_bytes(s_r, s_cw) if cur_t else s_r
            cur_t = t_r ^ (cur_t & t_cw_r)
    return _convert(cur_s, prg_id) ^ (cur_t & cw_final)


def _eval_all_aes(
    party: int,
    depth: int,
    root_seed: bytes,
    cws: list[tuple[bytes, int, int]],
    cw_final: int,
    n: int,
) -> bytearray:
    """Batched vectorized BFS evaluation using OpenSSL AES-128-ECB (AES-NI)."""
    seeds = np.frombuffer(root_seed, dtype=np.uint8).reshape(1, SEED_LEN).copy()
    bits = np.array([party], dtype=np.uint8)
    size = 1 << depth

    enc_l = _CIPHER_L.encryptor()
    enc_r = _CIPHER_R.encryptor()

    for level in range(depth):
        s_cw_bytes, t_cw_l, t_cw_r = cws[level]
        s_cw = np.frombuffer(s_cw_bytes, dtype=np.uint8)
        max_keep = math.ceil(n / (size >> (level + 1)))
        raw_in = seeds.tobytes()

        ct_l = np.frombuffer(enc_l.update(raw_in), dtype=np.uint8).reshape(-1, SEED_LEN)
        ct_r = np.frombuffer(enc_r.update(raw_in), dtype=np.uint8).reshape(-1, SEED_LEN)
        # Davies-Meyer/MMO XOR with input seeds
        s_l = np.bitwise_xor(ct_l, seeds)
        s_r = np.bitwise_xor(ct_r, seeds)

        t_l = s_l[:, 15] & 1
        t_r = s_r[:, 15] & 1
        s_l[:, 15] &= 0xFE
        s_r[:, 15] &= 0xFE

        mask = bits.astype(bool)
        if np.any(mask):
            s_l[mask] ^= s_cw
            s_r[mask] ^= s_cw
            t_l[mask] ^= t_cw_l
            t_r[mask] ^= t_cw_r

        cnt = seeds.shape[0]
        next_seeds = np.empty((cnt * 2, SEED_LEN), dtype=np.uint8)
        next_bits = np.empty(cnt * 2, dtype=np.uint8)
        next_seeds[0::2] = s_l
        next_seeds[1::2] = s_r
        next_bits[0::2] = t_l
        next_bits[1::2] = t_r

        if next_seeds.shape[0] > max_keep:
            seeds = next_seeds[:max_keep]
            bits = next_bits[:max_keep]
        else:
            seeds = next_seeds
            bits = next_bits

    enc_l.finalize()
    enc_r.finalize()

    raw_leaf = seeds[:n].tobytes()
    enc_g = _CIPHER_G.encryptor()
    ct_g = np.frombuffer(enc_g.update(raw_leaf) + enc_g.finalize(), dtype=np.uint8).reshape(n, SEED_LEN)
    conv = (ct_g[:, 0] ^ seeds[:n, 0]) & 1
    out = conv ^ (bits[:n] & (cw_final & 1))
    return bytearray(out.tobytes())


def _eval_all_sha256(
    party: int,
    depth: int,
    root_seed: bytes,
    cws: list[tuple[bytes, int, int]],
    cw_final: int,
    n: int,
) -> bytearray:
    """Reference BFS full-domain GGM evaluation using SHA-256."""
    nodes: list[tuple[bytes, int]] = [(root_seed, party)]
    size = 1 << depth
    for level in range(depth):
        s_cw, t_cw_l, t_cw_r = cws[level]
        nxt: list[tuple[bytes, int]] = []
        max_keep = math.ceil(n / (size >> (level + 1)))
        for s, t in nodes:
            s_l, t_l, s_r, t_r = _prg_sha256_single(s)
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
        out[i] = _convert_sha256_single(s) ^ (t & cw_final)
    return out


def eval_all(key: bytes, n: int) -> bytearray:
    """Full-domain GGM evaluation for x in [0, n) (BFS, O(n) PRG calls)."""
    party, depth, prg_id, root_seed, cws, cw_final = _unpack(key)
    if prg_id == PRG_AES:
        return _eval_all_aes(party, depth, root_seed, cws, cw_final, n)
    return _eval_all_sha256(party, depth, root_seed, cws, cw_final, n)
