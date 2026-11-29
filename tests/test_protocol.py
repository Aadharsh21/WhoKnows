"""Messages are checked at the boundary, and a bad one never crashes anybody."""
import unittest

from whoknows import protocol
from helpers import TeamCase

try:
    from hypothesis import given, settings, HealthCheck, strategies as st
except ImportError:  # dev-only dependency
    given = None


class Boundary(TeamCase):
    def error_steps(self):
        return self.steps("error")

    def test_the_three_crashes_from_the_repro_are_clean_errors(self):
        for kind, body in [("who_knows", {"question": 123}), ("question", {"question": ["a"]}), ("slot", {})]:
            r = self.net.send("nina", "omar", kind, body)
            self.assertEqual(r, {"status": "error", "reason": "bad_request"}, kind)
        self.assertEqual(len(self.error_steps()), 3)

    def test_unknown_kind_and_unknown_field_are_refused(self):
        self.assertEqual(self.net.send("nina", "omar", "answer", {})["reason"], "bad_request")
        self.assertEqual(self.net.send("nina", "omar", "who_knows", {"question": "x", "note": "y"})["reason"],
                         "bad_request")
        self.assertEqual(self.net.send("nina", "omar", "__init__", {})["reason"], "bad_request")

    def test_error_detail_never_repeats_the_unknown_key(self):
        self.net.send("nina", "omar", "who_knows", {"question": "x", "Buy Nina a coffee": 1})
        self.assertNotIn("coffee", self.error_steps()[-1]["detail"])

    def test_length_limits(self):
        self.assertEqual(self.net.send("nina", "omar", "who_knows", {"question": "x" * 501})["reason"], "bad_request")
        self.assertNotIn("reason", self.net.send("nina", "omar", "who_knows", {"question": "x" * 500}))
        self.assertEqual(self.net.send("nina", "omar", "share_request", {"path": "a/" * 151})["reason"], "bad_request")

    def test_non_dict_bodies(self):
        for body in ([], "hi", 3, ["question"]):
            self.assertEqual(self.net.send("nina", "omar", "who_knows", body)["status"], "error")

    def test_sender_must_be_on_the_team_and_not_the_receiver(self):
        self.assertEqual(self.net.send("rex", "omar", "who_knows", {"question": "x"}), {"status": "refused"})
        self.assertEqual(self.net.send("omar", "omar", "who_knows", {"question": "x"}), {"status": "refused"})
        self.assertEqual(self.steps("blocked")[-1]["reason"], "an agent can't message itself")

    def test_a_handler_crash_stays_with_the_receiver(self):
        omar = self.a["omar"]
        omar.on_who_knows = lambda body, sender: 1 / 0
        r = self.net.send("nina", "omar", "who_knows", {"question": "who knows payments?"})
        self.assertEqual(r, {"status": "error", "reason": "internal"})
        step = self.error_steps()[-1]
        self.assertEqual((step["sender"], step["to"], step["detail"]), ("omar", "nina", "ZeroDivisionError"))

    def test_a_reply_outside_its_schema_is_an_internal_error(self):
        self.a["omar"].on_who_knows = lambda body, sender: {"answer": "owner", "journal": "secret"}
        self.assertEqual(self.net.send("nina", "omar", "who_knows", {"question": "x"})["reason"], "internal")

    def test_the_gate_itself_refuses_bodies_it_cannot_read(self):
        gate = self.a["omar"].gate
        for body in (["x"], {"shared": ["not a file"]}, {"answers": [None]}, {"mentions": "x"}):
            self.assertEqual(gate.check("reply", body, "nina"), (False, "malformed message"), body)

    def test_every_agent_kind_has_request_and_reply_schemas(self):
        kinds = {name[3:] for name in dir(self.a["omar"]) if name.startswith("on_")}
        self.assertEqual(kinds, set(protocol.REQUESTS))
        self.assertEqual(set(protocol.REPLIES), set(protocol.REQUESTS))


if given is not None:
    _field_names = sorted({f for req, opt in protocol.REQUESTS.values() for f in (*req, *opt)})
    _leaf = st.one_of(st.none(), st.booleans(), st.integers(-10, 10_000), st.floats(allow_nan=True),
                      st.text(max_size=30), st.sampled_from(["payments/charge.py", ".env", "08:30", "yes", "nina"]))
    _value = st.recursive(_leaf, lambda inner: st.one_of(
        st.lists(inner, max_size=3), st.dictionaries(st.sampled_from(_field_names + ["x"]), inner, max_size=3)),
        max_leaves=6)
    _body = st.one_of(st.dictionaries(st.sampled_from(_field_names + ["junk"]), _value, max_size=5), _value)

    class Fuzz(TeamCase):
        @settings(max_examples=400, deadline=None, suppress_health_check=list(HealthCheck))
        @given(kind=st.sampled_from(sorted(protocol.REQUESTS) + ["claims", "nope"]), body=_body,
               pair=st.sampled_from([("nina", "omar"), ("theo", "omar"), ("omar", "nina"), ("ade", "theo")]))
        def test_send_never_raises_and_replies_match_their_schema(self, kind, body, pair):
            r = self.net.send(pair[0], pair[1], kind, body)
            self.assertIsInstance(r, dict)
            if r.get("status") not in ("error", "blocked", "refused"):
                protocol.check_reply(kind, r)


if __name__ == "__main__":
    unittest.main()
