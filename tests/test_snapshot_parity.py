"""The browser has no git, so it reads history from a JSON snapshot. Both must give the same night."""
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from whoknows import scenario, story
from whoknows.cards import SNAPSHOT, read_commits

TRACES = Path(__file__).resolve().parent.parent / "site" / "traces"
LONG_AGO = datetime(2000, 1, 1, tzinfo=timezone.utc)


class SnapshotParity(unittest.TestCase):
    def test_snapshot_lists_exactly_what_git_log_lists(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            with_git = scenario.build(Path(a), git=True)
            without = scenario.build(Path(b), git=False)
            self.assertFalse((with_git / "repo" / SNAPSHOT).exists())
            self.assertFalse((without / "repo" / ".git").exists())
            for since in (LONG_AGO, scenario.story_now().replace(day=1), scenario.story_now().replace(day=2, hour=9)):
                self.assertEqual(read_commits(with_git / "repo", since), read_commits(without / "repo", since), since)

    def test_repo_files_match(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            ra, rb = scenario.build(Path(a)) / "repo", scenario.build(Path(b), git=False) / "repo"
            files = lambda r: {p.relative_to(r).as_posix(): p.read_text()
                               for p in r.rglob("*") if p.is_file() and ".git" not in p.parts and ".whoknows" not in p.parts}
            self.assertEqual(files(ra), files(rb))

    def test_no_emails_in_the_snapshot(self):
        with tempfile.TemporaryDirectory() as b:
            text = (scenario.build(Path(b), git=False) / "repo" / SNAPSHOT).read_text()
            self.assertNotIn("@", text)

    def test_every_story_branch_is_byte_identical_without_git(self):
        index = json.loads((TRACES / "index.json").read_text())
        names = {code: name for code, name in index["main"].items()}
        self.assertEqual(len(names), 48)
        for choices in story.all_main_choices():
            code = "-".join(choices[k] for k, _ in story.MAIN_CHOICES)
            got = json.dumps(story.run("main", choices, git=False), separators=(",", ":"))
            self.assertEqual(got, (TRACES / names[code]).read_text(), code)
        rogue = json.dumps(story.run("rogue", git=False), separators=(",", ":"))
        self.assertEqual(rogue, (TRACES / "rogue.json").read_text())


if __name__ == "__main__":
    unittest.main()
