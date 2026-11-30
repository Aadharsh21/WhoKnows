"use client";

import { useEffect, useRef, useState } from "react";
import { useGSAP } from "@gsap/react";
import { gsap, ScrollTrigger, reduced } from "@/lib/motion";
import type { Bench } from "@/lib/types";
import s from "./Numbers.module.css";

const ARMS = [
  { id: "group_chat", name: "Group chat" },
  { id: "best_guess", name: "Message your best guess" },
  { id: "whoknows", name: "WhoKnows" },
] as const;

/** Scroll depth of each block (9.2.5, beat 4): group chat left at 0.3, best guess right at -0.2, WhoKnows left at 0.15. */
const DEPTH = [0.3, -0.2, 0.15];

const pct = (v: number) => `${Math.round(v * 1000) / 10}%`.replace(".0%", "%");
const n = (v: number) => v.toLocaleString("en-US");

export default function Numbers({ bench }: { bench: Bench }) {
  const root = useRef<HTMLElement>(null);
  const [hover, setHover] = useState<string | null>(null);
  const m = bench.main;
  const a = m.arms;
  const seeds = Array.isArray(bench.seeds) ? bench.seeds.length : Number(bench.seeds ?? 1);

  // Each block's people fill in once, when that block comes into view (scale 0.4 to 1, back.out).
  useGSAP(
    () => {
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        gsap.utils.toArray<HTMLElement>("[data-row]").forEach((row) => {
          const dots = row.querySelectorAll("[data-person]");
          gsap.set(dots, { scale: 0.4, opacity: 0 });
          ScrollTrigger.create({
            trigger: row,
            start: "top 80%",
            once: true,
            onEnter: () => gsap.to(dots, { scale: 1, opacity: 1, duration: 0.4, ease: "back.out(1.6)", stagger: { each: 0.018, ease: "power1.in" } }),
          });
        });
      });
    },
    { scope: root },
  );

  // Seam C (plan 9.2.5): the end of this section holds still (sticky, bottom-aligned) for 30vh while Break it rises
  // over it as a night sheet. As it rises, the held frame steps back: it scales to 0.94 (0.97 on phones) about the
  // middle of what is on screen, its corners round to 28px, and a veil darkens it. Scrolling back puts it away.
  const frame = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = frame.current;
    if (!el) return;
    const place = () => {
      el.style.top = `${Math.min(0, innerHeight - el.offsetHeight)}px`;
      el.style.transformOrigin = `50% ${Math.max(0, el.offsetHeight - innerHeight / 2)}px`;
    };
    place();
    const ro = new ResizeObserver(place);
    ro.observe(el);
    window.addEventListener("resize", place);
    if (reduced()) return () => {
      ro.disconnect();
      window.removeEventListener("resize", place);
    };
    const sheet = document.getElementById("break");
    const small = innerWidth < 768;
    const tw = gsap.fromTo(
      el,
      { scale: 1, borderRadius: 0, "--veil": 0 },
      {
        scale: small ? 0.97 : 0.94,
        borderRadius: 28,
        "--veil": 0.35,
        ease: "none",
        scrollTrigger: { trigger: sheet, start: "top bottom", end: "top top", scrub: 0.6, invalidateOnRefresh: true },
      },
    );
    return () => {
      tw.scrollTrigger?.kill();
      tw.kill();
      ro.disconnect();
      window.removeEventListener("resize", place);
    };
  }, []);

  return (
    <section id="numbers" ref={root} className={s.numbers} aria-labelledby="numbers-title">
      <div ref={frame} className={s.frame} data-tone="light">
      <i className={s.veil} aria-hidden="true" />
      <div className={s.inner}>
      <div className="section-head">
        <h2 id="numbers-title" className="section-title" data-reveal="">
          1,050 questions,
          <span className="push">three ways to ask</span>
        </h2>
        <p className="section-lede">
          A simulated {m.team}-person team over {m.weeks} weeks, averaged over {seeds} runs. The same questions go out three ways. Each dot is a person
          whose phone lights up for one question.
        </p>
      </div>

      {/* The three ways of asking as staggered blocks, like selectedbase's portraits: each on its own depth. */}
      <figure className={s.chart} data-chart="">
        <figcaption className="sr-only">People notified per question, by way of asking</figcaption>
        {ARMS.map((arm, i) => {
          const v = a[arm.id].notified_per_question;
          const whole = Math.floor(v);
          const part = v - whole;
          return (
            <div
              key={arm.id}
              className={s.block}
              data-i={i}
              data-depth={DEPTH[i]}
              data-row=""
              data-dim={(hover && hover !== arm.id) || undefined}
              onPointerEnter={() => setHover(arm.id)}
              onPointerLeave={() => setHover(null)}
              tabIndex={0}
              onFocus={() => setHover(arm.id)}
              onBlur={() => setHover(null)}
              aria-label={`${arm.name}: ${v} people notified per question`}
            >
              <span className={s.people} aria-hidden="true">
                {Array.from({ length: whole }, (_, k) => (
                  <i key={k} data-person="" />
                ))}
                {part > 0.05 && <i data-person="" data-part="" style={{ ["--part" as string]: part }} />}
              </span>
              <span className={s.blockName}>{arm.name}</span>
              <span className={s.blockValue}>
                <span className="num">{v}</span> people notified per question
              </span>
              {hover === arm.id && (
                <span className={s.tip} role="tooltip">
                  {n(a[arm.id].night_pings_per_week)} night pings a week
                </span>
              )}
            </div>
          );
        })}
      </figure>

      <div className={s.tableWrap} tabIndex={0} role="region" aria-label="The three ways of asking, measured">
        <table className={s.table}>
          <caption className="sr-only">The same three ways of asking, measured</caption>
          <thead>
            <tr>
              <th scope="col">
                <span className="sr-only">Measure</span>
              </th>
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
      </div>
      </div>
      <div className={s.hold} aria-hidden="true" />
    </section>
  );
}
