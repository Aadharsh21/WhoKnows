"use client";

import { useEffect, useRef } from "react";
import { gsap } from "@/lib/motion";
import { move, reveal } from "@/lib/ease";
import Wordmark, { type WordmarkHandle } from "./Wordmark";

/**
 * The opening (plan 9.2.5, beat 0), once per session; reduced motion and deep links skip it (the inline script in
 * layout.tsx decides before paint, so nothing flashes).
 *    0 ms        paper and grain, a clock at 00:00, three faint lines drifting: the paths messages will take
 *    0-1100 ms   the clock counts to 01:07, slowing into it
 *  600-1500 ms   "whoknows." assembles in the centre from scattered blocks
 * 1400-2100 ms   the paper lifts away from the bottom; the wordmark flies to its corner of the hero; the hero starts
 * Any key, click, wheel or touch jumps to the end. A failsafe ends it at 3.5 s. The arrow and the menu work as soon
 * as the paper starts to lift (the layer stops taking pointer events).
 */
export default function Preloader() {
  const el = useRef<HTMLDivElement>(null);
  const paper = useRef<HTMLDivElement>(null);
  const clock = useRef<HTMLSpanElement>(null);
  const mark = useRef<WordmarkHandle>(null);
  const flyer = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const root = document.documentElement;
    if (!root.classList.contains("preloading")) return;
    let finished = false;
    const done = () => {
      if (finished) return;
      finished = true;
      root.classList.remove("preloading");
      window.dispatchEvent(new Event("wk:lift"));
      window.dispatchEvent(new Event("wk:landed"));
    };
    try {
      sessionStorage.setItem("wk-seen", "1");
    } catch {
      /* private mode: it shows again next time, harmless */
    }

    const n = { m: 0 };
    const paint = () => {
      const m = Math.round(n.m);
      if (clock.current) clock.current.textContent = `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
    };
    const tl = gsap.timeline({ paused: true, onComplete: done });
    tl.to(n, { m: 67, duration: 1.1, ease: "expo.out", onUpdate: paint }, 0)
      .to(mark.current!.state, { scatter: 0, duration: 0.9, ease: "expo.out" }, 0.6)
      .add(() => {
        el.current!.style.pointerEvents = "none";
        window.dispatchEvent(new Event("wk:lift"));
      }, 1.4)
      .to(paper.current, { clipPath: "inset(0% 0% 100% 0%)", duration: 0.7, ease: move }, 1.4)
      .to(clock.current, { opacity: 0, duration: 0.3, ease: reveal }, 1.4)
      .add(() => fly(), 1.4);

    // The wordmark flies to the hero's corner mark, scaling to its size, then hands over to it.
    const fly = () => {
      const target = document.querySelector<HTMLElement>("[data-hero-mark] [data-wm-text]");
      const src = flyer.current?.querySelector<HTMLElement>("[data-wm-text]");
      if (!target || !src || !flyer.current || !target.getBoundingClientRect().width) {
        gsap.to(flyer.current, { opacity: 0, duration: 0.3 });
        return;
      }
      const a = src.getBoundingClientRect();
      const b = target.getBoundingClientRect();
      const s = b.height / a.height;
      gsap.to(flyer.current, {
        x: b.left - a.left,
        y: b.top - a.top,
        scale: s,
        transformOrigin: "0 0",
        duration: 0.6,
        ease: "expo.inOut",
        onComplete: () => {
          window.dispatchEvent(new Event("wk:landed"));
          gsap.to(flyer.current, { opacity: 0, duration: 0.15 });
        },
      });
    };

    const skip = () => {
      if (finished) return;
      tl.progress(1);
      done();
    };
    const opts = { passive: true, once: true } as const;
    window.addEventListener("keydown", skip, opts);
    window.addEventListener("pointerdown", skip, opts);
    window.addEventListener("wheel", skip, opts);
    window.addEventListener("touchstart", skip, opts);
    const failsafe = window.setTimeout(skip, 3500);
    (document.fonts?.ready ?? Promise.resolve()).then(() => tl.play());

    return () => {
      tl.kill();
      window.clearTimeout(failsafe);
      window.removeEventListener("keydown", skip);
      window.removeEventListener("pointerdown", skip);
      window.removeEventListener("wheel", skip);
      window.removeEventListener("touchstart", skip);
    };
  }, []);

  return (
    <div ref={el} className="preloader" aria-hidden="true">
      <div ref={paper} className="preloader-paper">
        <svg className="preloader-lines" viewBox="0 0 1440 900" preserveAspectRatio="none">
          <path d="M-40 640 C 260 520, 520 760, 820 600 S 1300 380, 1480 470" />
          <path d="M-40 300 C 320 360, 600 180, 900 300 S 1280 560, 1480 420" />
          <path d="M-40 790 C 380 820, 700 660, 1000 760 S 1300 860, 1480 780" />
        </svg>
        <span ref={clock} className="preloader-clock">
          00:00
        </span>
      </div>
      <div ref={flyer} className="preloader-mark">
        <Wordmark ref={mark} initial={1} />
      </div>
    </div>
  );
}
