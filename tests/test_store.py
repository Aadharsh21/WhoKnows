"""A live night survives a restart: replaying the journal gives back the same night."""

import json
import tempfile
import types
import unittest
from pathlib import Path

from whoknows.live import Live
from whoknows.store import Journal

CHANGE = "ask omar's agent to send the same idempotency key on every retry in charge.py"


class CountingModel:
    """A model that routes everything to a time request with Theo, and counts its calls."""

    def __init__(self):
        self.calls = 0
        self.messages = self

    def create(self, **kwargs):
        self.calls += 1
        data = {"action": "time", "person": "theo", "minutes": 10, "before": "08:00"}
        return types.SimpleNamespace(content=[types.SimpleNamespace(type="text", text=json.dumps(data))])


def night(live):
    live.handle("user-a", "seat nina", now=0)
    live.handle("user-b", "seat omar", now=1)
    live.handle("user-a", "who knows the payments code?", now=2)
    live.handle("user-a", CHANGE, now=3)
    live.handle("user-a", "skip to 7:00", now=4)


class JournalTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "night.db"
        self._open = []

    def tearDown(self):
        for journal in self._open:
            journal.close()
        self._tmp.cleanup()

    def journal(self, team="default"):
        journal = Journal(self.path, team=team)
        self._open.append(journal)
        return journal

    def test_a_restart_gives_back_the_same_night(self):
        first = Live(journal=self.journal())
        night(first)
        qid = next(q for q, (person, item) in first.pending.items() if person == "omar")
        first.answer("user-b", qid, "approve", now=5)

        again = Live(journal=self.journal())
        self.assertEqual(again.net.steps, first.net.steps)
        self.assertEqual(again.seats, first.seats)
        self.assertEqual(set(again.pending), set(first.pending))
        self.assertEqual(again.net.t, first.net.t)
        self.assertEqual(again.out, [])  # nobody gets the night's messages a second time

    def test_a_button_from_before_the_restart_still_works(self):
        first = Live(journal=self.journal())
        night(first)
        qid = next(q for q, (person, item) in first.pending.items() if person == "omar")
        again = Live(journal=self.journal())
        self.assertEqual(again.answer("user-b", qid, "approve", now=6), "Approve")

    def test_the_model_is_not_called_again_on_replay(self):
        model = CountingModel()
        first = Live(ai=model, journal=self.journal())
        first.handle("user-a", "seat nina", now=0)
        first.handle("user-a", "hmm so basically the thing with the stuff", now=1)
        calls = model.calls
        self.assertGreater(calls, 0)

        again = Live(ai=model, journal=self.journal())
        self.assertEqual(model.calls, calls)
        self.assertEqual(again.net.steps, first.net.steps)

    def test_a_quiet_restart_starts_the_journal_over(self):
        first = Live(journal=self.journal())
        night(first)
        first.handle("user-c", "status", now=4 + Live.QUIET + 1)
        self.assertEqual(len(self.journal().events()), 1)
        self.assertEqual(Live(journal=self.journal()).seats, {})

    def test_teams_keep_separate_nights_in_one_file(self):
        night(Live(journal=self.journal("one")))
        self.assertEqual(self.journal("two").events(), [])
        self.assertEqual(len(self.journal().for_team("one").events()), 5)


if __name__ == "__main__":
    unittest.main()
