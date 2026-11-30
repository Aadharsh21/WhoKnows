"use client";

import { useEffect, useRef } from "react";
import { gsap, ScrollTrigger, reduced } from "@/lib/motion";
import Wordmark, { type WordmarkHandle } from "./Wordmark";

/** The record's end (plan 9.2.5, beat 6): the giant "whoknows." assembles when the footer is 40% in view, over
 *  1.2 s, then leans and scatters a little under the pointer (more on press). */
export default function FooterMark({ className }: { className?: string }) {
  const mark = useRef<WordmarkHandle>(null);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const wm = mark.current;
    if (!wm || !box.current || reduced()) return;
    wm.state.scatter = 1;
    const st = ScrollTrigger.create({
      trigger: box.current.closest("footer"),
      start: "top 60%",
      once: true,
      onEnter: () => gsap.to(wm.state, { scatter: 0, duration: 1.2, ease: "expo.out" }),
    });
    return () => st.kill();
  }, []);

  return (
    <div ref={box} className={className} aria-hidden="true">
      <Wordmark ref={mark} initial={0} interactive press={0.5} />
    </div>
  );
}
