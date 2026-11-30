"use client";

import { useRef } from "react";
import { useGSAP } from "@gsap/react";
import { gsap, ScrollTrigger, SplitText, reduced, scrollToEl } from "@/lib/motion";
import Iridescent from "./Iridescent";
import { REPO } from "./Header";
import s from "./Hero.module.css";

const TICKER = [
  "who knows the payments code?",
  "nobody gets woken",
  "every answer comes with its source",
  "held until 7:00 am",
  "sent only to the people it affects",
  "the real engine, running in your browser",
];

const HAIRLINES = [
  { href: "#mission", label: "Play the night" },
  { href: "#night", label: "Every message" },
  { href: "#numbers", label: "The numbers" },
  { href: "#break", label: "Break the gate" },
  { href: REPO, label: "Source code", out: true },
];

export default function Hero({ fact, onStart }: { fact: { chat: string; whoknows: string }; onStart: () => void }) {
  const root = useRef<HTMLElement>(null);
  const arrow = useRef<HTMLAnchorElement>(null);

  useGSAP(
    () => {
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        const one = SplitText.create("[data-line='1']", { type: "chars", mask: "chars" });
        const two = SplitText.create("[data-line='2']", { type: "chars", mask: "chars" });
        const delay = document.documentElement.classList.contains("preloading") ? 1.15 : 0.1;
        const tl = gsap.timeline({ delay, defaults: { ease: "expo.out" } });
        tl.from(one.chars, { yPercent: 105, duration: 1.1, stagger: 0.03 }, 0)
          .from(two.chars, { yPercent: 105, duration: 1.1, stagger: 0.03 }, 0.18)
          .from("[data-hair-line]", { scaleY: 0, transformOrigin: "top", duration: 1.2, stagger: 0.07, ease: "expo.inOut" }, 0.2)
          .from("[data-hair-label]", { y: 10, opacity: 0, duration: 0.8, stagger: 0.07 }, 0.5)
          .from("[data-plus]", { scale: 0, opacity: 0, duration: 0.5, stagger: { each: 0.04, from: "random" }, ease: "back.out(2)" }, 0.6)
          .from("[data-arrow-path]", { strokeDashoffset: 260, duration: 1.1, ease: "expo.inOut" }, 0.45)
          .from("[data-hero-sub], [data-ticker], [data-hero-mark]", { opacity: 0, duration: 0.9, ease: "power2.out" }, 0.5);

        // Depth: as the page scrolls away, the two lines and the field drift at different speeds.
        const st = { trigger: root.current, start: "top top", end: "bottom top", scrub: 0.6 };
        gsap.to("[data-line='1']", { yPercent: -60, ease: "none", scrollTrigger: st });
        gsap.to("[data-line='2']", { yPercent: -25, ease: "none", scrollTrigger: st });
        gsap.to("[data-field]", { yPercent: 18, scale: 1.08, ease: "none", scrollTrigger: st });
        return () => {
          one.revert();
          two.revert();
          ScrollTrigger.getAll().forEach((t) => t.trigger === root.current && t.kill());
        };
      });
    },
    { scope: root },
  );

  const start = (e: React.MouseEvent) => {
    e.preventDefault();
    const a = arrow.current;
    const cover = document.querySelector<HTMLElement>("[data-cover]");
    if (!a || !cover || reduced()) {
      scrollToEl("#mission", { duration: 1 });
      onStart();
      return;
    }
    // Like a player growing out of its bar: night spreads from the arrow, the page moves under it, then it lifts.
    const b = a.getBoundingClientRect();
    const x = b.left + b.width / 2;
    const y = b.top + b.height / 2;
    const r = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
    cover.hidden = false;
    gsap
      .timeline()
      .fromTo(cover, { clipPath: `circle(0px at ${x}px ${y}px)`, opacity: 1 }, { clipPath: `circle(${r}px at ${x}px ${y}px)`, duration: 0.8, ease: "expo.inOut" })
      .add(() => {
        const target = document.getElementById("mission");
        if (target) window.scrollTo({ top: target.getBoundingClientRect().top + scrollY, behavior: "instant" as ScrollBehavior });
        onStart();
      })
      .to(cover, { opacity: 0, duration: 0.6, ease: "power2.out", delay: 0.05 })
      .add(() => {
        cover.hidden = true;
      });
  };

  return (
    <section id="top" ref={root} className={s.hero} aria-labelledby="hero-title">
      <div className={s.field} data-field="">
        <Iridescent />
      </div>

      <div className={s.ticker} data-ticker="" aria-hidden="true">
        <div className={s.tickerTrack}>
          {[0, 1].map((k) => (
            <span key={k}>
              {TICKER.map((t) => (
                <span key={t} className={s.tick}>
                  {t}
                </span>
              ))}
            </span>
          ))}
        </div>
      </div>

      <div className={s.plus} aria-hidden="true">
        {Array.from({ length: 8 }, (_, i) => (
          <span key={i} data-plus="">
            +
          </span>
        ))}
      </div>

      <h1 id="hero-title" className={s.title}>
        <span className={s.line1} data-line="1">
          At 1:07 AM,
        </span>
        <span className={s.line2} data-line="2">
          who knows?
        </span>
      </h1>

      <nav className={s.hairlines} aria-label="On this page">
        {HAIRLINES.map((h, i) => (
          <a
            key={h.href}
            href={h.href}
            className={s.hair}
            style={{ ["--i" as string]: i }}
            onClick={(e) => {
              if (h.out) return;
              e.preventDefault();
              scrollToEl(h.href, { duration: 1.2 });
            }}
            {...(h.out ? { target: "_blank", rel: "noreferrer" } : {})}
          >
            <span className={s.hairLabel} data-hair-label="">
              {h.label}
            </span>
            <i className={s.hairLine} data-hair-line="" aria-hidden="true" />
          </a>
        ))}
      </nav>

      <div className={s.action}>
        <p className={s.sub} data-hero-sub="">
          Your teammates&apos; agents answer for them while they sleep.
        </p>
        <a ref={arrow} href="#mission" className={s.arrow} onClick={start}>
          <svg viewBox="0 0 100 100" aria-hidden="true">
            <path data-arrow-path="" d="M14 86 L86 14 M34 14 H86 V66" />
          </svg>
          <span>Start the mission</span>
        </a>
        <p className={s.fact} data-hero-sub="">
          Group chat: <span className="num">{fact.chat}</span> night pings. WhoKnows: <span className="num">{fact.whoknows}</span>.
        </p>
      </div>

      <p className={s.wordmark} data-hero-mark="" aria-hidden="true">
        WHO.KNOWS
      </p>
    </section>
  );
}
