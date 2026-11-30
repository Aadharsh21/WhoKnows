"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { X } from "lucide-react";
import { reduced } from "@/lib/motion";
import { Spring, SPRINGS } from "@/lib/spring";
import s from "./SourceSheet.module.css";

export type Source = { person: string; name: string; path: string; quote: string; from: DOMRect | null };

/**
 * The real file behind a quoted answer, with the quoted passage marked (plan 9.2.5, the source sheet). It grows from
 * the chip that opened it on the `ui` spring and shuts in about half the time. Escape, the close button, a tap on the
 * dim backdrop, or (on touch) pulling it down closes it, with rubber banding past the edge. The file text comes from
 * the scenario the engine runs on, so what you read is exactly what the gate checked the quote against.
 */
export default function SourceSheet({ source, files, onClose }: { source: Source | null; files: Record<string, Record<string, string>>; onClose: () => void }) {
  const panel = useRef<HTMLDivElement>(null);
  const closeBtn = useRef<HTMLButtonElement>(null);
  const spring = useRef<Spring | null>(null);
  const [shown, setShown] = useState<Source | null>(null);
  const returnTo = useRef<HTMLElement | null>(null);

  // Open: remember focus, grow from the chip. Close: shrink back toward it, then unmount.
  useEffect(() => {
    if (source) {
      returnTo.current = document.activeElement as HTMLElement | null;
      setShown(source);
      return;
    }
    if (!shown) return;
    const sp = spring.current;
    if (!sp || reduced()) {
      setShown(null);
      returnTo.current?.focus?.();
      return;
    }
    // closing takes about half of opening: a stiffer spring toward 0
    const close = new Spring(sp.value, paint, { response: 0.2, damping: 1 }, () => {
      setShown(null);
      returnTo.current?.focus?.();
    });
    close.velocity = sp.velocity;
    sp.stop();
    close.to(0);
    return () => close.stop();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [source]);

  function paint(v: number) {
    const el = panel.current;
    if (!el) return;
    el.style.opacity = String(Math.min(1, v * 1.4));
    el.style.scale = String(0.9 + 0.1 * v);
    el.parentElement!.style.setProperty("--veil", String(0.35 * v));
  }

  useEffect(() => {
    const el = panel.current;
    if (!shown || !el) return;
    // origin-aware: the sheet grows from the chip
    if (shown.from) {
      const r = el.getBoundingClientRect();
      el.style.transformOrigin = `${shown.from.left + shown.from.width / 2 - r.left}px ${shown.from.top + shown.from.height / 2 - r.top}px`;
    }
    closeBtn.current?.focus({ preventScroll: true });
    const sp = new Spring(0, paint, SPRINGS.ui);
    spring.current = sp;
    if (reduced()) sp.set(1);
    else sp.to(1);
    // the marked passage scrolls into view inside the sheet
    el.querySelector("mark")?.scrollIntoView({ block: "center" });
    return () => sp.stop();
  }, [shown]);

  useEffect(() => {
    if (!shown) return;
    const key = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [shown, onClose]);

  // Pull down to close on touch, with rubber banding: offset = (1 - 1 / (d * 0.55 / h + 1)) * h
  const drag = useRef<{ y: number; h: number } | null>(null);
  const onPointerDown = (e: React.PointerEvent) => {
    if (e.pointerType !== "touch") return;
    drag.current = { y: e.clientY, h: panel.current?.offsetHeight ?? 600 };
  };
  const onPointerMove = (e: React.PointerEvent) => {
    const d = drag.current;
    if (!d || !panel.current) return;
    const dy = Math.max(0, e.clientY - d.y);
    const off = (1 - 1 / ((dy * 0.55) / d.h + 1)) * d.h;
    panel.current.style.translate = `0 ${off}px`;
  };
  const onPointerUp = (e: React.PointerEvent) => {
    const d = drag.current;
    drag.current = null;
    if (!d || !panel.current) return;
    const dy = e.clientY - d.y;
    panel.current.style.translate = "";
    if (dy > 90) onClose();
  };

  if (!shown) return null;
  const text = files[shown.person]?.[shown.path] ?? "";
  // The answer joins wrapped lines with a space, so match the quote with any whitespace between its words.
  const re = new RegExp(shown.quote.trim().split(/\s+/).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("\\s+"));
  const hit = text.match(re);
  const at = hit?.index ?? -1;
  const len = hit?.[0].length ?? 0;
  return createPortal(
    <div className={s.layer} onClick={onClose}>
      <div
        ref={panel}
        className={s.sheet}
        role="dialog"
        aria-modal="true"
        aria-label={`${shown.name}'s ${shown.path}`}
        onClick={(e) => e.stopPropagation()}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
      >
        <div className={s.grab} aria-hidden="true" />
        <div className={s.top}>
          <div>
            <p className={s.kick}>{shown.name}&apos;s notes, shared with your agent</p>
            <p className={s.path}>{shown.path}</p>
          </div>
          <button ref={closeBtn} type="button" className={s.close} onClick={onClose} aria-label="Close the file">
            <X size={18} strokeWidth={1.5} />
          </button>
        </div>
        <pre className={s.file}>
          {at >= 0 ? (
            <>
              {text.slice(0, at)}
              <mark>{text.slice(at, at + len)}</mark>
              {text.slice(at + len)}
            </>
          ) : (
            text
          )}
        </pre>
        <p className={s.foot}>The gate checked that the quote is word for word from this file before it left {shown.name}&apos;s agent.</p>
      </div>
    </div>,
    document.body,
  );
}
