"use client";

import { useLayoutEffect, useMemo, useRef, useState } from "react";
import { useGSAP } from "@gsap/react";
import { Moon } from "lucide-react";
import { Flip, gsap, ScrollTrigger, reduced } from "@/lib/motion";
import type { Recording, Scenario, Step } from "@/lib/types";
import s from "./Gallery.module.css";

type Cat = "who" | "notes" | "held" | "reached" | "decided" | "said";
type Item = { id: string; who: string; time: string; t: number; text: string; voice: "person" | "agent" | "decision"; cats: Cat[] };

const FILTERS: { id: Cat | "all"; label: string }[] = [
  { id: "all", label: "Everything" },
  { id: "who", label: "Found who knows" },
  { id: "notes", label: "Answered from notes" },
  { id: "held", label: "Held for the morning" },
  { id: "reached", label: "Reached a person" },
  { id: "decided", label: "Decided by a person" },
];

function itemsFrom(rec: Recording, sc: Scenario): Item[] {
  const first = (id: string) => sc.team.people.find((p) => p.id === id)?.name.split(" ")[0] ?? id;
  const items: Item[] = [];
  const seen = new Set<string>();
  rec.results.forEach((r, ri) => {
    const actor = rec.script[ri - 1]?.[0] === "play" ? rec.script[ri - 1][1] : r.seat;
    r.steps.forEach((st: Step, si) => {
      if (st.type === "phone") {
        const ph = st as Extract<Step, { type: "phone" }>;
        const key = `${ph.person}|${ph.text}`;
        if (seen.has(key)) return;
        seen.add(key);
        const cats: Cat[] = [];
        if (ph.sender === "person") cats.push("said");
        if (/owns the|changed .* (yesterday|today|tonight)/.test(ph.text)) cats.push("who");
        if (/own notes|quoted|docs\/|notes\//.test(ph.text) && ph.sender === "agent" && /"/.test(ph.text)) cats.push("notes");
        if (/will see it around|see both and pick|Nothing changes until/.test(ph.text)) cats.push("held");
        if (ph.sender === "agent" && ph.person !== actor) cats.push("reached");
        items.push({ id: `${ri}-${si}`, who: first(ph.person), time: ph.time, t: ph.t, text: ph.text, voice: ph.sender === "person" ? "person" : "agent", cats });
      } else if (st.type === "decision") {
        const d = st as Extract<Step, { type: "decision" }>;
        items.push({ id: `${ri}-${si}`, who: first(d.person), time: d.time, t: d.t, text: d.prompt, voice: "decision", cats: ["decided"] });
      }
    });
  });
  return items;
}

export default function Gallery({ recording, scenario }: { recording: Recording; scenario: Scenario }) {
  const root = useRef<HTMLElement>(null);
  const grid = useRef<HTMLUListElement>(null);
  const flipState = useRef<ReturnType<typeof Flip.getState> | null>(null);
  const [filter, setFilter] = useState<Cat | "all">("all");
  const items = useMemo(() => itemsFrom(recording, scenario), [recording, scenario]);
  const shown = filter === "all" ? items : items.filter((i) => i.cats.includes(filter));
  const counts = useMemo(
    () => Object.fromEntries(FILTERS.map((f) => [f.id, f.id === "all" ? items.length : items.filter((i) => i.cats.includes(f.id as Cat)).length])),
    [items],
  );

  // The wall comes in once, as one gesture, when it first scrolls into view.
  useGSAP(
    () => {
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        const tiles = gsap.utils.toArray<HTMLElement>("[data-g]");
        gsap.set(tiles, { opacity: 0, y: 16 });
        ScrollTrigger.batch(tiles, {
          start: "top 92%",
          once: true,
          onEnter: (batch) => gsap.to(batch, { opacity: 1, y: 0, duration: 0.7, ease: "expo.out", stagger: { each: 0.04, ease: "power1.in" } }),
        });
      });
    },
    { scope: root },
  );

  const pick = (id: Cat | "all") => {
    if (id === filter) return;
    if (grid.current && !reduced()) flipState.current = Flip.getState(grid.current.querySelectorAll("[data-g]"));
    setFilter(id);
  };

  // Filtering rearranges the wall: tiles that stay glide to their new places, new ones fade in, gone ones fade out.
  useLayoutEffect(() => {
    const state = flipState.current;
    if (!state || !grid.current) return;
    flipState.current = null;
    // Tiles that never scrolled into view are still hidden by the entrance; show them before rearranging.
    ScrollTrigger.getAll().forEach((st) => st.vars.once && st.trigger && grid.current?.contains(st.trigger as Node) && st.kill());
    gsap.set(grid.current.querySelectorAll("[data-g]"), { opacity: 1, y: 0 });
    Flip.from(state, {
      targets: grid.current.querySelectorAll("[data-g]"),
      duration: 0.55,
      ease: "power3.inOut",
      absolute: false,
      onEnter: (els) => gsap.fromTo(els, { opacity: 0, scale: 0.96 }, { opacity: 1, scale: 1, duration: 0.4, ease: "power2.out" }),
      onLeave: (els) => gsap.to(els, { opacity: 0, duration: 0.2 }),
    });
  }, [filter]);

  return (
    <section id="night" ref={root} className={s.gallery} aria-labelledby="night-title">
      <div className={s.head}>
        <h2 id="night-title" className="section-title">
          The whole night, every message
        </h2>
        <p className="section-lede">
          Everything that landed on someone&apos;s phone from 1:07 to 7:50 AM, straight from the engine&apos;s recording. Most of the night&apos;s work never reached a person at
          all.
        </p>
      </div>

      <div className={s.filters} role="group" aria-label="Filter the night">
        {FILTERS.map((f) => (
          <button key={f.id} type="button" className={s.filter} aria-pressed={filter === f.id} onClick={() => pick(f.id)}>
            {f.label}
            <span className="num">{counts[f.id]}</span>
          </button>
        ))}
      </div>

      <ul className={s.wall} ref={grid}>
        {shown.map((i) => (
          <li
            key={i.id}
            data-g=""
            data-flip-id={i.id}
            className={s.tile}
            data-voice={i.voice}
            data-reached={i.cats.includes("reached") || undefined}
          >
            <span className={s.meta}>
              {i.voice === "agent" ? `To ${i.who}` : i.voice === "decision" ? `${i.who} decides` : i.who}, {i.time}
              {i.t < 420 && i.t > 0 && i.voice !== "person" && <Moon size={11} strokeWidth={1.75} aria-label="at night" />}
            </span>
            <p className={s.text}>{i.text}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}
