"use client";

// One place that registers GSAP plugins and holds the page's Lenis instance.
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { SplitText } from "gsap/SplitText";
import { Flip } from "gsap/Flip";
import { MotionPathPlugin } from "gsap/MotionPathPlugin";
import type Lenis from "lenis";

if (typeof window !== "undefined") {
  gsap.registerPlugin(ScrollTrigger, SplitText, Flip, MotionPathPlugin);
}

let lenis: Lenis | null = null;
export const setLenis = (l: Lenis | null) => {
  lenis = l;
};

export function reduced(): boolean {
  return typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/** Smooth scroll to an element (Lenis when running, native otherwise). */
export function scrollToEl(el: Element | string, opts: { offset?: number; duration?: number } = {}) {
  const target = typeof el === "string" ? document.querySelector(el) : el;
  if (!target) return;
  if (lenis && !reduced()) {
    lenis.scrollTo(target as HTMLElement, { offset: opts.offset ?? 0, duration: opts.duration ?? 1.1, easing: (t) => 1 - Math.pow(1 - t, 4) });
  } else {
    const y = (target as HTMLElement).getBoundingClientRect().top + window.scrollY + (opts.offset ?? 0);
    window.scrollTo({ top: y, behavior: reduced() ? "auto" : "smooth" });
  }
}

export { gsap, ScrollTrigger, SplitText, Flip };
