"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowUp } from "lucide-react";
import { reduced, scrollToEl } from "@/lib/motion";
import { Spring, SPRINGS } from "@/lib/spring";
import s from "./MiniPlayer.module.css";

/**
 * Apple Music's mini player, for the night (plan 9.2.5): once the mission has started, if the stage leaves the
 * screen, a pill springs up at the bottom with the clock, the last line, and a way back. It hides while the stage is
 * on screen, while the menu is open and over the footer, rises above a focused form field, and keeps clear of the
 * home indicator on phones.
 */
export default function MiniPlayer({ started, time, line }: { started: boolean; time: string; line: string }) {
  const el = useRef<HTMLButtonElement>(null);
  const [away, setAway] = useState(false);
  const [footer, setFooter] = useState(false);
  const [menu, setMenu] = useState(false);
  const [lifted, setLifted] = useState(false);
  const spring = useRef<Spring | null>(null);

  useEffect(() => {
    const stage = document.querySelector("[data-stage]");
    const foot = document.querySelector("footer");
    const io = new IntersectionObserver((entries) => {
      for (const e of entries) {
        if (e.target === stage) setAway(!e.isIntersecting);
        if (e.target === foot) setFooter(e.isIntersecting);
      }
    });
    if (stage) io.observe(stage);
    if (foot) io.observe(foot);
    const menuEl = document.getElementById("menu");
    const mo = new MutationObserver(() => setMenu(!!menuEl && !menuEl.hidden));
    if (menuEl) mo.observe(menuEl, { attributes: true, attributeFilter: ["hidden"] });
    const focus = () => {
      const a = document.activeElement;
      setLifted(!!a && a.matches("input, textarea, select") && !a.closest("[data-stage]"));
    };
    document.addEventListener("focusin", focus);
    document.addEventListener("focusout", focus);
    return () => {
      io.disconnect();
      mo.disconnect();
      document.removeEventListener("focusin", focus);
      document.removeEventListener("focusout", focus);
    };
  }, []);

  const show = started && away && !footer && !menu;

  useEffect(() => {
    const node = el.current;
    if (!node) return;
    const paint = (v: number) => {
      node.style.translate = `-50% ${(1 - v) * 140}%`;
      node.style.opacity = String(v);
      node.style.visibility = v < 0.01 ? "hidden" : "visible";
    };
    spring.current ??= new Spring(0, paint, SPRINGS.ui);
    if (reduced()) spring.current.set(show ? 1 : 0);
    else spring.current.to(show ? 1 : 0);
  }, [show]);

  useEffect(() => () => spring.current?.stop(), []);

  return (
    <button
      ref={el}
      type="button"
      className={s.mini}
      data-lifted={lifted || undefined}
      onClick={() => scrollToEl("[data-stage]", { offset: -96, duration: 1.2 })}
      tabIndex={show ? 0 : -1}
      aria-hidden={!show}
    >
      <span className={s.clock}>{time}</span>
      <span className={s.line}>{line}</span>
      <span className={s.back}>
        <ArrowUp size={14} strokeWidth={1.75} aria-hidden="true" /> Back to the mission
      </span>
    </button>
  );
}
