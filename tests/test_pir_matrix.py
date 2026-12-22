import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import numpy as np
import pytest
from pir_matrix import (MatrixDB, answer, build_matrix, gen_shares,
                        query_matrix, recover)


def _db(n, rec=16):
    rng = np.random.default_rng(7)
    return [row.tobytes() for row in rng.integers(0, 256, (n, rec), dtype=np.uint8)]


@pytest.mark.parametrize("n", [1, 2, 3, 15, 16, 17, 100, 101, 1024])
def test_query_matrix_every_shape(n):
    db = _db(n)
    for idx in {0, n // 2, n - 1}:
        got, wire = query_matrix(db, idx)
        assert got == db[idx]
        s = build_matrix(db).s
        assert wire == 2 * s + 2 * s * 16


def test_shares_are_xor_of_unit_vector():
    mdb = build_matrix(_db(100))
    share0, share1 = gen_shares(mdb, 37)
    diff = share0 ^ share1
    assert diff.sum() == 1 and diff[37 // mdb.s] == 1
    assert set(np.unique(share0)) <= {0, 1}


def test_answer_empty_selection_is_zero_row():
    mdb = build_matrix(_db(100))
    ans = answer(mdb, np.zeros(mdb.s, dtype=np.uint8))
    assert ans.shape == (mdb.s * 16,) and not ans.any()


def test_ndarray_input_and_padding_not_retrievable():
    rows = np.arange(10 * 4, dtype=np.uint8).reshape(10, 4)
    got, _ = query_matrix(rows, 9)
    assert got == rows[9].tobytes()
    with pytest.raises(IndexError):
        query_matrix(rows, 10)  # padding cell, not a record


def test_rejects_bad_inputs():
    with pytest.raises(ValueError):
        build_matrix([])
    with pytest.raises(ValueError):
        build_matrix([b"ab", b"abc"])
    mdb = build_matrix(_db(16))
    with pytest.raises(ValueError):
        answer(mdb, np.zeros(3, dtype=np.uint8))


def test_ast_record_width_roundtrip():
    # REC=192 is the ast_index record width this route exists for.
    db = _db(5000, rec=192)
    got, wire = query_matrix(db, 4999)
    assert got == db[4999]
    assert wire == 2 * 71 + 2 * 71 * 192
