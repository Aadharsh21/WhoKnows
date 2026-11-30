// A small damped spring that keeps its velocity, so a spring interrupted halfway retargets smoothly
// instead of restarting (ux-motion 17). Settings follow Apple's (response, damping fraction).

export type SpringConfig = { response: number; damping: number };

export const SPRINGS = {
  /** presses and small toggles */
  snappy: { response: 0.25, damping: 0.9 },
  /** the mini player, sheets, the seat switch */
  ui: { response: 0.38, damping: 0.86 },
  /** the end card and big shared-element moves */
  soft: { response: 0.55, damping: 0.8 },
} satisfies Record<string, SpringConfig>;

export class Spring {
  value: number;
  velocity = 0;
  target: number;
  private k: number;
  private c: number;
  private raf = 0;
  private last = 0;

  constructor(
    initial: number,
    private onUpdate: (v: number) => void,
    config: SpringConfig = SPRINGS.ui,
    private onRest?: () => void,
  ) {
    this.value = initial;
    this.target = initial;
    // Apple's mapping: stiffness from the response period, damping from the fraction of critical damping (mass 1).
    const w = (2 * Math.PI) / config.response;
    this.k = w * w;
    this.c = 2 * config.damping * w;
  }

  /** Move toward a new target from wherever the spring is now, keeping its speed. */
  to(target: number) {
    this.target = target;
    if (!this.raf) {
      this.last = performance.now();
      this.raf = requestAnimationFrame(this.step);
    }
  }

  /** Jump without motion (reduced motion, first render). */
  set(value: number) {
    this.stop();
    this.value = this.target = value;
    this.velocity = 0;
    this.onUpdate(value);
  }

  stop() {
    cancelAnimationFrame(this.raf);
    this.raf = 0;
  }

  private step = (now: number) => {
    // Fixed small substeps keep the integration stable when a frame runs long.
    let dt = Math.min(0.064, (now - this.last) / 1000);
    this.last = now;
    while (dt > 0) {
      const h = Math.min(dt, 1 / 240);
      const a = -this.k * (this.value - this.target) - this.c * this.velocity;
      this.velocity += a * h;
      this.value += this.velocity * h;
      dt -= h;
    }
    const scale = Math.max(1, Math.abs(this.target));
    if (Math.abs(this.velocity) < 0.001 * scale && Math.abs(this.value - this.target) < 0.0005 * scale) {
      this.value = this.target;
      this.velocity = 0;
      this.raf = 0;
      this.onUpdate(this.value);
      this.onRest?.();
      return;
    }
    this.onUpdate(this.value);
    this.raf = requestAnimationFrame(this.step);
  };
}
