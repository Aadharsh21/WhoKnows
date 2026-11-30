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

/** The smooth scroll's current velocity (px per frame), 0 without Lenis. Marquees tied to scroll read it. */
export const scrollVelocity = () => lenis?.velocity ?? 0;

export function reduced(): boolean {
  return typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/** GSAP's expo.inOut, for Lenis (plan 9.2.4: anchors and the menu scroll over 1.2 s with it). */
const expoInOut = (t: number) =>
  t <= 0 ? 0 : t >= 1 ? 1 : t < 0.5 ? Math.pow(2, 20 * t - 10) / 2 : (2 - Math.pow(2, -20 * t + 10)) / 2;

/** Smooth scroll to an element (Lenis when running, native otherwise). */
export function scrollToEl(el: Element | string, opts: { offset?: number; duration?: number; onComplete?: () => void } = {}) {
  const target = typeof el === "string" ? document.querySelector(el) : el;
  if (!target) return;
  if (lenis && !reduced()) {
    lenis.scrollTo(target as HTMLElement, { offset: opts.offset ?? 0, duration: opts.duration ?? 1.2, easing: expoInOut, onComplete: opts.onComplete });
  } else {
    const y = (target as HTMLElement).getBoundingClientRect().top + window.scrollY + (opts.offset ?? 0);
    window.scrollTo({ top: y, behavior: reduced() ? "auto" : "smooth" });
    opts.onComplete?.();
  }
}

export { gsap, ScrollTrigger, SplitText, Flip };
