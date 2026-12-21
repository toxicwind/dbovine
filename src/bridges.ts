/**
 * Typed Bun bridges to dbovine's Python AST-index, Rust ipir-sp, and GPU INT8 backends.
 */
import { join } from "node:path";

export const MAX_INT8_SLICE_ROWS = 65_536;

export interface AstLookupOptions {
  root?: string;
  symbol: string;
  mode?: "lookup" | "refs";
  limit?: number;
  repoDir?: string;
}

export async function astIndexLookup(opts: AstLookupOptions): Promise<Record<string, unknown>> {
  const repoDir = opts.repoDir ?? join(import.meta.dir, "..");
  const args = ["python3", join(repoDir, "ast_index.py")];
  if (opts.root) args.push("--root", opts.root);
  args.push("--symbol", opts.symbol);
  if (opts.mode === "refs") args.push("--refs");
  if (opts.limit) args.push("--limit", String(opts.limit));
  const proc = Bun.spawn(args, { stdout: "pipe", stderr: "pipe" });
  const [out, err, code] = await Promise.all([
    new Response(proc.stdout).text(),
    new Response(proc.stderr).text(),
    proc.exited,
  ]);
  if (code !== 0) {
    throw new Error(`ast_index.py failed (exit ${code}): ${err.trim() || out.trim()}`);
  }
  return JSON.parse(out) as Record<string, unknown>;
}

export function assertGpuRowLimit(rows: number): void {
  if (rows <= 0 || rows > MAX_INT8_SLICE_ROWS) {
    throw new RangeError(`GPU INT8 slice rows=${rows} must be in [1, ${MAX_INT8_SLICE_ROWS}] to avoid .satfinite overflow`);
  }
}
