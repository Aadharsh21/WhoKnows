"use client";

import { useEffect, useRef } from "react";

// A slow, grainy, iridescent field: warped diagonal bands of blue, green, yellow, orange and red, drawn by a
// small WebGL shader. It leans gently toward the cursor, pauses off screen, and holds still for reduced motion.
// Without WebGL the CSS gradient behind the canvas shows instead.

const FRAG = `
precision mediump float;
uniform vec2 r;
uniform float t;
uniform vec2 m;
uniform float seed;

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  vec2 u = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), u.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), u.x), u.y);
}
float fbm(vec2 p) {
  float v = 0.0, a = 0.5;
  for (int i = 0; i < 5; i++) { v += a * noise(p); p *= 2.02; a *= 0.5; }
  return v;
}
vec3 band(float x) {
  vec3 c0 = vec3(0.42, 0.77, 0.96);
  vec3 c1 = vec3(0.55, 0.88, 0.61);
  vec3 c2 = vec3(1.00, 0.85, 0.42);
  vec3 c3 = vec3(1.00, 0.54, 0.29);
  vec3 c4 = vec3(1.00, 0.37, 0.36);
  float s = fract(x) * 5.0;
  vec3 a = c0, b = c1;
  if (s < 1.0) { a = c0; b = c1; }
  else if (s < 2.0) { a = c1; b = c2; }
  else if (s < 3.0) { a = c2; b = c3; }
  else if (s < 4.0) { a = c3; b = c4; }
  else { a = c4; b = c0; }
  return mix(a, b, smoothstep(0.0, 1.0, fract(s)));
}
void main() {
  vec2 uv = gl_FragCoord.xy / r.y;
  vec2 mp = (m - 0.5) * vec2(r.x / r.y, 1.0);
  vec2 p = uv + vec2(seed, -seed);
  float d = length(uv - (vec2(r.x / r.y, 1.0) * 0.5 + mp));
  float pull = exp(-d * 2.2) * 0.35;
  float n = fbm(p * 1.35 + vec2(t * 0.035, -t * 0.025));
  float w = (p.x * 0.75 - p.y * 1.05) * 1.05 + n * 1.7 + sin(p.x * 1.9 + t * 0.08) * 0.22 + pull;
  vec3 col = band(w * 0.85 + t * 0.006);
  col = mix(col, vec3(1.0), 0.05);
  float g = hash(gl_FragCoord.xy + fract(t * 7.0) * 91.0) - 0.5;
  col += g * 0.075;
  gl_FragColor = vec4(col, 1.0);
}`;

const VERT = `attribute vec2 a; void main() { gl_Position = vec4(a, 0.0, 1.0); }`;

export default function Iridescent({ className, seed = 0, still = false }: { className?: string; seed?: number; still?: boolean }) {
  const canvas = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const el = canvas.current;
    if (!el) return;
    const gl = el.getContext("webgl", { antialias: false, premultipliedAlpha: false, preserveDrawingBuffer: false });
    if (!gl) return;
    const compile = (type: number, src: string) => {
      const sh = gl.createShader(type)!;
      gl.shaderSource(sh, src);
      gl.compileShader(sh);
      return sh;
    };
    const prog = gl.createProgram()!;
    gl.attachShader(prog, compile(gl.VERTEX_SHADER, VERT));
    gl.attachShader(prog, compile(gl.FRAGMENT_SHADER, FRAG));
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return;
    gl.useProgram(prog);
    const buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(prog, "a");
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    const uR = gl.getUniformLocation(prog, "r");
    const uT = gl.getUniformLocation(prog, "t");
    const uM = gl.getUniformLocation(prog, "m");
    gl.uniform1f(gl.getUniformLocation(prog, "seed"), seed);

    const reduce = still || window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const mouse = { x: 0.5, y: 0.5, tx: 0.5, ty: 0.5 };
    let visible = true;
    let raf = 0;
    const start = performance.now() - seed * 40000;

    const size = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      const w = Math.max(1, Math.round(el.clientWidth * dpr * 0.75));
      const h = Math.max(1, Math.round(el.clientHeight * dpr * 0.75));
      if (el.width !== w || el.height !== h) {
        el.width = w;
        el.height = h;
        gl.viewport(0, 0, w, h);
      }
    };
    const draw = (now: number) => {
      size();
      mouse.x += (mouse.tx - mouse.x) * 0.04;
      mouse.y += (mouse.ty - mouse.y) * 0.04;
      gl.uniform2f(uR, el.width, el.height);
      gl.uniform1f(uT, reduce ? 12 : (now - start) / 1000);
      gl.uniform2f(uM, mouse.x, mouse.y);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      el.dataset.ready = "";
    };
    const loop = (now: number) => {
      draw(now);
      if (visible && !reduce) raf = requestAnimationFrame(loop);
    };
    const io = new IntersectionObserver(([e]) => {
      visible = e.isIntersecting && !document.hidden;
      cancelAnimationFrame(raf);
      if (visible) raf = requestAnimationFrame(loop);
    });
    io.observe(el);
    const onVis = () => {
      visible = !document.hidden;
      cancelAnimationFrame(raf);
      if (visible) raf = requestAnimationFrame(loop);
    };
    const onMove = (e: PointerEvent) => {
      const b = el.getBoundingClientRect();
      mouse.tx = (e.clientX - b.left) / b.width;
      mouse.ty = 1 - (e.clientY - b.top) / b.height;
    };
    const ro = new ResizeObserver(() => reduce && draw(performance.now()));
    ro.observe(el);
    document.addEventListener("visibilitychange", onVis);
    if (!reduce) window.addEventListener("pointermove", onMove, { passive: true });
    raf = requestAnimationFrame(loop);
    return () => {
      cancelAnimationFrame(raf);
      io.disconnect();
      ro.disconnect();
      document.removeEventListener("visibilitychange", onVis);
      window.removeEventListener("pointermove", onMove);
      gl.getExtension("WEBGL_lose_context")?.loseContext();
    };
  }, [seed, still]);

  return (
    <div className={`iridescent ${className ?? ""}`} aria-hidden="true">
      <canvas ref={canvas} />
    </div>
  );
}
