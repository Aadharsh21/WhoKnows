"use client";

// One field renderer for the whole page (plan 9.2.4, points 3 and 4).
//
// A single fixed, full-viewport WebGL canvas sits behind the page. Sections register a window: a DOM element
// plus a mood. Each frame, right after Lenis on the GSAP ticker, the renderer draws only the windows that are
// on screen, clipped to their rectangles with scissor, so the bands scroll with their section and never lag it.
// Without WebGL nothing is created and each window keeps its CSS stand-in (html stays without .field-live).

import { gsap } from "@/lib/motion";
import { FIELD_FRAG, FIELD_VERT } from "./field-shader";

export type Wipe = { x: number; y: number; r: number; day: number };
export type Mood = {
  /** 0 the night, 1 the full field */
  day: number;
  /** wash toward the paper, 0 for none (the lyrics glow) */
  paper?: number;
  /** lean toward the cursor, 0 to 1 */
  pull?: number;
  seed?: number;
  /** a circle in viewport px inside which `day` is replaced by wipe.day */
  wipe?: Wipe | null;
  grain?: number;
  /** CSS px from the window's top over which the night starts flat (where seam A's disc meets it) */
  flat?: number;
  /** the lyrics glow: a ramp position, 1 deep blue (1 AM) to 0.375 warm (7 AM); omit for the full field */
  tint?: number;
};

type Win = { el: HTMLElement; mood: Mood; z: number };

const wins = new Set<Win>();
let renderer: Renderer | null | undefined;

export type FieldHandle = { set: (m: Partial<Mood>) => void; mood: Mood; remove: () => void };

export function registerWindow(el: HTMLElement, mood: Mood, z = 0): FieldHandle {
  const w: Win = { el, mood: { ...mood }, z };
  wins.add(w);
  if (renderer === undefined) renderer = Renderer.create();
  renderer?.dirty();
  return {
    mood: w.mood,
    set: (m) => {
      Object.assign(w.mood, m);
      renderer?.dirty();
    },
    remove: () => {
      wins.delete(w);
      renderer?.dirty();
      if (!wins.size && renderer) {
        renderer.destroy();
        renderer = undefined;
      }
    },
  };
}

/** True once a WebGL field is drawing (sections drop their CSS stand-ins). */
export const fieldLive = () => !!renderer;

class Renderer {
  private gl: WebGLRenderingContext;
  private canvas: HTMLCanvasElement;
  private u: Record<string, WebGLUniformLocation | null> = {};
  private start = performance.now();
  private reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  private needs = true;
  private lastY = -1;
  private mouse = { x: -9999, y: -9999 };
  private scale = 0.75;
  private shown = false;
  private frame = 0;

  static create(): Renderer | null {
    if (typeof window === "undefined") return null;
    const canvas = document.createElement("canvas");
    canvas.className = "field-canvas";
    canvas.setAttribute("aria-hidden", "true");
    const gl = canvas.getContext("webgl", { antialias: false, alpha: true, premultipliedAlpha: true, powerPreference: "low-power" });
    if (!gl) return null;
    // A software renderer draws this full-screen shader at about 15 fps: keep the CSS stand-ins there instead.
    // (?field=force keeps it on, for checking the field in a headless browser.)
    const info = gl.getExtension("WEBGL_debug_renderer_info");
    const name = String(info ? gl.getParameter(info.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER));
    if (/swiftshader|llvmpipe|software|basic render/i.test(name) && !/[?&]field=force\b/.test(location.search)) {
      gl.getExtension("WEBGL_lose_context")?.loseContext();
      return null;
    }
    try {
      return new Renderer(canvas, gl);
    } catch {
      return null;
    }
  }

