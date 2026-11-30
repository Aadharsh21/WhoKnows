"use client";

import { useEffect, useRef } from "react";

/**
 * The ring cursor's hints, on the normal cursor (Aadharsh, 2026-11-29: "remove the ring, but keep the features").
 * Over a zone marked data-cursor="Word" (the arrow, lyric lines, the attack deck), a small label sits beside the real
 * pointer and moves with it exactly, with no trailing and no blend mode. Mouse and trackpad only; it is decoration
 * (aria-hidden, no pointer events), since every zone is already a labelled link or button.
 */
export default function CursorHint() {
  const el = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const tag = el.current;
    if (!tag || !matchMedia("(hover: hover) and (pointer: fine)").matches) return;
    let raf = 0;
    let x = 0;
    let y = 0;
    let label = "";
    const paint = () => {
      raf = 0;
      if (!label) {
        delete tag.dataset.on;
        return;
      }
      if (tag.textContent !== label) tag.textContent = label;
      tag.style.transform = `translate3d(${x + 16}px, ${y + 18}px, 0)`;
      tag.dataset.on = "";
    };
    const move = (e: PointerEvent) => {
      x = e.clientX;
      y = e.clientY;
      label = ((e.target as Element | null)?.closest?.("[data-cursor]") as HTMLElement | null)?.dataset.cursor ?? "";
      if (!raf) raf = requestAnimationFrame(paint);
    };
    const leave = () => {
      label = "";
      if (!raf) raf = requestAnimationFrame(paint);
    };
    window.addEventListener("pointermove", move, { passive: true });
    document.documentElement.addEventListener("pointerleave", leave);
    window.addEventListener("scroll", leave, { passive: true });
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("pointermove", move);
      document.documentElement.removeEventListener("pointerleave", leave);
      window.removeEventListener("scroll", leave);
    };
  }, []);

  return <div ref={el} className="cursor-hint" aria-hidden="true" />;
}
