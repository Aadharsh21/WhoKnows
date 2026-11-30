"use client";

import { useEffect, useRef } from "react";
import { reduced } from "@/lib/motion";
import { Spring, SPRINGS } from "@/lib/spring";

/** Paused things get smaller (plan 9.2.1), as Apple Music shrinks the artwork when you pause: the phone you are not
 *  playing settles to 0.94 and dims to 0.8 (the plan said 0.7; 0.8 keeps its small print above 4.5:1 on the night). A seat switch springs both (the `ui` spring), so a switch halfway
 *  through another switch carries its speed instead of restarting. */
export default function Paused({ paused, className, children, ...rest }: { paused: boolean; className?: string; children: React.ReactNode } & React.HTMLAttributes<HTMLDivElement>) {
  const el = useRef<HTMLDivElement>(null);
  const spring = useRef<Spring | null>(null);

  useEffect(() => {
    const node = el.current;
    if (!node) return;
    const paint = (v: number) => {
      node.style.scale = String(1 - 0.06 * v);
      node.style.opacity = String(1 - 0.2 * v);
    };
    spring.current = new Spring(paused ? 1 : 0, paint, SPRINGS.ui);
    paint(paused ? 1 : 0);
    return () => spring.current?.stop();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (reduced()) spring.current?.set(paused ? 1 : 0);
    else spring.current?.to(paused ? 1 : 0);
  }, [paused]);

  return (
    <div ref={el} className={className} data-paused={paused || undefined} {...rest}>
      {children}
    </div>
  );
}
