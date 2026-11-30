"use client";

import { useEffect, useRef } from "react";
import { registerWindow, type FieldHandle, type Mood } from "@/lib/field";

export type MoodName = "hero" | "night" | "glow";

const MOODS: Record<MoodName, Mood> = {
  hero: { day: 1, pull: 1 },
  night: { day: 0, flat: 520 },
  glow: { day: 1, paper: 0.84, grain: 0, tint: 1 },
};

/**
 * A window onto the page's one field (lib/field.ts): it fills its positioned parent and tells the renderer
 * where to draw and in which mood. Its own CSS background is the stand-in when WebGL is missing; once the
 * field is live (html.field-live) the stand-in goes transparent and the canvas behind the page shows through.
 * `onHandle` gives the section the handle, so it can tween `day`, `wipe` or `paper` itself.
 */
export default function FieldWindow({
  mood,
  seed = 0,
  z = 0,
  className,
  onHandle,
}: {
  mood: MoodName;
  seed?: number;
  z?: number;
  className?: string;
  onHandle?: (h: FieldHandle | null) => void;
}) {
  const el = useRef<HTMLDivElement>(null);
  const cb = useRef(onHandle);
  cb.current = onHandle;

  useEffect(() => {
    if (!el.current) return;
    const h = registerWindow(el.current, { ...MOODS[mood], seed }, z);
    cb.current?.(h);
    return () => {
      cb.current?.(null);
      h.remove();
    };
  }, [mood, seed, z]);

  return <div ref={el} className={`field-window field-${mood} ${className ?? ""}`} aria-hidden="true" />;
}
