"""Keeping a live night across restarts.

The engine is deterministic: the same things typed in the same order, at the
same times, give the same night. So instead of saving every agent's state, the
journal saves what people did (each message and each button they pressed) and
a restart replays it into a fresh Live.

The one thing that isn't deterministic is the model. The tape sits between the
engine and the model, records each reply as it comes in, and plays the same
replies back during a replay, so a restart never calls the model again and
never comes out differently.

Standard library only. Not used by the website (it has no sqlite3), so web.py
leaves this module out of the browser bundle.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import types
from pathlib import Path


class Tape:
    """A stand-in for the model client that records replies, or plays recorded ones back."""

    def __init__(self, client):
        self.client = client
        self.messages = self          # the engine calls client.messages.create(...)
        self.recorded: list = []      # replies seen since the last start()
        self.playback: list | None = None

    def start(self, playback: list | None = None) -> None:
        self.recorded = []
        self.playback = None if playback is None else list(playback)

    def create(self, **kwargs):
        if self.playback is not None:
            text = self.playback.pop(0) if self.playback else None
            if text is None:
                raise RuntimeError("no model reply was recorded here")  # the engine falls back to its rules
            return types.SimpleNamespace(content=[types.SimpleNamespace(type="text", text=text)])
        try:
            response = self.client.messages.create(**kwargs)
        except Exception:
            self.recorded.append(None)
            raise
        self.recorded.append(next((b.text for b in response.content if getattr(b, "type", "") == "text"), ""))
        return response


class Journal:
    """Everything people did in one team's night, in order, in SQLite."""

    def __init__(self, path, team: str = "default"):
        self.team = str(team)
        self._lock = threading.Lock()  # the bot calls in from worker threads
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.execute("""CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            team TEXT NOT NULL,
            at REAL NOT NULL,
            kind TEXT NOT NULL,
            user TEXT NOT NULL,
            args TEXT NOT NULL,
            tape TEXT NOT NULL DEFAULT '[]')""")
        self.db.execute("CREATE INDEX IF NOT EXISTS events_team ON events (team, id)")
        self.db.commit()

    def for_team(self, team) -> "Journal":
        """The same database, another team's night."""
        other = Journal.__new__(Journal)
        other.team, other._lock, other.db = str(team), self._lock, self.db
        return other

    def write(self, kind: str, user, args: dict, at: float, tape: list | None = None) -> None:
        with self._lock:
            self.db.execute("INSERT INTO events (team, at, kind, user, args, tape) VALUES (?, ?, ?, ?, ?, ?)",
                            (self.team, at, kind, json.dumps(user), json.dumps(args), json.dumps(tape or [])))
            self.db.commit()

    def events(self) -> list[dict]:
        with self._lock:
            rows = self.db.execute("SELECT at, kind, user, args, tape FROM events WHERE team = ? ORDER BY id",
                                   (self.team,)).fetchall()
        return [{"at": at, "kind": kind, "user": json.loads(user), "args": json.loads(args), "tape": json.loads(tape)}
                for at, kind, user, args, tape in rows]

    def clear(self) -> None:
        """Forget this team's night (it started over, so none of it can matter to a replay)."""
        with self._lock:
            self.db.execute("DELETE FROM events WHERE team = ?", (self.team,))
            self.db.commit()

    def close(self) -> None:
        self.db.close()
