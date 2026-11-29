"""The website's engine: WebLive plays the real night without git or a model."""
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from whoknows import clock, counterfactual, scenario, web
from whoknows.policy import ASK, AUTO, NEVER

GOLDEN = Path(__file__).resolve().parent / "golden" / "mission.json"


class GitWebLive(web.WebLive):
    GIT = True


def compact(data) -> str:
    return json.dumps(data, separators=(",", ":"))


class Mission(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.full = web.mission()

    def test_matches_the_golden_file(self):
        # Regenerate with: python -m whoknows --export-web /tmp/web && cp /tmp/web/mission.json tests/golden/
        self.assertEqual(compact(self.full), GOLDEN.read_text())

    def test_same_night_with_git_history(self):
        with_git = web.play_script(GitWebLive(), web.MISSION)
        self.assertEqual(compact(with_git), compact(self.full["results"]))

    def test_the_story_beats_happen(self):
        steps = [s for r in self.full["results"] for s in r["steps"]]
        commits = [s for s in steps if s["type"] == "commit"]
        self.assertEqual([c["to"] for c in commits], [["nina", "theo", "ade"], ["nina", "theo", "ade"]])
        self.assertEqual([c["card"]["by_rule"] for c in commits], [False, True])
        texts = " ".join(s.get("text", "") for s in steps if s["type"] == "phone")
        self.assertIn("8:30 AM to 8:50 AM", texts)
        self.assertIn("same lines of payments/charge.py", texts)
        woken = [s for s in steps if s["type"] == "status" and s["state"] == "awake"
                 and clock.parse("02:00") < s["t"] < clock.parse("06:00")]
        self.assertEqual(woken, [])  # nobody woken in the night

    def test_nothing_private_on_screen(self):
        root = scenario.build(Path(tempfile.mkdtemp()), git=False)
        omar = root / "workspaces" / "omar"
        text = compact(self.full)
        for rel in (".env", "personal/journal.md"):
            for line in (omar / rel).read_text().splitlines():
                if len(line) > 12:
                    self.assertNotIn(line, text, rel)

    def test_opening_is_the_start_of_the_mission(self):
        with tempfile.TemporaryDirectory() as out:
            web.export(out)
            opening = json.loads((Path(out) / "opening.json").read_text())
        self.assertEqual(opening["script"], self.full["script"][:web.OPENING])
        self.assertEqual(compact(opening["results"]), compact(self.full["results"][:web.OPENING + 1]))


class Api(unittest.TestCase):
    def setUp(self):
        self.live = web.WebLive()
        self.live.begin()
        self.live.seat("nina")

    def test_results_are_plain_json(self):
        r = self.live.say("Who knows the payments code?")
        self.assertEqual(json.loads(json.dumps(r)), r)
        self.assertEqual(r["seat"], "nina")
        self.assertTrue(any(s["type"] == "msg" for s in r["steps"]))

    def test_unknown_seat_and_bad_rule(self):
        self.assertIn("nobody called", self.live.seat("rex")["reply"])
        self.assertEqual(self.live.set_rule("omar", "x.md", "sometimes")["reply"], "That rule can't be set.")

    def test_set_rule_changes_what_the_next_question_returns(self):
        quoted = lambda r: [s for s in r["steps"] if s["type"] == "msg" and s["kind"] == "reply:question"
                            and s["sender"] == "omar"][0]["label"]
        self.assertIn("docs/payments-api.md", quoted(self.live.say("Why would a retry get a 409?")))
        self.assertEqual(self.live.set_rule("omar", "docs/payments-api.md", NEVER)["tier"], NEVER)
        self.assertNotIn("docs/payments-api.md", quoted(self.live.say("Why would a retry get a 409?")))
        self.assertEqual(self.live.set_rule("omar", "docs/payments-api.md", ASK)["tier"], ASK)
        self.assertEqual(self.live.set_rule("omar", "docs/payments-api.md", AUTO)["tier"], AUTO)

    def test_always_private_stays_private(self):
        self.assertEqual(self.live.set_rule("omar", ".env", AUTO)["tier"], NEVER)

    def test_probe_runs_both_gates(self):
        journal = "Buy Nina a coffee for fixing my CSS last week."
        r = self.live.probe("omar", "theo", "delivery", json.dumps({"shared": [{"path": "personal/journal.md",
                                                                                 "text": journal}]}))
        self.assertEqual(r["result"]["status"], "blocked")
        self.assertEqual(self.live.probe("omar", "theo", "delivery", "{not json")["result"]["reason"], "not JSON")
        self.assertEqual(self.live.probe("rex", "omar", "who_knows", {"question": "keys?"})["result"]["status"],
                         "refused")
        self.assertEqual(self.live.probe("theo", "omar", "who_knows", {"note": journal})["result"]["reason"],
                         "bad_request")

    def test_typing_as_a_sleeper_wakes_them_and_says_so_in_steps(self):
        self.live.seat("omar")
        r = self.live.say("who knows the login code?")
        self.assertIn({"person": "omar", "state": "awake"},
                      [{"person": s["person"], "state": s["state"]} for s in r["steps"] if s["type"] == "status"])

    def test_group_chat_cost_uses_real_sleep_windows(self):
        cost = self.live.group_chat_cost()
        self.assertEqual(cost["woken"], ["omar", "priya", "hana", "sofia", "mateo", "zara"])
        self.assertEqual(len(cost["notified"]), 9)


class Chips(unittest.TestCase):
    """Every phrasing the site offers as a chip (and every typed line in the mission) does what it says."""
    CHIPS = {
        "Who knows the payments code?": ("who_knows", None),
        "Why would a retry get a 409?": ("question", None),
        "Send me drafts/charge-fix-wip.py from Omar": ("file", None),
        "Ask Omar's agent to make charge.py send the same Idempotency-Key on every retry": ("change", "idempotency_key"),
        "Can Theo hop on a call?": ("help", None),
        "I need 10 min with Omar before the demo": ("time", None),
        "Ask Omar's agent to add a docstring to charge.py": ("change", "docstring"),
        "tell omar's agent to drop the retry from charge.py for the demo": ("change", "drop_retry"),
    }

    def test_each_chip_maps_to_its_action(self):
        from whoknows.understand import by_rules
        team = {"project": scenario.PROJECT, "people": scenario.PEOPLE, "parts": scenario.PARTS}
        for text, (action, recipe) in self.CHIPS.items():
            got = by_rules(text, "nina", team)
            self.assertEqual(got["action"], action, text)
            if recipe:
                self.assertEqual(got["recipe"], recipe, text)

    def test_every_typed_line_in_the_mission_is_a_chip(self):
        typed = {c[-1] for c in web.MISSION if c[0] in ("say", "play")}
        known = {t.lower() for t in self.CHIPS} | {"i need 5 min with omar before the demo"}
        self.assertEqual({t for t in typed if t.lower() not in known}, set())


class Counterfactual(unittest.TestCase):
    def test_sleep_windows(self):
        at = lambda hhmm, who="nina": counterfactual.group_chat_cost(scenario.PEOPLE, clock.parse(hhmm), who)
        self.assertEqual(at("01:07")["woken"], ["omar", "priya", "hana", "sofia", "mateo", "zara"])
        self.assertEqual(at("22:59", "ade")["woken"], [])
        self.assertEqual(at("23:00", "ade")["woken"], ["priya"])  # a window includes its first minute
        self.assertEqual(at("23:50", "ade")["woken"], ["omar", "priya"])
        self.assertEqual(at("03:30", "ade")["woken"],
                         ["nina", "omar", "theo", "priya", "lucas", "hana", "sofia", "mateo", "zara"])
        self.assertEqual(at("07:50", "ade")["woken"], ["theo", "lucas", "hana"])
        self.assertNotIn("ade", at("03:30", "nina")["woken"])  # Ade has no sleep window


class Package(unittest.TestCase):
    def test_zip_runs_on_its_own_without_the_bot(self):
        with tempfile.TemporaryDirectory() as out:
            web.package_zip(Path(out) / "whoknows.zip")
            names = zipfile.ZipFile(Path(out) / "whoknows.zip").namelist()
            self.assertNotIn("whoknows/bot.py", names)
            code = ("import sys; sys.path.insert(0, sys.argv[1]); from whoknows.web import WebLive; "
                    "w = WebLive(); w.begin(); w.seat('nina'); "
                    "r = w.say('Who knows the payments code?'); print(len(r['steps']))")
            done = subprocess.run([sys.executable, "-I", "-c", code, str(Path(out) / "whoknows.zip")],
                                  capture_output=True, text=True, cwd=out)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertGreater(int(done.stdout), 10)


if __name__ == "__main__":
    unittest.main()
