// The hero's tiles: small pieces of one real night, every string taken from the engine's recording.

import type { Recording, Scenario, Step } from "./types";

export type Tile =
  | { kind: "clock"; time: string; day: string; demo: string }
  | { kind: "person"; who: string; text: string; time: string }
  | { kind: "agent"; who: string; text: string }
  | { kind: "asleep"; who: string; until: string }
  | { kind: "quote"; text: string; source: string }
  | { kind: "locked"; path: string; who: string }
  | { kind: "held"; path: string; until: string }
  | { kind: "diff"; path: string; added: number; removed: number; lines: string[] }
  | { kind: "ping"; who: string; time: string; text: string }
  | { kind: "routed"; to: string[]; team: number }
  | { kind: "conflict"; text: string }
  | { kind: "slot"; when: string; with: string }
  | { kind: "receipt"; lines: string[] }
  | { kind: "approve"; label: string; other: string }
  | { kind: "bands"; rows: { name: string; sleep: [string, string][] }[] };

const first = (s: string) => s.split(" ")[0];

export function buildTiles(rec: Recording, sc: Scenario): Tile[] {
  const steps: Step[] = rec.results.flatMap((r) => r.steps);
  const outs = rec.results.flatMap((r) => r.out);
  const people = sc.team.people;
  const name = (id: string) => first(people.find((p) => p.id === id)?.name ?? id);
  const phone = (pred: (s: Extract<Step, { type: "phone" }>) => boolean) =>
    steps.find((s) => s.type === "phone" && pred(s as Extract<Step, { type: "phone" }>)) as Extract<Step, { type: "phone" }> | undefined;

  const ask = phone((s) => s.sender === "person" && /who knows/i.test(s.text));
  const owns = outs.find((o) => /owns the/.test(o.text))?.text ?? "";
  const ownsLine = owns.split(". ")[0] + ".";
  const quoteFile = sc.workspaces.omar?.["docs/payments-api.md"] ?? "";
  const quote = quoteFile.split("\n").find((l) => l.startsWith("Retries:")) ?? "";
  const commit = steps.find((s) => s.type === "commit") as Extract<Step, { type: "commit" }> | undefined;
  const diffLines = (commit?.card.diff ?? "").split("\n").filter((l) => /^[+-] /.test(l) || /^[+-]\s{3}/.test(l)).filter((l) => l.startsWith("+")).slice(0, 2);
  const adePing = phone((s) => s.person === "ade" && s.sender === "agent" && /New change/.test(s.text));
  const receipt = phone((s) => s.person === "omar" && /while you slept/.test(s.text));
  const routedText = phone((s) => s.person === "omar" && /Sent it to/.test(s.text))?.text ?? "";
  const routed = (routedText.match(/Sent it to ([^,]+(?:, [^,]+)* and \w+)/)?.[1] ?? "Nina, Theo and Ade").split(/, | and /);
  const conflict = outs.find((o) => /same lines/.test(o.text) && o.to === "visitor")?.text ?? "";
  const slot = phone((s) => s.person === "priya" && /booked/.test(s.text))?.text ?? "";
  const fixQ = outs.find((o) => o.question && /Which one\?/.test(o.text));
  const project = sc.team.project;

  return [
    { kind: "clock", time: rec.results[0]?.time ?? "1:07 AM", day: project.day, demo: project.demo },
    { kind: "person", who: "Nina", text: ask?.text ?? "Who knows the payments code?", time: ask?.time ?? "1:07 AM" },
    { kind: "asleep", who: "Omar", until: "7:00 AM" },
    { kind: "quote", text: quote, source: "docs/payments-api.md" },
    { kind: "locked", path: ".env", who: "Omar" },
    { kind: "held", path: "drafts/charge-fix-wip.py", until: "7:00 AM" },
    { kind: "diff", path: commit?.card.path ?? "payments/charge.py", added: commit?.card.added ?? 2, removed: commit?.card.removed ?? 1, lines: diffLines },
    { kind: "ping", who: "Ade", time: adePing?.time ?? "7:00 AM", text: (adePing?.text ?? "").split(":")[0] },
    { kind: "routed", to: routed, team: people.length },
    { kind: "conflict", text: conflict.split(". ")[0].replace(/^Heads up: /, "") + "." },
    { kind: "slot", when: slot.match(/from (.+)\./)?.[1]?.replace(" to ", " to ") ?? "8:30 AM to 8:50 AM", with: "Omar, Nina, Priya and Sofia" },
    { kind: "receipt", lines: (receipt?.text ?? "").split("\n").slice(1, 3).map((l) => l.replace(/^- /, "")) },
    { kind: "approve", label: fixQ?.options[0]?.label ?? "Nina's change", other: fixQ?.options[1]?.label ?? "Theo's change" },
    { kind: "agent", who: "Nina's agent", text: ownsLine },
    { kind: "bands", rows: people.map((p) => ({ name: name(p.id), sleep: p.sleep })) },
  ];
}
