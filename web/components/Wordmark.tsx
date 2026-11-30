"use client";

import { forwardRef, useEffect, useImperativeHandle, useRef } from "react";
import { gsap } from "@/lib/motion";
import { Spring } from "@/lib/spring";

/**
 * "whoknows." that can scatter into pixels and assemble again (plan 9.2.4, point 5), after selectedbase's logo.
 *
 * The real DOM text is always there (screen readers, the fallback, and the font the canvas copies). Once fonts are
 * ready, a 2D canvas over it draws the word from an offscreen copy:
 *   scatter 0  a soft constant wave: rows of the word slide a few pixels on a sine (amplitude 0.03, frequency 3)
 *   scatter >0 the word breaks into blocks that drift apart on blocky noise, and fade a little
 * A 2D canvas, not the field's WebGL context: the field canvas sits behind the page, and the preloader sits above it.
 * The parent drives `scatter` through the handle (GSAP can tween handle.state.scatter). Off screen it draws nothing;
 * with reduced motion it is the crisp DOM text and nothing else.
 */
export type WordmarkHandle = { state: { scatter: number }; el: HTMLElement | null };

type Props = {
  className?: string;
  /** starting scatter, 1 to assemble on cue */
  initial?: number;
  /** pointer bulge and press-to-scatter, for pointer: fine */
  interactive?: boolean;
  /** how far a press scatters (0 to 1) */
  press?: number;
};

const hash = (x: number, y: number) => {
  const s = Math.sin(x * 127.1 + y * 311.7) * 43758.5453;
  return s - Math.floor(s);
};

