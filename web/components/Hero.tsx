"use client";

import { useRef } from "react";
import { useGSAP } from "@gsap/react";
import { gsap, ScrollTrigger, scrollToEl } from "@/lib/motion";
import { move, reveal, T } from "@/lib/ease";
import FieldWindow from "./FieldWindow";
import Wordmark, { type WordmarkHandle } from "./Wordmark";
import { HEADLINE, REPO } from "@/lib/links";
import s from "./Hero.module.css";

// Each one is something the engine really does (plan 9.3).
const TICKER = [
  "who wrote this?",
  "answers come with their source",
  "your files stay yours",
  "held until they're free",
  "sent only to the people it affects",
  "lets your teammates sleep",
  "the real engine, running in your browser",
];

const HAIRLINES = [
  { href: "#mission", label: "Play the demo" },
  { href: "#how", label: "What it does" },
  { href: "#break", label: "Break it" },
  { href: "#get", label: "Get WhoKnows" },
  { href: REPO, label: "GitHub", out: true },
];

export default function Hero({ fact, onStart }: { fact: { channel: string; whoknows: string }; onStart: () => void }) {
  const root = useRef<HTMLElement>(null);
  const arrow = useRef<HTMLAnchorElement>(null);
  const mark = useRef<WordmarkHandle>(null);

  useGSAP(
    () => {
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        // Entrance, once (plan 9.2.5, beat 1): each line rises out of its mask, line 2 90ms after line 1
        // because it sits further right; the hairlines draw down; the arrow's stroke draws; the copy fades in.
        // Scroll depth and cursor lean are attributes read by <Depth />, so nothing here runs on scroll.
        // The lines rise inside their own masks: the inner spans are in the prerendered HTML, so the headline counts
        // as painted from the first frame (no new elements, which would push LCP to after hydration).
        const preloading = document.documentElement.classList.contains("preloading");
        // Without the opening, only play the entrance if the page came up quickly; on a slow phone the headline has
        // already been readable for a while, and hiding it to replay would be worse than no entrance.
        const fresh = preloading || performance.now() < 1200;
        const tl = gsap.timeline({ paused: preloading, delay: preloading ? 0 : 0.1 });
        // With the opening running, the entrance starts as its paper lifts (or at its failsafe).
        const lift = () => tl.play();
        if (preloading) window.addEventListener("wk:lift", lift, { once: true });
        if (fresh) tl.from("[data-line='1'] [data-line-inner]", { yPercent: 105, duration: T.reveal, ease: reveal }, 0)
          .from("[data-line='2'] [data-line-inner]", { yPercent: 105, duration: T.reveal, ease: reveal }, 0.09);
        if (fresh) tl
          .from("[data-hair-line]", { scaleY: 0, transformOrigin: "top", duration: 0.6, stagger: 0.04, ease: reveal }, 0.15)
          .from("[data-hair-label]", { yPercent: 100, opacity: 0, duration: 0.6, stagger: 0.04, ease: reveal }, 0.3)
          .from("[data-plus]", { scale: 0.6, opacity: 0, duration: 0.3, stagger: { each: 0.03, from: "random" }, ease: reveal }, 0.35)
          .from("[data-arrow-path]", { strokeDashoffset: 260, duration: 0.7, ease: move }, 0.3)
          .from("[data-hero-sub], [data-ticker]", { opacity: 0, duration: T.ui, ease: reveal }, 0.6);

        // The corner wordmark: without the opening it assembles here (900 ms); with it, the opening's mark flies in
        // and lands on it. Scrolling out of the hero scatters it (0 to 0.6 with progress).
        const wm = mark.current;
        const scat = { intro: 1, scroll: 0 };
        const apply = () => wm && (wm.state.scatter = Math.max(scat.intro, scat.scroll));
        const heroMark = root.current!.querySelector<HTMLElement>("[data-hero-mark]")!;
        if (preloading) {
          gsap.set(heroMark, { opacity: 0 });
          scat.intro = 0;
          window.addEventListener("wk:landed", () => gsap.set(heroMark, { opacity: 1 }), { once: true });
        } else {
          tl.to(scat, { intro: 0, duration: 0.9, ease: "expo.out", onUpdate: apply }, 0.2);
        }
        apply();
        ScrollTrigger.create({
          trigger: root.current,
          start: "top top",
          end: "bottom top",
          onUpdate: (st) => {
            scat.scroll = st.progress * 0.6;
            apply();
          },
        });

        // Seam A, the night falls (plan 9.2.5), after selectedbase's record: a night disc centred on the arrow grows
        // with the scroll and rides up with the hero; nothing is pinned. Its scale is scrubbed with a slight trail,
        // and the round edge stays visible until the hero has gone. The mission below starts in the same flat night.
        const disc = root.current?.querySelector<HTMLElement>("[data-night-disc]");
        const hero = root.current;
        const arrowEl = arrow.current;
        if (disc && hero && arrowEl) {
          let cx = 0;
          let cy = 0;
          const place = () => {
            const h = hero.getBoundingClientRect();
            const a = arrowEl.querySelector("svg")!.getBoundingClientRect();
            cx = a.left + a.width / 2 - h.left;
            cy = a.top + a.height / 2 - h.top;
            const R = Math.hypot(Math.max(cx, h.width - cx), Math.max(cy, h.height - cy)) + 4;
            Object.assign(disc.style, { left: `${cx - R}px`, top: `${cy - R}px`, width: `${2 * R}px`, height: `${2 * R}px` });
          };
          place();
          gsap.set(disc, { scale: 0 });
          gsap.to(disc, {
            scale: 1,
            ease: "none",
            scrollTrigger: {
              trigger: hero,
              start: "top top",
              end: "bottom top",
              scrub: 0.6,
              invalidateOnRefresh: true,
              onRefreshInit: place,
              onToggle: (st) => (disc.style.willChange = st.isActive ? "transform" : ""),
            },
            // The header's ink turns as soon as the round edge passes under it. Read from the scrubbed tween's own
            // updates, not the scroll's, because the scale trails the scroll.
            onUpdate: () => {
              const h = hero.getBoundingClientRect();
              const r = (gsap.getProperty(disc, "scale") as number) * (disc.offsetWidth / 2);
              const under = Math.hypot(innerWidth / 2 - (h.left + cx), 36 - (h.top + cy)) < r;
              const tone = under ? "dark" : "light";
              if (hero.dataset.tone !== tone) hero.dataset.tone = tone;
            },
          });
        }

        // The ticker pauses off screen (and on hover, in CSS).
        const tickerEl = root.current?.querySelector<HTMLElement>("[data-ticker]");
        const tio = new IntersectionObserver(([e]) => tickerEl && (e.isIntersecting ? delete tickerEl.dataset.off : (tickerEl.dataset.off = "")));
        if (tickerEl) tio.observe(tickerEl);

        // The ticker fades out over the first 20% of the scroll away from the hero.
        gsap.to("[data-ticker]", { opacity: 0, ease: "none", scrollTrigger: { trigger: root.current, start: "top top", end: "20% top", scrub: true } });
        return () => {
          tio.disconnect();
          window.removeEventListener("wk:lift", lift);
          tl.kill();
          ScrollTrigger.getAll().forEach((t) => t.trigger === root.current && t.kill());
        };
      });
    },
    { scope: root },
  );

  // The arrow plays the same seam as scrolling: it scrolls to the mission over 1.4 s, which drives the disc,
  // then the night begins.
  const start = (e: React.MouseEvent) => {
    e.preventDefault();
    scrollToEl("#mission", { duration: 1.4, onComplete: onStart });
  };

  return (
    <section id="top" ref={root} className={s.hero} data-tone="light" aria-labelledby="hero-title">
      <div className={s.field} data-field="" data-depth="0.05" data-lean="1">
        <FieldWindow mood="hero" />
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

      <div className={s.plus} aria-hidden="true" data-lean="3">
        {Array.from({ length: 8 }, (_, i) => (
          <span key={i} data-plus="">
            +
          </span>
        ))}
      </div>

      {/* Line 1 is the question every engineer asks; line 2, the answer, is the name (plan 8.2). The size is set from
          line 1's length, so a different headline still fits the screen. */}
      <h1 id="hero-title" className={s.title} style={{ ["--chars" as string]: HEADLINE.length }}>
        <span className={s.line1} data-line="1" data-depth="0.12">
          <span data-line-inner="">{HEADLINE}</span>
        </span>
        <span className={s.line2} data-line="2" data-depth="0.2">
          <span data-line-inner="">WhoKnows.</span>
        </span>
      </h1>

      <nav className={s.hairlines} aria-label="On this page" data-lean="2">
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
          Every engineer gets an agent. It answers from what they&apos;ve already written, and waits when they&apos;re busy.
        </p>
        <a ref={arrow} href="#mission" className={s.arrow} data-cursor="Start" onClick={start}>
          <svg viewBox="0 0 100 100" aria-hidden="true">
            <path data-arrow-path="" d="M14 86 L86 14 M34 14 H86 V66" />
          </svg>
          <span>Play the demo</span>
        </a>
        <p className={s.fact} data-hero-sub="">
          Post in #eng-help: <span className="num">{fact.channel}</span> people notified. Ask WhoKnows: <span className="num">{fact.whoknows}</span>.
        </p>
      </div>

      <div className={s.disc} data-night-disc="" aria-hidden="true" />

      <div className={s.wordmark} data-hero-mark="" data-lean="1" aria-hidden="true">
        <Wordmark ref={mark} interactive />
      </div>
    </section>
  );
}
