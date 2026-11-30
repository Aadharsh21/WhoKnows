// Everything the site needs that is generated, not written by hand:
//   public/engine/   the whoknows package, the team, and the recorded mission (python -m whoknows.cli --export-web)
//   public/pyodide/  the Python runtime that runs the engine in a Web Worker (from the pinned pyodide package)
//   public/data/     the benchmark results (site/bench.json, written by whoknows.bench)
import { execFileSync } from "node:child_process";
import { copyFileSync, mkdirSync, existsSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const web = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const repo = resolve(web, "..");
const python = process.env.PYTHON ?? "python3";

mkdirSync(join(web, "public/engine"), { recursive: true });
execFileSync(python, ["-m", "whoknows.cli", "--export-web", join(web, "public/engine")], { cwd: repo, stdio: "inherit" });

const pyodide = join(web, "node_modules/pyodide");
const out = join(web, "public/pyodide");
mkdirSync(out, { recursive: true });
for (const f of ["pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"]) {
  copyFileSync(join(pyodide, f), join(out, f));
}

mkdirSync(join(web, "public/data"), { recursive: true });
const bench = join(repo, "site/bench.json");
if (existsSync(bench)) copyFileSync(bench, join(web, "public/data/bench.json"));
console.log("Prepared engine, Pyodide runtime and benchmark data in public/");
