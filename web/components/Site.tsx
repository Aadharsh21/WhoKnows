"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Engine, type EngineState } from "@/lib/engine";
import { BEATS } from "@/lib/mission";
import { emptyNight, fold, type NightState } from "@/lib/night";
import { buildTiles } from "@/lib/tiles";
import { reduced, scrollToEl } from "@/lib/motion";
import type { Bench, Call, Recording, Scenario } from "@/lib/types";
import SmoothScroll from "./SmoothScroll";
import Nav from "./Nav";
import Hero from "./Hero";
import Mission from "./Mission";
import Numbers from "./Numbers";
import Gallery from "./Gallery";
import BreakIt from "./BreakIt";
import Footer from "./Footer";

const BASE = process.env.NEXT_PUBLIC_BASE_PATH ?? "";
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));
const norm = (t: string) => t.trim().toLowerCase().replace(/[?.!]+$/, "");
const fmt = (n: number) => n.toLocaleString("en-US");

export type Mode = "night" | "morning";

/** Flip the page between night and morning colors (a circle opening from the point given). */
export function flipMode(next: Mode, from?: { x: number; y: number }) {
  const root = document.documentElement;
  const apply = () => root.setAttribute("data-mode", next);
  const doc = document as Document & { startViewTransition?: (cb: () => void) => { ready: Promise<void> } };
  if (!doc.startViewTransition || reduced()) {
    apply();
    return;
  }
  const x = from?.x ?? window.innerWidth / 2;
  const y = from?.y ?? window.innerHeight / 2;
  const r = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y));
  const vt = doc.startViewTransition(apply);
  vt.ready.then(() => {
    root.animate(
      { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${r}px at ${x}px ${y}px)`] },
      { duration: 900, easing: "cubic-bezier(0.77, 0, 0.175, 1)", pseudoElement: "::view-transition-new(root)" },
    );
  });
}

export default function Site({ recording, scenario, bench }: { recording: Recording; scenario: Scenario; bench: Bench }) {
  const people = scenario.team.people;
  const initial = useMemo(() => fold(emptyNight(people), recording.results[0], ["begin"], people), [people, recording]);
  const engine = useRef<Engine | null>(null);
  const getEngine = () => (engine.current ??= new Engine(recording, BASE));

  const [night, setNight] = useState<NightState>(initial);
  const [beat, setBeat] = useState(0);
  const [busy, setBusy] = useState(false);
  const [caption, setCaption] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [engineState, setEngineState] = useState<EngineState>("recorded");
  const [groupChat, setGroupChat] = useState(false);
  const [mode, setMode] = useState<Mode>("night");
  const modeTouched = useRef(false);
  const tiles = useMemo(() => buildTiles(recording, scenario), [recording, scenario]);
  const arms = bench.main.arms;
  const fact = { chat: fmt(arms.group_chat.night_pings), whoknows: fmt(arms.whoknows.night_pings) };

  // Trio preview (?trio=lagoon|lime) so the three color systems can be compared side by side.
  useEffect(() => {
    const trio = new URLSearchParams(window.location.search).get("trio");
    if (trio && ["night", "lagoon", "lime"].includes(trio)) document.documentElement.setAttribute("data-trio", trio);
  }, []);

  // Start Python quietly once the page is idle, so the live engine is ready before anyone leaves the script.
  useEffect(() => {
    const e = getEngine();
    const sub = (s: EngineState) => setEngineState(s);
    e.listeners.add(sub);
    const conn = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection;
    if (conn?.saveData) return () => void e.listeners.delete(sub);
    const ric = (window as Window & { requestIdleCallback?: (cb: () => void, o?: { timeout: number }) => number }).requestIdleCallback;
    const go = () => e.warm().catch(() => undefined);
    const id = ric ? ric(go, { timeout: 5000 }) : window.setTimeout(go, 2500);
    return () => {
      e.listeners.delete(sub);
      if (!ric) window.clearTimeout(id);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // The page turns to morning colors when the night reaches 7:00 AM (unless the visitor picked a mode).
  useEffect(() => {
    if (modeTouched.current) return;
    const next: Mode = night.t >= 420 ? "morning" : "night";
    if (next !== mode) {
      const btn = document.querySelector("[data-sleep-anchor]")?.getBoundingClientRect();
      flipMode(next, btn ? { x: btn.left + btn.width / 2, y: btn.top + btn.height / 2 } : undefined);
      setMode(next);
    }
  }, [night.t, mode]);

  const pace = (packets: number) => (reduced() ? 120 : Math.min(1500, 420 + packets * 40));

  const run = useCallback(
    async (calls: Call[]) => {
      const e = getEngine();
      for (const call of calls) {
        const result = await e.call(call);
        let packets = 0;
        setNight((n) => {
          const next = fold(n, result, call, people);
          packets = next.packets.length;
          return next;
        });
        await wait(call[0] === "skip_to" ? (reduced() ? 120 : 700) : pace(packets || result.steps.length));
      }
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [people],
  );

  const guard = useCallback(
    async (job: () => Promise<void>) => {
      if (busy) return;
      setBusy(true);
      setNotice(null);
      try {
        await job();
      } catch {
        setNotice("The engine couldn't load in this browser, so only the recorded path works here. Try the Discord sandbox for the full thing.");
      } finally {
        setBusy(false);
      }
    },
    [busy],
  );

  const runBeat = useCallback(
    (i: number) =>
      guard(async () => {
        const b = BEATS[i];
        if (!b) return;
        await run(b.calls);
        setBeat(i + 1);
        if (b.then) {
          setCaption(b.then.caption);
          await wait(reduced() ? 200 : 900);
          await run(b.then.calls);
          await wait(1600);
          setCaption(null);
        }
      }),
    [guard, run],
  );

  const started = beat > 0;

  const say = useCallback(
    (text: string) =>
      guard(async () => {
        let next = beat;
        if (!started) {
          await run(BEATS[0].calls);
          next = 1;
          setBeat(1);
        }
        const b = BEATS[next];
        if (!text) return;
        if (b && b.kind !== "sleep" && norm(b.label) === norm(text)) {
          await run(b.calls);
          setBeat(next + 1);
          if (b.then) {
            setCaption(b.then.caption);
            await wait(900);
            await run(b.then.calls);
            await wait(1600);
            setCaption(null);
          }
          return;
        }
        await run([["say", text.slice(0, 600)]]);
      }),
    [beat, guard, run, started],
  );

  const answer = useCallback((key: string, value: string) => guard(() => run([["answer_key", key, value]])), [guard, run]);

  const start = useCallback(
    (text?: string) => {
      scrollToEl("[data-stage]", { offset: -88 });
      if (text) void say(text);
      else if (!started) void runBeat(0);
    },
    [say, runBeat, started],
  );

  const reset = useCallback(() => {
    engine.current = new Engine(recording, BASE);
    engine.current.listeners.add(setEngineState);
    engine.current.warm().catch(() => undefined);
    setNight(initial);
    setBeat(0);
    setCaption(null);
    setNotice(null);
    modeTouched.current = false;
  }, [initial, recording]);

  const toggleMode = () => {
    modeTouched.current = true;
    const next: Mode = mode === "night" ? "morning" : "night";
    flipMode(next);
    setMode(next);
  };

  return (
    <>
      <SmoothScroll />
      <Nav onAsk={(t) => start(t)} mode={mode} onMode={toggleMode} />
      <main id="top">
        <Hero tiles={tiles} fact={fact} onStart={() => start()} />
        <div id="main">
          <Mission
            scenario={scenario}
            night={night}
            beat={beat}
            busy={busy}
            caption={caption}
            notice={notice}
            engineState={engineState}
            groupChat={groupChat}
            onGroupChat={setGroupChat}
            onBeat={runBeat}
            onSay={say}
            onAnswer={answer}
            onReset={reset}
          />
        </div>
        <Gallery recording={recording} scenario={scenario} />
        <Numbers bench={bench} />
        <BreakIt scenario={scenario} engine={getEngine} />
      </main>
      <Footer />
    </>
  );
}
