// Shapes of what whoknows.web.WebLive returns. The page renders only these.

export type PersonId = string;

export type Person = {
  id: PersonId;
  name: string;
  role: string;
  sleep: [string, string][];
  policy?: { auto?: string[]; ask?: string[]; never?: string[] };
};

export type Part = { id: string; name: string; owner?: string | null; paths?: string[]; keywords?: string[] };

export type Scenario = {
  team: { project: { name: string; about: string; demo: string; day: string }; people: Person[]; parts: Part[] };
  workspaces: Record<PersonId, Record<string, string>>;
};

export type Card = {
  owner: PersonId;
  path: string;
  part?: string;
  message?: string;
  requested_by?: PersonId[];
  at?: string;
  by_rule?: boolean;
  added: number;
  removed: number;
  diff?: string;
  held_back?: string;
};

export type Step =
  | { type: "status"; t: number; time: string; person: PersonId; state: "awake" | "asleep" }
  | { type: "phone"; t: number; time: string; person: PersonId; sender: "person" | "agent"; text: string; card?: Card }
  | { type: "msg"; t: number; time: string; sender: PersonId; to: PersonId; kind: string; label: string; files: string[] }
  | { type: "blocked"; t: number; time: string; sender: PersonId; to: PersonId; kind: string; reason: string }
  | { type: "commit"; t: number; time: string; card: Card }
  | { type: "decision"; t: number; time: string; person: PersonId; key: string; prompt: string; value?: string }
  | { type: string; t: number; time: string; [k: string]: unknown };

export type Out = {
  kind: "dm" | "channel";
  to: string;
  text: string;
  card: Card | null;
  question: string | null;
  options: { value: string; label: string }[];
  diffs: Record<string, string> | null;
};

export type Pending = { qid: string; person: PersonId; key: string; prompt: string; options: { value: string; label: string }[] };

export type Result = {
  reply: string | null;
  steps: Step[];
  out: Out[];
  t: number;
  time: string;
  seat: PersonId | null;
  pending: Pending[];
  result?: unknown;
  tier?: string;
};

export type Call = [string, ...string[]];

export type Recording = { script: Call[]; results: Result[] };

export type Bench = {
  main: {
    team: number;
    weeks: number;
    questions: number;
    seeds?: number;
    arms: Record<string, Record<string, number>>;
  };
  assumptions?: string[];
  [k: string]: unknown;
};
