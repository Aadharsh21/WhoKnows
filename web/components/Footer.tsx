import { DiscordMark, GithubMark } from "./icons";
import { REPO, DISCORD } from "./Nav";
import s from "./Footer.module.css";

export default function Footer() {
  return (
    <footer className={s.footer}>
      <div className={s.top}>
        <p className={s.big}>Built in 36 hours at DevHacks 2026.</p>
        <div className={s.actions}>
          <a href={REPO} className="pill pill-primary" target="_blank" rel="noreferrer">
            <GithubMark size={16} /> View the code
          </a>
          <a href={DISCORD} className="pill pill-ghost" target="_blank" rel="noreferrer">
            <DiscordMark size={16} /> Play it in Discord
          </a>
        </div>
      </div>
      <div className={s.bottom}>
        <span>By Aadharsh Arunn and Swayam Vinod Sugandhi</span>
        <a href="https://youtu.be/fG9bHwREPaI" target="_blank" rel="noreferrer">
          Demo video
        </a>
        <a href={`${REPO}/blob/main/docs/design.md`} target="_blank" rel="noreferrer">
          How it works
        </a>
        <span className={s.fonts}>Type: Geist, Geist Mono, Instrument Serif, Departure Mono</span>
      </div>
    </footer>
  );
}
