"use client";

import { useEffect, useRef, useState } from "react";
import { Search, Moon, Sun } from "lucide-react";
import { DiscordMark, GithubMark } from "./icons";
import s from "./Nav.module.css";

export const REPO = "https://github.com/Aadharsh21/WhoKnows";
export const DISCORD = "https://discord.gg/NdTDPptqSs";

export default function Nav({
  onAsk,
  mode,
  onMode,
}: {
  onAsk: (text: string) => void;
  mode: "night" | "morning";
  onMode: () => void;
}) {
  const [scrolled, setScrolled] = useState(false);
  const [open, setOpen] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const on = () => setScrolled(window.scrollY > 24);
    on();
    window.addEventListener("scroll", on, { passive: true });
    return () => window.removeEventListener("scroll", on);
  }, []);

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      const typing = (e.target as HTMLElement)?.closest("input, textarea");
      if (e.key === "/" && !typing) {
        e.preventDefault();
        setOpen(true);
        input.current?.focus();
      }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    const text = input.current?.value.trim() ?? "";
    onAsk(text);
    if (input.current) input.current.value = "";
    input.current?.blur();
    setOpen(false);
  };

  return (
    <>
    <a href="#main" className="skip">
      Skip to the demo
    </a>
    <header className={s.nav} data-scrolled={scrolled || undefined}>
      <div className={s.left}>
        <a href="#top" className={s.mark} aria-label="WhoKnows, back to top">
          WhoKnows
        </a>
        <nav aria-label="Sections" className={s.links}>
          <a href="#mission">Demo</a>
          <a href="#night">The night</a>
          <a href="#numbers">Numbers</a>
          <a href="#break">Break it</a>
        </nav>
      </div>

      <form className={s.ask} data-open={open || undefined} onSubmit={submit} role="search">
        <label htmlFor="ask" className="sr-only">
          Ask the team anything
        </label>
        <Search size={15} strokeWidth={1.75} aria-hidden="true" className={s.askIcon} />
        <input
          id="ask"
          ref={input}
          type="text"
          name="q"
          placeholder="Ask the team anything"
          autoComplete="off"
          maxLength={600}
          onFocus={() => setOpen(true)}
          onBlur={() => setOpen(false)}
        />
        <kbd className={s.kbd} aria-hidden="true">
          /
        </kbd>
      </form>

      <div className={s.right}>
        <button
          type="button"
          className={s.icon}
          onClick={onMode}
          aria-label={mode === "night" ? "Switch to morning colors" : "Switch to night colors"}
          title={mode === "night" ? "Morning" : "Night"}
        >
          {mode === "night" ? <Sun size={16} strokeWidth={1.75} /> : <Moon size={16} strokeWidth={1.75} />}
        </button>
        <a href={REPO} className={s.text} target="_blank" rel="noreferrer">
          <GithubMark size={15} />
          <span>GitHub</span>
        </a>
        <a href={DISCORD} className="pill pill-primary pill-small" target="_blank" rel="noreferrer">
          <DiscordMark size={15} />
          <span className={s.hideSm}>Try it in</span> Discord
        </a>
      </div>
    </header>
    </>
  );
}
