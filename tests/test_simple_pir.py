import numpy as np
import pytest
import simple_pir


@pytest.mark.parametrize("n", [16, 255, 256, 1024, 4096])
def test_simple_pir_roundtrip(n):
    params = simple_pir.make_params(n=n, d=64, p=256)
    rng = np.random.default_rng(123 + n)
    db = rng.integers(0, params.p, size=n, dtype=np.uint8)
    padded = np.zeros(params.rows * params.cols, dtype=np.uint32)
    padded[:n] = db
    D = padded.reshape(params.rows, params.cols)
    _, A = simple_pir.gen_matrix_a(params, b"\x07" * 32)
    H = simple_pir.preprocess(db, params, A)

    for idx in [0, n // 2, n - 1]:
        q, s, r = simple_pir.query(params, A, idx)
        ans = simple_pir.answer(D, q)
        got = simple_pir.recover(params, H, ans, s, r)
        assert got == int(db[idx]), f"n={n} idx={idx}: got {got} != {int(db[idx])}"


def test_simple_pir_run_once():
    res = simple_pir.run_once(n=4096, d=64, p=256)
    assert res["ok"] is True
    assert res["wire_bytes"] == res["upload_bytes"] + res["download_bytes"]
