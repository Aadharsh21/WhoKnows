// The mission as beats the visitor plays. Each beat is a list of engine calls; the first ones match the
// recorded script exactly (web.MISSION), so they answer instantly. Anything else goes to the live engine.

import type { Call } from "./types";

export type Beat = {
  id: string;
  kind: "start" | "chip" | "sleep" | "morning";
  label: string;
  calls: Call[];
  /** calls that run on their own right after (a simulated teammate acting) */
  then?: { caption: string; calls: Call[] };
};

export const BEATS: Beat[] = [
  { id: "start", kind: "start", label: "Start as Nina", calls: [["seat", "nina"]] },
  { id: "who", kind: "chip", label: "Who knows the payments code?", calls: [["say", "Who knows the payments code?"]] },
  { id: "why", kind: "chip", label: "Why would a retry get a 409?", calls: [["say", "Why would a retry get a 409?"]] },
  { id: "file", kind: "chip", label: "Send me drafts/charge-fix-wip.py from Omar", calls: [["say", "Send me drafts/charge-fix-wip.py from Omar"]] },
  { id: "call", kind: "chip", label: "Can Theo hop on a call?", calls: [["say", "Can Theo hop on a call?"]] },
  {
    id: "change",
    kind: "chip",
    label: "Ask Omar's agent to make charge.py send the same Idempotency-Key on every retry",
    calls: [["skip_to", "01:35"], ["say", "Ask Omar's agent to make charge.py send the same Idempotency-Key on every retry"]],
    then: {
      caption: "1:38 AM. Theo, still up, asks Omar's agent for a different fix to the same lines.",
      calls: [["skip_to", "01:38"], ["play", "theo", "tell omar's agent to drop the retry from charge.py for the demo"]],
    },
  },
  {
    id: "time",
    kind: "chip",
    label: "I need 10 min with Omar before the demo",
    calls: [["skip_to", "01:40"], ["say", "I need 10 min with Omar before the demo"]],
  },
  {
    id: "sleep",
    kind: "sleep",
    label: "Sleep until 7:00 AM",
    calls: [
      ["skip_to", "06:31"],
      ["play", "priya", "I need 10 min with Omar before the demo"],
      ["skip_to", "06:46"],
      ["play", "sofia", "I need 5 min with Omar before the demo"],
      ["skip_to", "06:59"],
      ["seat", "omar"],
      ["skip_to", "07:00"],
    ],
  },
  {
    id: "docstring",
    kind: "morning",
    label: "Back to Nina: ask Omar's agent to add a docstring to charge.py",
    calls: [["skip_to", "07:49"], ["seat", "nina"], ["skip_to", "07:50"], ["say", "Ask Omar's agent to add a docstring to charge.py"]],
  },
];

/** The order the recording answers Omar's morning questions in (any other order goes live). */
export const MORNING_ORDER = ["omar_receipts", "omar_fix", "omar_share", "omar_slot", "omar_trust"];
