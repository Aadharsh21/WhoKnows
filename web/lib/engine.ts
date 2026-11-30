"use client";

// The page's handle on the engine.
//
// The night the site plays is deterministic: the same calls always give the same JSON. So while the visitor
// stays on the scripted path, answers come straight from the recording made at build time (the real engine's
// own output, checked byte for byte against the CLI in CI), and the page responds instantly. The moment the
// visitor does something the recording doesn't cover, the real engine takes over: Python running in a Web
// Worker, which first replays everything the visitor already did so it stands in exactly the same night.

import type { Call, Recording, Result } from "./types";

type Pending = { resolve: (v: unknown) => void; reject: (e: Error) => void };
export type EngineState = "recorded" | "loading" | "live" | "unavailable";

const same = (a: Call, b: Call) => a.length === b.length && a.every((x, i) => String(x).trim().toLowerCase() === String(b[i]).trim().toLowerCase());

export class Engine {
  private worker: Worker | null = null;
  private ready: Promise<void> | null = null;
  private seq = 0;
  private waiting = new Map<number, Pending>();
  private onScript = true;
  private synced = -1; // how many history calls the worker has applied (-1: not even begin)
  readonly history: Call[] = [];
  state: EngineState = "recorded";
  bootMs = 0;
  listeners = new Set<(s: EngineState) => void>();

  constructor(private recording: Recording, private base: string) {}

  private setState(s: EngineState) {
    this.state = s;
    this.listeners.forEach((f) => f(s));
  }

  /** The script call the visitor would make next, if they're still on it. */
  next(offset = 0): Call | null {
    if (!this.onScript) return null;
    return this.recording.script[this.history.length + offset] ?? null;
  }

  begin(): Result {
    return this.recording.results[0];
  }

  /** Start Python in the background. Safe to call more than once. */
  warm(): Promise<void> {
    if (this.ready) return this.ready;
    this.setState(this.onScript ? "recorded" : "loading");
    this.ready = new Promise<void>((resolve, reject) => {
      try {
        this.worker = new Worker(`${this.base}/worker/engine.js`, { type: "module" });
      } catch (e) {
        reject(e as Error);
        return;
      }
      this.worker.onmessage = (ev: MessageEvent) => {
        const { id, ok, result, error } = ev.data;
        const p = this.waiting.get(id);
        if (!p) return;
        this.waiting.delete(id);
        if (ok) p.resolve(result);
        else p.reject(new Error(error));
      };
      this.worker.onerror = () => reject(new Error("worker failed"));
      this.post("boot", [], this.base).then((r) => {
        this.bootMs = (r as { ms: number }).ms;
        resolve();
      }, reject);
    }).then(
      () => this.setState(this.onScript ? "recorded" : "live"),
      (e) => {
        this.setState("unavailable");
        throw e;
      },
    );
    return this.ready;
  }

  private post(method: string, args: unknown[], base?: string): Promise<unknown> {
    const id = ++this.seq;
    return new Promise((resolve, reject) => {
      this.waiting.set(id, { resolve, reject });
      this.worker!.postMessage({ id, method, args, base });
    });
  }

  private async sync() {
    await this.warm();
    if (this.synced < 0) {
      await this.post("begin", []);
      this.synced = 0;
    }
    while (this.synced < this.history.length) {
      const [name, ...args] = this.history[this.synced];
      await this.post(name, args);
      this.synced += 1;
    }
  }

  /** Make one call on the night. Recorded while on the script, live after. */
  async call(call: Call): Promise<Result> {
    const i = this.history.length;
    const scripted = this.recording.script[i];
    if (this.onScript && scripted && same(scripted, call)) {
      this.history.push(scripted);
      return this.recording.results[i + 1];
    }
    if (this.onScript) {
      this.onScript = false;
      if (this.state !== "unavailable") this.setState("loading");
    }
    await this.sync();
    this.setState("live");
    const [name, ...args] = call;
    const result = (await this.post(name, args)) as Result;
    this.history.push(call);
    this.synced = this.history.length;
    return result;
  }

  /** A raw message through the real network and gates (the Break it game), on a separate night. Always live. */
  async probe(sender: string, to: string, kind: string, body: string): Promise<Result> {
    await this.warm();
    return (await this.post("lab_probe", [sender, to, kind, body])) as Result;
  }
}
