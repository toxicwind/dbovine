import { writeFileSync } from "node:fs";
import { gen, evalAll } from "../src/dpf";
import { makeParams, genMatrixA, preprocess, query, answer, recover } from "../src/simple-pir";

interface Stats {
  n: number;
  min_ms: number;
  p50_ms: number;
  p95_ms: number;
  max_ms: number;
  mean_ms: number;
}

function stats(vals: number[]): Stats {
  const s = [...vals].sort((a, b) => a - b);
  const n = s.length;
  const pct = (p: number) => +s[Math.min(n - 1, Math.max(0, Math.round(p * (n - 1))))].toFixed(3);
  const mean = s.reduce((a, b) => a + b, 0) / n;
  return {
    n,
    min_ms: +s[0].toFixed(3),
    p50_ms: pct(0.5),
    p95_ms: pct(0.95),
    max_ms: +s[n - 1].toFixed(3),
    mean_ms: +mean.toFixed(3),
  };
}

function benchDpf(n: number, mode: "aes" | "sha256", reps: number) {
  const alpha = Math.min(1337, n - 1);
  // warmup
  const [wk0, wk1] = gen(n, alpha, mode);
  evalAll(wk0, n);
  evalAll(wk1, n);

  const times: number[] = [];
  let bad = 0;
  let comm = wk0.length + wk1.length;
  for (let r = 0; r < reps; r++) {
    const t0 = performance.now();
    const [k0, k1] = gen(n, alpha, mode);
    const v0 = evalAll(k0, n);
    const v1 = evalAll(k1, n);
    const t1 = performance.now();
    times.push(t1 - t0);
    comm = k0.length + k1.length;
    if (bad === 0) {
      for (let i = 0; i < n; i++) {
        if ((v0[i] ^ v1[i]) !== (i === alpha ? 1 : 0)) {
          bad++;
          break;
        }
      }
    }
  }
  return { n, prg: mode, comm_bytes: comm, ok: bad === 0, ...stats(times) };
}

function benchSimplePir(n: number, d: number, reps: number) {
  const params = makeParams(n, d, 256);
  const db = new Uint8Array(n);
  for (let i = 0; i < n; i++) db[i] = (i * 37 + 13) & 0xff;
  const { A } = genMatrixA(params, new Uint8Array(32).fill(0x42));
  const tp0 = performance.now();
  const H = preprocess(db, params, A);
  const preMs = performance.now() - tp0;

  const idx = Math.min(4321, n - 1);
  // warmup
  const wq = query(params, A, idx);
  const wa = answer(db, params, wq.q);
  recover(params, H, wa, wq.s, wq.r);

  const times: number[] = [];
  let ok = true;
  for (let r = 0; r < reps; r++) {
    const t0 = performance.now();
    const { q, s, r: row } = query(params, A, idx);
    const ans = answer(db, params, q);
    const got = recover(params, H, ans, s, row);
    const t1 = performance.now();
    times.push(t1 - t0);
    if (got !== db[idx]) ok = false;
  }
  return { n, d, preproc_ms: +preMs.toFixed(3), ok, ...stats(times) };
}

function benchColdCli(cmd: string[], reps: number) {
  const times: number[] = [];
  for (let i = 0; i < reps; i++) {
    const t0 = performance.now();
    const res = Bun.spawnSync(cmd, { stdout: "pipe", stderr: "pipe" });
    const t1 = performance.now();
    if (res.exitCode !== 0) {
      throw new Error(`CLI failed (${cmd.join(" ")}): ${res.stderr.toString()}`);
    }
    times.push(t1 - t0);
  }
  return stats(times);
}

const pyProc = Bun.spawnSync(["python3", "bench/py_bench.py"], { stdout: "pipe", stderr: "pipe" });
if (pyProc.exitCode !== 0) {
  throw new Error(`py_bench failed: ${pyProc.stderr.toString()}`);
}
const py = JSON.parse(pyProc.stdout.toString());

const bun = {
  runtime: `bun ${Bun.version}`,
  dpf_aes_4096: benchDpf(4096, "aes", 20),
  dpf_aes_16384: benchDpf(16384, "aes", 10),
  dpf_sha256_1024: benchDpf(1024, "sha256", 10),
  simple_pir_16384_d64: benchSimplePir(16384, 64, 15),
};

const cold = {
  bun_selftest: benchColdCli(["bun", "run", "./src/cli.ts", "selftest"], 10),
  python_simple_pir: benchColdCli(["python3", "simple_pir.py"], 5),
  python_ast_index_import: benchColdCli(["python3", "-c", "import ast_index; print('ok')"], 10),
};

function ratio(pyMs: number, bunMs: number) {
  return +(pyMs / Math.max(bunMs, 1e-6)).toFixed(2);
}

const summary = {
  dpf_aes_4096_bun_speedup_vs_py: ratio(py.dpf_aes_4096.p50_ms, bun.dpf_aes_4096.p50_ms),
  dpf_aes_16384_bun_speedup_vs_py: ratio(py.dpf_aes_16384.p50_ms, bun.dpf_aes_16384.p50_ms),
  dpf_sha256_1024_bun_speedup_vs_py: ratio(py.dpf_sha256_1024.p50_ms, bun.dpf_sha256_1024.p50_ms),
  simple_pir_16384_d64_bun_speedup_vs_py: ratio(py.simple_pir_16384_d64.p50_ms, bun.simple_pir_16384_d64.p50_ms),
  cold_cli_bun_vs_py_simple_pir: ratio(cold.python_simple_pir.p50_ms, cold.bun_selftest.p50_ms),
  cold_cli_bun_vs_py_ast_import: ratio(cold.python_ast_index_import.p50_ms, cold.bun_selftest.p50_ms),
};

const report = {
  generated_at: new Date().toISOString(),
  host_runtime: {
    bun: Bun.version,
    python: py.runtime,
    platform: process.platform,
    arch: process.arch,
  },
  wire_format_compatible: py.dpf_aes_4096.comm_bytes === bun.dpf_aes_4096.comm_bytes,
  python: py,
  bun,
  cold_cli: cold,
  summary,
};

writeFileSync("docs/PY_VS_BUN.json", JSON.stringify(report, null, 2) + "\n");
console.log(JSON.stringify(report, null, 2));
