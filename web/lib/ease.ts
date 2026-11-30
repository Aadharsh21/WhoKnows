// The site's easing and timing tokens, mirrored from globals.css so GSAP and CSS move alike (plan 9.2.4).
// Closing takes about half of opening. ux-motion's numbers win where they are more specific.

/** Line reveals and entrances (selectedbase's reveal curve). */
export const EASE_REVEAL = "cubic-bezier(0.215, 0.61, 0.355, 1)";
/** State changes, wipes, slider moves. */
export const EASE_MOVE = "cubic-bezier(0.4, 0, 0.2, 1)";
/** Things leaving. */
export const EASE_EXIT = "cubic-bezier(0.7, 0, 0.84, 0)";

/** GSAP accepts CSS cubic-bezier only through CustomEase, so the same curves are written as functions. */
function bezier(x1: number, y1: number, x2: number, y2: number) {
  const cx = 3 * x1, bx = 3 * (x2 - x1) - cx, ax = 1 - cx - bx;
  const cy = 3 * y1, by = 3 * (y2 - y1) - cy, ay = 1 - cy - by;
  const x = (t: number) => ((ax * t + bx) * t + cx) * t;
  const dx = (t: number) => (3 * ax * t + 2 * bx) * t + cx;
  const y = (t: number) => ((ay * t + by) * t + cy) * t;
  return (p: number) => {
    if (p <= 0) return 0;
    if (p >= 1) return 1;
    let t = p;
    for (let i = 0; i < 6; i++) {
      const d = dx(t);
      if (Math.abs(d) < 1e-6) break;
      t -= (x(t) - p) / d;
    }
    // Newton can wander near flat ends; fall back to bisection when it does.
    if (t < 0 || t > 1 || Math.abs(x(t) - p) > 1e-4) {
      let lo = 0, hi = 1;
      t = p;
      for (let i = 0; i < 24; i++) {
        if (x(t) < p) lo = t;
        else hi = t;
        t = (lo + hi) / 2;
      }
    }
    return y(t);
  };
}

export const reveal = bezier(0.215, 0.61, 0.355, 1);
export const move = bezier(0.4, 0, 0.2, 1);
export const exit = bezier(0.7, 0, 0.84, 0);

/** Durations in seconds, for GSAP. */
export const T = {
  press: 0.1,
  hover: 0.15,
  ui: 0.3,
  wipe: 0.7,
  reveal: 0.8,
  big: 1.2,
  /** stagger between masked lines */
  line: 0.07,
} as const;
