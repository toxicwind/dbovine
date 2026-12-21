/**
 * Genuine 2-party Distributed Point Function (Boyle-Gilboa-Ishai 2016, GGM tree)
 * Wire-compatible with dpf.py (header: >BBH party, depth, prg_id).
 *
 *   eval(k0, x) XOR eval(k1, x) == 1  if x == alpha
 *   eval(k0, x) XOR eval(k1, x) == 0  otherwise
 */
import { createCipheriv, randomBytes } from "node:crypto";

export const SEED_LEN = 16;
export const PRG_AES = 0;
export const PRG_SHA256 = 1;
export type PrgMode = "aes" | "sha256";

const AES_KEY_L = Buffer.from("000102030405060708090a0b0c0d0e0f", "hex");
const AES_KEY_R = Buffer.from("101112131415161718191a1b1c1d1e1f", "hex");
const AES_KEY_G = Buffer.from("202122232425262728292a2b2c2d2e2f", "hex");

function aesMmoBatch(key: Buffer, data: Uint8Array): Uint8Array {
  const cipher = createCipheriv("aes-128-ecb", key, null);
  cipher.setAutoPadding(false);
  const ct = cipher.update(data);
  const tail = cipher.final();
  const out = new Uint8Array(ct.length + tail.length);
  out.set(ct, 0);
  if (tail.length > 0) out.set(tail, ct.length);
  for (let i = 0; i < out.length; i++) out[i] ^= data[i];
  return out;
}

function xorSeed(a: Uint8Array, b: Uint8Array): Uint8Array {
  const out = new Uint8Array(SEED_LEN);
  for (let i = 0; i < SEED_LEN; i++) out[i] = a[i] ^ b[i];
  return out;
}

function prgAes(seed: Uint8Array): [Uint8Array, number, Uint8Array, number] {
  const l = aesMmoBatch(AES_KEY_L, seed);
  const r = aesMmoBatch(AES_KEY_R, seed);
  const tL = l[15] & 1;
  const tR = r[15] & 1;
  l[15] &= 0xfe;
  r[15] &= 0xfe;
  return [l, tL, r, tR];
}

function convertAes(seed: Uint8Array): number {
  return aesMmoBatch(AES_KEY_G, seed)[0] & 1;
}

function sha256(data: Uint8Array): Uint8Array {
  const h = new Bun.CryptoHasher("sha256");
  h.update(data);
  return h.digest();
}

function prgSha256(seed: Uint8Array): [Uint8Array, number, Uint8Array, number] {
  const h = sha256(seed);
  const sL = h.slice(0, 16);
  const tL = h[16] & 1;
  const rIn = new Uint8Array(1 + SEED_LEN);
  rIn[0] = 0x52; // 'R'
  rIn.set(seed, 1);
  const sR = sha256(rIn).slice(0, 16);
  const tIn = new Uint8Array(1 + SEED_LEN);
  tIn[0] = 0x54; // 'T'
  tIn.set(seed, 1);
  const tR = sha256(tIn)[0] & 1;
  return [sL, tL, sR, tR];
}

function convertSha256(seed: Uint8Array): number {
  const gIn = new Uint8Array(1 + SEED_LEN);
  gIn[0] = 0x47; // 'G'
  gIn.set(seed, 1);
  return sha256(gIn)[0] & 1;
}

function prg(seed: Uint8Array, prgId: number): [Uint8Array, number, Uint8Array, number] {
  return prgId === PRG_AES ? prgAes(seed) : prgSha256(seed);
}

function convert(seed: Uint8Array, prgId: number): number {
  return prgId === PRG_AES ? convertAes(seed) : convertSha256(seed);
}

