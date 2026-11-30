"""The engine for the website: the same Live night the Discord bot plays, driven from a browser.

WebLive runs without git (history comes from a JSON snapshot) and without a
model (free text goes through the rule-based understander). Every call returns
plain JSON: the bot's direct reply, the new network steps, and the new messages
for the visitor and for the simulated teammates. The page renders only what
comes back from here, so every message on screen is a real one.

Standard library only, so it runs under Pyodide in a Web Worker.
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from . import clock, counterfactual, scenario
from .live import Live, Out
from .policy import ASK, AUTO, NEVER, normalize

VISITOR = "visitor"


def _out(o: Out) -> dict:
    return {"kind": o.kind, "to": o.to, "text": o.text, "card": o.card, "question": o.question,
            "options": [{"value": v, "label": label} for v, label in o.options], "diffs": o.diffs}


class WebLive(Live):
    GIT = False

    def __init__(self):
        self._steps: list[dict] = []
        super().__init__(ai=None)

    # ------------------------------------------------------------ plumbing

    def on_step(self, s: dict) -> None:
        self._steps.append(s)
        super().on_step(s)

    def _start_over_if_quiet(self, now: float):
        return None  # one visitor, one night: never restart it under them

    def _drain(self, reply=None, **extra) -> dict:
        steps, out = self._steps, self.out
        self._steps, self.out = [], []
        return {"reply": reply, "steps": steps, "out": [_out(o) for o in out], "t": self.net.t,
                "time": clock.fmt(self.net.t), "seat": self.seat_of(VISITOR),
                "pending": self.pending_for(VISITOR), **extra}

    def pending_for(self, user) -> list[dict]:
        return [{"qid": qid, "person": person, "key": item.key, "prompt": item.prompt,
                 "options": [{"value": v, "label": label} for v, label in item.options]}
                for qid, (person, item) in self.pending.items() if self.seats.get(person) == user]

    # ------------------------------------------------------------- the API

    def begin(self) -> dict:
        """Everything recorded since the night began (the 1:07 AM status of every phone)."""
        return self._drain()

    def reset(self) -> None:
        self._steps = []
        super().reset()

    def restart(self) -> dict:
        self.seats.clear()
        self.reset()
        return self._drain()

    def seat(self, person: str) -> dict:
        if person not in self.net.agents:
            return self._drain(f"There's nobody called {person} on the team.")
        return self._drain(self.take_seat(VISITOR, person))

    def say(self, text: str) -> dict:
        """The visitor types into their seat's phone."""
        return self._drain(self.handle(VISITOR, str(text)[:600], now=0.0))

    def play(self, person: str, text: str) -> dict:
        """A simulated teammate types (Theo at 1:38, say). They hold the seat only while typing."""
        user = f"sim:{person}"
        if person not in self.net.agents or (person in self.seats and self.seats[person] != user):
            return self._drain(f"{person} isn't free to play.")
        self.seats[person] = user
        try:
            reply = self.handle(user, str(text)[:600], now=0.0)
        finally:
            self.seats.pop(person, None)
        return self._drain(reply)

    def answer_question(self, qid: str, value: str) -> dict:
        return self._drain(self.answer(VISITOR, qid, value, now=0.0))

    def answer_key(self, key: str, value: str) -> dict:
        """Answer the visitor's pending question with this decision key (for scripts and tests)."""
        qid = next((p["qid"] for p in self.pending_for(VISITOR) if p["key"] == key), None)
        if qid is None:
            return self._drain(f"No question waiting for {key}.")
        return self.answer_question(qid, value)

    def skip_to(self, hhmm: str) -> dict:
        return self._drain(self.move_clock(hhmm))

    def set_rule(self, person: str, path: str, tier: str) -> dict:
        """Change one file's sharing rule for a teammate. Always-private files stay private."""
        if person not in self.net.agents or tier not in (AUTO, ASK, NEVER):
            return self._drain("That rule can't be set.")
        policy = self.net.agents[person].policy
        path = normalize(path)
        policy.auto = tuple(r for r in policy.auto if r != path)
        policy.ask = tuple(r for r in policy.ask if r != path)
        policy.never = tuple(r for r in policy.never if r != path)
        policy.ask_first.discard(path)
        if tier == NEVER:
            policy.never += (path,)
        elif tier == ASK:
            policy.ask_first.add(path)  # ask_first wins over a matching auto glob
        else:
            policy.auto = (path,) + policy.auto
        now = policy.tier(path)
        self.net.record("rule", person=person, path=path, tier=now)
        return self._drain(None, tier=now)

    def probe(self, sender: str, to: str, kind: str, body) -> dict:
        """Send one raw message from any agent (or an outsider) through the real network and gates."""
        if isinstance(body, str):
            try:
                body = json.loads(body)
            except ValueError:
                return self._drain(None, result={"status": "error", "reason": "not JSON"})
        return self._drain(None, result=self.net.send(str(sender), str(to), str(kind), body))

    def group_chat_cost(self, t: int | None = None, sender: str | None = None) -> dict:
        """The same message sent to a group chat instead: who it reaches and who it wakes.
        Uses everyone's real sleep windows, even if the visitor woke someone early."""
        t = self.net.t if t is None else t
        sender = sender or self.seat_of(VISITOR) or "nina"
        return counterfactual.group_chat_cost(scenario.PEOPLE, t, sender)


