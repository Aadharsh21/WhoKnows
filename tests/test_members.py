"""A real team: agents only for the people who signed up, built from their own commits."""

import time
import unittest

from whoknows.members import MemberTeam, owner_of

NOW = time.time()


class Source:
    """A repo's history, written out by hand: what sources.GitHub or LocalGit would give."""

    def __init__(self, name, commits, owners=()):
        self.name, self._commits, self._owners = name, commits, list(owners)

    def commits(self, days=1825, max_commits=None):
        return self._commits

    def codeowners(self):
        return self._owners


def commit(sha, name, email, subject, files, login="", hours=5):
    return {"sha": sha, "name": name, "email": email, "login": login, "at": NOW - hours * 3600,
            "subject": subject, "body": "", "files": files}


SHOP = Source("shop", [
    commit("a1", "Maya Chen", "maya@example.com", "Retry uploads with backoff when storage times out",
           ["src/uploads/retry.py"], login="mayac"),
    commit("b2", "Sam Ortiz", "sam@example.com", "Add the export command to the CLI", ["src/cli/export.py"]),
    commit("c3", "Maya Chen", "maya@example.com", "Cap upload retries at five", ["src/uploads/retry.py"], hours=30),
], owners=[("/src/cli/", "@sam-o")])

DOCS = Source("docs", [
    commit("d4", "Lee Park", "123+leep@users.noreply.github.com", "Rewrite the upload guide", ["README.md"]),
])

MAYA = {"id": "u_maya", "name": "Maya Chen", "logins": {"mayac"}, "emails": {"maya@example.com"}}
LEE = {"id": "u_lee", "name": "Lee Park", "logins": {"leep"}, "emails": {"lee@example.com"}}
NEW = {"id": "u_new", "name": "Rin", "logins": set(), "emails": {"rin@example.com"}}


class MemberTeamTests(unittest.TestCase):
    def setUp(self):
        self.team = MemberTeam([MAYA, LEE, NEW], [SHOP, DOCS], now=NOW)

    def tearDown(self):
        self.team.close()

    def test_only_people_who_signed_up_get_an_agent(self):
        self.assertEqual(set(self.team.net.agents), {"u_maya", "u_lee", "u_new"})
        self.assertEqual(self.team.commits, {"u_maya": 2, "u_lee": 1, "u_new": 0})

    def test_a_member_asks_and_the_right_teammate_answers(self):
        result = self.team.ask("u_new", "who knows the upload retry?")
        self.assertEqual(result["who"][0]["person"], "Maya Chen")
        self.assertTrue(any("backoff" in q["text"] for q in result["quotes"]))
        self.assertEqual(result["notified"], 0)

    def test_someone_who_never_signed_up_is_left_out_entirely(self):
        result = self.team.ask("u_new", "who knows the export command in the CLI?")
        self.assertEqual(result["who"], [])
        self.assertFalse(any("Sam" in q["person"] for q in result["quotes"]))

    def test_two_repos_keep_their_files_apart(self):
        parts = {p["id"] for p in self.team.net.parts}
        self.assertIn("shop/src/uploads/retry.py", parts)
        self.assertIn("docs/README.md", parts)

    def test_an_unknown_member_cant_ask(self):
        with self.assertRaises(KeyError):
            self.team.ask("u_stranger", "anything?")


class OwnerTests(unittest.TestCase):
    def test_matched_by_verified_email_or_github_login(self):
        self.assertEqual(owner_of({"emails": ["maya@example.com"]}, [MAYA]), MAYA)
        self.assertEqual(owner_of({"emails": ["mayac@github.com"]}, [MAYA]), MAYA)
        self.assertEqual(owner_of({"emails": ["9+leep@users.noreply.github.com"]}, [LEE]), LEE)

    def test_a_name_alone_matches_nobody(self):
        self.assertIsNone(owner_of({"name": "Maya Chen", "emails": ["someone@else.com"]}, [MAYA]))
        self.assertIsNone(owner_of({"emails": ["mayac@example.org"]}, [MAYA]))


if __name__ == "__main__":
    unittest.main()
