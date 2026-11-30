"use client";

import { useRef, useState } from "react";
import { useGSAP } from "@gsap/react";
import { gsap, ScrollTrigger } from "@/lib/motion";
import type { Bench } from "@/lib/types";
import s from "./Numbers.module.css";

const ARMS = [
  { id: "group_chat", name: "Group chat" },
  { id: "best_guess", name: "Message your best guess" },
  { id: "whoknows", name: "WhoKnows" },
] as const;

const pct = (v: number) => `${Math.round(v * 1000) / 10}%`.replace(".0%", "%");
const n = (v: number) => v.toLocaleString("en-US");

export default function Numbers({ bench }: { bench: Bench }) {
  const root = useRef<HTMLElement>(null);
  const [hover, setHover] = useState<string | null>(null);
  const m = bench.main;
  const a = m.arms;
  const seeds = Array.isArray(bench.seeds) ? bench.seeds.length : Number(bench.seeds ?? 1);

  // Each row of people fills in once, when the chart first comes into view.
  useGSAP(
    () => {
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        const rows = gsap.utils.toArray<HTMLElement>("[data-row]");
        rows.forEach((row) => gsap.set(row.querySelectorAll("[data-person]"), { scale: 0.4, opacity: 0 }));
        ScrollTrigger.create({
          trigger: "[data-chart]",
          start: "top 75%",
          once: true,
          onEnter: () =>
            rows.forEach((row, i) =>
              gsap.to(row.querySelectorAll("[data-person]"), {
                scale: 1,
                opacity: 1,
                duration: 0.4,
                ease: "back.out(1.6)",
                stagger: { each: 0.018, ease: "power1.in" },
                delay: i * 0.12,
              }),
            ),
        });
      });
    },
    { scope: root },
  );

  return (
    <section id="numbers" ref={root} className={s.numbers} aria-labelledby="numbers-title">
      <div className="section-head">
        <h2 id="numbers-title" className="section-title">
          1,050 questions,
          <span className="push">three ways to ask</span>
        </h2>
        <p className="section-lede">
          A simulated {m.team}-person team over {m.weeks} weeks, averaged over {seeds} runs. The same questions go out three ways. Each dot is a person
          whose phone lights up for one question.
        </p>
      </div>

      <figure className={s.chart} data-chart="">
        <figcaption className="sr-only">People notified per question, by way of asking</figcaption>
        {ARMS.map((arm) => {
          const v = a[arm.id].notified_per_question;
          const whole = Math.floor(v);
          const part = v - whole;
          return (
            <div
              key={arm.id}
              className={s.row}
              data-row=""
              data-dim={(hover && hover !== arm.id) || undefined}
              onPointerEnter={() => setHover(arm.id)}
              onPointerLeave={() => setHover(null)}
              tabIndex={0}
              onFocus={() => setHover(arm.id)}
              onBlur={() => setHover(null)}
              aria-label={`${arm.name}: ${v} people notified per question`}
            >
              <span className={s.rowName}>{arm.name}</span>
              <span className={s.people} aria-hidden="true">
                {Array.from({ length: whole }, (_, i) => (
                  <i key={i} data-person="" />
                ))}
                {part > 0.05 && <i data-person="" data-part="" style={{ ["--part" as string]: part }} />}
              </span>
              <span className={`${s.rowValue} num`}>{v}</span>
              {hover === arm.id && (
                <span className={s.tip} role="tooltip">
                  {v} people notified per question, {n(a[arm.id].night_pings_per_week)} night pings a week
                </span>
              )}
            </div>
          );
        })}
        <p className={s.axis}>People notified per question (average)</p>
      </figure>

      <div className={s.tableWrap}>
        <table className={s.table}>
          <caption className="sr-only">The same three ways of asking, measured</caption>
          <thead>
            <tr>
              <th scope="col" />
              {ARMS.map((arm) => (
                <th key={arm.id} scope="col" data-us={arm.id === "whoknows" || undefined}>
                  {arm.name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row">Night pings in 5 weeks</th>
              {ARMS.map((arm) => (
                <td key={arm.id} className="num" data-us={arm.id === "whoknows" || undefined}>
                  {n(a[arm.id].night_pings)}
                </td>
              ))}
            </tr>
            <tr>
              <th scope="row">Minutes until 9 in 10 questions are answered</th>
              {ARMS.map((arm) => (
                <td key={arm.id} className="num" data-us={arm.id === "whoknows" || undefined}>
                  {a[arm.id].p90_minutes}
                </td>
              ))}
            </tr>
            <tr>
              <th scope="row">Answered on the spot</th>
              {ARMS.map((arm) => (
                <td key={arm.id} className="num" data-us={arm.id === "whoknows" || undefined}>
                  {pct(a[arm.id].answered_at_once)}
                </td>
              ))}
            </tr>
            <tr>
              <th scope="row">First person contacted knew the answer</th>
              {ARMS.map((arm) => (
                <td key={arm.id} className="num" data-us={arm.id === "whoknows" || undefined}>
                  {pct(a[arm.id].first_try)}
                </td>
              ))}
            </tr>
          </tbody>
        </table>
        <p className={s.honest}>
          WhoKnows isn&apos;t perfect: in {n(a.whoknows.fallbacks)} of {n(m.questions)} questions the agents couldn&apos;t find who knew, and the asker fell back to the
          group chat, night pings included.
        </p>
      </div>

      {bench.assumptions && (
        <details className={s.how}>
          <summary>How it was measured</summary>
          <ul>
            {bench.assumptions.map((x) => (
              <li key={x}>{x}</li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}
