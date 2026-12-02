"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Engine, type EngineState } from "@/lib/engine";
import { BEATS } from "@/lib/mission";
import { emptyNight, fold, type NightState } from "@/lib/night";
import { reduced, scrollToEl } from "@/lib/motion";
import type { Bench, Call, Recording, Scenario } from "@/lib/types";
import SmoothScroll from "./SmoothScroll";
import Depth from "./Depth";
import Reveal from "./Reveal";
import Header from "./Header";
import Preloader from "./Preloader";
import Hero from "./Hero";
import Mission from "./Mission";
import Numbers from "./Numbers";
import Lyrics from "./Lyrics";
import BreakIt from "./BreakIt";
import Footer from "./Footer";
import WhatItDoes from "./WhatItDoes";
import GetIt from "./GetIt";
import Faq from "./Faq";
import MiniPlayer from "./MiniPlayer";
import CursorHint from "./CursorHint";

const BASE = process.env.NEXT_PUBLIC_BASE_PATH ?? "";
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));
const norm = (t: string) => t.trim().toLowerCase().replace(/[?.!]+$/, "");

/** The last thing said on the visitor's phone, cut to its first sentence, for the mini player. */
function lastLine(night: NightState) {
  const seat = night.seat ?? "nina";
  const m = night.phones[seat]?.at(-1);
  if (!m) return "The night is on";
  const first = m.text.split("\n")[0].split(". ")[0];
  return first.length > 80 ? `${first.slice(0, 77)}...` : first;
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
  const [resumed, setResumed] = useState(false);
  // Every engine call the visitor causes is kept for this tab, so a reload opens where they left off (9.2.7, 4).
  const history = useRef<Call[]>([]);
  // The visitor's own night as a recording (their calls and the engine's results), for the lyrics.
  const played = useRef<Recording["results"]>([]);
  const [mine, setMine] = useState<Recording | null>(null);
  const publish = () => setMine(history.current.length ? { script: [...history.current], results: [recording.results[0], ...played.current] } : null);
  const save = (beatNow: number) => {
    try {
      sessionStorage.setItem("wk-night", JSON.stringify({ calls: history.current, beat: beatNow }));
    } catch {
      /* storage off: the night just won't survive a reload */
    }
  };
  const arms = bench.main.arms;
  // The hero's fact: people notified per question, from the benchmark (29.0 and 1.23 today).
  const one = (v: number) => (Math.round(v * 10) / 10).toLocaleString("en-US");
  const fact = { channel: one(arms.group_chat.notified_per_question), whoknows: one(arms.whoknows.notified_per_question) };

  // Start Python when the visitor gets near something that may need it (the mission or Break it), not on every
  // page load: downloading and compiling the engine (about 10 MB) slowed the first seconds on laptops. The scripted
  // path never needs it; by the time someone goes off script, it is usually warm.
  useEffect(() => {
    const e = getEngine();
    const sub = (st: EngineState) => setEngineState(st);
    e.listeners.add(sub);
    const targets = ["mission", "break"].map((id) => document.getElementById(id)).filter(Boolean) as HTMLElement[];
    const io = new IntersectionObserver(
      (entries) => {
        if (!entries.some((en) => en.isIntersecting)) return;
        io.disconnect();
        e.warm().catch(() => undefined);
      },
      { rootMargin: "0px 0px -35% 0px" },
    );
    targets.forEach((t) => io.observe(t));
    return () => {
      io.disconnect();
      e.listeners.delete(sub);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (beat > 0) save(beat);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [beat, night]);

  // Resume: replay the saved calls quietly (no pacing), then open the stage where the visitor left it.
  useEffect(() => {
    let saved: { calls: Call[]; beat: number } | null = null;
    try {
      saved = JSON.parse(sessionStorage.getItem("wk-night") ?? "null");
    } catch {
      saved = null;
    }
    if (!saved?.calls?.length || !saved.beat) return;
    let cancelled = false;
    setBusy(true);
    (async () => {
      try {
        const e = getEngine();
        let n = initial;
        const results: Recording["results"] = [];
        for (const call of saved.calls) {
          const r = await e.call(call);
          results.push(r);
          n = fold(n, r, call, people);
        }
        if (cancelled) return;
        history.current = [...saved.calls];
        played.current = results;
        publish();
        setNight(n);
        setBeat(saved.beat);
        setResumed(true);
      } catch {
        /* a replay that can't run just starts fresh */
      } finally {
        if (!cancelled) setBusy(false);
      }
    })();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const pace = (packets: number) => (reduced() ? 120 : Math.min(1500, 420 + packets * 40));

  const run = useCallback(
    async (calls: Call[]) => {
      const e = getEngine();
      for (const call of calls) {
        const result = await e.call(call);
        history.current.push(call);
        played.current.push(result);
        publish();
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
        setNotice("The engine couldn't load in this browser, so only the recorded path works here. Another browser, or a clone from GitHub, runs the full thing.");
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

  // The hero's arrow has already carried the visitor to the stage; begin the night as Nina.
  const start = useCallback(() => {
    if (!started) void runBeat(0);
  }, [runBeat, started]);

  const reset = useCallback(() => {
    engine.current = new Engine(recording, BASE);
    engine.current.listeners.add(setEngineState);
    engine.current.warm().catch(() => undefined);
    setNight(initial);
    setBeat(0);
    setResumed(false);
    history.current = [];
    played.current = [];
    setMine(null);
    try {
      sessionStorage.removeItem("wk-night");
    } catch {
      /* nothing to forget */
    }
    setCaption(null);
    setNotice(null);
    scrollToEl("#mission", { duration: 0.8 });
  }, [initial, recording]);

  return (
    <>
      <Preloader />
      <SmoothScroll />
      <Depth />
      <Reveal />
      <Header />
      <main>
        <Hero fact={fact} onStart={start} />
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
          resumed={resumed}
        />
        <WhatItDoes />
        <Lyrics recording={recording} mine={mine} scenario={scenario} />
        <Numbers bench={bench} />
        <BreakIt scenario={scenario} engine={getEngine} />
        <GetIt />
        <Faq />
      </main>
      <Footer />
      <MiniPlayer started={started} time={night.time} line={caption ?? lastLine(night)} />
      <CursorHint />
      <div className="grain" aria-hidden="true" />
    </>
  );
}
