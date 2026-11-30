"use client";

import { useEffect, useRef } from "react";
import { gsap, reduced } from "@/lib/motion";

/** A short count from 0000 to 0100 while the fonts settle, then the page is uncovered from the bottom up.
 *  Once per session. An inline script adds html.preloading before paint, so nothing flashes. */
export default function Preloader() {
  const el = useRef<HTMLDivElement>(null);
  const num = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    const root = document.documentElement;
    if (!root.classList.contains("preloading")) return;
    const done = () => root.classList.remove("preloading");
    if (reduced()) {
      done();
      return;
    }
    const n = { v: 0 };
    const fonts = document.fonts?.ready ?? Promise.resolve();
    const tl = gsap.timeline({ paused: true });
    tl.to(n, {
      v: 100,
      duration: 0.9,
      ease: "power2.inOut",
      onUpdate: () => {
        if (num.current) num.current.textContent = String(Math.round(n.v)).padStart(4, "0");
      },
    }).to(el.current, { clipPath: "inset(0 0 100% 0)", duration: 0.7, ease: "expo.inOut", onComplete: done });
    fonts.then(() => tl.play());
    const failsafe = window.setTimeout(done, 3500);
    try {
      sessionStorage.setItem("wk-seen", "1");
    } catch {
      /* private mode: show it again next time, harmless */
    }
    return () => {
      tl.kill();
      window.clearTimeout(failsafe);
    };
  }, []);

  return (
    <div ref={el} className="preloader" aria-hidden="true">
      <span ref={num}>0000</span>
    </div>
  );
}