const Wordmark = forwardRef<WordmarkHandle, Props>(function Wordmark({ className, initial = 0, interactive = false, press = 0.35 }, ref) {
  const root = useRef<HTMLSpanElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const state = useRef({ scatter: initial });
  useImperativeHandle(ref, () => ({ state: state.current, el: root.current }), []);

  useEffect(() => {
    const el = root.current;
    const cv = canvas.current;
    if (!el || !cv) return;
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
      state.current.scatter = 0;
      return;
    }
    const ctx = cv.getContext("2d");
    if (!ctx) return;
    const text = el.querySelector<HTMLElement>("[data-wm-text]")!;
    const off = document.createElement("canvas");
    const octx = off.getContext("2d")!;
    let W = 0, H = 0, dpr = 1, pad = 0;
    let visible = false;
    let ready = false;
    const pointer = { x: -1, y: -1, on: false };
    let pressSpring: Spring | null = null;
    let pressed = 0;

    const layout = () => {
      const r = text.getBoundingClientRect();
      if (!r.width) return;
      dpr = Math.min(devicePixelRatio || 1, 2);
      pad = Math.round(r.height * 0.6);
      W = Math.round(r.width + pad * 2);
      H = Math.round(r.height + pad * 2);
      cv.style.width = `${W}px`;
      cv.style.height = `${H}px`;
      cv.style.left = `${-pad}px`;
      cv.style.top = `${-pad}px`;
      cv.width = off.width = Math.round(W * dpr);
      cv.height = off.height = Math.round(H * dpr);
      const cs = getComputedStyle(text);
      octx.setTransform(dpr, 0, 0, dpr, 0, 0);
      octx.clearRect(0, 0, W, H);
      octx.font = `${cs.fontStyle} ${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
      octx.letterSpacing = cs.letterSpacing;
      octx.fillStyle = getComputedStyle(el).color;
      octx.textBaseline = "alphabetic";
      // Place the baseline where the DOM text puts it.
      const m = octx.measureText(text.textContent ?? "");
      const lineH = r.height;
      const ascent = m.fontBoundingBoxAscent ?? m.actualBoundingBoxAscent;
      const descent = m.fontBoundingBoxDescent ?? m.actualBoundingBoxDescent;
      const base = pad + (lineH - (ascent + descent)) / 2 + ascent;
      octx.fillText(text.textContent ?? "", pad, base);
      ready = true;
      el.dataset.drawn = "";
    };

    const draw = (time: number) => {
      if (!ready || !visible) return;
      const s = Math.min(1, Math.max(0, state.current.scatter + pressed));
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.clearRect(0, 0, cv.width, cv.height);
      const t = time;
      const amp = 0.03 * (H - pad * 2);
      if (s < 0.003) {
        // The wave: horizontal strips, each slid on a sine, plus a bulge away from the pointer.
        const rows = 24;
        const sh = Math.ceil(off.height / rows);
        for (let i = 0; i < rows; i++) {
          const y = i * sh;
          const v = y / off.height;
          let dx = Math.sin((v * 3 + t * 0.35) * Math.PI * 2) * amp * dpr;
          if (pointer.on) {
            const py = pointer.y * dpr;
            const d = Math.abs(y + sh / 2 - py) / off.height;
            dx += Math.exp(-d * d * 18) * amp * 2.2 * dpr * Math.sign(pointer.x * dpr - off.width / 2 || 1) * -1;
          }
          ctx.drawImage(off, 0, y, off.width, sh, dx, y, off.width, sh);
        }
        return;
      }
      // Scatter: blocks of the word drift apart on a blocky noise (groups of 3 blocks share a drift).
      const b = Math.max(3, Math.round((H - pad * 2) / 14)) * dpr;
      const reach = (H - pad * 2) * 1.4 * dpr;
      for (let y = 0; y < off.height; y += b) {
        for (let x = 0; x < off.width; x += b) {
          const gx = Math.floor(x / (b * 3));
          const gy = Math.floor(y / (b * 3));
          const n1 = hash(gx, gy);
          const n2 = hash(gx + 17.3, gy - 9.1);
          const n3 = hash(x * 0.37, y * 0.71);
          const k = s * s * (0.4 + n3 * 0.6);
          const dx = (n1 - 0.5) * reach * k * 2;
          const dy = (n2 - 0.5) * reach * k;
          ctx.globalAlpha = Math.max(0, 1 - s * (0.3 + n3 * 0.6));
          ctx.drawImage(off, x, y, b, b, x + dx, y + dy, b, b);
        }
      }
      ctx.globalAlpha = 1;
    };

    // At rest the wave is slow, so it draws every other frame; scattering draws every frame.
    let n = 0;
    const tick = () => {
      n++;
      if (state.current.scatter + pressed < 0.003 && n % 2) return;
      draw(performance.now() / 1000);
    };
    const io = new IntersectionObserver(([e]) => {
      visible = e.isIntersecting;
    });
    io.observe(el);
    const ro = new ResizeObserver(() => ready && layout());
    ro.observe(text);
    (document.fonts?.ready ?? Promise.resolve()).then(() => {
      layout();
      gsap.ticker.add(tick);
    });

    const fine = interactive && matchMedia("(hover: hover) and (pointer: fine)").matches;
    const onMove = (e: PointerEvent) => {
      const r = cv.getBoundingClientRect();
      pointer.x = e.clientX - r.left;
      pointer.y = e.clientY - r.top;
      pointer.on = pointer.x > -40 && pointer.x < r.width + 40 && pointer.y > -40 && pointer.y < r.height + 40;
    };
    const onDown = () => {
      if (pointer.on) pressSpring?.to(press);
    };
    const onUp = () => pressSpring?.to(0);
    if (fine) {
      pressSpring = new Spring(0, (v) => (pressed = v), { response: 0.45, damping: 0.6 });
      window.addEventListener("pointermove", onMove, { passive: true });
      window.addEventListener("pointerdown", onDown);
      window.addEventListener("pointerup", onUp);
    }

    return () => {
      gsap.ticker.remove(tick);
      io.disconnect();
      ro.disconnect();
      pressSpring?.stop();
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerdown", onDown);
      window.removeEventListener("pointerup", onUp);
      delete el.dataset.drawn;
    };
  }, [interactive, press]);

  return (
    <span ref={root} className={`wordmark ${className ?? ""}`}>
      <span data-wm-text="">whoknows.</span>
      <canvas ref={canvas} aria-hidden="true" />
    </span>
  );
});

export default Wordmark;
