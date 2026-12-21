"""CPU-safe tests for gpu/pir_kernel.py mathematical invariants and fallback paths."""
from __future__ import annotations

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from gpu import pir_kernel  # noqa: E402


def test_cpu_ref_scan_single_and_batch() -> None:
    rng = np.random.default_rng(7)
    R, C = 128, 32
    db_u8 = rng.integers(0, 256, size=(R, C), dtype=np.uint8)
    q_u32 = rng.integers(0, 2**32, size=(R,), dtype=np.uint32)

    expected = ((q_u32.astype(np.uint64) @ db_u8.astype(np.uint64)) & np.uint64(0xFFFFFFFF)).astype(np.uint32)
    got_single = pir_kernel._cpu_ref_scan(db_u8, q_u32)
    assert got_single.shape == (C,)
    assert got_single.dtype == np.uint32
    np.testing.assert_array_equal(got_single, expected)

    q_batch = rng.integers(0, 2**32, size=(4, R), dtype=np.uint32)
    got_batch = pir_kernel._cpu_ref_scan(db_u8, q_batch)
    assert got_batch.shape == (4, C)
    for i in range(4):
        np.testing.assert_array_equal(got_batch[i], pir_kernel._cpu_ref_scan(db_u8, q_batch[i]))


def test_int8_four_slice_identity_exact_on_cpu() -> None:
    """Verify the 4-slice signed-INT8 mod-2^32 identity on CPU without needing CUDA."""
    rng = np.random.default_rng(123)
    R, C = 256, 64
    db_u8 = rng.integers(0, 256, size=(R, C), dtype=np.uint8)
    q_u32 = rng.integers(0, 2**32, size=(R,), dtype=np.uint32)

    ref = pir_kernel._cpu_ref_scan(db_u8, q_u32)

    d_s = db_u8.astype(np.int32) - 128  # [-128, 127]
    q_i32 = torch.from_numpy(q_u32.view(np.int32))
    q_tile, q_bias = pir_kernel._pack_queries_to_int8_tile(q_i32)

    # Exact int32 matmul on CPU reproducing the GPU slice recombination
    d_s_np = d_s.astype(np.int64)
    acc = np.zeros((C,), dtype=np.int64)
    for k in range(4):
        s_k = q_tile[k, :].numpy().astype(np.int64)
        slice_dot = s_k @ d_s_np
        acc = (acc + (slice_dot << (8 * k))) & 0xFFFFFFFF

    colsum_bias = (d_s_np.sum(axis=0) * 128 * pir_kernel.OFFSET_MUL_01010101) & 0xFFFFFFFF
    got = ((acc + (int(q_bias[0].item()) & 0xFFFFFFFF) + colsum_bias) & 0xFFFFFFFF).astype(np.uint32)
    np.testing.assert_array_equal(got, ref)


def test_pack_queries_rejects_out_of_range_batch() -> None:
    with pytest.raises(ValueError):
        pir_kernel._pack_queries_to_int8_tile(torch.zeros((9, 16), dtype=torch.int32))
    with pytest.raises(ValueError):
        pir_kernel._pack_queries_to_int8_tile(torch.zeros((0, 16), dtype=torch.int32))
