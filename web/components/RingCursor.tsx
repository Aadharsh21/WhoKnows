"use client";

import { useEffect, useRef } from "react";
import { gsap, reduced } from "@/lib/motion";

/**
 * A small ring that trails the pointer (plan 9.2.6), pointer: fine only. Over a zone marked data-cursor="Word" it
 * grows to 64px and shows that word. The system cursor stays visible everywhere, so clicks never feel late: the ring
 * is decoration (aria-hidden, difference blend, no pointer events).
 */
export default function RingCursor() {
  const el = useRef<HTMLDivElement>(null);
  const word = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    const ring = el.current;
    if (!ring || reduced() || !matchMedia("(hover: hover) and (pointer: fine)").matches) return;
    const target = { x: -100, y: -100 };
    const now = { x: -100, y: -100 };
    let shown = false;
    const move = (e: PointerEvent) => {
      target.x = e.clientX;
      target.y = e.clientY;
      if (!shown) {
        shown = true;
        now.x = target.x;
        now.y = target.y;
        ring.dataset.on = "";
      }
      const zone = (e.target as Element | null)?.closest?.("[data-cursor]") as HTMLElement | null;
      const label = zone?.dataset.cursor ?? "";
      if (label) {
        if (word.current && word.current.textContent !== label) word.current.textContent = label;
        ring.dataset.big = "";
      } else delete ring.dataset.big;
    };
    const leave = () => {
      shown = false;
      delete ring.dataset.on;
    };
    const tick = () => {
      now.x += (target.x - now.x) * 0.18;
      now.y += (target.y - now.y) * 0.18;
      ring.style.translate = `${now.x.toFixed(1)}px ${now.y.toFixed(1)}px`;
    };
    window.addEventListener("pointermove", move, { passive: true });
    document.documentElement.addEventListener("pointerleave", leave);
    gsap.ticker.add(tick);
    return () => {
      window.removeEventListener("pointermove", move);
      document.documentElement.removeEventListener("pointerleave", leave);
      gsap.ticker.remove(tick);
    };
  }, []);

  return (
    <div ref={el} className="ring-cursor" aria-hidden="true">
      <span ref={word} />
    </div>
  );
}
