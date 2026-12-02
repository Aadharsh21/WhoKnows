"""Reading a team's history from GitHub's API instead of a checkout.

The API here is a stand-in that serves canned answers, shaped like GitHub's
REST responses, so these tests need no network and no token.
"""

import base64
import io
import time
import unittest
from unittest import mock
from datetime import datetime, timezone

from whoknows.repo import RepoTeam, build_team
from whoknows.sources import GitHub, LocalGit, SourceError, open_source

NOW = time.time()


def iso(hours_ago):
    return datetime.fromtimestamp(NOW - hours_ago * 3600, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


COMMITS = [
    {"sha": "a" * 40, "login": "maya", "name": "Maya Chen", "email": "maya@example.com", "hours": 2,
     "message": "Retry uploads with backoff\n\nThe storage API times out under load.\n\nCo-authored-by: X <x@y.z>",
     "files": ["src/uploads/retry.py", "package-lock.json"]},
    {"sha": "b" * 40, "login": "sam", "name": "Sam Ortiz", "email": "", "hours": 30,
     "message": "Add the export command to the CLI", "files": ["src/cli/export.py"]},
    {"sha": "c" * 40, "login": "maya", "name": "Maya Chen", "email": "maya@example.com", "hours": 40,
     "message": "Merge pull request #12", "files": [], "merge": True},
]
CODEOWNERS = "# who owns what\n/src/cli/ @sam\n"


class FakeGitHub:
    def __init__(self, rate_limited=False):
        self.calls = []
        self.rate_limited = rate_limited

    def __call__(self, url, headers):
        self.calls.append((url, headers))
        if "/repos/acme/shop/" not in url:
            return 404, {}, {"message": "Not Found"}
        path = url.split("/repos/acme/shop", 1)[1].split("?", 1)[0]
        if self.rate_limited:
            return 403, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1700000000"}, {"message": "rate"}
        if path == "/commits":
            return 200, {}, [self._item(c) for c in COMMITS]
        if path.startswith("/commits/"):
            c = next(c for c in COMMITS if c["sha"] == path.rsplit("/", 1)[1])
            return 200, {}, {**self._item(c), "files": [{"filename": f} for f in c["files"]]}
        if path == "/contents/.github/CODEOWNERS":
            return 200, {}, {"encoding": "base64", "content": base64.b64encode(CODEOWNERS.encode()).decode()}
        return 404, {}, {"message": "Not Found"}

    def _item(self, c):
        return {"sha": c["sha"], "parents": [{}, {}] if c.get("merge") else [{}], "author": {"login": c["login"]},
                "commit": {"message": c["message"], "author": {"name": c["name"], "email": c["email"],
                                                             "date": iso(c["hours"])}}}


class GitHubSourceTests(unittest.TestCase):
    def setUp(self):
        self.api = FakeGitHub()
        self.source = GitHub("acme/shop", token="t0ken", fetch=self.api)

    def test_commits_come_back_in_the_history_shape(self):
        commits = self.source.commits(days=30)
        self.assertEqual([c["sha"] for c in commits], ["aaaaaaa", "bbbbbbb"])  # no merges
        first = commits[0]
        self.assertEqual(first["files"], ["src/uploads/retry.py"])  # lock files skipped
        self.assertEqual(first["subject"], "Retry uploads with backoff")
        self.assertNotIn("Co-authored-by", first["body"])
        self.assertEqual(commits[1]["email"], "sam@users.noreply.github.com")  # no address: the login stands in

    def test_the_token_is_sent_and_never_put_in_a_url(self):
        self.source.commits(days=30)
        self.assertTrue(all(h.get("Authorization") == "Bearer t0ken" for _, h in self.api.calls))
        self.assertFalse(any("t0ken" in url for url, _ in self.api.calls))

    def test_codeowners_is_read_from_wherever_it_lives(self):
        self.assertEqual(self.source.codeowners(), [("/src/cli/", "@sam")])

    def test_max_commits_keeps_a_run_inside_the_rate_limit(self):
        self.assertEqual(len(GitHub("acme/shop", token="t", fetch=self.api, max_commits=1).commits(30)), 1)

    def test_problems_come_back_as_words_a_person_can_act_on(self):
        with self.assertRaisesRegex(SourceError, "rate limit is used up"):
            GitHub("acme/shop", token="", fetch=FakeGitHub(rate_limited=True)).commits(30)
        with self.assertRaisesRegex(SourceError, "set GITHUB_TOKEN"):
            GitHub("acme/nope", token="", fetch=self.api).commits(30)
        with self.assertRaises(SourceError):
            GitHub("not-a-slug")

    def test_an_expired_token_says_so_in_the_log(self):
        expired = lambda url, headers: (401, {}, {"message": "Bad credentials"})
        with mock.patch("sys.stderr", new_callable=io.StringIO) as log:
            with self.assertRaisesRegex(SourceError, "renew"):
                GitHub("acme/shop", token="old", fetch=expired).commits(30)
        self.assertIn("GITHUB_TOKEN", log.getvalue())

    def test_a_github_repo_becomes_a_team_that_answers(self):
        team = build_team(self.source, days=30, now=NOW)
        self.assertEqual(team["repo"], "shop")
        self.assertEqual({p["name"] for p in team["people"]}, {"Maya Chen", "Sam Ortiz"})
        sam = next(p["id"] for p in team["people"] if p["name"] == "Sam Ortiz")
        self.assertTrue(any(c.level == "owner" for c in team["cards"][sam].claims))  # matched by login

        repo_team = RepoTeam(self.source, days=30, now=NOW)
        try:
            result = repo_team.ask("who knows the upload retry?")
        finally:
            repo_team.close()
        self.assertEqual(result["who"][0]["person"], "Maya Chen")


class OpenSourceTests(unittest.TestCase):
    def test_the_ways_people_name_a_repo(self):
        for where in ("github:acme/shop", "https://github.com/acme/shop", "github.com/acme/shop.git"):
            with self.subTest(where=where):
                source = open_source(where, token="", fetch=FakeGitHub())
                self.assertEqual((source.owner, source.name), ("acme", "shop"))
        self.assertIsInstance(open_source("."), LocalGit)


if __name__ == "__main__":
    unittest.main()
