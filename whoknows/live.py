"""The live demo, with no chat app attached.

Live runs the demo team as agents that real people can step into: take a seat
(say, Nina), and Nina's agent works for you. Seats nobody has taken are played
by simulated teammates who follow the same rules and answer with their default
choice. Live turns what people type into actions for their agents, puts
questions in front of real people instead of answering them, and collects
everything that should be shown somewhere as outgoing messages. The Discord bot
is a thin layer that delivers those messages.
"""

from __future__ import annotations

import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import clock, scenario
from .agent import join_names
from .cards import Claim
from .drafting import SmartDrafter
from .network import Network
from .story import build_network
from .understand import HELP, Understander


class LiveNetwork(Network):
    def __init__(self, team, choices=None, live=None):
        super().__init__(team, choices)
        self.live = live

    def record(self, step_type: str, **data) -> None:
        super().record(step_type, **data)
        if self.live:
            self.live.on_step(self.steps[-1])

    def ask_person(self, person: str, item) -> None:
        if self.live and self.live.is_real(person):
            self.live.ask_real(person, item)
        else:
            super().ask_person(person, item)


@dataclass
class Out:
    kind: str                  # "dm" or "channel"
    to: object                 # a user for DMs, a channel name otherwise
    text: str
    card: dict | None = None   # a commit card to show with the message
    question: str | None = None
    options: list = field(default_factory=list)
    diffs: dict | None = None


