"""Many teams at once: separate nights, and only the ones in use kept in memory."""

import tempfile
import unittest
from pathlib import Path

from whoknows.store import Journal
from whoknows.teams import Teams


class TeamsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.journal = Journal(Path(self._tmp.name) / "teams.db")

    def tearDown(self):
        self.journal.close()
        self._tmp.cleanup()

    def test_each_team_has_its_own_night(self):
        teams = Teams()
        teams.call("one", "handle", "user-a", "seat nina", 0)
        teams.call("one", "handle", "user-a", "skip to 7:00", 1)
        two = teams.get("two")
        self.assertEqual(teams.get("one").net.t, 420)
        self.assertEqual(two.net.t, 67)
        self.assertEqual(two.seats, {})

    def test_call_hands_back_what_it_queued(self):
        teams = Teams()
        teams.call("one", "handle", "user-a", "seat nina", 0)
        reply, out = teams.call("one", "handle", "user-a", "who knows the payments code?", 1)
        self.assertIsNone(reply)
        self.assertTrue(any(o.kind == "dm" and o.to == "user-a" for o in out))
        self.assertEqual(teams.get("one").out, [])

    def test_quiet_nights_are_let_go_and_come_back_from_the_journal(self):
        teams = Teams(journal=self.journal, keep=2)
        teams.call("one", "handle", "user-a", "seat nina", 0)
        teams.call("one", "handle", "user-a", "skip to 7:00", 1)
        teams.get("two")
        teams.get("three")
        self.assertEqual(teams.loaded(), ["two", "three"])
        back = teams.get("one")
        self.assertEqual(back.net.t, 420)
        self.assertEqual(back.seats, {"nina": "user-a"})

    def test_without_a_journal_nothing_is_let_go(self):
        teams = Teams(keep=1)
        for team in ("one", "two", "three"):
            teams.get(team)
        self.assertEqual(len(teams.loaded()), 3)


if __name__ == "__main__":
    unittest.main()
