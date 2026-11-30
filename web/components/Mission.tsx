"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowUp, Check, Moon, RotateCcw } from "lucide-react";
import { gsap, ScrollTrigger, reduced, scrollToEl } from "@/lib/motion";
import { move, reveal } from "@/lib/ease";
import { BEATS } from "@/lib/mission";
import { OBJECTIVES, OBJECTIVE_TEXT, type NightState } from "@/lib/night";
import type { EngineState } from "@/lib/engine";
import type { Scenario } from "@/lib/types";
import Phone from "./Phone";
import Network from "./Network";
import FieldWindow from "./FieldWindow";
import Paused from "./Paused";
import SourceSheet, { type Source } from "./SourceSheet";
import EndCard from "./EndCard";
import type { FieldHandle } from "@/lib/field";
import { useGSAP } from "@gsap/react";
import s from "./Mission.module.css";

function fmtMinutes(t: number) {
  const m = ((Math.round(t) % 1440) + 1440) % 1440;
  const h = Math.floor(m / 60);
  return `${h % 12 || 12}:${String(m % 60).padStart(2, "0")} ${h < 12 ? "AM" : "PM"}`;
}

/** The night's clock: when time jumps, the minutes roll forward instead of teleporting. */
function Clock({ t, demo }: { t: number; demo: number }) {
  const el = useRef<HTMLSpanElement>(null);
  const left = useRef<HTMLSpanElement>(null);
  const shown = useRef(t);
  useEffect(() => {
    const from = { v: shown.current };
    const paint = (v: number) => {
      if (el.current) el.current.textContent = fmtMinutes(v);
      const d = Math.max(0, demo - v);
      if (left.current) left.current.textContent = d > 0 ? `${Math.floor(d / 60)} h ${Math.round(d % 60)} min to the demo` : "Demo time";
    };
    if (reduced() || Math.abs(t - from.v) < 2) {
      shown.current = t;
      paint(t);
      return;
    }
    const tw = gsap.to(from, {
      v: t,
      duration: Math.min(1.4, 0.4 + Math.abs(t - from.v) / 400),
      ease: "power2.inOut",
      onUpdate: () => {
        shown.current = from.v;
        paint(from.v);
      },
    });
    return () => {
      tw.kill();
    };
  }, [t, demo]);
  return (
    <div className={s.clockBox}>
      <span ref={el} className={s.clock} data-clock="" aria-live="polite">
        {fmtMinutes(t)}
      </span>
      <span ref={left} className={s.clockLeft} />
    </div>
  );
}

function Counter({ label, value, other, pop }: { label: string; value: number; other?: number; pop?: boolean }) {
  const el = useRef<HTMLSpanElement>(null);
  const shown = useRef(value);
  useEffect(() => {
    const o = { v: shown.current };
    if (reduced() || o.v === value) {
      shown.current = value;
      if (el.current) el.current.textContent = String(value);
      return;
    }
    const tw = gsap.to(o, {
      v: value,
      duration: 0.5,
      ease: "power2.out",
      onUpdate: () => {
        shown.current = Math.round(o.v);
        if (el.current) el.current.textContent = String(Math.round(o.v));
      },
    });
    return () => {
      tw.kill();
    };
  }, [value]);
  return (
    <div className={s.counter} data-pop={(pop && value > 0) || undefined}>
      <span ref={el} className={`${s.counterValue} num`}>
        {value}
      </span>
      <span className={s.counterLabel}>{label}</span>
      {other !== undefined && (
        <span className={s.counterOther}>
          Group chat: <span className="num">{other}</span>
        </span>
      )}
    </div>
  );
}

