"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Pause, Play } from "lucide-react";
import { gsap, reduced } from "@/lib/motion";
import { Spring, SPRINGS } from "@/lib/spring";
import type { FieldHandle } from "@/lib/field";
import FieldWindow from "./FieldWindow";
import type { Recording, Scenario, Step } from "@/lib/types";
import s from "./Lyrics.module.css";

type Line = { id: string; who: string; to?: string; time: string; t: number; text: string; voice: "person" | "agent" | "decision"; reached: boolean };

const STEP_MS = 2600;

/** Every message that landed on a phone, in order, straight from the engine's recording. */
function linesFrom(rec: Recording, sc: Scenario): Line[] {
  const first = (id: string) => sc.team.people.find((p) => p.id === id)?.name.split(" ")[0] ?? id;
  const out: Line[] = [];
  const seen = new Set<string>();
  rec.results.forEach((r, ri) => {
    const call = rec.script[ri - 1];
    const actor = call?.[0] === "play" ? call[1] : r.seat;
    r.steps.forEach((st: Step, si) => {
      if (st.type === "phone") {
        const ph = st as Extract<Step, { type: "phone" }>;
        const key = `${ph.person}|${ph.text}`;
        if (seen.has(key)) return;
        seen.add(key);
        const person = ph.sender === "person";
        out.push({
          id: `${ri}-${si}`,
          who: first(ph.person),
          time: ph.time,
          t: ph.t,
          text: ph.text,
          voice: person ? "person" : "agent",
          reached: !person && ph.person !== actor,
        });
      } else if (st.type === "decision") {
        const d = st as Extract<Step, { type: "decision" }>;
        out.push({ id: `${ri}-${si}`, who: first(d.person), time: d.time, t: d.t, text: d.prompt, voice: "decision", reached: false });
      }
    });
  });
  return out;
}

const short = (text: string) => {
  const flat = text.replace(/\n- /g, " ").replace(/\s+/g, " ").trim();
  if (flat.length <= 150) return flat;
  const cut = flat.slice(0, 150);
  return cut.slice(0, cut.lastIndexOf(" ")) + "...";
};

