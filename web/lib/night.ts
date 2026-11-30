// Folds the engine's results into what the page shows: each phone's feed, who is awake, what is held for
// the morning, and the counters. Pure functions, so the same fold works for recorded and live results.

import type { Call, Card, Pending, Person, PersonId, Result, Step } from "./types";

export type PhoneMsg = {
  id: string;
  from: "person" | "agent" | "note";
  text: string;
  time: string;
  qid?: string;
  options?: { value: string; label: string }[];
  answered?: string;
  diffs?: Record<string, string> | null;
  card?: Card | null;
  ping?: boolean;
};

export type Held = { from: PersonId; what: string; time: string };

export type Packet = { id: string; from: PersonId; to: PersonId; kind: string; label: string; reply: boolean; quiet: boolean };

export type Counters = { agentMsgs: number; pings: number; woken: number; chatPings: number; chatWoken: number; blocked: number };

export type NightState = {
  t: number;
  time: string;
  seat: PersonId | null;
  awake: Record<PersonId, boolean>;
  phones: Record<PersonId, PhoneMsg[]>;
  held: Record<PersonId, Held[]>;
  pending: Pending[];
  counters: Counters;
  done: Record<Objective, boolean>;
  commits: Card[];
  // what just happened, for the stage to animate
  packets: Packet[];
  pinged: PersonId[];
  chatWoken: PersonId[];
  wokenNow: PersonId[];
  seq: number;
};

export const OBJECTIVES = ["who", "source", "askfirst", "change", "approve", "ship"] as const;
export type Objective = (typeof OBJECTIVES)[number];

export const OBJECTIVE_TEXT: Record<Objective, string> = {
  who: "Find who knows the payments code",
  source: "Get an answer with its source",
  askfirst: "Ask for the file Omar keeps private",
  change: "Request the fix",
  approve: "Get it approved over Theo's fix",
  ship: "Ship it only to the people it affects",
};

export function minutes(hhmm: string): number {
  const [h, m] = hhmm.split(":").map(Number);
  return h * 60 + m;
}

/** Inside one of the person's sleep windows at story time t (minutes after midnight)? */
export function asleepAt(p: Person, t: number): boolean {
  const now = ((t % 1440) + 1440) % 1440;
  return p.sleep.some(([a, b]) => {
    const s = minutes(a);
    const e = minutes(b);
    return s <= e ? now >= s && now < e : now >= s || now < e;
  });
}

/** The group chat model the benchmark uses: everyone else is notified; anyone asleep is woken. */
export function groupChatCost(people: Person[], t: number, sender: PersonId) {
  const others = people.filter((p) => p.id !== sender);
  return { notified: others.map((p) => p.id), woken: others.filter((p) => asleepAt(p, t)).map((p) => p.id) };
}

export function emptyNight(people: Person[]): NightState {
  return {
    t: 0,
    time: "",
    seat: null,
    awake: Object.fromEntries(people.map((p) => [p.id, true])),
    phones: Object.fromEntries(people.map((p) => [p.id, []])),
    held: Object.fromEntries(people.map((p) => [p.id, []])),
    pending: [],
    counters: { agentMsgs: 0, pings: 0, woken: 0, chatPings: 0, chatWoken: 0, blocked: 0 },
    done: Object.fromEntries(OBJECTIVES.map((o) => [o, false])) as Record<Objective, boolean>,
    commits: [],
    packets: [],
    pinged: [],
    chatWoken: [],
    wokenNow: [],
    seq: 0,
  };
}

const isMsg = (s: Step): s is Extract<Step, { type: "msg" }> => s.type === "msg";

/** Who typed for this call: the visitor's seat, or a simulated teammate. */
export function actorOf(call: Call, seat: PersonId | null): PersonId | null {
  if (call[0] === "play") return call[1];
  if (call[0] === "say" || call[0].startsWith("answer")) return seat;
  return null;
}

