"""
4-slice signed-INT8 mod-2^32 tensor-core matrix-scan PIR kernel.

Inspired by VIPIR (arXiv:2606.11536) and SandwichPIR (ePrint 2026/1816).

Core identity (exact mod 2^32 arithmetic with zero .satfinite overflow):
  Given unsigned byte database D_u in {0..255}^(R x C) and uint32 query q in Z_{2^32}^R:
    - Shift DB to signed int8:      D_s = D_u - 128            in [-128, 127]
    - Split q into 4 unsigned bytes: u_k = (q >> 8k) & 0xFF    for k in {0, 1, 2, 3}
    - Shift each slice to signed:   s_k = u_k - 128            in [-128, 127]

  Each elementwise product satisfies |s_k[r] * D_s[r, c]| <= 128 * 128 = 16,384.
  Summing over a chunk of R_chunk <= 65,536 rows guarantees:
    |sum_r s_k[r] * D_s[r, c]| <= 65,536 * 16,384 = 2^30 < INT32_MAX (2^31 - 1)
  so Ampere SM86 saturating INT8 tensor-core MMA (torch._int_mm / mma.sync.satfinite)
  NEVER saturates for any possible input!

  Expanding the offset terms mod 2^32:
    q^T D_u[c] == sum_k 2^(8k) * sum_chunks acc_{chunk,k}[c]
                + sum_k 2^(8k) * (128 * sum_r s_k[r] + 16384 * R)
                + 0x01010101 * 128 * sum_r D_s[r, c]          (mod 2^32)

  Layout note:
    On Ampere SM86, torch._int_mm(Q_pad, D_s) requires D_s to be column-major
    (stride(0) == 1) to dispatch cuBLASLt TN INT8 tensor-core kernels at near
    GDDR6X peak bandwidth (~750-780 GB/s on RTX 3090 vs ~107 GB/s row-major).
    We store each chunk contiguously as (C, R_chunk) int8 and pass chunk.t()
    (zero-copy view of shape (R_chunk, C)).

  Tile packing:
    torch._int_mm requires M > 16 and multiples of 8 on CUDA. We pack the 4 byte
    slices of 1 query into rows 0..3 of a single M=32 tile (or up to 8 independent
    queries into rows 0..31 of the exact same M=32 tile!), reading the database
    from VRAM only ONCE per chunk.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np
import torch


MAX_CHUNK_ROWS = 65_536  # Guarantees |acc| <= 2^30 < INT32_MAX (2x safety margin)
TILE_M = 32              # Single M=32 tensor-core tile (fits up to 8 queries x 4 slices)
BYTES_PER_WORD = 4
OFFSET_MUL_01010101 = 0x01010101


def _pack_queries_to_int8_tile(q_u32: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
    """
    Pack a batch of B uint32 queries (shape [B, R_chunk], 1 <= B <= 8) into a
    single M=32 signed-int8 tile [32, R_chunk] and return the per-query scalar
    q_bias (shape [B], int32 mod 2^32) covering the 128*sum(s_k) + 16384*R terms.

    Note: q_u32 may be passed as int32 (bit-exact two's complement) or uint32.
    """
    if q_u32.ndim == 1:
        q_u32 = q_u32.unsqueeze(0)
    B, R = q_u32.shape
    if not (1 <= B <= 8):
        raise ValueError(f"Batch size B must be in [1, 8] for a single M=32 tile, got {B}")

    # Reinterpret as int32 for bitwise shifts (PyTorch CUDA handles int32 natively)
    q_i32 = q_u32.to(torch.int32) if q_u32.dtype != torch.int32 else q_u32
    device = q_i32.device

    # Extract 4 byte slices u_k in [0, 255] -> s_k = u_k - 128 in [-128, 127]
    # Allocate full M=32 tile with zeros in unused rows
    q_tile = torch.zeros((TILE_M, R), dtype=torch.int8, device=device)

    # Track per-query scalar bias mod 2^32 using int64 on-device then wrap to int32
    q_bias_i64 = torch.zeros((B,), dtype=torch.int64, device=device)
    const_16384_R = 16384 * R

    for k in range(4):
        shift = 8 * k
        # Arithmetic right shift followed by & 0xFF gives the exact unsigned byte
        u_k = (q_i32 >> shift) & 0xFF
        s_k = (u_k - 128).to(torch.int8)
        q_tile[0 + k : 4 * B + k : 4, :] = s_k
        # Scalar per-query term: (128 * sum_r s_k[r] + 16384 * R) << (8*k) mod 2^32
        s_sum = s_k.sum(dim=1, dtype=torch.int32).to(torch.int64)
        term = (128 * s_sum + const_16384_R) & 0xFFFFFFFF
        q_bias_i64 = (q_bias_i64 + ((term << shift) & np.uint64(0xFFFFFFFF))) & np.uint64(0xFFFFFFFF)

    return q_tile, q_bias_i64.to(torch.int32)


def _cpu_ref_scan(db_u8: np.ndarray, q_u32: np.ndarray) -> np.ndarray:
    """
    Exact mod-2^32 reference vector-matrix scan on CPU:
      y = (q^T @ D_u) mod 2^32
    db_u8: shape (R, C), dtype uint8
    q_u32: shape (R,) or (B, R), dtype uint32
    Returns: shape (C,) or (B, C), dtype uint32
    """
    single = q_u32.ndim == 1
    if single:
        q_u32 = q_u32[None, :]
    B, R = q_u32.shape
    C = db_u8.shape[1]
    out = np.zeros((B, C), dtype=np.uint64)
    # Chunk to avoid huge float/int64 temporaries
    step = 4096
    for r0 in range(0, R, step):
        r1 = min(r0 + step, R)
        d_blk = db_u8[r0:r1].astype(np.uint64)
        q_blk = q_u32[:, r0:r1].astype(np.uint64)
        out = (out + (q_blk @ d_blk)) & np.uint64(0xFFFFFFFF)
    res = out.astype(np.uint32)
    return res[0] if single else res


@dataclass
class PIRConfig:
    rows: int
    cols: int
    chunk_rows: int = MAX_CHUNK_ROWS
    device: str = "cuda"


class Int8TensorCorePIR:
    """
    GPU single-server matrix-scan PIR engine using 4-slice signed-INT8
    tensor-core GEMMs (torch._int_mm) with exact mod 2^32 accumulation.
    """

    def __init__(
        self,
        chunks_col_major: list[torch.Tensor],
        global_colsum_bias_i32: torch.Tensor,
        rows: int,
        cols: int,
        chunk_rows: int,
        device: str = "cuda",
    ) -> None:
        self.chunks_col_major = chunks_col_major  # Each shape (C, R_i) contiguous int8
        self.global_colsum_bias_i32 = global_colsum_bias_i32  # Shape (C,) int32 (mod 2^32)
        self.rows = rows
        self.cols = cols
        self.chunk_rows = chunk_rows
        self.device = device
        self.db_bytes = rows * cols
        self.row_offsets: list[tuple[int, int]] = []
        cur = 0
        for ch in chunks_col_major:
            r_i = ch.shape[1]
            self.row_offsets.append((cur, cur + r_i))
            cur += r_i

    @classmethod
    def from_random_db(
        cls,
        rows: int,
        cols: int,
        chunk_rows: int = MAX_CHUNK_ROWS,
        device: str = "cuda",
        seed: int = 42,
    ) -> "Int8TensorCorePIR":
        """
        Allocate a random signed-int8 database directly on GPU in chunked
        column-major (C, R_i) layout (avoiding host RAM spikes for multi-GB DBs).
        """
        if cols % 8 != 0:
            raise ValueError(f"cols ({cols}) must be a multiple of 8 for torch._int_mm")
        if chunk_rows > MAX_CHUNK_ROWS:
            raise ValueError(f"chunk_rows ({chunk_rows}) must be <= {MAX_CHUNK_ROWS} to avoid .satfinite overflow")

        gen = torch.Generator(device=device)
        gen.manual_seed(seed)

        chunks: list[torch.Tensor] = []
        colsum_i64 = torch.zeros((cols,), dtype=torch.int64, device=device)

        remaining = rows
        while remaining > 0:
            r_i = min(remaining, chunk_rows)
            # Align inner dimension to multiple of 8 if needed
            if r_i % 8 != 0:
                raise ValueError(f"Each chunk row count ({r_i}) must be a multiple of 8 for torch._int_mm")
            ch = torch.randint(-128, 128, (cols, r_i), dtype=torch.int8, device=device, generator=gen)
            chunks.append(ch)
            for _c0 in range(0, cols, 2048):
                _c1 = min(_c0 + 2048, cols)
                colsum_i64[_c0:_c1] += ch[_c0:_c1].sum(dim=1, dtype=torch.int32).to(torch.int64)
            remaining -= r_i

        # 0x01010101 * 128 * sum_r D_s[r, c] mod 2^32
        global_colsum_bias_i32 = ((colsum_i64 * 128 * OFFSET_MUL_01010101) & 0xFFFFFFFF).to(torch.int32)
        return cls(chunks, global_colsum_bias_i32, rows, cols, chunk_rows, device)

    @classmethod
    def from_uint8_array(
        cls,
        db_u8: np.ndarray,
        chunk_rows: int = MAX_CHUNK_ROWS,
        device: str = "cuda",
    ) -> "Int8TensorCorePIR":
        """Build from a host uint8 numpy array of shape (R, C)."""
        rows, cols = db_u8.shape
        if cols % 8 != 0:
            raise ValueError(f"cols ({cols}) must be a multiple of 8")
        if rows % 8 != 0:
            raise ValueError(f"rows ({rows}) must be a multiple of 8")
        if chunk_rows > MAX_CHUNK_ROWS:
            raise ValueError(f"chunk_rows ({chunk_rows}) must be <= {MAX_CHUNK_ROWS}")

        chunks: list[torch.Tensor] = []
        colsum_i64 = torch.zeros((cols,), dtype=torch.int64, device=device)

        for r0 in range(0, rows, chunk_rows):
            r1 = min(r0 + chunk_rows, rows)
            # D_s = D_u - 128 in [-128, 127], stored column-major as (C, R_i) contiguous
            d_s_np = (db_u8[r0:r1].astype(np.int16) - 128).astype(np.int8)
            ch = torch.from_numpy(np.ascontiguousarray(d_s_np.T)).to(device)
            chunks.append(ch)
            for _c0 in range(0, cols, 2048):
                _c1 = min(_c0 + 2048, cols)
                colsum_i64[_c0:_c1] += ch[_c0:_c1].sum(dim=1, dtype=torch.int32).to(torch.int64)

        global_colsum_bias_i32 = ((colsum_i64 * 128 * OFFSET_MUL_01010101) & 0xFFFFFFFF).to(torch.int32)
        return cls(chunks, global_colsum_bias_i32, rows, cols, chunk_rows, device)

    def scan(
        self,
        q_i32: torch.Tensor,
        return_prepacked: bool = False,
    ) -> torch.Tensor:
        """
        Execute the 4-slice signed-INT8 mod-2^32 scan on GPU.
        q_i32: shape (R,) for single query or (B, R) for 1 <= B <= 8 batched queries.
               dtype int32 (bit-exact two's-complement representation of uint32).
        Returns: shape (C,) if 1D input else (B, C), dtype int32 (bit-exact uint32).
        """
        single = q_i32.ndim == 1
        if single:
            q_i32 = q_i32.unsqueeze(0)
        B, R = q_i32.shape
        if R != self.rows:
            raise ValueError(f"Query length {R} != DB rows {self.rows}")
        if not (1 <= B <= 8):
            raise ValueError(f"Batch size B must be in [1, 8], got {B}")

        # Accumulate shifted slice results mod 2^32 in int32 (wrapping arithmetic)
        acc_total = torch.zeros((B, self.cols), dtype=torch.int32, device=self.device)
        q_bias_total = torch.zeros((B,), dtype=torch.int32, device=self.device)

        for ch, (r0, r1) in zip(self.chunks_col_major, self.row_offsets):
            q_tile, q_bias_chunk = _pack_queries_to_int8_tile(q_i32[:, r0:r1])
            q_bias_total = q_bias_total + q_bias_chunk

            # Single M=32 tensor-core GEMM reads DB chunk from VRAM ONCE
            # q_tile: (32, R_i) row-major int8
            # ch.t(): (R_i, C) col-major int8 (zero-copy transpose view)
            # out_i32: (32, C) int32 (guaranteed zero .satfinite overflow for R_i <= 65,536)
            out_i32 = torch._int_mm(q_tile, ch.t())

            # Recombine 4 byte slices with wrapping mod-2^32 left shifts {0, 8, 16, 24}
            s0 = out_i32[0 : 4 * B : 4, :]
            s1 = out_i32[1 : 4 * B : 4, :]
            s2 = out_i32[2 : 4 * B : 4, :]
            s3 = out_i32[3 : 4 * B : 4, :]
            acc_total = acc_total + s0 + (s1 << 8) + (s2 << 16) + (s3 << 24)

        # Add scalar query bias + precomputed column-sum bias (all wrapping mod 2^32)
        res = acc_total + q_bias_total.unsqueeze(1) + self.global_colsum_bias_i32.unsqueeze(0)
        return res[0] if single else res

    def scan_prepacked(
        self,
        q_tiles: list[torch.Tensor],
        q_bias_total: torch.Tensor,
        batch_size: int,
    ) -> torch.Tensor:
        """
        Execute scan using pre-packed M=32 query tiles to isolate pure
        tensor-core scan throughput vs end-to-end packing latency.
        """
        B = batch_size
        acc_total = torch.zeros((B, self.cols), dtype=torch.int32, device=self.device)
        for ch, q_tile in zip(self.chunks_col_major, q_tiles):
            out_i32 = torch._int_mm(q_tile, ch.t())
            s0 = out_i32[0 : 4 * B : 4, :]
            s1 = out_i32[1 : 4 * B : 4, :]
            s2 = out_i32[2 : 4 * B : 4, :]
            s3 = out_i32[3 : 4 * B : 4, :]
            acc_total = acc_total + s0 + (s1 << 8) + (s2 << 16) + (s3 << 24)
        res = acc_total + q_bias_total.unsqueeze(1) + self.global_colsum_bias_i32.unsqueeze(0)
        return res[0] if B == 1 else res

    def prepack(self, q_i32: torch.Tensor) -> tuple[list[torch.Tensor], torch.Tensor, int]:
        """Pre-pack query tensor into M=32 tiles for each DB chunk."""
        if q_i32.ndim == 1:
            q_i32 = q_i32.unsqueeze(0)
        B = q_i32.shape[0]
        q_tiles = []
        q_bias_total = torch.zeros((B,), dtype=torch.int32, device=self.device)
        for r0, r1 in self.row_offsets:
            qt, qb = _pack_queries_to_int8_tile(q_i32[:, r0:r1])
            q_tiles.append(qt)
            q_bias_total = q_bias_total + qb
        return q_tiles, q_bias_total, B


def verify_exactness(seed: int = 1234) -> dict:
    """
    Verify bit-exact 0-bit error against CPU reference on:
      1. Multi-chunk random uint32 vector-matrix scan (R=70,000 > MAX_CHUNK_ROWS)
      2. Adversarial extreme-values test (0xFFFFFFFF query & 0xFF DB bytes)
      3. End-to-end SimplePIR-style record recovery (Delta = 2^24, p = 2^8)
      4. Batched B=8 queries in a single M=32 tile
    """
    rng = np.random.default_rng(seed)
    results = {}

    # 1. Multi-chunk random scan (R = 65,536 + 4,096 = 69,632; C = 512)
    R, C = 65536 + 4096, 512
    db_u8 = rng.integers(0, 256, size=(R, C), dtype=np.uint8)
    q_u32 = rng.integers(0, 2**32, size=(R,), dtype=np.uint32)
    ref = _cpu_ref_scan(db_u8, q_u32)

    pir = Int8TensorCorePIR.from_uint8_array(db_u8, chunk_rows=65536, device="cuda")
    q_gpu = torch.from_numpy(q_u32.view(np.int32)).to("cuda")
    got = pir.scan(q_gpu).cpu().numpy().view(np.uint32)
    diff_count = int(np.sum(got != ref))
    results["random_multichunk_diff_words"] = diff_count
    assert diff_count == 0, f"Random multi-chunk mismatch: {diff_count} / {C} words differ!"

    # 2. Adversarial saturation stress test (all 0xFF query, all 0xFF / 0x00 DB)
    R_adv, C_adv = 65536, 256
    db_adv = np.zeros((R_adv, C_adv), dtype=np.uint8)
    db_adv[:, : C_adv // 2] = 0xFF
    q_adv = np.full((R_adv,), 0xFFFFFFFF, dtype=np.uint32)
    ref_adv = _cpu_ref_scan(db_adv, q_adv)

    pir_adv = Int8TensorCorePIR.from_uint8_array(db_adv, chunk_rows=65536, device="cuda")
    got_adv = pir_adv.scan(torch.from_numpy(q_adv.view(np.int32)).to("cuda")).cpu().numpy().view(np.uint32)
    diff_adv = int(np.sum(got_adv != ref_adv))
    results["adversarial_saturation_diff_words"] = diff_adv
    assert diff_adv == 0, f"Adversarial saturation mismatch: {diff_adv} / {C_adv}"

    # 3. End-to-end SimplePIR-style record recovery (p = 2^8, Delta = 2^24)
    n_lwe = 16
    Delta = np.uint32(1 << 24)
    target_row = 65536 + 1337
    A = rng.integers(0, 2**32, size=(R, n_lwe), dtype=np.uint32)
    s = rng.integers(0, 2**32, size=(n_lwe,), dtype=np.uint32)
    e = rng.integers(-64, 65, size=(R,), dtype=np.int32).astype(np.uint32)
    # Hint H = A^T @ D_u mod 2^32 (shape [n_lwe, C])
    H = np.zeros((n_lwe, C), dtype=np.uint64)
    for r0 in range(0, R, 8192):
        r1 = min(r0 + 8192, R)
        H = (H + (A[r0:r1].astype(np.uint64).T @ db_u8[r0:r1].astype(np.uint64))) & np.uint64(0xFFFFFFFF)
    H = H.astype(np.uint32)
    # Query q = A @ s + e + Delta * e_{target_row} mod 2^32
    As = (A.astype(np.uint64) @ s.astype(np.uint64)) & np.uint64(0xFFFFFFFF)
    q_pir = (As.astype(np.uint32) + e)
    q_pir[target_row] = np.uint32((np.uint64(q_pir[target_row]) + np.uint64(Delta)) & np.uint64(0xFFFFFFFF))
    # Server evaluates y = q_pir^T @ D_u on GPU via INT8 tensor cores
    y_gpu = pir.scan(torch.from_numpy(q_pir.view(np.int32)).to("cuda")).cpu().numpy().view(np.uint32)
    # Client decrypts: d = y - s^T @ H mod 2^32 -> round(d / Delta) mod 256
    sH = ((s.astype(np.uint64) @ H.astype(np.uint64)) & np.uint64(0xFFFFFFFF)).astype(np.uint32)
    d = (y_gpu - sH).astype(np.uint64)
    recovered = ((d + (1 << 23)) >> 24) & 0xFF
    expected = db_u8[target_row].astype(np.uint64)
    bit_errors = int(np.sum(np.unpackbits((recovered ^ expected).astype(np.uint8))))
    results["simplepir_recovery_bit_errors"] = bit_errors
    results["simplepir_recovery_bytes"] = int(C)
    assert bit_errors == 0, f"SimplePIR record recovery had {bit_errors} bit errors!"

    # 4. Batched B=8 queries in a single M=32 tile
    q_batch = rng.integers(0, 2**32, size=(8, R), dtype=np.uint32)
    ref_batch = _cpu_ref_scan(db_u8, q_batch)
    got_batch = pir.scan(torch.from_numpy(q_batch.view(np.int32)).to("cuda")).cpu().numpy().view(np.uint32)
    diff_batch = int(np.sum(got_batch != ref_batch))
    results["batch8_diff_words"] = diff_batch
    assert diff_batch == 0, f"Batch-8 mismatch: {diff_batch} words differ!"

    results["all_passed"] = True
    return results


if __name__ == "__main__":
    print("Running exactness verification...")
    res = verify_exactness()
    for k, v in res.items():
        print(f"  {k}: {v}")
