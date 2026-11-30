"use client";

import { useRef } from "react";
import { useGSAP } from "@gsap/react";
import { ArrowRight } from "lucide-react";
import { gsap, SplitText, reduced } from "@/lib/motion";
import type { Tile } from "@/lib/tiles";
import TileView from "./Tile";
import s from "./Hero.module.css";

// Where each tile sits around the headline (left %, top %, width px, depth layer 1..3).
// The center stays clear, as in the reference: a loose ring of evidence around one question.
const PLACES: Record<Tile["kind"], { x: number; y: number; w: number; d: 1 | 2 | 3; m?: number }> = {
  clock: { x: 1.52, y: 2.99, w: 150, d: 2, m: 1 },
  person: { x: 17.12, y: 8.71, w: 178, d: 1, m: 2 },
  agent: { x: 35.45, y: 0.75, w: 184, d: 3 },
  asleep: { x: 53.64, y: 4.98, w: 128, d: 2, m: 3 },
  quote: { x: 68.33, y: 1.49, w: 196, d: 1 },
  conflict: { x: 86.36, y: 7.96, w: 170, d: 3 },
  held: { x: 4.39, y: 32.59, w: 160, d: 3, m: 4 },
  locked: { x: 1.06, y: 55.47, w: 140, d: 1 },
  ping: { x: 82.73, y: 32.59, w: 172, d: 2, m: 5 },
  diff: { x: 81.82, y: 55.22, w: 226, d: 3 },
  bands: { x: 1.52, y: 77.86, w: 178, d: 2 },
  receipt: { x: 19.85, y: 82.09, w: 204, d: 1, m: 6 },
  routed: { x: 42.88, y: 87.81, w: 176, d: 3 },
  approve: { x: 60.61, y: 82.34, w: 158, d: 2 },
  slot: { x: 85.61, y: 80.85, w: 150, d: 1 },
};

