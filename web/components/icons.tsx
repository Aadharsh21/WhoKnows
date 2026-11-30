import { siDiscord, siGithub } from "simple-icons";

// Real brand marks (simple-icons, CC0), drawn at the text color.
export function GithubMark({ size = 16 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" fill="currentColor">
      <path d={siGithub.path} />
    </svg>
  );
}
export function DiscordMark({ size = 16 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" fill="currentColor">
      <path d={siDiscord.path} />
    </svg>
  );
}
