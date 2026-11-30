"""On a big team, who knows asks the likely people first instead of everyone."""

import tempfile
import unittest
from pathlib import Path

from whoknows import bench
from whoknows.cards import parts_in
from helpers import TeamCase


class BigTeamTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.team = bench.make_team(Path(cls._tmp.name), 30, seed=1)
        cls.agents = bench.Agents(cls.team)
        cls.questions = bench.make_questions(cls.team, seed=1)[:40]

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def asked(self, net, asker):
        return {s["to"] for s in net.steps if s["type"] == "msg" and s["kind"] == "who_knows" and s["sender"] == asker}

    def test_fewer_agents_are_asked_and_the_same_people_are_found(self):
        fewer = 0
        for q in self.questions:
            routed = self.agents.network(q.t)
            hits = [p for p, _ in routed.agents[q.asker].find_who_knows(q.fact.question)]
            everyone = self.agents.network(q.t)
            everyone.ROUTE_ABOVE = 10 ** 6
            all_hits = [p for p, _ in everyone.agents[q.asker].find_who_knows(q.fact.question)]
            with self.subTest(question=q.fact.question):
                self.assertEqual(q.fact.holder in hits, q.fact.holder in all_hits)
            fewer += len(self.asked(routed, q.asker)) < len(self.asked(everyone, q.asker))
        self.assertGreater(fewer, len(self.questions) // 2)

    def test_if_nobody_likely_knows_everyone_is_asked(self):
        q = self.questions[0]
        net = self.agents.network(q.t)
        parts = set(parts_in(q.fact.question, net.parts))
        stranger = next(p for p in net.others(q.asker) if not any(c.part in parts for c in net.agents[p].card.claims))
        net.likely = lambda asker, question: [stranger]  # point it at someone with no tie to the question
        net.agents[q.asker].find_who_knows(q.fact.question)
        self.assertEqual(self.asked(net, q.asker), set(net.others(q.asker)))


class SmallTeamTests(TeamCase):
    def test_a_small_team_still_asks_everyone(self):
        self.a["nina"].find_who_knows("who knows the payments code?")
        asked = {s["to"] for s in self.steps("msg", kind="who_knows", sender="nina")}
        self.assertEqual(asked, set(self.net.others("nina")))


if __name__ == "__main__":
    unittest.main()
