"""The live demo with a model attached, and the controls people type into it.

The model here is a stand-in that returns whatever JSON a test gives it, so CI
can check what happens when a real model leaves a field out or writes a time
the engine can't read, without an API key.
"""

import json
import types
import unittest

from whoknows import scenario
from whoknows.live import Live
from whoknows.understand import Understander, by_rules

TEAM = {"project": scenario.PROJECT, "people": scenario.PEOPLE, "parts": scenario.PARTS}


class FakeModel:
    """Answers every messages.create call with the same JSON, like Claude with structured output."""

    def __init__(self, data):
        self.data = data
        self.messages = self

    def create(self, **kwargs):
        block = types.SimpleNamespace(type="text", text=json.dumps(self.data))
        return types.SimpleNamespace(content=[block])


UNMATCHED = "hmm so basically the thing with the stuff"  # no rule catches this, so it goes to the model


class ModelRoutingTests(unittest.TestCase):
    def parse(self, data, me="nina"):
        return Understander(FakeModel(data)).parse(UNMATCHED, me, TEAM)

    def test_a_request_missing_what_it_needs_is_not_understood(self):
        self.assertEqual(self.parse({"action": "claim", "part": "not-a-part"})["action"], "unknown")
        self.assertEqual(self.parse({"action": "file", "person": "omar"})["action"], "unknown")
        self.assertEqual(self.parse({"action": "change", "person": "omar", "intent": "fix it"})["action"], "unknown")
        self.assertEqual(self.parse({"action": "help"})["action"], "unknown")

    def test_asking_yourself_is_not_a_request(self):
        self.assertEqual(self.parse({"action": "help", "person": "nina"})["action"], "unknown")

    def test_times_the_model_writes_are_read_or_fall_back_to_the_demo(self):
        for written, expected in (("9am", "09:00"), ("8:30 PM", "20:30"), ("08:15", "08:15"),
                                  ("13pm", "09:00"), ("soon", "09:00"), (None, "09:00")):
            with self.subTest(written=written):
                a = self.parse({"action": "time", "person": "omar", "minutes": 10, "before": written})
                self.assertEqual(a["before"], expected)

    def test_minutes_stay_reasonable(self):
        self.assertEqual(self.parse({"action": "time", "person": "omar", "minutes": 900})["minutes"], 120)

    def test_a_broken_model_reply_falls_back_to_the_rules(self):
        broken = types.SimpleNamespace(messages=types.SimpleNamespace(create=lambda **k: 1 / 0))
        self.assertEqual(Understander(broken).parse(UNMATCHED, "nina", TEAM)["action"], "unknown")


class LiveWithModelTests(unittest.TestCase):
    def live(self, data):
        live = Live(ai=FakeModel(data))
        live.handle("user-a", "seat nina", now=0)
        return live

    def test_half_requests_get_a_reply_instead_of_a_crash(self):
        for data in ({"action": "claim", "part": "nonsense"}, {"action": "file", "person": "omar"},
                     {"action": "change", "person": "omar", "intent": "x"}):
            with self.subTest(data=data):
                reply = self.live(data).handle("user-a", UNMATCHED, now=1)
                self.assertIn("didn't catch that", reply)

    def test_a_time_request_with_a_loose_deadline_still_goes_through(self):
        live = self.live({"action": "time", "person": "theo", "minutes": 10, "before": "9am"})
        live.handle("user-a", UNMATCHED, now=1)
        self.assertTrue(any(s["type"] == "msg" and s["kind"] == "time" for s in live.net.steps))


class ClockControlTests(unittest.TestCase):
    def setUp(self):
        self.live = Live()
        self.live.handle("user-a", "seat nina", now=0)

    def test_times_no_clock_shows_are_refused(self):
        for typed in ("skip to 99", "skip to 13pm", "skip to 7:99", "skip to 30:00"):
            with self.subTest(typed=typed):
                self.assertIn("isn't a time", self.live.handle("user-a", typed, now=1))
                self.assertEqual(self.live.net.t, 67)

    def test_real_times_still_work(self):
        self.assertEqual(by_rules("skip to 7:45 am", "nina", TEAM)["before"], "07:45")
        self.assertEqual(by_rules("skip to 12 am", "nina", TEAM)["before"], "00:00")
        self.live.handle("user-a", "skip to 7:00", now=1)
        self.assertEqual(self.live.net.t, 420)


class ResetTests(unittest.TestCase):
    def test_question_ids_never_repeat_across_nights(self):
        live = Live()
        live.handle("user-a", "seat omar", now=0)
        live.handle("user-b", "seat nina", now=0)
        live.handle("user-b", "ask omar's agent to send the same idempotency key on every retry in charge.py", now=1)
        live.handle("user-a", "skip to 7:00", now=2)
        first = set(live.pending)
        self.assertTrue(first)
        live.reset()
        live.handle("user-b", "ask omar's agent to send the same idempotency key on every retry in charge.py", now=3)
        live.handle("user-a", "skip to 7:00", now=4)
        self.assertTrue(live.pending)
        self.assertFalse(first & set(live.pending))
        stale = next(iter(first))
        self.assertIn("expired", live.answer("user-a", stale, "approve", now=5))


if __name__ == "__main__":
    unittest.main()
