"""Many teams at once, each with its own night.

Live is one team's night. Teams keeps one Live per team id and makes it the
first time that team shows up. With a journal, only the nights in use stay in
memory: the least recently used are let go once there are more than KEEP, and
the journal brings any of them back, step for step, the next time it's needed.

Standard library only.
"""

from __future__ import annotations

import threading
from collections import OrderedDict

from .live import Live


class Teams:
    KEEP = 32  # nights held in memory at once when there's a journal to bring the rest back

    def __init__(self, ai=None, journal=None, keep: int | None = None, make=Live, real_time=None):
        self.ai = ai
        self.journal = journal
        self.real_time = real_time  # a clock.RealClock: every team runs on the real time of day
        self.keep = keep or self.KEEP
        self.make = make
        self._nights: OrderedDict[str, Live] = OrderedDict()
        self._lock = threading.Lock()  # get() is called from the bot's worker threads
        self.homes: dict = {}  # user -> the team they picked, for someone in more than one

    def get(self, team) -> Live:
        team = str(team)
        with self._lock:
            live = self._nights.get(team)
            if live is None:
                journal = self.journal.for_team(team) if self.journal is not None else None
                extra = {"real_time": self.real_time} if self.real_time is not None else {}
                live = self._nights[team] = self.make(ai=self.ai, journal=journal, **extra)
            self._nights.move_to_end(team)
            self._let_go()
            return live

    def _let_go(self) -> None:
        # Without a journal a night can't come back, so nothing is ever let go.
        if self.journal is None:
            return
        while len(self._nights) > self.keep:
            oldest = next(iter(self._nights))
            if self._nights[oldest].out:
                break  # messages still waiting to go out; keep it until they're sent
            del self._nights[oldest]

    def loaded(self) -> list[str]:
        with self._lock:
            return list(self._nights)

    def call(self, team, method: str, *args):
        """Run one Live method for a team and hand back what it returned and everything it queued to send."""
        live = self.get(team)
        result = getattr(live, method)(*args)
        out, live.out = live.out, []
        return result, out