export default function Mission({
  scenario,
  night,
  beat,
  busy,
  caption,
  notice,
  engineState,
  groupChat,
  onGroupChat,
  onBeat,
  onSay,
  onAnswer,
  onReset,
  resumed,
}: {
  scenario: Scenario;
  night: NightState;
  beat: number;
  busy: boolean;
  caption: string | null;
  notice: string | null;
  engineState: EngineState;
  groupChat: boolean;
  onGroupChat: (v: boolean) => void;
  onBeat: (i: number) => void;
  onSay: (text: string) => void;
  onAnswer: (key: string, value: string) => void;
  onReset: () => void;
  resumed?: boolean;
}) {
  const people = scenario.team.people;
  const byId = Object.fromEntries(people.map((p) => [p.id, p]));
  const [view, setView] = useState<"nina" | "omar">("nina");
  const [text, setText] = useState("");
  const [source, setSource] = useState<Source | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const started = beat > 0;
  const next = BEATS[beat];
  const seat = night.seat ?? "nina";
  const morningPending = night.pending.length > 0;
  const finished = beat >= BEATS.length && !morningPending;
  const delay = reduced() ? 0 : Math.min(1300, 250 + night.packets.length * 45);
  const demo = 9 * 60;
  const morning = night.t >= 420;
  const root = useRef<HTMLElement>(null);

  // The giant line behind the stage slides with the scroll, like the reference's release section.
  useGSAP(
    () => {
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        gsap.fromTo("[data-marquee]", { xPercent: 0 }, { xPercent: -33.333, ease: "none", scrollTrigger: { trigger: root.current, start: "top bottom", end: "bottom top", scrub: 0.8 } });
        // Late in seam A the stage content rises 24px and fades in, once. The plan said at 90%; at 40% of the
        // screen it arrives while the disc is still closing, so the rising night is never an empty half-screen.
        const inner = root.current?.querySelector<HTMLElement>("[data-stage-in]");
        if (inner && inner.getBoundingClientRect().top > innerHeight * 0.4) {
          gsap.set(inner, { y: 24, autoAlpha: 0 });
          ScrollTrigger.create({
            trigger: root.current,
            start: "top 40%",
            once: true,
            onEnter: () => gsap.to(inner, { y: 0, autoAlpha: 1, duration: 0.4, ease: reveal, clearProps: "transform,opacity,visibility" }),
          });
        }
      });
    },
    { scope: root },
  );

  // The sunrise (plan 9.2.5): seam A in reverse. The night fell from the arrow; the day breaks from the clock.
  // Once the clock has rolled to 7:00, the field's wipe circle grows from the stage clock and turns night to day
  // inside it (1.2 s, expo.inOut). The section's tokens switch halfway, and its text and line colours are
  // registered as animatable (globals.css), so they cross over during the second half instead of jumping.
  const field = useRef<FieldHandle | null>(null);
  const [phase, setPhase] = useState<"night" | "morning">(morning ? "morning" : "night");
  useEffect(() => {
    const h = field.current;
    if (!morning) {
      setPhase("night");
      if (!h) return;
      h.set({ wipe: null });
      if (reduced()) return void h.set({ day: 0 });
      const v = { d: h.mood.day };
      const tw = gsap.to(v, { d: 0, duration: 0.6, ease: move, onUpdate: () => h.set({ day: v.d }) });
      return () => void tw.kill();
    }
    if (!h || reduced() || h.mood.day >= 1) {
      h?.set({ day: 1, wipe: null });
      setPhase("morning");
      return;
    }
    const clockEl = root.current?.querySelector<HTMLElement>("[data-clock]");
    const centre = () => {
      const b = clockEl?.getBoundingClientRect();
      return b ? { x: b.left + b.width / 2, y: b.top + b.height / 2 } : { x: innerWidth / 2, y: innerHeight / 2 };
    };
    const v = { r: 0 };
    const tl = gsap.timeline({ delay: 1.0 });
    tl.to(v, {
      r: Math.hypot(innerWidth, innerHeight) * 1.1,
      duration: 1.2,
      ease: "expo.inOut",
      onUpdate: () => h.set({ wipe: { ...centre(), r: v.r, day: 1 } }),
    })
      .add(() => setPhase("morning"), 0.6)
      .add(() => h.set({ day: 1, wipe: null }));
    return () => {
      tl.kill();
    };
  }, [morning]);

  // On phones, follow the visitor's seat.
  useEffect(() => {
    if (seat === "nina" || seat === "omar") setView(seat);
  }, [seat]);

  const send = (e: React.FormEvent) => {
    e.preventDefault();
    const t = text.trim();
    if (!t || busy) return;
    setText("");
    onSay(t);
  };

  const composer = (who: "nina" | "omar") => {
    if (seat !== who) return null;
    if (!started) {
      return (
        <div className={s.composer}>
          <button type="button" className="pill pill-primary" onClick={() => onBeat(0)} disabled={busy}>
            Start as Nina
          </button>
        </div>
      );
    }
    const chip = next && (next.kind === "chip" || next.kind === "morning") && !morningPending ? next : null;
    return (
      <div className={s.composer}>
        {next?.kind === "sleep" && !morningPending && (
          <button type="button" className={`pill pill-primary ${s.sleepBtn}`} data-sleep-anchor="" onClick={() => onBeat(beat)} disabled={busy}>
            <Moon size={16} strokeWidth={1.75} aria-hidden="true" /> {next.label}
          </button>
        )}
        {chip && (
          <button type="button" className={s.chip} onClick={() => onBeat(beat)} disabled={busy}>
            {chip.label}
          </button>
        )}
        {morningPending && <p className={s.hint}>Omar decides. Pick an answer above.</p>}
        <form className={s.inputRow} onSubmit={send}>
          <label htmlFor={`say-${who}`} className="sr-only">
            Message your agent
          </label>
          <input
            id={`say-${who}`}
            ref={input}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={engineState === "loading" ? "Waking the engine..." : "Or type to your agent"}
            maxLength={600}
            autoComplete="off"
            disabled={busy}
          />
          <button type="submit" className={s.send} aria-label="Send" disabled={busy || !text.trim()}>
            <ArrowUp size={16} strokeWidth={2} />
          </button>
        </form>
      </div>
    );
  };

  const phone = (who: "nina" | "omar") => (
    <Phone
      person={byId[who]}
      msgs={night.phones[who] ?? []}
      awake={night.awake[who]}
      seat={seat === who && started}
      held={night.held[who] ?? []}
      time={night.time}
      t={night.t}
      pending={night.pending}
      busy={busy}
      delay={delay}
      onAnswer={onAnswer}
      pinged={night.pinged.includes(who)}
      onSource={setSource}
    >
      {composer(who)}
    </Phone>
  );

  // The phone being played is full size; the other one is paused (smaller, dimmer).
  const playing = started ? seat : "nina";
  const others = people.filter((p) => p.id !== "nina" && p.id !== "omar");
  const lastPing = [...others].reverse().find((p) => night.phones[p.id]?.at(-1)?.ping);

  return (
    <section id="mission" ref={root} className={s.mission} data-phase={phase} data-tone={phase === "morning" ? "light" : "dark"} aria-labelledby="mission-title">
      <FieldWindow
        mood="night"
        seed={2.3}
        className={s.field}
        onHandle={(h) => {
          field.current = h;
          if (h && morning) h.set({ day: 1, wipe: null });
        }}
      />
      <div className={s.marquee} aria-hidden="true">
        <div data-marquee="">
          {Array.from({ length: 3 }, (_, i) => (
            <span key={i}>Fix checkout before 9 AM&nbsp;&nbsp;</span>
          ))}
        </div>
      </div>
      <div className={s.inner} data-stage-in="">
      <div className={s.head}>
        <div>
          <h2 id="mission-title" className={s.title}>
            Fix checkout
            <span className={s.push}>before 9 AM</span>
          </h2>
          <p className={s.lede}>
            It&apos;s 1:07 AM and you&apos;re Nina. Find who wrote the payments code and get it fixed without waking anyone. Every message
            here comes from the real engine.
          </p>
        </div>
        <ol className={s.objectives} aria-label="Objectives">
          {OBJECTIVES.map((o) => (
            <li key={o} data-done={night.done[o] || undefined}>
              <span className={s.check} aria-hidden="true">
                <Check size={12} strokeWidth={2.5} />
              </span>
              {OBJECTIVE_TEXT[o]}
              <span className="sr-only">{night.done[o] ? " (done)" : ""}</span>
            </li>
          ))}
        </ol>
      </div>

      <div className={s.tabs} role="tablist" aria-label="Whose phone">
        {(["nina", "omar"] as const).map((w) => (
          <button key={w} role="tab" aria-selected={view === w} className={s.tab} onClick={() => setView(w)} type="button">
            {byId[w].name.split(" ")[0]}
            {seat === w && started ? " (you)" : ""}
          </button>
        ))}
      </div>

      <div className={s.stage} data-stage="" data-view={view} data-group={groupChat || undefined}>
        <Paused className={s.side} data-who="nina" paused={playing !== "nina"}>
          {phone("nina")}
        </Paused>

        <div className={s.center}>
          <Clock t={night.t} demo={demo} />
          <Network people={people} night={night} groupChat={groupChat} />
          <div className={s.counters}>
            <Counter label="Wake-ups" value={night.counters.woken} other={night.counters.chatWoken} pop />
            <Counter label="Pings to people" value={night.counters.pings} other={night.counters.chatPings} pop />
            <Counter label="Agent messages" value={night.counters.agentMsgs} />
          </div>
          <div className={s.captionRow} aria-live="polite">
            {caption ? (
              <p className={s.caption}>{caption}</p>
            ) : groupChat && night.chatWoken.length ? (
              <p className={s.caption} data-pop="">
                In a group chat, that message would have woken {night.chatWoken.map((id) => byId[id].name.split(" ")[0]).join(", ").replace(/, ([^,]+)$/, " and $1")}.
              </p>
            ) : lastPing && night.pinged.length ? (
              <p className={s.caption}>
                {lastPing.name.split(" ")[0]}&apos;s phone: {night.phones[lastPing.id].at(-1)!.text.split(". ")[0].replace(/\.$/, "")}.
              </p>
            ) : null}
          </div>
        </div>

        <Paused className={s.side} data-who="omar" paused={playing !== "omar"}>
          {phone("omar")}
        </Paused>
      </div>

      <div className={s.controls}>
        <label className={s.toggle}>
          <input type="checkbox" checked={groupChat} onChange={(e) => onGroupChat(e.target.checked)} />
          <span className={s.switch} aria-hidden="true" />
          Group chat mode
          <span className={s.toggleHint}>see what the same night costs in a group chat</span>
        </label>
        <span className={s.engine} data-state={engineState}>
          <i aria-hidden="true" />
          {engineState === "live"
            ? "Live: the real Python engine is running in your browser"
            : engineState === "loading"
              ? "Starting the Python engine in your browser"
              : engineState === "unavailable"
                ? "Recorded run (the live engine couldn't start here)"
                : "Recorded run of the real engine; it goes live when you leave the script"}
        </span>
        <button type="button" className="pill pill-ghost pill-small" onClick={onReset} disabled={busy || !started}>
          <RotateCcw size={14} strokeWidth={1.75} aria-hidden="true" /> Play again
        </button>
      </div>

      {notice && <p className={s.notice}>{notice}</p>}
      {resumed && !busy && (
        <p className={s.notice}>
          You&apos;re back where you left off.{" "}
          <button type="button" className={`link ${s.inlineBtn}`} onClick={onReset}>
            Start over
          </button>
        </p>
      )}

      {finished && (
        <EndCard
          fixedAt={night.commits[0]?.at ?? "7:00 AM"}
          counters={night.counters}
          onReset={onReset}
          onGroupChat={() => {
            onGroupChat(true);
            scrollToEl("[data-stage]", { offset: -96, duration: 1 });
          }}
        />
      )}
      </div>
      <SourceSheet source={source} files={scenario.workspaces} onClose={() => setSource(null)} />
    </section>
  );
}
