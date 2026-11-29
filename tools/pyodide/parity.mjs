// Runs the recorded website mission under Pyodide (the Python the browser runs) and checks it
// matches the CPython golden file byte for byte.
//   python -m whoknows --export-web /tmp/web
//   npm install --no-save pyodide@314.0.8
//   node tools/pyodide/parity.mjs /tmp/web/whoknows.zip tests/golden/mission.json
import { loadPyodide } from "pyodide";
import { readFileSync } from "node:fs";

const [zipPath, goldenPath] = process.argv.slice(2);
const started = Date.now();
const py = await loadPyodide();
const readyMs = Date.now() - started;
py.unpackArchive(new Uint8Array(readFileSync(zipPath)), "zip", { extractDir: "/home/pyodide/pkg" });
const version = py.runPython("import sys; sys.version.split()[0]");
const got = py.runPython(`
import json, sys
sys.path.insert(0, "/home/pyodide/pkg")
from whoknows import web
json.dumps(web.mission(), separators=(",", ":"))
`);
const same = got === readFileSync(goldenPath, "utf8");
console.log(`Pyodide Python ${version}: ready in ${readyMs} ms, mission ${same ? "matches" : "DIFFERS FROM"} the golden file`);
process.exit(same ? 0 : 1);
