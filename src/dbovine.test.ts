import { describe, expect, test } from "bun:test";
import { gen, evalPoint, evalAll } from "./dpf";
import { makeParams, genMatrixA, preprocess, query, answer, recover } from "./simple-pir";
import { assertGpuRowLimit, MAX_INT8_SLICE_ROWS } from "./bridges";

describe("dbovine Bun DPF-FSS", () => {
  for (const mode of ["aes", "sha256"] as const) {
    test(`dpf-${mode} gen/evalPoint/evalAll 0-bit error`, () => {
      const n = 256;
      const alpha = 173;
      const [k0, k1] = gen(n, alpha, mode);
      expect(k0.length).toBe(k1.length);
      const v0 = evalAll(k0, n);
      const v1 = evalAll(k1, n);
      for (let i = 0; i < n; i++) {
        expect(v0[i] ^ v1[i]).toBe(i === alpha ? 1 : 0);
      }
      expect(evalPoint(k0, alpha) ^ evalPoint(k1, alpha)).toBe(1);
      expect(evalPoint(k0, 0) ^ evalPoint(k1, 0)).toBe(0);
    });
  }
});

describe("dbovine Bun SimplePIR", () => {
  test("mod 2^32 LWE exact recovery", () => {
    const params = makeParams(4096, 64, 256);
    const db = new Uint8Array(params.n);
    for (let i = 0; i < params.n; i++) db[i] = (i * 73 + 19) & 0xff;
    const { A } = genMatrixA(params, new Uint8Array(32).fill(7));
    const H = preprocess(db, params, A);
    for (const idx of [0, 777, 2048, 4095]) {
      const { q, s, r } = query(params, A, idx);
      const ans = answer(db, params, q);
      expect(recover(params, H, ans, s, r)).toBe(db[idx]);
    }
  });
});

describe("dbovine GPU INT8 row guard", () => {
  test("enforces R <= 65536", () => {
    expect(() => assertGpuRowLimit(MAX_INT8_SLICE_ROWS)).not.toThrow();
    expect(() => assertGpuRowLimit(MAX_INT8_SLICE_ROWS + 1)).toThrow();
    expect(() => assertGpuRowLimit(0)).toThrow();
  });
});
