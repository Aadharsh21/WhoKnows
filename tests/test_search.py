"""Hybrid search: rare words count more, the same idea in other words still matches, meaning can too."""

import unittest

from whoknows import search

PAYMENTS = """# Payments

Every payment goes through the gateway. The gateway is slow on Mondays.

Retries: every retry of the same charge must send the same Idempotency-Key header.
Without it the gateway treats the retry as a duplicate charge and rejects it with a 409.
"""

GATEWAY = """# Gateway

The gateway runs in us-west. Payments, refunds and payouts all go through the gateway.
"""


class SearchTests(unittest.TestCase):
    def test_a_rare_word_outranks_a_common_one(self):
        found = search.answers("payments idempotency gateway", {"docs/gateway.md": GATEWAY,
                                                               "docs/payments.md": PAYMENTS}, need=1)
        self.assertEqual(found[0]["path"], "docs/payments.md")
        self.assertIn("Idempotency-Key", found[0]["text"])

    def test_the_same_idea_in_other_words_still_finds_the_note(self):
        found = search.answers("why are people getting double charged?", {"docs/payments.md": PAYMENTS}, need=1)
        self.assertTrue(found)
        self.assertIn("duplicate charge", found[0]["text"])
        # The old word match needed the note's own words.
        self.assertEqual(search.best_passage(PAYMENTS, search.terms("why are people getting double charged?"))[1], 1)

    def test_a_quote_is_always_copied_word_for_word(self):
        for question in ("why a 409 on retry?", "double charged", "idempotency"):
            with self.subTest(question=question):
                for a in search.answers(question, {"docs/payments.md": PAYMENTS}, need=1):
                    self.assertIn(a["text"], PAYMENTS)

    def test_a_heading_alone_is_never_the_answer(self):
        found = search.answers("payments", {"docs/payments.md": PAYMENTS}, need=1)
        self.assertFalse(found[0]["text"].startswith("#"))

    def test_related_words_alone_dont_pass_the_bar(self):
        # "double" only relates to "duplicate" (half weight), so a question needing two terms isn't answered by it.
        self.assertEqual(search.answers("double twice repeat", {"docs/payments.md": PAYMENTS}, need=2), [])

    def test_charge_and_charged_are_one_word(self):
        self.assertEqual(search.stem("charge"), search.stem("charged"))
        self.assertEqual(search.stem("changes"), search.stem("changed"))


class EmbedderTests(unittest.TestCase):
    """A stand-in embedder: texts about money point one way, everything else another."""

    def setUp(self):
        def embed(texts):
            return [[1.0, 0.0] if any(w in t.lower() for w in ("money", "charge", "payment", "refund"))
                    else [0.0, 1.0] for t in texts]
        self._saved = search.embedder
        search.embedder = embed

    def tearDown(self):
        search.embedder = self._saved

    def test_meaning_finds_a_note_with_no_words_in_common(self):
        found = search.answers("where did the money go?", {"docs/payments.md": PAYMENTS}, need=1)
        self.assertTrue(found)
        self.assertIn(found[0]["text"], PAYMENTS)

    def test_a_broken_embedder_falls_back_to_words(self):
        search.embedder = lambda texts: 1 / 0
        self.assertTrue(search.answers("idempotency", {"docs/payments.md": PAYMENTS}, need=1))


if __name__ == "__main__":
    unittest.main()
