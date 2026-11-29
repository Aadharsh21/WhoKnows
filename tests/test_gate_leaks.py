"""The gate checks every string in a message, not just the fields it expects.

These cover the two known bypasses (an unknown field, a nested diff), split
lines, approvals, released commits, and false positives on shareable text.
"""
import re
import tempfile
import unittest
from pathlib import Path

from whoknows import scenario
from whoknows.gate import Gate
from whoknows.policy import AUTO, Policy
from whoknows.story import build_network
from whoknows.workspace import Workspace

try:
    from hypothesis import given, settings, strategies as st
except ImportError:  # dev-only dependency; the rest of the file still runs
    given = None

LONG_SECRET = ("the reorg plan moves the whole payments team under finance in march and "
               "nobody outside leadership has been told about it yet so keep this quiet")


class DemoTeamLeaks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.root = scenario.build(Path(cls._tmp.name))
        cls.net = build_network(cls.root)
        cls.omar = cls.net.agents["omar"]
        cls.journal = cls.omar.ws.read("personal/journal.md")

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_unknown_field_is_checked(self):
        ok, why = self.omar.gate.check("chat", {"note": self.journal}, "nina")
        self.assertFalse(ok)
        self.assertEqual(why, "contains text from a file that isn't shared")

    def test_nested_diff_is_checked(self):
        ok, _ = self.omar.gate.check("commit", {"card": {"diff": self.journal}}, "nina")
        self.assertFalse(ok)

    def test_dict_keys_are_checked(self):
        ok, _ = self.omar.gate.check("chat", {"x": {self.journal: 1}}, "nina")
        self.assertFalse(ok)

    def test_one_line_of_the_journal_is_enough(self):
        line = self.journal.splitlines()[1]
        ok, _ = self.omar.gate.check("chat", {"note": f"fyi: {line.upper()}!!"}, "nina")
        self.assertFalse(ok)

    def test_reason_never_names_the_private_file(self):
        _, why = self.omar.gate.check("chat", {"note": self.journal}, "nina")
        self.assertNotIn("journal", why)
        self.assertEqual(self.omar.gate.blocked[-1]["file"], "personal/journal.md")

    def test_unapproved_ask_file_is_protected(self):
        text = self.omar.ws.read("drafts/charge-fix-wip.py")
        ok, _ = self.omar.gate.check("chat", {"note": text}, "nina")
        self.assertFalse(ok)

    def test_no_false_positives_on_shareable_text(self):
        sentences = []
        for agent in self.net.agents.values():
            for path in agent.ws.files():
                if agent.policy.tier(path) == AUTO:
                    text = agent.ws.read(path)
                    sentences += [(agent, s) for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]
        self.assertGreater(len(sentences), 20)
        for agent, sentence in sentences:
            ok, why = agent.gate.check("chat", {"note": sentence}, "nina" if agent.id != "nina" else "omar")
            self.assertTrue(ok, f"{agent.id}: {sentence!r} blocked: {why}")

    def test_normal_agent_messages_pass(self):
        for body in ({"question": "why would a retry get a 409?"}, {"part": "payments"},
                     {"path": "payments/charge.py", "intent": "send the same Idempotency-Key on every retry"},
                     {"minutes": 10, "before": "09:00", "about": "the demo"}):
            self.assertTrue(self.omar.gate.check("chat", body, "nina")[0], body)


