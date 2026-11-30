"use client";

import { useEffect } from "react";
import { gsap, ScrollTrigger, reduced } from "@/lib/motion";

/**
 * The page's two depth systems (plan 9.2.4, point 2), built once for every section.
 *
 * Scroll depth: any element with data-depth="0.2" drifts against the scroll at that speed,
 * y = (progress - 0.5) * depth * 100vh, clamped to 80px. Halved under 768px, off for reduced motion.
 * Body text never gets depth; only grounds, display lines and staggered blocks.
 *
 * Cursor depth (pointer: fine only): elements with data-lean="1|2|3" shift 4, 8 or 12px against the cursor
 * with a 0.08 lerp. Only marks, hairlines and the field lean, never text.
 */
export default function Depth() {
  useEffect(() => {
    if (reduced()) return;
    const triggers: ScrollTrigger[] = [];

    const build = () => {
      triggers.splice(0).forEach((t) => t.kill());
      const half = innerWidth < 768 ? 0.5 : 1;
      document.querySelectorAll<HTMLElement>("[data-depth]").forEach((el) => {
        const depth = Number(el.dataset.depth) * half;
        if (!depth) return;
        const setY = gsap.quickSetter(el, "y", "px") as (v: number) => void;
        triggers.push(
          ScrollTrigger.create({
            trigger: el,
            start: "top bottom",
            end: "bottom top",
            onUpdate: (st) => setY(Math.max(-80, Math.min(80, (st.progress - 0.5) * depth * innerHeight))),
          }),
        );
      });
    };
    build();
    // Sections mount their depth elements at different times; rebuild when the DOM settles or the width changes.
    let timer = 0;
    const rebuild = () => {
      clearTimeout(timer);
      timer = window.setTimeout(() => {
        build();
        ScrollTrigger.refresh();
      }, 200);
    };
    const mo = new MutationObserver((records) => {
      if (records.some((r) => r.type === "attributes" || [...r.addedNodes].some((n) => n instanceof HTMLElement && (n.hasAttribute("data-depth") || n.querySelector("[data-depth]"))))) rebuild();
    });
    mo.observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ["data-depth"] });
    window.addEventListener("resize", rebuild);

    // Cursor depth.
    const fine = matchMedia("(hover: hover) and (pointer: fine)").matches;
    let tick: (() => void) | null = null;
    let move: ((e: PointerEvent) => void) | null = null;
    if (fine) {
      const target = { x: 0, y: 0 };
      const now = { x: 0, y: 0 };
      move = (e: PointerEvent) => {
        target.x = e.clientX / innerWidth - 0.5;
        target.y = e.clientY / innerHeight - 0.5;
      };
      let leaners: HTMLElement[] = [];
      let found = 0;
      tick = () => {
        now.x += (target.x - now.x) * 0.08;
        now.y += (target.y - now.y) * 0.08;
        if (Math.abs(target.x - now.x) < 0.0005 && Math.abs(target.y - now.y) < 0.0005) return;
        // look the elements up once a second at most, not every frame
        const t = performance.now();
        if (t - found > 1000) {
          leaners = [...document.querySelectorAll<HTMLElement>("[data-lean]")];
          found = t;
        }
        leaners.forEach((el) => {
          const px = 4 * Number(el.dataset.lean || 1);
          el.style.translate = `${(-now.x * 2 * px).toFixed(2)}px ${(-now.y * 2 * px).toFixed(2)}px`;
        });
      };
      window.addEventListener("pointermove", move, { passive: true });
      gsap.ticker.add(tick);
    }

    return () => {
      triggers.forEach((t) => t.kill());
      mo.disconnect();
      clearTimeout(timer);
      window.removeEventListener("resize", rebuild);
      if (move) window.removeEventListener("pointermove", move);
      if (tick) gsap.ticker.remove(tick);
    };
  }, []);
  return null;
}
