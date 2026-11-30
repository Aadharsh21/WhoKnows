"""People, teams and what they connected, for real teams instead of the demo.

Everything a hosted WhoKnows has to remember about who's who lives here, in
SQLite: the people who signed up and the accounts they signed in with
(GitHub, Google, Microsoft), the teams they made, who's on each one, invite
codes, sign-in sessions, and the repos a team connected.

Nothing in it is shared between teams. Session tokens are stored only as a
hash, so a copy of the database can't be used to sign in as anyone, and invite
codes expire.

Standard library only. Not part of the browser bundle (no sqlite3 there).
"""

from __future__ import annotations

import hashlib
import re
import secrets
import sqlite3
import threading
import time
from pathlib import Path

SESSION_DAYS = 30
INVITE_DAYS = 7
DAY = 86400


class AccountError(ValueError):
    """Something a person asked for that can't be done. The text says why, in words for them."""


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(8)}"


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, email TEXT, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS identities (
    provider TEXT NOT NULL, subject TEXT NOT NULL, user_id TEXT NOT NULL REFERENCES users(id),
    login TEXT, email TEXT, PRIMARY KEY (provider, subject));
CREATE TABLE IF NOT EXISTS teams (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, created_by TEXT NOT NULL REFERENCES users(id), created REAL NOT NULL,
    version INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS members (
    team_id TEXT NOT NULL REFERENCES teams(id), user_id TEXT NOT NULL REFERENCES users(id),
    role TEXT NOT NULL, joined REAL NOT NULL, PRIMARY KEY (team_id, user_id));
CREATE TABLE IF NOT EXISTS invites (
    code_hash TEXT PRIMARY KEY, team_id TEXT NOT NULL REFERENCES teams(id), created_by TEXT NOT NULL,
    expires REAL NOT NULL, uses_left INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS connections (
    id TEXT PRIMARY KEY, team_id TEXT NOT NULL REFERENCES teams(id), added_by TEXT NOT NULL,
    kind TEXT NOT NULL, ref TEXT NOT NULL, created REAL NOT NULL, UNIQUE (team_id, kind, ref));
"""

REPO = re.compile(r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$")


class Accounts:
    def __init__(self, path):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript(SCHEMA)
        self._lock = threading.Lock()  # the API server answers from several threads

    def close(self) -> None:
        self.db.close()

    def _do(self, sql: str, args=()):
        with self._lock:
            cur = self.db.execute(sql, args)
            self.db.commit()
            return cur

    def _all(self, sql: str, args=()) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self.db.execute(sql, args).fetchall()]

    def _one(self, sql: str, args=()) -> dict | None:
        rows = self._all(sql, args)
        return rows[0] if rows else None

    # ------------------------------------------------------------ people

    def sign_in(self, provider: str, subject: str, name: str, email: str | None = None, login: str | None = None,
                user_id: str | None = None) -> dict:
        """The person behind a provider account, made the first time they sign in. With user_id (someone already
        signed in), the account is linked to them instead, so a Google user can add their GitHub."""
        subject = str(subject)
        email = (email or "").strip().lower() or None
        login = (login or "").strip().lower() or None
        known = self._one("SELECT user_id FROM identities WHERE provider = ? AND subject = ?", (provider, subject))
        if known:
            if user_id and known["user_id"] != user_id:
                raise AccountError(f"That {provider} account already belongs to someone else on WhoKnows.")
            self._do("UPDATE identities SET login = ?, email = ? WHERE provider = ? AND subject = ?",
                     (login, email, provider, subject))
            return self.user(known["user_id"])
        if user_id is None:
            user_id = _id("u")
            self._do("INSERT INTO users (id, name, email, created) VALUES (?, ?, ?, ?)",
                     (user_id, (name or login or "Someone").strip()[:80], email, time.time()))
        elif self.user(user_id) is None:
            raise AccountError("Sign in again first.")
        self._do("INSERT INTO identities (provider, subject, user_id, login, email) VALUES (?, ?, ?, ?, ?)",
                 (provider, subject, user_id, login, email))
        return self.user(user_id)

    def user(self, user_id: str) -> dict | None:
        user = self._one("SELECT id, name, email FROM users WHERE id = ?", (user_id,))
        if user:
            user["identities"] = self._all("SELECT provider, login, email FROM identities WHERE user_id = ?", (user_id,))
        return user

    def handles(self, user_id: str) -> tuple[set[str], set[str]]:
        """A person's GitHub logins and email addresses, to find their commits by."""
        logins, emails = set(), set()
        user = self.user(user_id) or {"identities": []}
        if user.get("email"):
            emails.add(user["email"])
        for i in user["identities"]:
            if i["provider"] == "github" and i["login"]:
                logins.add(i["login"])
            if i["email"]:
                emails.add(i["email"])
        return logins, emails

    # ---------------------------------------------------------- sessions

    def new_session(self, user_id: str) -> str:
        token = secrets.token_urlsafe(32)
        self._do("INSERT INTO sessions (token_hash, user_id, expires) VALUES (?, ?, ?)",
                 (_hash(token), user_id, time.time() + SESSION_DAYS * DAY))
        return token

    def session_user(self, token: str | None) -> dict | None:
        if not token:
            return None
        row = self._one("SELECT user_id, expires FROM sessions WHERE token_hash = ?", (_hash(token),))
        if not row or row["expires"] < time.time():
            return None
        return self.user(row["user_id"])

    def end_session(self, token: str) -> None:
        self._do("DELETE FROM sessions WHERE token_hash = ?", (_hash(token),))

    # ------------------------------------------------------------- teams

    def create_team(self, user_id: str, name: str) -> dict:
        name = " ".join(str(name or "").split())[:60]
        if not name:
            raise AccountError("Give the team a name.")
        team_id = _id("t")
        now = time.time()
        self._do("INSERT INTO teams (id, name, created_by, created) VALUES (?, ?, ?, ?)", (team_id, name, user_id, now))
        self._do("INSERT INTO members (team_id, user_id, role, joined) VALUES (?, ?, 'owner', ?)", (team_id, user_id, now))
        return self.team(team_id)

    def team(self, team_id: str) -> dict | None:
        return self._one("SELECT id, name, created_by, version FROM teams WHERE id = ?", (team_id,))

    def teams_of(self, user_id: str) -> list[dict]:
        return self._all("SELECT t.id, t.name, m.role FROM teams t JOIN members m ON m.team_id = t.id "
                         "WHERE m.user_id = ? ORDER BY m.joined", (user_id,))

    def role(self, team_id: str, user_id: str) -> str | None:
        row = self._one("SELECT role FROM members WHERE team_id = ? AND user_id = ?", (team_id, user_id))
        return row["role"] if row else None

    def members(self, team_id: str) -> list[dict]:
        return self._all("SELECT u.id, u.name, m.role FROM members m JOIN users u ON u.id = m.user_id "
                         "WHERE m.team_id = ? ORDER BY m.joined", (team_id,))

    def _touch(self, team_id: str) -> None:
        """Bump the team's version, so whatever was built from its old shape is rebuilt."""
        self._do("UPDATE teams SET version = version + 1 WHERE id = ?", (team_id,))

    def leave(self, team_id: str, user_id: str) -> None:
        if self.role(team_id, user_id) == "owner" and \
                len([m for m in self.members(team_id) if m["role"] == "owner"]) == 1 and len(self.members(team_id)) > 1:
            raise AccountError("You're the team's only owner. Make someone else an owner before you leave.")
        self._do("DELETE FROM members WHERE team_id = ? AND user_id = ?", (team_id, user_id))
        self._touch(team_id)

    # ----------------------------------------------------------- invites

    def invite(self, team_id: str, user_id: str, uses: int = 25) -> dict:
        if self.role(team_id, user_id) != "owner":
            raise AccountError("Only the team's owners can invite people.")
        code = secrets.token_urlsafe(9)
        expires = time.time() + INVITE_DAYS * DAY
        self._do("INSERT INTO invites (code_hash, team_id, created_by, expires, uses_left) VALUES (?, ?, ?, ?, ?)",
                 (_hash(code), team_id, user_id, expires, max(1, min(uses, 200))))
        return {"code": code, "expires": expires}

    def join(self, code: str, user_id: str) -> dict:
        row = self._one("SELECT team_id, expires, uses_left FROM invites WHERE code_hash = ?", (_hash(str(code)),))
        if not row or row["expires"] < time.time() or row["uses_left"] < 1:
            raise AccountError("That invite doesn't work anymore. Ask for a new one.")
        if self.role(row["team_id"], user_id) is None:
            self._do("INSERT INTO members (team_id, user_id, role, joined) VALUES (?, ?, 'member', ?)",
                     (row["team_id"], user_id, time.time()))
            self._do("UPDATE invites SET uses_left = uses_left - 1 WHERE code_hash = ?", (_hash(str(code)),))
            self._touch(row["team_id"])
        return self.team(row["team_id"])

    # ------------------------------------------------------- connections

    def connect(self, team_id: str, user_id: str, kind: str, ref: str) -> dict:
        if self.role(team_id, user_id) is None:
            raise AccountError("You're not on that team.")
        if kind != "github":
            raise AccountError("Only GitHub repos can be connected so far.")
        ref = str(ref or "").strip().removeprefix("https://github.com/").removesuffix(".git").strip("/")
        if not REPO.match(ref):
            raise AccountError("That isn't a GitHub repo. Use owner/name, like pallets/flask.")
        try:
            self._do("INSERT INTO connections (id, team_id, added_by, kind, ref, created) VALUES (?, ?, ?, ?, ?, ?)",
                     (_id("c"), team_id, user_id, kind, ref, time.time()))
        except sqlite3.IntegrityError:
            raise AccountError(f"{ref} is already connected.") from None
        self._touch(team_id)
        return next(c for c in self.connections(team_id) if c["ref"] == ref)

    def connections(self, team_id: str) -> list[dict]:
        return self._all("SELECT id, kind, ref, added_by FROM connections WHERE team_id = ? ORDER BY created", (team_id,))

    def disconnect(self, team_id: str, user_id: str, connection_id: str) -> None:
        row = self._one("SELECT added_by FROM connections WHERE id = ? AND team_id = ?", (connection_id, team_id))
        if not row:
            raise AccountError("No such connection.")
        if row["added_by"] != user_id and self.role(team_id, user_id) != "owner":
            raise AccountError("Only whoever connected it, or an owner, can take it away.")
        self._do("DELETE FROM connections WHERE id = ?", (connection_id,))
        self._touch(team_id)