export default function Lyrics({ recording, scenario, mine: own }: { recording: Recording; scenario: Scenario; mine?: Recording | null }) {
  // The visitor's own night once it has something to show; until then, the whole recorded night.
  const ownLines = useMemo(() => (own ? linesFrom(own, scenario) : []), [own, scenario]);
  const recorded = useMemo(() => linesFrom(recording, scenario), [recording, scenario]);
  const mine = ownLines.length > 1;
  const all = mine ? ownLines : recorded;
  const [onlyReached, setOnlyReached] = useState(false);
  const lines = useMemo(() => (onlyReached ? all.filter((l) => l.reached) : all), [all, onlyReached]);
  const [active, setActive] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [inView, setInView] = useState(false);
  const root = useRef<HTMLElement>(null);
  const view = useRef<HTMLDivElement>(null);
  const list = useRef<HTMLOListElement>(null);
  const touched = useRef(false);
  const cur = lines[Math.min(active, lines.length - 1)];

  // Play like synced lyrics: one line every few seconds while the section is on screen.
  useEffect(() => {
    const el = root.current;
    if (!el) return;
    const io = new IntersectionObserver(([e]) => setInView(e.isIntersecting), { threshold: 0.35 });
    io.observe(el);
    return () => io.disconnect();
  }, []);
  useEffect(() => {
    if (inView && !touched.current && !reduced()) setPlaying(true);
    if (!inView) setPlaying(false);
  }, [inView]);
  useEffect(() => {
    if (!playing) return;
    const id = window.setInterval(() => {
      setActive((a) => {
        if (a >= lines.length - 1) {
          setPlaying(false);
          return a;
        }
        return a + 1;
      });
    }, STEP_MS);
    return () => window.clearInterval(id);
  }, [playing, lines.length]);

  // Move the column so the current line sits a third of the way down. Lines below follow a beat later,
  // so the column moves like a wave rather than a block; the current line sharpens, the rest go soft.
  const layout = useCallback(
    (instant = false) => {
      const ol = list.current;
      const vp = view.current;
      if (!ol || !vp) return;
      const items = [...ol.children] as HTMLElement[];
      const target = items[active];
      if (!target) return;
      const anchor = vp.clientHeight * 0.32;
      const shift = anchor - target.offsetTop;
      const calm = instant || reduced();
      items.forEach((item, i) => {
        const d = Math.abs(i - active);
        gsap.to(item, {
          y: shift,
          opacity: i === active ? 1 : Math.max(0.16, 0.42 - d * 0.06),
          filter: calm ? "blur(0px)" : `blur(${i === active ? 0 : Math.min(4, 1 + d * 0.8)}px)`,
          scale: i === active ? 1 : 0.97,
          duration: calm ? 0 : 0.9,
          ease: "expo.out",
          delay: calm ? 0 : Math.max(0, i - active + 1) * 0.035,
          overwrite: "auto",
        });
      });
    },
    [active],
  );
  useEffect(() => layout(), [layout]);
  useEffect(() => {
    const on = () => layout(true);
    window.addEventListener("resize", on);
    return () => window.removeEventListener("resize", on);
  }, [layout]);
  useEffect(() => {
    setActive(0);
    requestAnimationFrame(() => layout(true));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [onlyReached]);

  // Seeking or stepping by hand pauses autoplay for 4 s, then it carries on (Apple Music). Pausing with the
  // button is a choice, so that one stays paused.
  const resume = useRef(0);
  const holdThenResume = () => {
    setPlaying(false);
    window.clearTimeout(resume.current);
    resume.current = window.setTimeout(() => {
      if (!touched.current && !reduced()) setPlaying(true);
    }, 4000);
  };
  useEffect(() => () => window.clearTimeout(resume.current), []);
  const seek = (i: number) => {
    setActive(Math.max(0, Math.min(lines.length - 1, i)));
    holdThenResume();
  };

  // Keys, while focus is in this section: Space plays or pauses, Up and Down step.
  const onKey = (e: React.KeyboardEvent) => {
    const onButton = (e.target as HTMLElement).closest("button");
    if (e.key === " " && !onButton) {
      e.preventDefault();
      touched.current = true;
      setPlaying((p) => !p);
    } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      seek(active + (e.key === "ArrowDown" ? 1 : -1));
    }
  };

  // The glow behind the paper warms with the time of the line being played: deep blue at 1 AM, warm by 7 AM.
  const glow = useRef<FieldHandle | null>(null);
  useEffect(() => {
    const h = glow.current;
    if (!h || !cur) return;
    const target = 1 - 0.625 * Math.max(0, Math.min(1, (cur.t - 67) / (420 - 67)));
    if (reduced()) return void h.set({ tint: target });
    const v = { x: h.mood.tint ?? 1 };
    const tw = gsap.to(v, { x: target, duration: 1.2, ease: "power2.inOut", onUpdate: () => h.set({ tint: v.x }) });
    return () => void tw.kill();
  }, [cur]);

  // Paused things get smaller: the clock springs down to 0.9 while the night is paused.
  const clockBox = useRef<HTMLDivElement>(null);
  const clockSpring = useRef<Spring | null>(null);
  useEffect(() => {
    const el = clockBox.current;
    if (!el) return;
    clockSpring.current ??= new Spring(0.9, (v) => (el.style.scale = String(v)), SPRINGS.ui);
    if (reduced()) clockSpring.current.set(playing ? 1 : 0.9);
    else clockSpring.current.to(playing ? 1 : 0.9);
  }, [playing]);
  useEffect(() => () => clockSpring.current?.stop(), []);

  return (
    <section id="night" ref={root} className={s.lyrics} aria-labelledby="night-title" onKeyDown={onKey}>
      <FieldWindow
        mood="glow"
        seed={5.1}
        className={s.glow}
        onHandle={(h) => {
          glow.current = h;
        }}
      />
      <div className={s.inner}>
        <div className={s.side}>
          <h2 id="night-title" className={s.title} data-reveal="">
            {mine ? "Your night," : "The whole night,"}
            <span className={s.push}>line by line</span>
          </h2>
          <div className={s.now} aria-live="polite">
            <div ref={clockBox} className={s.clockBox}>
              <span className={s.clock}>{cur?.time ?? ""}</span>
            </div>
            {/* selectedbase's autoplay line: fills over each line's 2.6 s, and stops while paused */}
            <span className={s.progress} aria-hidden="true">
              <i key={`${active}-${lines.length}`} data-playing={playing || undefined} />
            </span>
            <span className={s.whom}>
              {cur ? (cur.voice === "person" ? `${cur.who} types` : cur.voice === "decision" ? `${cur.who} decides` : `To ${cur.who}'s phone`) : ""}
            </span>
          </div>
          <div className={s.controls}>
            <button
              type="button"
              className="pill pill-primary pill-small"
              onClick={() => {
                touched.current = true;
                if (active >= lines.length - 1) setActive(0);
                setPlaying((p) => !p);
              }}
            >
              {playing ? <Pause size={14} strokeWidth={2} aria-hidden="true" /> : <Play size={14} strokeWidth={2} aria-hidden="true" />}
              {playing ? "Pause" : active >= lines.length - 1 ? "Play again" : "Play"}
            </button>
            <button type="button" className={s.toggle} aria-pressed={onlyReached} onClick={() => setOnlyReached((o) => !o)}>
              Only what reached a person
            </button>
          </div>
          <p className={s.count}>
            <span className="num">{all.filter((l) => l.reached).length}</span> of <span className="num">{all.length}</span> messages reached someone&apos;s phone
            unasked. The agents handled the rest.
          </p>
        </div>

        <div ref={view} className={s.view}>
          <ol ref={list} className={s.list}>
            {lines.map((l, i) => (
              <li key={l.id} className={s.line} data-voice={l.voice} data-reached={l.reached || undefined} aria-current={i === active ? "true" : undefined}>
                <button type="button" onClick={() => seek(i)} className={s.lineBtn} data-cursor="Seek">
                  <span className={s.meta}>
                    {l.voice === "person" ? l.who : l.voice === "decision" ? `${l.who} decides` : `To ${l.who}`}, {l.time}
                    {l.reached && <b className={s.reachedTag}>reached a person</b>}
                  </span>
                  <span className={s.text}>{short(l.text)}</span>
                </button>
              </li>
            ))}
          </ol>
        </div>
      </div>
    </section>
  );
}
