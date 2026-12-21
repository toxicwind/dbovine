import { gen, evalAll } from "./dpf";
import { makeParams, genMatrixA, preprocess, query, answer, recover } from "./simple-pir";

const cmd = process.argv[2] ?? "selftest";

if (cmd === "selftest" || cmd === "bench") {
  const n = 4096;
  const alpha = 1337;
  const t0 = performance.now();
  const [k0, k1] = gen(n, alpha, "aes");
  const v0 = evalAll(k0, n);
  const v1 = evalAll(k1, n);
  const t1 = performance.now();
  let ones = 0;
  let bad = 0;
  for (let i = 0; i < n; i++) {
    const bit = v0[i] ^ v1[i];
    if (bit === 1) ones++;
    if (bit !== (i === alpha ? 1 : 0)) bad++;
  }

  const params = makeParams(16384, 64, 256);
  const db = new Uint8Array(params.n);
  for (let i = 0; i < params.n; i++) db[i] = (i * 37 + 13) & 0xff;
  const { A } = genMatrixA(params, new Uint8Array(32).fill(0x42));
  const H = preprocess(db, params, A);
  const sIdx = 4321;
  const tp0 = performance.now();
  const { q, s, r } = query(params, A, sIdx);
  const ans = answer(db, params, q);
  const got = recover(params, H, ans, s, r);
  const tp1 = performance.now();

  console.log(JSON.stringify({
    runtime: `bun ${Bun.version}`,
    dpf_aes: { n, alpha, ones, bad, ok: bad === 0, comm_bytes: k0.length + k1.length, ms: +(t1 - t0).toFixed(3) },
    simple_pir: { n: params.n, idx: sIdx, expected: db[sIdx], got, ok: got === db[sIdx], ms: +(tp1 - tp0).toFixed(3) },
  }, null, 2));
  if (bad !== 0 || got !== db[sIdx]) process.exit(1);
} else {
  console.error(`Usage: dbovine-bun [selftest|bench]`);
  process.exit(2);
}