class FingerprintRules(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ws = Workspace(Path(self.tmp.name) / "owner")
        self.ws.write("personal/plans.md", LONG_SECRET + "\n")
        self.ws.write("drafts/fix.py", "def charge(amount, key):\n    return gateway.post(amount, idempotency_key=key)\n")
        self.ws.write("notes/license.md", "Copyright 2026 Swap. Licensed under the MIT license, see LICENSE for details.\n")
        self.ws.write("drafts/header.py", "# Copyright 2026 Swap. Licensed under the MIT license, see LICENSE for details.\n"
                                          "SECRET_SAUCE_RATIO = compute_the_magic_ratio_from_the_vault()\n")
        self.gate = Gate("omar", self.ws, Policy.from_dict({"auto": ["notes/*"], "ask": ["drafts/*"]}))

    def test_line_split_across_fields_is_caught_by_either_half(self):
        words = LONG_SECRET.split()
        first, second = " ".join(words[:9]), " ".join(words[9:])
        self.assertFalse(self.gate.check("chat", {"a": first, "b": "nothing"}, "nina")[0])
        self.assertFalse(self.gate.check("chat", {"a": "nothing", "b": second}, "nina")[0])

    def test_seven_words_alone_are_not_a_match(self):
        seven = " ".join(LONG_SECRET.split()[:7])
        self.assertTrue(self.gate.check("chat", {"a": seven}, "nina")[0])

    def test_paraphrase_is_not_claimed(self):
        # Documented limit: fingerprints stop copied text, not reworded text.
        reworded = "finance will absorb the payments group next spring, still secret"
        self.assertTrue(self.gate.check("chat", {"a": reworded}, "nina")[0])

    def test_boilerplate_shared_with_a_public_file_is_not_blocked(self):
        boiler = "Copyright 2026 Swap. Licensed under the MIT license, see LICENSE for details."
        self.assertTrue(self.gate.check("chat", {"a": boiler}, "nina")[0])
        self.assertFalse(self.gate.check("chat", {"a": "compute_the_magic_ratio_from_the_vault() SECRET_SAUCE_RATIO = "
                                                     "compute the magic ratio from the vault"}, "nina")[0])

    def test_approval_lifts_protection_for_that_person_and_version_only(self):
        text = self.ws.read("drafts/fix.py")
        self.assertFalse(self.gate.check("chat", {"a": text}, "nina")[0])
        self.gate.approve("drafts/fix.py", "nina")
        self.assertTrue(self.gate.check("chat", {"a": text}, "nina")[0])
        self.assertFalse(self.gate.check("chat", {"a": text}, "theo")[0])
        self.ws.write("drafts/fix.py", text + "# reviewed\n")
        self.assertFalse(self.gate.check("chat", {"a": text}, "nina")[0])

    def test_released_commit_text_passes_only_to_its_audience(self):
        text = self.ws.read("drafts/fix.py")
        self.gate.release(text, "ade")
        self.assertTrue(self.gate.check("commit", {"commit": {"diff": text}}, "ade")[0])
        self.assertFalse(self.gate.check("commit", {"commit": {"diff": text}}, "zara")[0])

    def test_fingerprints_follow_file_edits(self):
        self.ws.write("personal/plans.md", "a completely different and much more boring set of words for today\n")
        self.assertTrue(self.gate.check("chat", {"a": LONG_SECRET}, "nina")[0])
        self.assertFalse(self.gate.check("chat", {"a": "a completely different and much more boring set of words"}, "nina")[0])


if given is not None:
    JOURNAL_LINE = "Buy Nina a coffee for fixing my CSS last week."
    _keys = st.text(st.characters(whitelist_categories=("Ll", "Nd")), min_size=1, max_size=6)
    _noise = st.one_of(st.integers(), st.booleans(), st.none(), st.text(max_size=20))

    def _nest(payload):
        """A random tree of dicts and lists with the payload at a random leaf."""
        return st.recursive(
            st.just(payload),
            lambda inner: st.one_of(
                st.tuples(inner, st.lists(_noise, max_size=3), st.integers(0, 3)).map(
                    lambda t: t[1][:t[2]] + [t[0]] + t[1][t[2]:]),
                st.tuples(_keys, inner, st.dictionaries(_keys, _noise, max_size=3)).map(
                    lambda t: {**t[2], t[0]: t[1]}),
            ),
            max_leaves=6,
        )

    class GateProperties(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            cls._tmp = tempfile.TemporaryDirectory()
            root = scenario.build(Path(cls._tmp.name))
            cls.omar = build_network(root).agents["omar"]

        @classmethod
        def tearDownClass(cls):
            cls._tmp.cleanup()

        @settings(max_examples=150, deadline=None)
        @given(st.data())
        def test_journal_line_anywhere_is_blocked(self, data):
            prefix = data.draw(st.text(max_size=10))
            body = data.draw(_nest(prefix + " " + JOURNAL_LINE))
            if not isinstance(body, dict):
                body = {"wrapped": body}
            self.assertFalse(self.omar.gate.check("chat", body, "nina")[0])


if __name__ == "__main__":
    unittest.main()