export default function Hero({
  tiles,
  fact,
  onStart,
}: {
  tiles: Tile[];
  fact: { chat: string; whoknows: string };
  onStart: (fromHero: HTMLElement | null) => void;
}) {
  const root = useRef<HTMLElement>(null);

  useGSAP(
    () => {
      const el = root.current!;
      const tileEls = gsap.utils.toArray<HTMLElement>("[data-tile]", el);
      const mm = gsap.matchMedia();

      mm.add("(prefers-reduced-motion: reduce)", () => {
        gsap.from([...tileEls, "[data-hero-copy] > *"], { opacity: 0, duration: 0.4, ease: "none" });
      });

      mm.add("(prefers-reduced-motion: no-preference)", () => {
        // Entrance, once: the headline rises out of its mask, then the night's pieces settle around it,
        // nearest first, like a constellation coming into focus.
        const split = SplitText.create("[data-hero-title]", { type: "lines", mask: "lines", linesClass: s.line });
        const rect = el.getBoundingClientRect();
        const cx = rect.width / 2;
        const cy = rect.height / 2;
        const byDistance = [...tileEls].sort((a, b) => {
          const ra = a.getBoundingClientRect();
          const rb = b.getBoundingClientRect();
          const da = Math.hypot(ra.left + ra.width / 2 - rect.left - cx, ra.top + ra.height / 2 - rect.top - cy);
          const db = Math.hypot(rb.left + rb.width / 2 - rect.left - cx, rb.top + rb.height / 2 - rect.top - cy);
          return da - db;
        });
        const tl = gsap.timeline({ defaults: { ease: "expo.out" } });
        tl.from("[data-hero-chip]", { y: 10, opacity: 0, duration: 0.6 }, 0)
          .from(split.lines, { yPercent: 110, duration: 0.9, stagger: 0.08 }, 0.05)
          .from("[data-hero-sub]", { y: 12, opacity: 0, duration: 0.7 }, 0.25)
          .from("[data-hero-cta]", { y: 12, opacity: 0, duration: 0.7 }, 0.32)
          .from(
            byDistance.map((t) => t.querySelector("[data-drift]")),
            { opacity: 0, scale: 0.96, y: 10, duration: 0.8, stagger: { each: 0.035, ease: "power1.in" } },
            0.2,
          );

        // Idle: each tile drifts a few pixels on its own slow loop.
        const drifts = tileEls.map((t, i) =>
          gsap.to(t.querySelector("[data-drift]"), {
            x: gsap.utils.random(-5, 5),
            y: gsap.utils.random(-8, 8),
            rotation: gsap.utils.random(-0.6, 0.6),
            duration: gsap.utils.random(8, 14),
            ease: "sine.inOut",
            yoyo: true,
            repeat: -1,
            delay: 1.2 + (i % 5) * 0.4,
          }),
        );

        // Pause the drift when the hero is off screen.
        const io = new IntersectionObserver(([e]) => drifts.forEach((d) => (e.isIntersecting ? d.resume() : d.pause())));
        io.observe(el);

        return () => {
          io.disconnect();
          split.revert();
        };
      });

      // Depth: tiles on three layers lean away from the cursor (pointer devices only).
      mm.add("(prefers-reduced-motion: no-preference) and (hover: hover) and (pointer: fine)", () => {
        const layers = [1, 2, 3].map((d) => {
          const els = tileEls.filter((t) => t.dataset.depth === String(d)).map((t) => t.querySelector("[data-depth-layer]"));
          return { d, x: gsap.quickTo(els, "x", { duration: 1.1, ease: "power3.out" }), y: gsap.quickTo(els, "y", { duration: 1.1, ease: "power3.out" }) };
        });
        const move = (e: PointerEvent) => {
          const r = el.getBoundingClientRect();
          const nx = (e.clientX - r.left) / r.width - 0.5;
          const ny = (e.clientY - r.top) / r.height - 0.5;
          layers.forEach(({ d, x, y }) => {
            x(-nx * d * 4);
            y(-ny * d * 4);
          });
        };
        el.addEventListener("pointermove", move);
        return () => el.removeEventListener("pointermove", move);
      });
    },
    { scope: root },
  );

  const start = () => {
    const el = root.current;
    if (el && !reduced()) {
      // The pieces of the night pour down into the stage below, nearest the button first.
      const tileEls = gsap.utils.toArray<HTMLElement>("[data-tile]", el);
      const r = el.getBoundingClientRect();
      gsap.to(
        tileEls.map((t) => t.querySelector("[data-drift]")),
        {
          y: (i, target: HTMLElement) => r.bottom - target.getBoundingClientRect().top + 80,
          x: (i, target: HTMLElement) => (r.left + r.width / 2 - (target.getBoundingClientRect().left + target.offsetWidth / 2)) * 0.55,
          scale: 0.7,
          opacity: 0,
          duration: 0.9,
          ease: "power3.in",
          stagger: { each: 0.025, from: "center" },
          onComplete: () => {
            gsap.set(tileEls.map((t) => t.querySelector("[data-drift]")), { clearProps: "opacity,scale,x,y" });
            gsap.from(tileEls.map((t) => t.querySelector("[data-drift]")), { opacity: 0, duration: 0.6, delay: 0.6 });
          },
        },
      );
    }
    onStart(el);
  };

  return (
    <section ref={root} className={s.hero} aria-labelledby="hero-title">
      <div className={s.field} aria-hidden="true">
        {tiles.map((t) => {
          const p = PLACES[t.kind];
          return (
            <div
              key={t.kind}
              data-tile=""
              data-depth={p.d}
              data-mobile={p.m ?? undefined}
              className={s.place}
              style={{ left: `${p.x}%`, top: `${p.y}%`, width: p.w, ["--m" as string]: p.m ?? 0 }}
            >
              <div data-depth-layer="">
                <div data-drift="" className={s.drift}>
                  <TileView tile={t} />
                </div>
              </div>
            </div>
          );
        })}
      </div>

      <div className={s.copy} data-hero-copy="">
        <a href="#numbers" className={s.chip} data-hero-chip="">
          <span>
            Group chat: <span className="num">{fact.chat}</span> night pings. WhoKnows: <span className="num">{fact.whoknows}</span>.
          </span>
          <ArrowRight size={14} strokeWidth={1.75} aria-hidden="true" />
        </a>
        <h1 id="hero-title" className={s.title} data-hero-title="">
          Your teammates&apos; agents <br className={s.br} />
          answer while they sleep
        </h1>
        <p className={s.sub} data-hero-sub="">
          Agents find who knows, quote the source, and hold everything until morning.
        </p>
        <div data-hero-cta="">
          <button type="button" className={`pill pill-primary ${s.cta}`} onClick={start}>
            Start the mission
          </button>
        </div>
      </div>
    </section>
  );
}