export function gen(n: number, alpha: number, mode: PrgMode = "aes"): [Uint8Array, Uint8Array] {
  if (n < 2) throw new RangeError("n must be >= 2");
  if (alpha < 0 || alpha >= n) throw new RangeError(`alpha=${alpha} out of range [0, ${n})`);
  const prgId = mode === "aes" ? PRG_AES : PRG_SHA256;
  const depth = Math.ceil(Math.log2(n));

  const s0 = new Uint8Array(randomBytes(SEED_LEN));
  const s1 = new Uint8Array(randomBytes(SEED_LEN));
  let curS0 = s0;
  let curS1 = s1;
  let curT0 = 0;
  let curT1 = 1;

  const cws: Array<[Uint8Array, number, number]> = [];
  for (let level = 0; level < depth; level++) {
    const bit = (alpha >>> (depth - 1 - level)) & 1;
    const [s0L, t0L, s0R, t0R] = prg(curS0, prgId);
    const [s1L, t1L, s1R, t1R] = prg(curS1, prgId);

    if (bit === 0) {
      const sCw = xorSeed(s0R, s1R);
      const tCwL = t0L ^ t1L ^ 1;
      const tCwR = t0R ^ t1R ^ 0;
      curS0 = curT0 ? xorSeed(s0L, sCw) : s0L;
      curS1 = curT1 ? xorSeed(s1L, sCw) : s1L;
      curT0 = t0L ^ (curT0 & tCwL);
      curT1 = t1L ^ (curT1 & tCwL);
      cws.push([sCw, tCwL, tCwR]);
    } else {
      const sCw = xorSeed(s0L, s1L);
      const tCwL = t0L ^ t1L ^ 0;
      const tCwR = t0R ^ t1R ^ 1;
      curS0 = curT0 ? xorSeed(s0R, sCw) : s0R;
      curS1 = curT1 ? xorSeed(s1R, sCw) : s1R;
      curT0 = t0R ^ (curT0 & tCwR);
      curT1 = t1R ^ (curT1 & tCwR);
      cws.push([sCw, tCwL, tCwR]);
    }
  }

  const cwFinal = 1 ^ convert(curS0, prgId) ^ convert(curS1, prgId);

  const pack = (party: number, rootSeed: Uint8Array): Uint8Array => {
    const buf = new Uint8Array(4 + SEED_LEN + depth * (SEED_LEN + 1) + 1);
    const view = new DataView(buf.buffer);
    view.setUint8(0, party);
    view.setUint8(1, depth);
    view.setUint16(2, prgId, false);
    buf.set(rootSeed, 4);
    let off = 4 + SEED_LEN;
    for (const [sCw, tCwL, tCwR] of cws) {
      buf.set(sCw, off);
      off += SEED_LEN;
      buf[off++] = ((tCwL & 1) << 1) | (tCwR & 1);
    }
    buf[off] = cwFinal & 1;
    return buf;
  };

  return [pack(0, s0), pack(1, s1)];
}

interface UnpackedKey {
  party: number;
  depth: number;
  prgId: number;
  rootSeed: Uint8Array;
  cws: Array<[Uint8Array, number, number]>;
  cwFinal: number;
}

function unpack(key: Uint8Array): UnpackedKey {
  const view = new DataView(key.buffer, key.byteOffset, key.byteLength);
  const party = view.getUint8(0);
  const depth = view.getUint8(1);
  const prgId = view.getUint16(2, false);
  let off = 4;
  const rootSeed = key.slice(off, off + SEED_LEN);
  off += SEED_LEN;
  const cws: Array<[Uint8Array, number, number]> = [];
  for (let i = 0; i < depth; i++) {
    const sCw = key.slice(off, off + SEED_LEN);
    off += SEED_LEN;
    const flags = key[off++];
    cws.push([sCw, (flags >>> 1) & 1, flags & 1]);
  }
  const cwFinal = key[off] & 1;
  return { party, depth, prgId, rootSeed, cws, cwFinal };
}

