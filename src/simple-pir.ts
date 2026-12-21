/**
 * Real single-server computational PIR (SimplePIR, LWE mod 2^32).
 * Uses native Uint32Array wrapping arithmetic matching simple_pir.py.
 */
import { randomBytes } from "node:crypto";

const Q = 4294967296; // 2^32

export interface SimplePIRParams {
  n: number;
  rows: number;
  cols: number;
  d: number;
  p: number;
  delta: number;
  noiseBound: number;
}

export function makeParams(n: number, d = 128, p = 256, noiseBound = 3): SimplePIRParams {
  const cols = Math.ceil(Math.sqrt(n));
  const rows = Math.ceil(n / cols);
  const delta = Math.floor(Q / p);
  return { n, rows, cols, d, p, delta, noiseBound };
}

function nextU32Stream(seed: Uint8Array, count: number): Uint32Array {
  // Deterministic SHA-256 counter-mode PRG (fast, reproducible, zero deps)
  const out = new Uint32Array(count);
  let off = 0;
  let ctr = 0;
  const buf = new Uint8Array(seed.length + 4);
  buf.set(seed, 0);
  const dv = new DataView(buf.buffer);
  while (off < count) {
    dv.setUint32(seed.length, ctr++, true);
    const h = new Bun.CryptoHasher("sha256");
    h.update(buf);
    const digest = h.digest();
    const words = new Uint32Array(digest.buffer, digest.byteOffset, 8);
    const take = Math.min(8, count - off);
    out.set(words.subarray(0, take), off);
    off += take;
  }
  return out;
}

export function genMatrixA(params: SimplePIRParams, seed?: Uint8Array): { seed: Uint8Array; A: Uint32Array } {
  const s = seed ?? new Uint8Array(randomBytes(32));
  const A = nextU32Stream(s, params.cols * params.d);
  return { seed: s, A };
}

export function preprocess(db: Uint8Array, params: SimplePIRParams, A: Uint32Array): Uint32Array {
  const { rows, cols, d } = params;
  const H = new Uint32Array(rows * d);
  for (let r = 0; r < rows; r++) {
    const dbBase = r * cols;
    const hBase = r * d;
    for (let c = 0; c < cols; c++) {
      const idx = dbBase + c;
      if (idx >= db.length) break;
      const val = db[idx];
      if (val === 0) continue;
      const aBase = c * d;
      for (let j = 0; j < d; j++) {
        H[hBase + j] = (H[hBase + j] + Math.imul(val, A[aBase + j])) >>> 0;
      }
    }
  }
  return H;
}

export function query(params: SimplePIRParams, A: Uint32Array, idx: number): { q: Uint32Array; s: Uint32Array; r: number } {
  if (idx < 0 || idx >= params.n) throw new RangeError(`idx=${idx} out of range [0, ${params.n})`);
  const r = Math.floor(idx / params.cols);
  const c = idx % params.cols;
  const s = nextU32Stream(new Uint8Array(randomBytes(32)), params.d);
  const eRand = nextU32Stream(new Uint8Array(randomBytes(32)), params.cols);
  const span = 2 * params.noiseBound + 1;
  const q = new Uint32Array(params.cols);
  for (let i = 0; i < params.cols; i++) {
    const aBase = i * params.d;
    let acc = 0;
    for (let j = 0; j < params.d; j++) {
      acc = (acc + Math.imul(A[aBase + j], s[j])) >>> 0;
    }
    const noise = (eRand[i] % span) - params.noiseBound;
    q[i] = (acc + noise) >>> 0;
  }
  q[c] = (q[c] + params.delta) >>> 0;
  return { q, s, r };
}

export function answer(db: Uint8Array, params: SimplePIRParams, q: Uint32Array): Uint32Array {
  const { rows, cols } = params;
  const ans = new Uint32Array(rows);
  for (let r = 0; r < rows; r++) {
    const dbBase = r * cols;
    let acc = 0;
    for (let c = 0; c < cols; c++) {
      const idx = dbBase + c;
      if (idx >= db.length) break;
      acc = (acc + Math.imul(db[idx], q[c])) >>> 0;
    }
    ans[r] = acc;
  }
  return ans;
}

export function recover(params: SimplePIRParams, H: Uint32Array, ans: Uint32Array, s: Uint32Array, r: number): number {
  const hBase = r * params.d;
  let hs = 0;
  for (let j = 0; j < params.d; j++) {
    hs = (hs + Math.imul(H[hBase + j], s[j])) >>> 0;
  }
  const noisy = (ans[r] - hs) >>> 0;
  return Math.round(noisy / params.delta) % params.p;
}