class Live:
    START = "01:07"
    QUIET = 20 * 60   # seconds of silence before the night starts over for whoever comes next
    BUSY = 10 * 60    # someone who wrote this recently is still playing

    def __init__(self, ai=None, journal=None, real_time=None):
        """journal (a store.Journal) keeps the night across restarts: it's replayed here and added to as people play.
        real_time (a clock.RealClock) runs the team on the real time of day instead of the demo's story time."""
        self.journal = journal
        self.real_time = real_time
        self._now: float | None = None  # the wall time of what's being handled, so a replay starts nights the same
        self.tape = None
        if journal is not None and ai is not None:
            from .store import Tape  # not imported up top: the browser build has no sqlite3
            ai = self.tape = Tape(ai)
        self._replaying = False
        self.ai = ai
        self.understand = Understander(ai)
        self.seats: dict[str, object] = {}
        self.last_seen: dict = {}  # user -> when they last wrote, so a shared night survives many visitors
        self.out: list[Out] = []
        self._qid = 0  # never restarts, so a button left over from an earlier night can't answer this one's question
        earlier = journal.events() if journal is not None else []
        self._replaying = bool(earlier)  # a night coming back gets its start from the journal, not from now
        self.reset()
        self._replaying = False
        if journal is not None:
            self.replay(earlier)

    # ------------------------------------------------------------ setup

    GIT = True        # build the demo repo with git; the browser has none and reads a snapshot instead

    def reset(self) -> None:
        root = scenario.build(Path(tempfile.mkdtemp(prefix="whoknows-")), git=self.GIT)
        self.out = []
        self.pending: dict[str, tuple] = {}
        self.questions: dict[str, str] = {}  # each seat's last question, for "pass it on"
        self.net = build_network(root, network_cls=LiveNetwork, drafter=SmartDrafter(self.ai), live=self)
        if self.real_time is not None:
            now = time.time() if self._now is None else self._now
            self.start = self.real_time.minutes(now)
            if self.journal is not None and not self._replaying:
                self.journal.write("start", None, {}, now)
        else:
            self.start = clock.parse(self.START)
        self.net.start(self.start)

    def tick(self, now: float | None = None) -> None:
        """Bring a real-time team up to now: who fell asleep, who woke up, what was waiting for them."""
        if self.real_time is None:
            return
        now = time.time() if now is None else now
        self._tape_start()
        before = len(self.net.steps)
        self._catch_up(now)
        if len(self.net.steps) > before:
            self._remember("tick", None, {}, now)  # only ticks that changed something, so the journal stays short

    def _catch_up(self, now: float) -> None:
        if self.real_time is not None:
            t = self.real_time.minutes(now)
            if t > self.net.t:
                self.net.advance_to(t)

    def is_real(self, person: str) -> bool:
        return person in self.seats

    def seat_of(self, user) -> str | None:
        return next((p for p, u in self.seats.items() if u == user), None)

    def name(self, pid: str) -> str:
        return self.net.name(pid)

    def _who(self, pid: str) -> str:
        if pid == "board":
            return "Board"
        return f"{self.name(pid)}'s agent" if pid in self.net.agents else f"{pid} (not on the team)"

    # --------------------------------------------------- what gets shown

    def on_step(self, s: dict) -> None:
        kind = s["type"]
        if kind == "phone":
            if s.get("sender") == "person":
                return
            pid = s["person"]
            if self.is_real(pid):
                self.out.append(Out("dm", self.seats[pid], s["text"], card=s.get("card")))
            else:
                self.out.append(Out("channel", "teammates", f"**{self.name(pid)}'s phone**, {s['time']}: {s['text']}",
                                    card=s.get("card")))
        elif kind == "decision":
            pid = s["person"]
            if not self.is_real(pid):
                label = next(o["label"] for o in s["options"] if o["value"] == s["chosen"])
                self.out.append(Out("channel", "teammates",
                                    f"**{self.name(pid)}** was asked, {s['time']}: {s['prompt']}\n"
                                    f"Simulated {self.name(pid)} picked **{label}**."))
        elif kind == "msg":
            files = f" [{', '.join(s['files'])}]" if s.get("files") else ""
            self.out.append(Out("channel", "backchannel",
                                f"`{s['time']}` {self._who(s['sender'])} > {self._who(s['to'])}: {s['label']}{files}"))
        elif kind == "blocked":
            self.out.append(Out("channel", "backchannel",
                                f"`{s['time']}` BLOCKED {self._who(s['sender'])} > {self._who(s['to'])}: "
                                f"{s['label']} ({s['reason']})"))
        elif kind == "commit":
            c = s["card"]
            to = join_names(self.name(p) for p in s["to"]) or "nobody"
            self.out.append(Out("channel", "backchannel",
                                f"`{s['time']}` COMMIT {self.name(c['owner'])}'s {c['path']} "
                                f"+{c['added']} -{c['removed']}, sent only to {to}"))
        elif kind == "board":
            self.out.append(Out("channel", "team-board", self.board_text(s["parts"])))
        elif kind == "status":
            pid = s["person"]
            if s["t"] == self.start:
                return
            self.out.append(Out("channel", "backchannel", f"`{s['time']}` {self.name(pid)} is {s['state']}"))
            if self.is_real(pid):
                agent = self.net.agents[pid]
                if s["state"] == "asleep":
                    self.out.append(Out("dm", self.seats[pid],
                                        f"It's {s['time']} in the demo and {self.name(pid)} is asleep now. "
                                        f"Your agent won't wake you. It holds everything until {agent.wakes_at()}."))
                else:
                    self.out.append(Out("dm", self.seats[pid], f"Good morning. It's {s['time']} in the demo."))

    def board_text(self, parts) -> str:
        rows = []
        for p in parts:
            owners = join_names(self.name(o) for o in p["owners"]) or "NOBODY"
            note = f" ({p['note']})" if p["note"] else ""
            rows.append(f"- {p['name']}: {owners}{note}")
        return f"**Team board, {clock.fmt(self.net.t)}**\n" + "\n".join(rows)

    def status_text(self, user=None) -> str:
        awake = [self.name(a) for a in self.net.order if self.net.agents[a].awake()]
        asleep = [self.name(a) for a in self.net.order if not self.net.agents[a].awake()]
        mine = self.seat_of(user)
        taken = [f"{self.name(p)}{' (you)' if p == mine else ''}" for p in self.net.order if p in self.seats]
        free = [self.name(p) for p in self.net.order if p not in self.seats]
        return (f"It's {clock.fmt(self.net.t)} in the demo. Demo day starts at 9:00 AM.\n"
                f"Awake: {', '.join(awake) or 'nobody'}. Asleep: {', '.join(asleep) or 'nobody'}.\n"
                f"Taken by real people: {', '.join(taken) or 'none yet'}. Free seats: {', '.join(free) or 'none'}.")

    # ------------------------------------------------------- questions

    def ask_real(self, person: str, item) -> None:
        self._qid += 1
        qid = f"q{self._qid}"
        self.pending[qid] = (person, item)
        self.out.append(Out("dm", self.seats[person], item.prompt, question=qid, options=list(item.options),
                            diffs=item.extra.get("diffs")))

    def answer(self, user, qid: str, value: str, now: float | None = None) -> str:
        now = self._now = time.time() if now is None else now
        self._catch_up(now)
        self._tape_start()
        result = self._answer(user, qid, value, now)
        self._remember("answer", user, {"qid": qid, "value": value}, now)
        return result

    def _answer(self, user, qid: str, value: str, now: float) -> str:
        self.last_seen[user] = now
        person, item = self.pending.get(qid, (None, None))
        if item is None:
            return "That question has expired."
        if self.seats.get(person) != user:
            return "That question is for someone else."
        if value not in {v for v, _ in item.options}:
            return "That's an invalid option. Please use one of the approval buttons."
        del self.pending[qid]
        self.net.choices[item.key] = value
        choice = self.net.decide(person, item.key, item.prompt, item.options, **item.extra)
        item.on_answer(choice)
        return next(label for v, label in item.options if v == choice)

    # ----------------------------------------------------- what people type

    def take_seat(self, user, person: str) -> str:
        holder = self.seats.get(person)
        if holder is not None and holder != user:
            free = ", ".join(self.name(p) for p in self.net.order if p not in self.seats)
            return f"Someone already has {self.name(person)}. Free seats: {free}."
        old = self.seat_of(user)
        if old:
            del self.seats[old]
        self.seats[person] = user
        agent = self.net.agents[person]
        state = "awake" if agent.awake() else f"asleep until {agent.wakes_at()}"
        return (f"You're {agent.person['name']} ({agent.person['role']}). It's {clock.fmt(self.net.t)} in the demo "
                f"and you're {state}. Your agent works for you from now on. Say help to see what you can ask it.")

    def move_clock(self, hhmm: str | None, user=None) -> str | None:
        if self.real_time is not None:
            return "This team runs on the real time, so the clock can't be moved."
        if not clock.valid(hhmm):
            return "That isn't a time on a clock. Try: skip to 7:00"
        t = clock.parse(hhmm)
        if t <= self.net.t:
            return f"Demo time only moves forward. It's {clock.fmt(self.net.t)}. Say reset to start the night over."
        self.net.advance_to(t)
        done = f"It's now {clock.fmt(t)} in the demo."
        if user is None:
            return done
        # Everything that happened on the way (who fell asleep at 2:00, who woke at 7:00) is already queued,
        # so the new time goes after it and the chat reads in order instead of jumping back to 2:00 AM.
        self.out.append(Out("dm", user, done))
        return None

    def _wake_early(self, person: str) -> None:
        agent = self.net.agents[person]
        agent.person["sleep"] = []
        self.net.record("status", person=person, state="awake")
        agent.wake()

    def handle(self, user, text: str, now: float | None = None) -> str | None:
        """What someone typed in a DM. Returns the bot's direct reply, if any; everything else goes to out."""
        now = self._now = time.time() if now is None else now
        self._catch_up(now)
        self._tape_start()
        note = self._start_over_if_quiet(now)
        if note and self.journal is not None and not self._replaying:
            self.journal.clear()  # everything before a fresh night is gone, so a replay can start here
        others = [u for u, t in self.last_seen.items() if u != user and now - t < self.BUSY]
        self.last_seen[user] = now
        reply = self._handle(user, text, others_playing=bool(others))
        self._remember("say", user, {"text": text}, now)
        if note:
            return note + ("\n\n" + reply if reply else "")
        return reply

    # ------------------------------------------------------ the journal

    def _tape_start(self) -> None:
        if self.tape is not None and not self._replaying:
            self.tape.start()

    def _remember(self, kind: str, user, args: dict, now: float) -> None:
        if self.journal is not None and not self._replaying:
            self.journal.write(kind, user, args, now, self.tape.recorded if self.tape else None)

    def replay(self, events: list | None = None) -> int:
        """Play the journal back into this night. Nothing it produces is sent again. Returns how many events."""
        events = self.journal.events() if events is None else events
        self._replaying = True
        try:
            if events and events[0]["kind"] == "start":
                self._now = events[0]["at"]
                self.reset()  # the night started when it really did, not when the bot came back
            for e in events:
                if self.tape is not None:
                    self.tape.start(playback=e["tape"])
                if e["kind"] == "say":
                    self.handle(e["user"], e["args"]["text"], now=e["at"])
                elif e["kind"] == "answer":
                    self.answer(e["user"], e["args"]["qid"], e["args"]["value"], now=e["at"])
                elif e["kind"] == "tick":
                    self._catch_up(e["at"])
        finally:
            self._replaying = False
            self._now = None
            if self.tape is not None:
                self.tape.start()
        self.out = []  # people already saw all of this before the restart
        if self.real_time is not None:
            self.tick()  # whatever happened while the bot was down (a 7:00 AM summary) still goes out
        return len(events)

    def _start_over_if_quiet(self, now: float) -> str | None:
        """A public server gets visitors hours apart. Give each new one a fresh night instead of the last one's."""
        if self.real_time is not None:
            return None  # a real team's day doesn't start over because nobody wrote for a while
        if not self.last_seen or now - max(self.last_seen.values()) < self.QUIET:
            return None
        self.seats.clear()
        self.last_seen.clear()
        self.reset()
        return "It had been quiet for a while, so the night started over at 1:07 AM and every seat is free again."

    def _handle(self, user, text: str, others_playing: bool = False) -> str | None:
        me = self.seat_of(user)
        a = self.understand.parse(text, me, self.net.team)
        act = a["action"]
        if act == "help_text":
            return HELP
        if act == "seat":
            return self.take_seat(user, a["person"])
        if act == "status":
            return self.status_text(user)
        if act == "board":
            return self.board_text(self.net.board_snapshot())
        if act == "reset":
            if others_playing:
                return ("Someone else is playing right now, so I won't restart the night under them. "
                        "It starts over on its own after 20 quiet minutes.")
            self.reset()
            return "Started the night over at 1:07 AM. Everyone kept their seat."
        if act == "clock":
            return self.move_clock(a["before"], user)
        if act == "check":
            self.net.team_check()
            return "Ran the team board check. The results are in #team-board."
        if not me:
            free = ", ".join(f"{self.name(p)} ({self.net.agents[p].person['role']})"
                             for p in self.net.order if p not in self.seats)
            return f"Take a seat first, like: seat nina. Free seats: {free}."
        agent = self.net.agents[me]
        if not agent.awake():
            self._wake_early(me)
        self.net.typed(me, text)
        if act == "who_knows":
            agent.find_who_knows(a.get("question") or text)
        elif act == "question":
            self.questions[me] = a.get("question") or text
            agent.ask_question(self.questions[me])
        elif act == "pass_on":
            question = self.questions.get(me)
            if not question:
                return "Ask your question first, then say pass it on."
            if not agent.last_hits:
                agent.find_who_knows(question)
            if not agent.last_hits:
                return "Nobody's agent knows of anyone on that, so there's no one to pass it to yet."
            agent.pass_on(question)
        elif act == "fetch":
            agent.fetch_from(a["person"], a.get("part"), look_for=("must", "idempotency"))
        elif act == "file":
            agent.request_file(a["person"], a["path"])
        elif act == "help":
            agent.ask_for_help(a["person"], a.get("minutes") or 15, a.get("about") or text, part=a.get("part"))
        elif act == "change":
            agent.request_change(a["person"], a["path"], a.get("recipe") or "", a.get("intent") or text)
        elif act == "time":
            agent.request_time(a["person"], a.get("minutes") or 10, a.get("before") or "09:00", a.get("about") or text)
        elif act == "claim":
            part = next((p for p in self.net.parts if p["id"] == a.get("part")), None)
            if part is None:
                return "Which part are you doing? Say it like: i'm doing the readme tonight."
            agent.card.claims.append(Claim(part["id"], "claims", f"said they're doing {a.get('detail', part['name'])}"))
            return f"Got it. Your agent will put you down for the {part['name']} at the next board check."
        else:
            return "I didn't catch that. Here's what I understand:\n" + HELP
        return None