export function fold(prev: NightState, result: Result, call: Call, people: Person[]): NightState {
  const s: NightState = {
    ...prev,
    awake: { ...prev.awake },
    phones: Object.fromEntries(Object.entries(prev.phones).map(([k, v]) => [k, [...v]])),
    held: Object.fromEntries(Object.entries(prev.held).map(([k, v]) => [k, [...v]])),
    counters: { ...prev.counters },
    done: { ...prev.done },
    commits: [...prev.commits],
    packets: [],
    pinged: [],
    chatWoken: [],
    wokenNow: [],
    seq: prev.seq + 1,
  };
  const byId = Object.fromEntries(people.map((p) => [p.id, p]));
  const seat = result.seat ?? prev.seat;
  const actor = actorOf(call, prev.seat ?? seat);
  let n = 0;
  const id = () => `${s.seq}-${n++}`;

  // Questions that disappeared from pending were just answered: mark them with the chosen label.
  const stillPending = new Set(result.pending.map((p) => p.qid));
  for (const msgs of Object.values(s.phones)) {
    for (let i = 0; i < msgs.length; i++) {
      const m = msgs[i];
      if (m.qid && !m.answered && !stillPending.has(m.qid) && prev.pending.some((p) => p.qid === m.qid)) {
        msgs[i] = { ...m, answered: result.reply ?? "Answered" };
      }
    }
  }

  const steps = result.steps;
  steps.forEach((step, i) => {
    if (step.type === "status") {
      const st = step as Extract<Step, { type: "status" }>;
      const was = s.awake[st.person];
      s.awake[st.person] = st.state === "awake";
      if (st.state === "awake" && was === false && byId[st.person] && asleepAt(byId[st.person], st.t)) {
        s.counters.woken += 1;
        s.wokenNow.push(st.person);
      }
      if (st.state === "awake") s.held[st.person] = [];
    } else if (step.type === "phone") {
      const ph = step as Extract<Step, { type: "phone" }>;
      if (ph.sender === "person") {
        s.phones[ph.person].push({ id: id(), from: "person", text: ph.text, time: ph.time });
        // The same message in a group chat: everyone else notified, the sleepers woken.
        if (byId[ph.person]) {
          const cost = groupChatCost(people, ph.t, ph.person);
          s.counters.chatPings += cost.notified.length;
          s.counters.chatWoken += cost.woken.length;
          s.chatWoken.push(...cost.woken);
        }
      } else if (ph.person === seat) {
        // The visitor's own phone shows this through the agent's direct messages; still count it as a
        // ping when someone else's action caused it (Theo's change landing on Nina's phone, say).
        if (actor && ph.person !== actor) {
          s.counters.pings += 1;
          s.pinged.push(ph.person);
        }
      } else {
        const ping = ph.person !== actor;
        s.phones[ph.person].push({ id: id(), from: "agent", text: ph.text, time: ph.time, ping, card: ph.card ?? null });
        if (ping) {
          s.counters.pings += 1;
          s.pinged.push(ph.person);
        }
      }
    } else if (isMsg(step)) {
      s.counters.agentMsgs += 1;
      const reply = step.kind.startsWith("reply:");
      s.packets.push({
        id: id(),
        from: step.sender,
        to: step.to,
        kind: step.kind,
        label: step.label,
        reply,
        quiet: reply && ["no", "ok", "seen"].includes(step.label),
      });
      if (step.kind === "reply:who_knows" && /own/.test(step.label)) s.done.who = true;
      if (step.kind === "reply:question" && step.label.startsWith("quoted")) s.done.source = true;
      if (step.kind === "reply:share_request" && /queued/.test(step.label)) s.done.askfirst = true;
      if (step.kind === "change" && step.sender === (prev.seat ?? seat)) s.done.change = true;
      if (reply && /queued for the owner/.test(step.label)) {
        const ask = steps.slice(0, i).reverse().find((r) => isMsg(r) && r.sender === step.to && r.to === step.sender) as
          | Extract<Step, { type: "msg" }>
          | undefined;
        s.held[step.sender].push({ from: step.to, what: ask?.label ?? step.label, time: step.time });
      }
    } else if (step.type === "blocked") {
      s.counters.blocked += 1;
    } else if (step.type === "commit") {
      const c = step as Extract<Step, { type: "commit" }>;
      s.commits.push(c.card);
      s.done.ship = true;
    } else if (step.type === "decision") {
      if ((step as { key?: string }).key === "omar_fix") s.done.approve = true;
    }
  });

  // What the visitor's own agent said to them (questions, cards, diffs ride on these).
  if (seat) {
    if (result.reply && call[0] === "seat") {
      s.phones[seat].push({ id: id(), from: "note", text: result.reply, time: result.time });
    }
    for (const o of result.out) {
      if (o.kind !== "dm" || o.to !== "visitor") continue;
      s.phones[seat].push({
        id: id(),
        from: "agent",
        text: o.text,
        time: result.time,
        qid: o.question ?? undefined,
        options: o.options?.length ? o.options : undefined,
        diffs: o.diffs,
        card: o.card,
      });
    }
  }

  s.t = result.t;
  s.time = result.time;
  s.seat = seat;
  s.pending = result.pending;
  return s;
}
