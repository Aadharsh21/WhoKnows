"""Where a real team's history comes from.

A source gives repo.build_team two things: recent commits (who, when, what they
said, which files) and the CODEOWNERS rules. LocalGit reads a checkout on disk,
the way repo.py always has. GitHub reads the same things through GitHub's API,
so a team can point WhoKnows at a repo without cloning it:

    python3 -m whoknows.repo github:pallets/flask "who knows the CLI?"

Set GITHUB_TOKEN for private repos and for the higher rate limit (5,000
requests an hour instead of 60). Each commit's file list is one request, so
max_commits keeps a first run inside the limit.

Standard library only. The HTTP call is one function (fetch) so tests can hand
it canned answers.
"""

from __future__ import annotations

import base64
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path


class SourceError(RuntimeError):
    """A source couldn't be read. The text says why, in words a person can act on."""


class LocalGit:
    """A git checkout on disk."""

    def __init__(self, path):
        self.path = Path(path)
        self.name = self.path.resolve().name

    def commits(self, days: int = 1825, max_commits: int = 4000) -> list[dict]:
        from .repo import read_history
        return read_history(self.path, days, max_commits)

    def codeowners(self) -> list[tuple[str, str]]:
        from .repo import read_codeowners
        return read_codeowners(self.path)


def _fetch(url: str, headers: dict) -> tuple[int, dict, object]:
    """GET a GitHub API URL: (status, response headers, parsed JSON)."""
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status, dict(response.headers), json.loads(response.read() or b"null")
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read() or b"null")
        except ValueError:
            body = None
        return e.code, dict(e.headers or {}), body
    except (urllib.error.URLError, OSError) as e:
        raise SourceError(f"couldn't reach GitHub ({type(e).__name__})") from None


class GitHub:
    """A repo on GitHub, read through its REST API. `slug` is owner/name."""

    API = "https://api.github.com"
    PER_PAGE = 100

    def __init__(self, slug: str, token: str | None = None, fetch=None, max_commits: int = 300):
        owner, _, name = slug.strip("/").partition("/")
        if not owner or not name or "/" in name:
            raise SourceError(f"{slug!r} isn't owner/name")
        self.owner, self.name = owner, name
        self.token = token if token is not None else os.environ.get("GITHUB_TOKEN")
        self.fetch = fetch or _fetch
        self.max_commits = max_commits

    def _get(self, path: str, **params):
        query = f"?{urllib.parse.urlencode(params)}" if params else ""
        headers = {"Accept": "application/vnd.github+json", "User-Agent": "whoknows",
                   "X-GitHub-Api-Version": "2022-11-28"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        status, head, data = self.fetch(f"{self.API}/repos/{self.owner}/{self.name}{path}{query}", headers)
        if status == 404:
            raise SourceError(f"no repo {self.owner}/{self.name}, or it's private (set GITHUB_TOKEN)")
        if status in (403, 429) and str(head.get("X-RateLimit-Remaining", head.get("x-ratelimit-remaining"))) == "0":
            reset = head.get("X-RateLimit-Reset") or head.get("x-ratelimit-reset")
            when = datetime.fromtimestamp(int(reset), timezone.utc).strftime("%H:%M UTC") if reset else "later"
            raise SourceError(f"GitHub's rate limit is used up until {when}" +
                              ("" if self.token else "; GITHUB_TOKEN raises it from 60 to 5,000 an hour"))
        if status == 401 and self.token:
            print("GitHub turned down GITHUB_TOKEN. It has probably expired: make a new one and update it.",
                  file=sys.stderr)
            raise SourceError("GitHub turned down this server's token; whoever runs it needs to renew it")
        if status >= 400:
            raise SourceError(f"GitHub said {status} for {path}")
        return data

    def commits(self, days: int = 1825, max_commits: int | None = None) -> list[dict]:
        """Recent non-merge commits, newest first, in the shape repo.read_history gives."""
        from .repo import EMAIL, SKIP, TRAILER
        limit = min(max_commits or self.max_commits, self.max_commits)
        since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        listed, page = [], 1
        while len(listed) < limit:
            batch = self._get("/commits", since=since, per_page=self.PER_PAGE, page=page) or []
            listed += [c for c in batch if len(c.get("parents") or []) <= 1]  # no merges
            if len(batch) < self.PER_PAGE:
                break
            page += 1
        out = []
        for item in listed[:limit]:
            detail = self._get(f"/commits/{item['sha']}") or {}
            commit = detail.get("commit") or item.get("commit") or {}
            author = commit.get("author") or {}
            message = commit.get("message") or ""
            subject, _, body = message.partition("\n")
            login = ((detail.get("author") or item.get("author") or {}).get("login") or "").lower()
            at = datetime.fromisoformat(str(author.get("date", "1970-01-01T00:00:00Z")).replace("Z", "+00:00"))
            out.append({
                "sha": item["sha"][:7], "name": (author.get("name") or login or "someone").strip(),
                "email": (author.get("email") or f"{login}@users.noreply.github.com").strip().lower(),
                "login": login, "at": int(at.timestamp()),
                "subject": EMAIL.sub("", subject).strip(),
                "body": EMAIL.sub("", TRAILER.sub("", body)).strip(),
                "files": [f["filename"] for f in detail.get("files") or [] if not SKIP.search(f["filename"])],
            })
        return out

    def codeowners(self) -> list[tuple[str, str]]:
        from .repo import CODEOWNERS
        for path in CODEOWNERS:
            try:
                data = self._get(f"/contents/{path}")
            except SourceError:
                continue
            if not isinstance(data, dict) or data.get("encoding") != "base64":
                continue
            text = base64.b64decode(data.get("content", "")).decode("utf-8", errors="replace")
            rules = []
            for line in text.splitlines():
                line = line.split("#", 1)[0].strip()
                if line:
                    pattern, *owners = line.split()
                    rules += [(pattern, owner) for owner in owners]
            return rules
        return []


def open_source(where: str, **kwargs):
    """github:owner/name, a github.com URL, or a path to a checkout."""
    if where.startswith("github:"):
        return GitHub(where[len("github:"):], **kwargs)
    for prefix in ("https://github.com/", "http://github.com/", "github.com/"):
        if where.startswith(prefix):
            return GitHub(where[len(prefix):].removesuffix(".git").rstrip("/"), **kwargs)
    return LocalGit(where)
