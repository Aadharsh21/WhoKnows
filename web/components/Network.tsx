"use client";

import { useEffect, useMemo, useRef } from "react";
import { Moon } from "lucide-react";
import { gsap, reduced } from "@/lib/motion";
import type { NightState } from "@/lib/night";
import type { Person } from "@/lib/types";
import s from "./Mission.module.css";

const W = 640;
const H = 420;
// Nina sits by her phone on the left, Omar by his on the right; everyone else rings the space between.
const ANGLES: Record<string, number> = {
  nina: 180, omar: 0, theo: 142, priya: 108, lucas: 72, hana: 38, ade: 218, sofia: 252, mateo: 288, zara: 322,
};

function place(id: string, i: number, n: number) {
  const a = ((ANGLES[id] ?? (i / n) * 360) * Math.PI) / 180;
  return { x: W / 2 + Math.cos(a) * W * 0.41, y: H / 2 - Math.sin(a) * H * 0.4 };
}

export default function Network({
  people,
  night,
  groupChat,
}: {
  people: Person[];
  night: NightState;
  groupChat: boolean;
}) {
  const layer = useRef<SVGGElement>(null);
  const svg = useRef<SVGSVGElement>(null);
  const pos = useMemo(() => Object.fromEntries(people.map((p, i) => [p.id, place(p.id, i, people.length)])), [people]);

  // Each agent-to-agent message crosses the space between two nodes. Requests leave together as one wave;
  // replies come back just behind them. "no" and "ok" replies are small and quiet; real answers carry a label.
  useEffect(() => {
    const g = layer.current;
    if (!g || !night.packets.length) return;
    const fast = reduced();
    const ns = "http://www.w3.org/2000/svg";
    const tl = gsap.timeline({ onComplete: () => g.replaceChildren() });
    let labels = 0;
    const reqs = night.packets.filter((p) => !p.reply);
    const reps = night.packets.filter((p) => p.reply);
    [reqs, reps].forEach((batch, bi) => {
      batch.forEach((p, i) => {
        const a = pos[p.from];
        const b = pos[p.to];
        if (!a || !b) return;
        const cx = (a.x + b.x) / 2 + (W / 2 - (a.x + b.x) / 2) * 0.35;
        const cy = (a.y + b.y) / 2 + (H / 2 - (a.y + b.y) / 2) * 0.35;
        const path = `M${a.x},${a.y} Q${cx},${cy} ${b.x},${b.y}`;
        const trail = document.createElementNS(ns, "path");
        trail.setAttribute("d", path);
        trail.setAttribute("class", s.trail);
        g.appendChild(trail);
        const showLabel = !p.quiet && labels < 4;
        const dot = document.createElementNS(ns, "g");
        const c = document.createElementNS(ns, "circle");
        c.setAttribute("r", p.quiet ? "2.5" : "4");
        c.setAttribute("class", p.quiet ? s.dotQuiet : s.dot);
        dot.appendChild(c);
        if (showLabel) {
          labels += 1;
          const t = document.createElementNS(ns, "text");
          t.textContent = p.label.length > 34 ? p.label.slice(0, 33) + "..." : p.label;
          t.setAttribute("class", s.packetLabel);
          t.setAttribute("y", "-12");
          t.setAttribute("text-anchor", "middle");
          dot.appendChild(t);
        }
        g.appendChild(dot);
        const at = bi * 0.42 + i * 0.03;
        if (fast) {
          gsap.set(dot, { x: b.x, y: b.y });
          tl.fromTo(dot, { opacity: 0 }, { opacity: 1, duration: 0.12 }, 0).to(dot, { opacity: 0, duration: 0.2 }, 0.5);
          return;
        }
        gsap.set(dot, { opacity: 0, x: a.x, y: a.y });
        tl.fromTo(trail, { opacity: 0 }, { opacity: 1, duration: 0.2 }, at)
          .to(trail, { opacity: 0, duration: 0.6 }, at + 0.55)
          .to(dot, { opacity: 1, duration: 0.12 }, at)
          .to(dot, { duration: 0.55, motionPath: { path, start: 0, end: 1 }, ease: "power2.inOut" }, at)
          .to(dot, { opacity: 0, duration: 0.3 }, at + (showLabel ? 1.4 : 0.6));
      });
    });
    return () => {
      tl.kill();
      g.replaceChildren();
    };
  }, [night.seq, night.packets, pos]);

  // A person's phone lighting up (amber): pinged now, or woken in group chat mode.
  useEffect(() => {
    const root = svg.current;
    if (!root) return;
    const hit = new Set([...night.pinged, ...(groupChat ? night.chatWoken : []), ...night.wokenNow]);
    hit.forEach((id) => {
      const ring = root.querySelector(`[data-node="${id}"] [data-ring]`);
      if (!ring) return;
      if (reduced()) {
        gsap.fromTo(ring, { opacity: 1 }, { opacity: 0, duration: 0.6, delay: 0.4 });
        return;
      }
      gsap.fromTo(ring, { opacity: 1, scale: 0.85, transformOrigin: "50% 50%" }, { opacity: 0, scale: 1.6, duration: 1.2, ease: "power2.out", delay: 0.5 });
      const node = root.querySelector(`[data-node="${id}"] [data-buzz]`);
      if (node) gsap.to(node, { keyframes: { x: [-2, 2, -2, 2, 0] }, duration: 0.28, ease: "none", delay: 0.5 });
    });
  }, [night.seq, night.pinged, night.chatWoken, night.wokenNow, groupChat]);

  return (
    <svg ref={svg} className={s.network} viewBox={`0 0 ${W} ${H}`} role="img" aria-label="The team's agents and the messages between them">
      <ellipse cx={W / 2} cy={H / 2} rx={W * 0.41} ry={H * 0.4} className={s.orbit} />
      <g ref={layer} />
      {people.map((p) => {
        const { x, y } = pos[p.id];
        const awake = night.awake[p.id];
        const first = p.name.split(" ")[0];
        const flood = groupChat && night.chatWoken.includes(p.id);
        return (
          <g key={p.id} data-node={p.id} transform={`translate(${x} ${y})`} className={s.node} data-awake={awake || undefined} data-flood={flood || undefined} data-seat={night.seat === p.id || undefined}>
            <circle data-ring="" r="24" className={s.ring} opacity="0" />
            <g data-buzz="">
              <circle r="21" className={s.nodeDisc} />
              <text className={s.nodeInitial} textAnchor="middle" dy="0.35em">
                {first[0]}
              </text>
              {!awake && (
                <g transform="translate(11 -21)" className={s.nodeMoon}>
                  <circle r="8" />
                  <Moon x={-5} y={-5} width={10} height={10} strokeWidth={2} />
                </g>
              )}
            </g>
            <text className={s.nodeName} textAnchor="middle" y="36">
              {first}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
