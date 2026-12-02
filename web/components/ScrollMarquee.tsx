"use client";

import { useEffect, useRef, useState } from "react";
import { gsap, reduced, scrollVelocity } from "@/lib/motion";

/** How long a fling takes to settle back to the base speed (seconds, exponential, so it never stops abruptly). */
const SETTLE = 0.9;
/** Pointer travel before a press counts as a pull and not a click on a link. */
const PULL = 5;

/**
 * The marquee tied to scroll (plan 9.2.4, point 9), after React Bits' ScrollVelocity, rewritten small: a slow base
 * drift plus the smooth scroll's velocity, its direction following the scroll's, clamped so a fling never blurs it.
 * The track holds two copies and wraps at half its width. It stops off screen, and is still text for reduced motion.
 *
 * With `pullable`, the line can be grabbed: while held it follows the pointer exactly (no lag, no friction), and when
 * let go it keeps the speed it was thrown with, which eases back to the base drift on its own. A pull of more than a
 * few pixels never counts as a click on a link inside. Touch pulls sideways; vertical swipes still scroll the page.
 */
export default function ScrollMarquee({
  className,
  trackClassName,
  base = 40,
  pullable = false,
  children,
}: {
  className?: string;
  trackClassName?: string;
  base?: number;
  pullable?: boolean;
  children: React.ReactNode;
}) {
  const box = useRef<HTMLDivElement>(null);
  const track = useRef<HTMLDivElement>(null);
  const [pulling, setPulling] = useState(false);

  useEffect(() => {
    const el = box.current;
    const tr = track.current;
    if (!el || !tr || reduced()) return;
    let x = 0;
    let dir = -1;
    let visible = false;
    let fling = 0; // px/s from the last throw, settling to 0
    let held = false;
    let pulled = false;
    let lastX = 0;
    let lastT = 0;
    let vel = 0; // px/s while held, smoothed
    let downX = 0;
    let id = -1;

    const wrap = () => {
      const half = tr.scrollWidth / 2;
      if (half > 0) x = ((x % half) - half) % half;
      tr.style.transform = `translate3d(${x.toFixed(2)}px, 0, 0)`;
    };

    const io = new IntersectionObserver(([e]) => (visible = e.isIntersecting));
    io.observe(el);
    const tick = (_t: number, dt: number) => {
      if (!visible || held) return;
      const v = scrollVelocity();
      if (Math.abs(v) > 0.2) dir = v > 0 ? -1 : 1;
      const speed = base + Math.min(600, Math.abs(v) * 30);
      fling *= Math.exp(-dt / 1000 / SETTLE);
      if (Math.abs(fling) < 1) fling = 0;
      x += ((dir * speed + fling) * dt) / 1000;
      wrap();
    };
    gsap.ticker.add(tick);

    if (!pullable) return () => {
      gsap.ticker.remove(tick);
      io.disconnect();
    };

    const down = (e: PointerEvent) => {
      if (e.button !== 0 || held) return;
      held = true;
      pulled = false;
      id = e.pointerId;
      downX = lastX = e.clientX;
      lastT = performance.now();
      vel = 0;
      fling = 0; // catching a moving line stops it under the finger
    };
    const move = (e: PointerEvent) => {
      if (!held || e.pointerId !== id) return;
      const now = performance.now();
      const dx = e.clientX - lastX;
      if (!pulled && Math.abs(e.clientX - downX) > PULL) {
        pulled = true;
        setPulling(true);
        el.setPointerCapture(id);
      }
      if (!pulled) return;
      x += dx;
      wrap();
      const dt = Math.max(1, now - lastT);
      vel = vel * 0.5 + (dx / dt) * 1000 * 0.5;
      lastX = e.clientX;
      lastT = now;
    };
    const up = (e: PointerEvent) => {
      if (!held || e.pointerId !== id) return;
      held = false;
      if (pulled) {
        // A throw keeps its speed; a pull that stopped before letting go just resumes the drift.
        const still = performance.now() - lastT > 80;
        fling = still ? 0 : Math.max(-4000, Math.min(4000, vel - dir * base));
        if (el.hasPointerCapture(id)) el.releasePointerCapture(id);
        setPulling(false);
      }
    };
    // A pull ends with a click on whatever link is under the pointer; swallow it.
    const click = (e: MouseEvent) => {
      if (!pulled) return;
      e.preventDefault();
      e.stopPropagation();
      pulled = false;
    };
    const noDrag = (e: DragEvent) => e.preventDefault(); // links would otherwise start a native drag

    el.addEventListener("pointerdown", down);
    el.addEventListener("pointermove", move);
    // on the window: a press that never became a pull may be let go anywhere
    window.addEventListener("pointerup", up);
    window.addEventListener("pointercancel", up);
    el.addEventListener("click", click, true);
    el.addEventListener("dragstart", noDrag);
    return () => {
      gsap.ticker.remove(tick);
      io.disconnect();
      el.removeEventListener("pointerdown", down);
      el.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      window.removeEventListener("pointercancel", up);
      el.removeEventListener("click", click, true);
      el.removeEventListener("dragstart", noDrag);
    };
  }, [base, pullable]);

  return (
    <div ref={box} className={className} data-pullable={pullable || undefined} data-pulling={pulling || undefined}>
      <div ref={track} className={trackClassName}>
        {children}
        <span aria-hidden="true" inert style={{ display: "contents" }}>
          {children}
        </span>
      </div>
    </div>
  );
}
