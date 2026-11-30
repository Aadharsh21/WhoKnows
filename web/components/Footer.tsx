import { REPO, DISCORD, VIDEO } from "./Header";
import FooterMark from "./FooterMark";
import s from "./Footer.module.css";

const WORDS = [
  { label: "Play it in Discord", href: DISCORD },
  { label: "Read the code", href: REPO },
  { label: "Watch the demo", href: VIDEO },
];

export default function Footer() {
  return (
    <footer className={s.footer} data-tone="dark">
      <div className={s.top}>
        <div className={s.about}>
          <p className={s.kick}>Built in 36 hours at DevHacks 2026</p>
          <p>
            WhoKnows gives every teammate an agent. At night the agents find who knows the code, answer from shareable notes with the source, and hold
            everything else until people wake up.
          </p>
        </div>
        <nav className={s.cols} aria-label="Footer">
          <div>
            <p className={s.kick}>On this page</p>
            <a className="link link-bare" href="#mission">Play the night</a>
            <a className="link link-bare" href="#night">Every message</a>
            <a className="link link-bare" href="#numbers">The numbers</a>
            <a className="link link-bare" href="#break">Break the gate</a>
          </div>
          <div>
            <p className={s.kick}>Elsewhere</p>
            <a className="link link-bare" href={REPO} target="_blank" rel="noreferrer">
              GitHub
            </a>
            <a className="link link-bare" href={DISCORD} target="_blank" rel="noreferrer">
              Discord sandbox
            </a>
            <a className="link link-bare" href={VIDEO} target="_blank" rel="noreferrer">
              Demo video
            </a>
          </div>
        </nav>
      </div>

      <div className={s.marquee}>
        <div className={s.track}>
          {[0, 1].map((k) => (
            <span key={k} aria-hidden={k === 1 || undefined}>
              {WORDS.map((w) => (
                <a key={w.label} href={w.href} target="_blank" rel="noreferrer" tabIndex={k === 1 ? -1 : undefined}>
                  {w.label}
                </a>
              ))}
            </span>
          ))}
        </div>
      </div>

      <FooterMark className={s.mark} />
      <div className={s.bottom}>
        <span>By Aadharsh Arunn and Swayam Vinod Sugandhi</span>
        <span>Type: Geist, Geist Mono, Instrument Serif, Departure Mono</span>
      </div>
    </footer>
  );
}
