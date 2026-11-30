// Every link and switch the page uses, in one place, so a launch flips flags instead of editing copy.

const BASE = process.env.NEXT_PUBLIC_BASE_PATH ?? "";

export const REPO = "https://github.com/swadlabs/WhoKnows";
export const DOCS = `${REPO}/tree/main/docs`;
export const SELF_HOST = `${REPO}/blob/main/docs/hosting.md`;
export const RELEASES = `${REPO}/releases`;
export const VIDEO = "https://youtu.be/fG9bHwREPaI";
export const PRIVACY = `${BASE}/privacy/`;

/** The hosted API on Railway. Empty until it is set at build time; nothing on the page calls it without it. */
export const API = (process.env.NEXT_PUBLIC_API_URL ?? "").replace(/\/$/, "");
/** The Slack beta is open: show "Add to Slack" and the Slack answers in the questions. */
export const SLACK_LIVE = process.env.NEXT_PUBLIC_SLACK_LIVE === "1" && API !== "";
export const SLACK_INSTALL = `${API}/slack/install`;
/** A release exists on PyPI and GHCR: show `pipx install whoknows` and `docker run` instead of the clone steps. */
export const RELEASED = process.env.NEXT_PUBLIC_RELEASED === "1";

/** The headline's first line (plan 8.2, D18). Line 2 is always the wordmark. */
export const HEADLINE = "Who wrote this?";

/** Old and short anchors that still land somewhere (plan 9.2). */
export const ANCHOR_ALIASES: Record<string, string> = {
  "#rogue": "#break",
  "#demo": "#mission",
  "#day": "#night",
};
