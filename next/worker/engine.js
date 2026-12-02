// The WhoKnows engine in a Web Worker: real Python (Pyodide) running whoknows.web.WebLive.
// The page posts {id, method, args}; the worker answers {id, ok, result} with WebLive's JSON.
// Nothing here decides anything: every message the page shows comes back from the engine.

let live = null;
let lab = null;

async function boot(base) {
  const { loadPyodide } = await import(`${base}/pyodide/pyodide.mjs`);
  const py = await loadPyodide({ indexURL: `${base}/pyodide/` });
  const zip = await fetch(`${base}/engine/whoknows.zip`).then((r) => {
    if (!r.ok) throw new Error(`engine package: ${r.status}`);
    return r.arrayBuffer();
  });
  py.unpackArchive(zip, "zip", { extractDir: "/home/pyodide/lib" });
  py.runPython(`
import sys, json
sys.path.insert(0, "/home/pyodide/lib")
from whoknows.web import WebLive
_live = WebLive()
_lab = None  # a separate night for the Break it game, so attacks never touch the visitor's mission

def _call(name, args_json):
    args = json.loads(args_json)
    return json.dumps(getattr(_live, name)(*args))

def _probe(args_json):
    global _lab
    if _lab is None:
        _lab = WebLive()
        _lab.begin()
    return json.dumps(_lab.probe(*json.loads(args_json)))
`);
  live = py.globals.get("_call");
  lab = py.globals.get("_probe");
}

self.onmessage = async (event) => {
  const { id, method, args, base } = event.data;
  try {
    if (method === "boot") {
      const t0 = performance.now();
      await boot(base);
      self.postMessage({ id, ok: true, result: { ms: Math.round(performance.now() - t0) } });
      return;
    }
    if (!live) throw new Error("engine not started");
    if (method === "lab_probe") {
      self.postMessage({ id, ok: true, result: JSON.parse(lab(JSON.stringify(args ?? []))) });
      return;
    }
    const allowed = ["begin", "restart", "seat", "say", "play", "answer_question", "answer_key", "skip_to", "set_rule", "probe", "group_chat_cost"];
    if (!allowed.includes(method)) throw new Error(`unknown call ${method}`);
    const result = JSON.parse(live(method, JSON.stringify(args ?? [])));
    self.postMessage({ id, ok: true, result });
  } catch (error) {
    self.postMessage({ id, ok: false, error: String(error && error.message ? error.message : error).slice(0, 400) });
  }
};
