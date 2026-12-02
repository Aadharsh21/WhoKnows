"use client";

import { useEffect, useRef, useState } from "react";
import { gsap, reduced, scrollToEl } from "@/lib/motion";
import { exit, move, reveal, T } from "@/lib/ease";
import s from "./Header.module.css";

import { ANCHOR_ALIASES, DOCS, PRIVACY, REPO, SLACK_INSTALL, SLACK_LIVE, VIDEO } from "@/lib/links";

const LINKS = [
  { href: "#mission", label: "Play the demo" },
  { href: "#how", label: "What it does" },
  { href: "#night", label: "Every message" },
  { href: "#numbers", label: "The numbers" },
  { href: "#break", label: "Break it" },
  { href: "#get", label: "Get WhoKnows" },
  { href: "#faq", label: "Questions" },
];
const OUT = [
  ...(SLACK_LIVE ? [{ href: SLACK_INSTALL, label: "Add to Slack", out: true }] : []),
  { href: REPO, label: "GitHub", out: true },
  { href: DOCS, label: "Docs", out: true },
  { href: VIDEO, label: "Demo video", out: true },
  { href: PRIVACY, label: "Privacy", out: false },
];

/** The fixed header: the wordmark and Menu, drawn in difference so it reads on paper, night and the field.
 *  Menu opens a black overlay that grows from the button as a circle, like a player expanding from its bar. */
export default function Header() {
  const [open, setOpen] = useState(false);
  const [tone, setTone] = useState<"light" | "dark">("light");
  const button = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const tl = useRef<gsap.core.Timeline | null>(null);

  useEffect(() => {
    const el = panel.current;
    const btn = button.current;
    if (!el || !btn) return;
    const b = btn.getBoundingClientRect();
    const x = b.left + b.width / 2;
    const y = b.top + b.height / 2;
    const r = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
    tl.current?.kill();
    if (open) {
      el.hidden = false;
      document.documentElement.style.overflow = "hidden";
      if (reduced()) {
        gsap.set(el, { clipPath: "none", opacity: 1 });
      } else {
        tl.current = gsap
          .timeline()
          .fromTo(el, { clipPath: `circle(0px at ${x}px ${y}px)` }, { clipPath: `circle(${r}px at ${x}px ${y}px)`, duration: T.wipe, ease: move })
          .from(el.querySelectorAll("[data-menu-link]"), { yPercent: 110, duration: T.reveal, ease: reveal, stagger: 0.045 }, 0.3)
          .from(el.querySelector("[data-menu-mark]"), { yPercent: 30, opacity: 0, duration: T.big, ease: reveal }, 0.25);
      }
      (el.querySelector("a") as HTMLElement | null)?.focus({ preventScroll: true });
    } else if (!el.hidden) {
      document.documentElement.style.overflow = "";
      const done = () => {
        el.hidden = true;
      };
      if (reduced()) done();
      else tl.current = gsap.timeline({ onComplete: done }).to(el, { clipPath: `circle(0px at ${x}px ${y}px)`, duration: 0.35, ease: exit });
    }
  }, [open]);

  // Ink follows what is under the header: black on paper and the field, white over the night.
  useEffect(() => {
    let raf = 0;
    const check = () => {
      raf = 0;
      const under = document.elementsFromPoint(innerWidth / 2, 36).find((el) => el.closest("[data-tone]"));
      const t = (under?.closest("[data-tone]") as HTMLElement | null)?.dataset.tone;
      const next = t === "dark" ? "dark" : "light";
      setTone(next);
      // The grain reads the same tone, so it can switch from ink specks to light specks over the night.
      document.documentElement.dataset.under = next;
    };
    const on = () => {
      if (!raf) raf = requestAnimationFrame(check);
    };
    check();
    window.addEventListener("scroll", on, { passive: true });
    window.addEventListener("resize", on);
    const mo = new MutationObserver(on);
    mo.observe(document.body, { attributes: true, subtree: true, attributeFilter: ["data-tone", "data-phase"] });
    return () => {
      window.removeEventListener("scroll", on);
      window.removeEventListener("resize", on);
      mo.disconnect();
      cancelAnimationFrame(raf);
    };
  }, []);

  // Old anchors keep working (#rogue went to Break it, #demo and #day are short names): rewrite and scroll there.
  useEffect(() => {
    const follow = () => {
      const to = ANCHOR_ALIASES[location.hash];
      if (!to || !document.querySelector(to)) return;
      history.replaceState(null, "", to);
      setTimeout(() => scrollToEl(to, { duration: reduced() ? 0 : 1.2 }), 60);
    };
    follow();
    window.addEventListener("hashchange", follow);
    return () => window.removeEventListener("hashchange", follow);
  }, []);

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape" && open) {
        setOpen(false);
        button.current?.focus();
      }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [open]);

  const go = (e: React.MouseEvent, href: string) => {
    if (!href.startsWith("#")) return;
    e.preventDefault();
    setOpen(false);
    setTimeout(() => scrollToEl(href, { offset: 0, duration: 1.2 }), reduced() ? 0 : 360);
  };

  return (
    <>
      <a href="#mission" className="skip">
        Skip to the demo
      </a>
      <header className={s.header} data-ink={open ? "dark" : tone}>
        <a href="#top" className={s.mark} aria-label="WhoKnows, back to the top">
          whoknows<span>.</span>
        </a>
        <span className={s.right}>
          <a href="#get" className={s.get} onClick={(e) => go(e, "#get")} hidden={open}>
            Get WhoKnows
          </a>
          <button ref={button} type="button" className={s.menuBtn} aria-expanded={open} aria-controls="menu" onClick={() => setOpen((o) => !o)}>
          {open ? "Close" : "Menu"}
          </button>
        </span>
      </header>

      <div id="menu" ref={panel} className={s.panel} hidden role="dialog" aria-modal="true" aria-label="Menu">
        <nav className={s.cols} aria-label="Sections">
          <ul>
            {LINKS.map((l) => (
              <li key={l.href}>
                <a href={l.href} onClick={(e) => go(e, l.href)}>
                  <span data-menu-link="">{l.label}</span>
                </a>
              </li>
            ))}
          </ul>
          <ul>
            {OUT.map((l) => (
              <li key={l.href}>
                <a href={l.href} {...(l.out ? { target: "_blank", rel: "noreferrer" } : {})}>
                  <span data-menu-link="">{l.label}</span>
                </a>
              </li>
            ))}
          </ul>
        </nav>
        <p className={s.panelMark} data-menu-mark="" aria-hidden="true">
          whoknows.
        </p>
        <div className={s.panelFoot}>
          <span>Started at DevHacks 2026</span>
          <span>Aadharsh Arunn and Swayam Vinod Sugandhi</span>
        </div>
      </div>
    </>
  );
}