# ---------------------------------------------------------------- the mission

# The night the site plays, as calls on WebLive. The first OPENING calls are recorded at build time
# (opening.json) so the page can play them before the engine has loaded in the browser.
MISSION = [
    ("seat", "nina"),
    ("say", "Who knows the payments code?"),
    ("say", "Why would a retry get a 409?"),
    ("say", "Send me drafts/charge-fix-wip.py from Omar"),
    ("say", "Can Theo hop on a call?"),
    ("skip_to", "01:35"),
    ("say", "Ask Omar's agent to make charge.py send the same Idempotency-Key on every retry"),
    ("skip_to", "01:38"),
    ("play", "theo", "tell omar's agent to drop the retry from charge.py for the demo"),
    ("skip_to", "01:40"),
    ("say", "I need 10 min with Omar before the demo"),
    ("skip_to", "06:31"),
    ("play", "priya", "I need 10 min with Omar before the demo"),
    ("skip_to", "06:46"),
    ("play", "sofia", "I need 5 min with Omar before the demo"),
    ("skip_to", "06:59"),
    ("seat", "omar"),
    ("skip_to", "07:00"),
    ("answer_key", "omar_receipts", "ok"),
    ("answer_key", "omar_fix", "nina"),
    ("answer_key", "omar_share", "share"),
    ("answer_key", "omar_slot", "yes"),
    ("answer_key", "omar_trust", "yes"),
    ("skip_to", "07:49"),
    ("seat", "nina"),
    ("skip_to", "07:50"),
    ("say", "Ask Omar's agent to add a docstring to charge.py"),
]
OPENING = 3


def play_script(live: WebLive, script) -> list[dict]:
    """Run calls on a WebLive and return what each one returned."""
    results = [live.begin()]
    for name, *args in script:
        results.append(getattr(live, name)(*args))
    return results


def mission() -> dict:
    """Recorded results of the whole mission, for the page and for the golden test."""
    results = play_script(WebLive(), MISSION)
    return {"script": [list(c) for c in MISSION], "results": results}


# The browser gets the engine, never the Discord client.
LEAVE_OUT = {"bot.py", "store.py", "transport.py", "accounts.py", "auth.py", "api.py"}  # Discord, SQLite, sockets: none exist in the browser
ZIP_TIME = (2026, 1, 1, 0, 0, 0)  # fixed, so the zip is the same bytes on every build


def package_zip(dest: Path) -> list[str]:
    """Zip the whoknows package (Python files only, no bot) with fixed timestamps."""
    src = Path(__file__).resolve().parent
    names = sorted(p.name for p in src.glob("*.py") if p.name not in LEAVE_OUT)
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for name in names:
            info = zipfile.ZipInfo(f"whoknows/{name}", ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, (src / name).read_bytes())
    return names


def export(outdir) -> dict:
    """Write what the website's engine needs: the package, the team, and the recorded mission."""
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    modules = package_zip(outdir / "whoknows.zip")
    team = {"project": scenario.PROJECT, "people": scenario.PEOPLE, "parts": scenario.PARTS}
    (outdir / "scenario.json").write_text(json.dumps(
        {"team": team, "workspaces": scenario.WORKSPACES, "commits": scenario.snapshot_commits()}, indent=1))
    full = mission()
    opening = {"script": full["script"][:OPENING], "results": full["results"][:OPENING + 1]}
    (outdir / "opening.json").write_text(json.dumps(opening, separators=(",", ":")))
    (outdir / "mission.json").write_text(json.dumps(full, separators=(",", ":")))
    return {"modules": modules, "calls": len(full["script"]), "opening": OPENING}
