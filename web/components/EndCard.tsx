"use client";

import { useEffect, useRef, useState } from "react";
import { reduced, scrollToEl } from "@/lib/motion";
import { Spring, SPRINGS } from "@/lib/spring";
import type { Counters } from "@/lib/night";
import s from "./Mission.module.css";

/**
 * The end of the night (plan 9.2.5): a card that grows from the stage clock on the `soft` spring. Your night is on
 * top; the same night as a group chat peeks out behind it, offset and tinted pop, like selectedbase's stacked covers.
 * "Compare" swaps the two on a spring. Every number comes from the engine's counters.
 */
export default function EndCard({
  fixedAt,
  counters,
  onReset,
  onGroupChat,
}: {
  fixedAt: string;
  counters: Counters;
  onReset: () => void;
  onGroupChat: () => void;
}) {
  const root = useRef<HTMLDivElement>(null);
  const [chatOnTop, setChatOnTop] = useState(false);
  const swap = useRef<Spring | null>(null);

  // Grow from the clock.
  useEffect(() => {
    const el = root.current;
    if (!el) return;
    const clock = document.querySelector("[data-clock]")?.getBoundingClientRect();
    const r = el.getBoundingClientRect();
    if (clock) el.style.transformOrigin = `${clock.left + clock.width / 2 - r.left}px ${clock.top + clock.height / 2 - r.top}px`;
    const paint = (v: number) => {
      el.style.scale = String(0.85 + 0.15 * v);
      el.style.opacity = String(Math.min(1, v * 1.3));
    };
    const sp = new Spring(0, paint, SPRINGS.soft);
    if (reduced()) sp.set(1);
    else sp.to(1);
    return () => sp.stop();
  }, []);

  // Swap the stack: 0 is your night in front, 1 is the group chat in front.
  useEffect(() => {
    const el = root.current;
    if (!el) return;
    swap.current ??= new Spring(
      0,
      (v) => {
        el.style.setProperty("--swap", String(v));
        el.dataset.front = v > 0.5 ? "chat" : "yours";
      },
      SPRINGS.ui,
    );
    if (reduced()) swap.current.set(chatOnTop ? 1 : 0);
    else swap.current.to(chatOnTop ? 1 : 0);
  }, [chatOnTop]);
  useEffect(() => () => swap.current?.stop(), []);

  return (
    <div ref={root} className={s.endStack} data-front="yours" role="status">
      <div className={s.endCard} data-card="chat" aria-hidden={!chatOnTop}>
        <p className={s.endKick}>The same night in a group chat</p>
        <h3>
          <span className="num">{counters.chatWoken}</span> people woken
        </h3>
        <p>
          <span className="num">{counters.chatPings}</span> pings landed on people&apos;s phones. Every message went to everyone.
        </p>
      </div>
      <div className={s.endCard} data-card="yours" aria-hidden={chatOnTop}>
        <p className={s.endKick}>Your night</p>
        <h3>Fixed by {fixedAt}.</h3>
        <p>
          <span className="num">{counters.woken}</span> people woken. <span className="num">{counters.pings}</span> pings to people.{" "}
          <span className="num">{counters.agentMsgs}</span> messages between agents did the rest.
        </p>
      </div>
      <div className={s.endActions}>
        <button type="button" className="pill pill-ghost pill-small" onClick={() => setChatOnTop((c) => !c)} aria-pressed={chatOnTop}>
          {chatOnTop ? "Show my night" : "Compare with a group chat"}
        </button>
        <button type="button" className="pill pill-primary pill-small" onClick={onReset}>
          Play again
        </button>
        <button type="button" className="pill pill-ghost pill-small" onClick={onGroupChat}>
          Try Group chat mode
        </button>
        <button type="button" className="pill pill-ghost pill-small" onClick={() => scrollToEl("#break", { duration: 1.2 })}>
          Try to break it
        </button>
      </div>
    </div>
  );
}
