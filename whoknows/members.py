"""A real team: one agent for each person who signed up, and nobody else.

The demo has a made-up team, and repo.py gives an agent to every recent
contributor to a repo. Here the team is whoever joined it. Each member's agent
knows their own commits to the repos the team connected (found by their GitHub
login, or by an email address their sign-in provider verified) and the
CODEOWNERS lines that name them. Contributors who never signed up get no agent,
and nothing they wrote is used.

    team = MemberTeam(members, [GitHub("acme/shop")])
    team.ask(member_id, "who knows the upload retry?")

Members are {"id", "name", "logins", "emails"}, from accounts.Accounts.
"""

from __future__ import annotations

import dataclasses
import tempfile
from pathlib import Path

from .cards import Card
from .network import Network
from .policy import Policy
from .repo import RepoAgent, _notes_text, ask_from, build_team
from .workspace import Workspace


def owner_of(person: dict, members: list[dict]) -> dict | None:
    """The member a repo contributor is, if any: by a verified email address, or by GitHub login."""
    emails = {e.lower() for e in person.get("emails", [])}
    logins = {e.split("@")[0] for e in emails if e.endswith("@github.com")}  # GitHub's API gives login@github.com
    logins |= {e.split("@")[0].split("+")[-1] for e in emails if e.endswith("@users.noreply.github.com")}
    for m in members:
        if emails & {e.lower() for e in m.get("emails", ())} or logins & {x.lower() for x in m.get("logins", ())}:
            return m
    return None


class MemberTeam:
    def __init__(self, members: list[dict], sources: list, days: int = 365, now: float | None = None, workdir=None):
        self.members = members
        infos = [build_team(source, days, top=500, now=now) for source in sources]
        several = len(infos) > 1  # then a part is named with its repo, so two repos' README.md stay apart
        cards = {m["id"]: Card(m["id"]) for m in members}
        notes = {m["id"]: [] for m in members}
        parts, part_terms, common = [], {}, set()
        for info in infos:
            repo = info["repo"]

            def named(path, repo=repo):
                return f"{repo}/{path}" if several else path

            parts += [{**p, "id": named(p["id"]), "name": named(p["name"]), "paths": [named(x) for x in p["paths"]]}
                      for p in info["parts"]]
            part_terms.update({named(f): terms for f, terms in info["part_terms"].items()})
            common |= set(info["common"])
            for person in info["people"]:
                member = owner_of(person, members)
                if member is None:
                    continue  # never signed up: no agent, and their history stays out
                cards[member["id"]].claims += [dataclasses.replace(c, part=named(c.part))
                                               for c in info["cards"][person["id"]].claims]
                notes[member["id"]] += info["notes"][person["id"]]
        self.sources = [info["repo"] for info in infos]
        self.commits = {m["id"]: len(notes[m["id"]]) for m in members}

        self._tmp = tempfile.TemporaryDirectory() if workdir is None else None
        root = Path(workdir or self._tmp.name)
        people = [{"id": m["id"], "name": m["name"], "role": "", "sleep": [], "policy": {"auto": ["notes/*"]}}
                  for m in members]
        team = {"project": {"name": ", ".join(self.sources) or "team"}, "people": people, "parts": parts}
        self.net = Network(team)
        self.net.part_terms = part_terms
        self.net.common_words = frozenset(common)
        for person in people:
            ws_root = root / person["id"]
            (ws_root / "notes").mkdir(parents=True, exist_ok=True)
            (ws_root / "notes" / "commits.md").write_text(
                _notes_text(notes[person["id"]]), encoding="utf-8")
            self.net.add(RepoAgent(person, Workspace(ws_root), Policy.from_dict(person["policy"]),
                                   cards[person["id"]], team, None))
        self.net.start(0)

    def ask(self, member_id: str, question: str, show: int = 5, quote_from: int = 3) -> dict:
        """A member's own agent asks everyone else's."""
        agent = self.net.agents.get(member_id)
        if agent is None:
            raise KeyError(member_id)
        return ask_from(self.net, agent, question, show, quote_from)

    def close(self) -> None:
        if self._tmp:
            self._tmp.cleanup()
