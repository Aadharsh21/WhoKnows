import type { Metadata } from "next";
import { API, REPO, SELF_HOST, SLACK_LIVE } from "@/lib/links";
import s from "./privacy.module.css";

export const metadata: Metadata = {
  title: "Privacy: WhoKnows",
  description: "What the WhoKnows website and Slack app collect, and what they don't.",
};

const BASE = process.env.NEXT_PUBLIC_BASE_PATH ?? "";

/** Plain words, only what is true today (rule 11). The Slack part is filled in before the beta opens. */
export default function Privacy() {
  return (
    <main className={s.page}>
      <a className={s.mark} href={`${BASE}/`}>
        whoknows<span>.</span>
      </a>
      <h1 className={s.title}>Privacy</h1>
      <p className={s.date}>Last updated 30 November 2026</p>

      <h2>This website</h2>
      <p>
        It collects nothing about you: no analytics, no cookies, and nothing you type leaves your browser. The demo runs there too. What you play is kept in this tab only, so a
        reload opens where you left off, and it is gone when you close the tab. Fonts and the engine are served from this site.
      </p>
      {API && <p>The Get WhoKnows section sends one empty request to our server to wake it up. Nothing about you is in it.</p>}

      <h2>The Slack app</h2>
      {SLACK_LIVE ? (
        <p>
          It stores your workspace&apos;s ID and its access token (encrypted), the GitHub accounts people link, the notes people save to their own
          agent, and requests waiting for someone&apos;s yes. It does not read your Slack channels or store your email address. A team&apos;s owner can
          delete all of it from the app&apos;s Home tab.
        </p>
      ) : (
        <p>The Slack app isn&apos;t open yet. Before it opens, this section will list exactly what it stores and how to delete it.</p>
      )}

      <h2>Running it yourself</h2>
      <p>
        If you host WhoKnows on your own server, everything stays there. See the{" "}
        <a className="link" href={SELF_HOST}>
          self-hosting guide
        </a>
        .
      </p>

      <h2>Questions</h2>
      <p>
        WhoKnows is made by Aadharsh Arunn and Swayam Vinod Sugandhi. Ask anything by opening an issue on{" "}
        <a className="link" href={`${REPO}/issues`}>
          GitHub
        </a>
        .
      </p>

      <p className={s.back}>
        <a className="link" href={`${BASE}/`}>
          Back to WhoKnows
        </a>
      </p>
    </main>
  );
}
