"use client";

import { useEffect } from "react";
import { gsap, ScrollTrigger, SplitText, reduced } from "@/lib/motion";
import { reveal, T } from "@/lib/ease";

/**
 * The site's one scroll reveal (plan 9.2.4, point 8): section titles marked data-reveal rise line by line out of a
 * mask, 800 ms --ease-reveal, 70 ms per line, once, when they reach 80% of the viewport. The lede beside a title
 * fades in with its last line. Nothing else fades in on scroll. The split is undone when the reveal ends, so React
 * owns plain text again (the lyrics title changes its words). Reduced motion: titles are simply there.
 */
export default function Reveal() {
  useEffect(() => {
    if (reduced()) return;
    const made: { st: ScrollTrigger; split: SplitText; tl?: gsap.core.Timeline }[] = [];
    let raf = requestAnimationFrame(() => {
      raf = 0;
      document.querySelectorAll<HTMLElement>("[data-reveal]").forEach((el) => {
        if (el.getBoundingClientRect().top < innerHeight * 0.8) return; // already on screen: leave it be
        const split = SplitText.create(el, { type: "lines", mask: "lines", aria: "none" });
        const lede = el.closest(".section-head")?.querySelector<HTMLElement>(".section-lede");
        gsap.set(split.lines, { yPercent: 100 });
        if (lede) gsap.set(lede, { opacity: 0 });
        const item: (typeof made)[number] = {
          split,
          st: ScrollTrigger.create({
            trigger: el,
            start: "top 80%",
            once: true,
            onEnter: () => {
              const n = split.lines.length;
              item.tl = gsap
                .timeline({ onComplete: () => split.revert() })
                .to(split.lines, { yPercent: 0, duration: T.reveal, ease: reveal, stagger: T.line });
              if (lede) item.tl.to(lede, { opacity: 1, duration: T.reveal, ease: reveal, clearProps: "opacity" }, (n - 1) * T.line);
            },
          }),
        };
        made.push(item);
      });
    });
    return () => {
      if (raf) cancelAnimationFrame(raf);
      made.forEach(({ st, split, tl }) => {
        st.kill();
        tl?.kill();
        split.revert();
      });
    };
  }, []);
  return null;
}
