"""Agents in two processes, over real HTTP on localhost.

Nina's agent runs in one Network and everyone else's in another, each served by
its own AgentHost. Asking who knows the payments code should come back exactly
as it does with everyone in one process, and anything unsigned, forged, stale
or replayed should be refused.
"""

import hashlib
import hmac
import io
import json
import tempfile
import time
import unittest
from pathlib import Path

from whoknows import clock, scenario
from whoknows.story import build_network
from whoknows.transport import AgentHost, HTTPTransport, _canonical, keyring_for, seal


def split(net, keep):
    """Leave only `keep` running in this network; everyone else becomes a remote teammate."""
    for pid in list(net.agents):
        if pid not in keep:
            first = net.agents.pop(pid).first
            net.remote[pid] = first
    return net


class TwoProcessTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.alone = build_network(scenario.build(root / "alone"))
        self.alone.start(clock.parse("01:07"))

        everyone = [p["id"] for p in scenario.PEOPLE]
        self.keys = keyring_for(everyone)
        self.mine = split(build_network(scenario.build(root / "a")), {"nina"})
        self.theirs = split(build_network(scenario.build(root / "b")), set(everyone) - {"nina"})
        self.host_a = AgentHost(self.mine, self.keys).start()
        self.host_b = AgentHost(self.theirs, self.keys).start()
        self.mine.transport = HTTPTransport({pid: self.host_b.url for pid in self.theirs.agents}, self.keys)
        self.theirs.transport = HTTPTransport({"nina": self.host_a.url}, self.keys)
        for net in (self.mine, self.theirs):
            net.start(clock.parse("01:07"))

    def tearDown(self):
        self.host_a.stop()
        self.host_b.stop()
        self._tmp.cleanup()

    def phone(self, net, person="nina"):
        return [s["text"] for s in net.steps if s["type"] == "phone" and s["person"] == person
                and s.get("sender") == "agent"]

    def test_who_knows_comes_back_the_same_over_http(self):
        self.alone.agents["nina"].find_who_knows("who knows the payments code?")
        self.mine.agents["nina"].find_who_knows("who knows the payments code?")
        self.assertEqual(self.phone(self.mine), self.phone(self.alone))

    def test_answers_are_quoted_from_the_other_side(self):
        nina = self.mine.agents["nina"]
        nina.find_who_knows("who knows the payments code?")
        nina.ask_question("why would a retry get a 409?")
        self.assertTrue(any("docs/payments-api.md" in t for t in self.phone(self.mine)))

    def test_the_receivers_rules_still_hold_across_the_wire(self):
        reply = self.mine.send("nina", "omar", "share_request", {"path": ".env"})
        self.assertNotIn("shared", reply)
        self.assertNotIn(".env", json.dumps([s for s in self.mine.steps if s["type"] == "msg"
                                             and s["sender"] == "omar" and s.get("files")]))

    def test_a_request_signed_with_the_wrong_key_is_refused(self):
        forged = dict(self.keys, nina=b"not ninas key".ljust(32, b"."))
        self.mine.transport = HTTPTransport({"omar": self.host_b.url}, forged)
        self.assertEqual(self.mine.send("nina", "omar", "who_knows", {"question": "payments?"}),
                         {"status": "error", "reason": "unreachable"})

    def test_a_reply_signed_by_someone_else_is_refused(self):
        wrong = dict(self.keys)
        wrong["omar"] = b"a different omar key".ljust(32, b".")
        self.mine.transport = HTTPTransport({"omar": self.host_b.url}, wrong)
        self.assertEqual(self.mine.send("nina", "omar", "who_knows", {"question": "payments?"})["reason"], "bad_reply")

    def test_an_address_that_doesnt_answer_is_an_error_not_a_crash(self):
        self.mine.transport = HTTPTransport({"omar": "http://127.0.0.1:9"}, self.keys, timeout=1)
        self.assertEqual(self.mine.send("nina", "omar", "who_knows", {"question": "payments?"})["reason"], "unreachable")


class EnvelopeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        net = build_network(scenario.build(Path(self._tmp.name)))
        net.start(clock.parse("01:07"))
        self.keys = keyring_for([p["id"] for p in scenario.PEOPLE])
        self.host = AgentHost(split(net, {"omar"}), self.keys)

    def tearDown(self):
        self.host.server.server_close()
        self._tmp.cleanup()

    def post(self, envelope):
        raw = _canonical(envelope)
        return self.host.handle("/message", str(len(raw)), io.BytesIO(raw))

    def envelope(self, **change):
        fields = {"frm": "nina", "to": "omar", "kind": "who_knows", "body": {"question": "payments?"}, "t": 67}
        return seal({**fields, **change}, self.keys["nina"])

    def test_a_good_envelope_is_answered(self):
        status, payload = self.post(self.envelope())
        self.assertEqual(status, 200)
        self.assertEqual(payload["reply"]["answer"], "owner")

    def test_the_same_envelope_twice_is_refused(self):
        sealed = self.envelope()
        self.assertEqual(self.post(sealed)[0], 200)
        self.assertEqual(self.post(sealed), (400, {"error": "seen before"}))

    def test_an_old_envelope_is_refused(self):
        fields = {"frm": "nina", "to": "omar", "kind": "who_knows", "body": {"question": "payments?"}, "t": 67,
                  "at": time.time() - 3600, "nonce": "an-hour-old"}
        stale = {**fields, "sig": hmac.new(self.keys["nina"], _canonical(fields), hashlib.sha256).hexdigest()}
        self.assertEqual(self.post(stale), (400, {"error": "too old"}))

    def test_changing_a_signed_field_breaks_the_signature(self):
        tampered = self.envelope()
        tampered["body"] = {"question": "something else"}
        self.assertEqual(self.post(tampered), (400, {"error": "bad signature"}))

    def test_unsigned_and_unknown_senders_are_refused(self):
        unsigned = {k: v for k, v in self.envelope().items() if k != "sig"}
        self.assertEqual(self.post(unsigned)[1]["error"], "not a signed envelope")
        stranger = seal({"frm": "mallory", "to": "omar", "kind": "who_knows", "body": {}, "t": 67}, b"x" * 32)
        self.assertEqual(self.post(stranger)[1]["error"], "unknown sender")

    def test_a_message_for_an_agent_not_hosted_here_is_refused(self):
        self.assertEqual(self.post(self.envelope(to="theo"))[1]["error"], "that agent isn't hosted here")

    def test_a_malformed_request_is_refused_before_the_agent_sees_it(self):
        status, payload = self.post(self.envelope(kind="who_knows", body={"question": 5}))
        self.assertEqual(status, 400)

    def test_too_large_is_refused_before_parsing(self):
        self.assertEqual(self.host.handle("/message", str(10 ** 9), io.BytesIO(b""))[0], 413)


if __name__ == "__main__":
    unittest.main()