export function evalPoint(key: Uint8Array, x: number): number {
  const { party, depth, prgId, rootSeed, cws, cwFinal } = unpack(key);
  let curS = rootSeed;
  let curT = party;
  for (let level = 0; level < depth; level++) {
    const bit = (x >>> (depth - 1 - level)) & 1;
    const [sL, tL, sR, tR] = prg(curS, prgId);
    const [sCw, tCwL, tCwR] = cws[level];
    if (bit === 0) {
      curS = curT ? xorSeed(sL, sCw) : sL;
      curT = tL ^ (curT & tCwL);
    } else {
      curS = curT ? xorSeed(sR, sCw) : sR;
      curT = tR ^ (curT & tCwR);
    }
  }
  return convert(curS, prgId) ^ (curT & cwFinal);
}

export function evalAll(key: Uint8Array, n: number): Uint8Array {
  const { party, depth, prgId, rootSeed, cws, cwFinal } = unpack(key);
  const size = 1 << depth;
  let seeds = new Uint8Array(SEED_LEN);
  seeds.set(rootSeed, 0);
  let bits = new Uint8Array([party]);

  for (let level = 0; level < depth; level++) {
    const [sCw, tCwL, tCwR] = cws[level];
    const maxKeep = Math.ceil(n / (size >> (level + 1)));
    const cnt = bits.length;
    const nextCnt = Math.min(cnt * 2, maxKeep);
    const nextSeeds = new Uint8Array(nextCnt * SEED_LEN);
    const nextBits = new Uint8Array(nextCnt);

    if (prgId === PRG_AES) {
      const batchL = aesMmoBatch(AES_KEY_L, seeds);
      const batchR = aesMmoBatch(AES_KEY_R, seeds);
      for (let i = 0; i < cnt; i++) {
        const base = i * SEED_LEN;
        const t = bits[i];
        let tL = batchL[base + 15] & 1;
        let tR = batchR[base + 15] & 1;
        batchL[base + 15] &= 0xfe;
        batchR[base + 15] &= 0xfe;

        const outL = i * 2;
        if (outL < nextCnt) {
          const ob = outL * SEED_LEN;
          for (let j = 0; j < SEED_LEN; j++) nextSeeds[ob + j] = batchL[base + j] ^ (t ? sCw[j] : 0);
          nextBits[outL] = tL ^ (t ? tCwL : 0);
        }
        const outR = i * 2 + 1;
        if (outR < nextCnt) {
          const ob = outR * SEED_LEN;
          for (let j = 0; j < SEED_LEN; j++) nextSeeds[ob + j] = batchR[base + j] ^ (t ? sCw[j] : 0);
          nextBits[outR] = tR ^ (t ? tCwR : 0);
        }
      }
    } else {
      for (let i = 0; i < cnt; i++) {
        const base = i * SEED_LEN;
        const s = seeds.subarray(base, base + SEED_LEN);
        const t = bits[i];
        const [sL, tL, sR, tR] = prgSha256(s);
        const outL = i * 2;
        if (outL < nextCnt) {
          nextSeeds.set(t ? xorSeed(sL, sCw) : sL, outL * SEED_LEN);
          nextBits[outL] = tL ^ (t ? tCwL : 0);
        }
        const outR = i * 2 + 1;
        if (outR < nextCnt) {
          nextSeeds.set(t ? xorSeed(sR, sCw) : sR, outR * SEED_LEN);
          nextBits[outR] = tR ^ (t ? tCwR : 0);
        }
      }
    }
    seeds = nextSeeds;
    bits = nextBits;
  }

  const out = new Uint8Array(n);
  if (prgId === PRG_AES) {
    const conv = aesMmoBatch(AES_KEY_G, seeds.subarray(0, n * SEED_LEN));
    for (let i = 0; i < n; i++) out[i] = (conv[i * SEED_LEN] & 1) ^ (bits[i] & cwFinal);
  } else {
    for (let i = 0; i < n; i++) {
      out[i] = convertSha256(seeds.subarray(i * SEED_LEN, (i + 1) * SEED_LEN)) ^ (bits[i] & cwFinal);
    }
  }
  return out;
}