  private constructor(canvas: HTMLCanvasElement, gl: WebGLRenderingContext) {
    this.canvas = canvas;
    this.gl = gl;
    const sh = (type: number, src: string) => {
      const s = gl.createShader(type)!;
      gl.shaderSource(s, src);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error("field shader");
      return s;
    };
    const prog = gl.createProgram()!;
    gl.attachShader(prog, sh(gl.VERTEX_SHADER, FIELD_VERT));
    gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, FIELD_FRAG));
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error("field link");
    gl.useProgram(prog);
    const buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    const a = gl.getAttribLocation(prog, "a");
    gl.enableVertexAttribArray(a);
    gl.vertexAttribPointer(a, 2, gl.FLOAT, false, 0, 0);
    for (const n of ["origin", "size", "t", "seed", "day", "wipe", "wipeDay", "paper", "paperRgb", "mouse", "pull", "grain", "flatTop", "tint"]) this.u[n] = gl.getUniformLocation(prog, n);
    // The paper colour for the glow mood, read once from the page's own token.
    const ground = getComputedStyle(document.documentElement).getPropertyValue("--ground").trim() || "#f2f1ed";
    const hex = ground.replace("#", "");
    const rgb = hex.length === 6 ? [0, 2, 4].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255) : [0.95, 0.945, 0.93];
    gl.uniform3f(this.u.paperRgb, rgb[0], rgb[1], rgb[2]);

    document.body.prepend(canvas);
    document.documentElement.classList.add("field-live");
    gsap.ticker.add(this.tick);
    document.addEventListener("visibilitychange", this.dirty);
    window.addEventListener("resize", this.dirty);
    window.addEventListener("pointermove", this.onMove, { passive: true });
    canvas.addEventListener("webglcontextlost", this.onLost);
  }

  dirty = () => {
    this.needs = true;
  };

  private onMove = (e: PointerEvent) => {
    this.mouse.x = e.clientX;
    this.mouse.y = e.clientY;
  };

  private onLost = (e: Event) => {
    e.preventDefault();
    this.destroy();
    renderer = null;
  };

  destroy() {
    gsap.ticker.remove(this.tick);
    document.removeEventListener("visibilitychange", this.dirty);
    window.removeEventListener("resize", this.dirty);
    window.removeEventListener("pointermove", this.onMove);
    this.canvas.removeEventListener("webglcontextlost", this.onLost);
    document.documentElement.classList.remove("field-live");
    this.gl.getExtension("WEBGL_lose_context")?.loseContext();
    this.canvas.remove();
  }

  private size() {
    const vw = innerWidth;
    const vh = innerHeight;
    // The field is soft, so it is drawn at about half a CSS pixel whatever the screen's density, then scaled up:
    // on an integrated GPU that is the difference between a smooth page and a slow one.
    this.scale = vw < 768 ? 0.4 : 0.5;
    const k = this.scale;
    const w = Math.max(1, Math.round(vw * k));
    const h = Math.max(1, Math.round(vh * k));
    if (this.canvas.width !== w || this.canvas.height !== h) {
      this.canvas.width = w;
      this.canvas.height = h;
    }
    return { k: w / vw, vw, vh, h };
  }

  private tick = () => {
    if (document.hidden) return;
    // Reduced motion: the field is drawn once and holds still, redrawn only when the page moves under it.
    if (this.reduce && !this.needs && this.lastY === scrollY) return;
    // Still page, nothing changing: the bands drift slowly, so every other frame is plenty. Scrolling, a mood
    // change (the seams, the sunrise) or a resize draws every frame.
    this.frame++;
    if (!this.needs && this.lastY === scrollY && this.frame % 2) return;
    this.lastY = scrollY;
    this.needs = false;
    const gl = this.gl;
    const { k, vw, vh, h } = this.size();
    const t = this.reduce ? 12 : (performance.now() - this.start) / 1000;
    // Only windows on screen are drawn; with none, the canvas is cleared once and then left alone,
    // so the paper sections never see it and an idle page costs nothing.
    const list = [...wins]
      .sort((a, b) => a.z - b.z)
      .map((w) => ({ w, r: w.el.getBoundingClientRect() }))
      .filter(({ r }) => r.bottom > 0 && r.top < vh && r.right > 0 && r.left < vw && r.width && r.height);
    if (!list.length && !this.shown) return;
    gl.viewport(0, 0, this.canvas.width, this.canvas.height);
    gl.disable(gl.SCISSOR_TEST);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    this.shown = list.length > 0;
    gl.enable(gl.SCISSOR_TEST);
    gl.uniform1f(this.u.t, t);
    for (const { w, r } of list) {
      const m = w.mood;
      const x0 = Math.max(0, Math.floor(r.left * k));
      const y0 = Math.max(0, Math.floor((vh - r.bottom) * k));
      const x1 = Math.min(this.canvas.width, Math.ceil(r.right * k));
      const y1 = Math.min(h, Math.ceil((vh - r.top) * k));
      gl.scissor(x0, y0, Math.max(0, x1 - x0), Math.max(0, y1 - y0));
      gl.uniform2f(this.u.origin, r.left * k, (vh - r.bottom) * k);
      gl.uniform2f(this.u.size, r.width * k, r.height * k);
      gl.uniform1f(this.u.seed, m.seed ?? 0);
      gl.uniform1f(this.u.day, m.day);
      if (m.wipe) gl.uniform3f(this.u.wipe, m.wipe.x * k, (vh - m.wipe.y) * k, m.wipe.r * k);
      else gl.uniform3f(this.u.wipe, 0, 0, -1);
      gl.uniform1f(this.u.wipeDay, m.wipe?.day ?? 1);
      gl.uniform1f(this.u.paper, m.paper ?? 0);
      gl.uniform2f(this.u.mouse, (this.mouse.x - r.left) / r.width, 1 - (this.mouse.y - r.top) / r.height);
      gl.uniform1f(this.u.pull, this.reduce ? 0 : (m.pull ?? 0));
      gl.uniform1f(this.u.grain, m.grain ?? 0.06);
      gl.uniform1f(this.u.flatTop, (m.flat ?? 0) * k);
      gl.uniform1f(this.u.tint, m.tint ?? -1);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    }
    gl.disable(gl.SCISSOR_TEST);
  };
}
