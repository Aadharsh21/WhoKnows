"use client";

import { useEffect, useRef } from "react";
import { gsap, reduced, scrollVelocity } from "@/lib/motion";

/**
 * The marquee tied to scroll (plan 9.2.4, point 9), after React Bits' ScrollVelocity, rewritten small: a slow base
 * drift plus the smooth scroll's velocity, its direction following the scroll's, clamped so a fling never blurs it.
 * The track holds two copies and wraps at half its width. It stops off screen, and is still text for reduced motion.
 */
export default function ScrollMarquee({ className, trackClassName, base = 40, children }: { className?: string; trackClassName?: string; base?: number; children: React.ReactNode }) {
  const box = useRef<HTMLDivElement>(null);
  const track = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = box.current;
    const tr = track.current;
    if (!el || !tr || reduced()) return;
    let x = 0;
    let dir = -1;
    let visible = false;
    const io = new IntersectionObserver(([e]) => (visible = e.isIntersecting));
    io.observe(el);
    const tick = (_t: number, dt: number) => {
      if (!visible) return;
      const v = scrollVelocity();
      if (Math.abs(v) > 0.2) dir = v > 0 ? -1 : 1;
      const speed = base + Math.min(600, Math.abs(v) * 30);
      x += (dir * speed * dt) / 1000;
      const half = tr.scrollWidth / 2;
      if (half > 0) x = ((x % half) - half) % half;
      tr.style.transform = `translate3d(${x.toFixed(2)}px, 0, 0)`;
    };
    gsap.ticker.add(tick);
    return () => {
      gsap.ticker.remove(tick);
      io.disconnect();
    };
  }, [base]);

  return (
    <div ref={box} className={className}>
      <div ref={track} className={trackClassName}>
        {children}
        <span aria-hidden="true" inert style={{ display: "contents" }}>
          {children}
        </span>
      </div>
    </div>
  );
}
