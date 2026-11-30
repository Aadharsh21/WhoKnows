"""The WhoKnows API: real people, real teams, one server everything talks to.

The web app, and later Slack, Microsoft Teams and the MCP server, are all
clients of this. It signs people in (auth.py), keeps who's on which team and
what they connected (accounts.py), and answers questions with each member's
own agent (members.py).

    GET    /api/health
    GET    /api/signin                         the ways to sign in that are set up
    GET    /auth/<provider>/start?next=/path   off to GitHub, Google or Microsoft
    GET    /auth/<provider>/callback           and back, signed in
    POST   /auth/logout
    GET    /api/me                             you, your sign-ins, your teams
    POST   /api/teams                          {"name"}
    GET    /api/teams/<id>                     members and connected repos
    POST   /api/teams/<id>/invites             an invite link (owners)
    POST   /api/join                           {"code"}
    POST   /api/teams/<id>/connections         {"repo": "owner/name"}
    DELETE /api/teams/<id>/connections/<cid>
    POST   /api/teams/<id>/leave
    POST   /api/teams/<id>/ask                 {"question"}: your agent asks everyone else's

Signed in is a session cookie (HttpOnly, SameSite=Lax, Secure on https), or
the same token as "Authorization: Bearer" for clients that aren't browsers.
Every request that changes something must be JSON, which a page on another
site can't send without the browser asking first (and this server never says
yes), so a stranger's page can't act as you. A team you're not on answers 404,
as if it didn't exist.

    WHOKNOWS_SECRET=<at least 32 random characters>
    WHOKNOWS_BASE_URL=https://whoknows.example.com
    WHOKNOWS_GITHUB_CLIENT_ID=... WHOKNOWS_GITHUB_CLIENT_SECRET=...   (and/or Google, Microsoft)
    GITHUB_TOKEN=...            optional: reads private repos, higher rate limit
    python3 -m whoknows.api     listens on PORT (default 8400)

Standard library only. Not part of the browser bundle.
"""

from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
import urllib.parse
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .accounts import AccountError, Accounts
from .auth import SignIn, SignInError
from .members import MemberTeam
from .sources import GitHub, SourceError

MAX_BODY = 64 * 1024
MAX_QUESTION = 500
SESSION_COOKIE = "wk_session"
SIGNIN_COOKIE = "wk_signin"
REBUILD_AFTER = 15 * 60  # a team's agents are rebuilt this often, so new commits show up


class Reply:
    def __init__(self, status: int, body=None, headers: list | None = None):
        self.status, self.body, self.headers = status, body, headers or []


def _json(status: int, body) -> Reply:
    return Reply(status, body)


def _error(status: int, message: str) -> Reply:
    return Reply(status, {"error": message})


class App:
    """Every route, as a plain function of the request, so tests can call it without a socket."""

    def __init__(self, accounts: Accounts, signin: SignIn, base_url: str, source_for=None, now=time.time):
        self.accounts = accounts
        self.signin = signin
        self.base_url = base_url.rstrip("/")
        self.secure = self.base_url.startswith("https://")
        self.source_for = source_for or (lambda c: GitHub(c["ref"]))
        self.now = now
        self._built: dict[str, tuple] = {}   # team id -> (version, when, MemberTeam)
        self._building: dict[str, threading.Lock] = {}
        self._lock = threading.Lock()

    # ----------------------------------------------------------- plumbing

    def _cookie(self, name: str, value: str, max_age: int, path: str = "/") -> tuple:
        parts = [f"{name}={value}", f"Path={path}", f"Max-Age={max_age}", "HttpOnly", "SameSite=Lax"]
        if self.secure:
            parts.append("Secure")
        return ("Set-Cookie", "; ".join(parts))

    def _token(self, headers: dict) -> str | None:
        auth = headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            return auth[7:].strip()
        jar = SimpleCookie()
        try:
            jar.load(headers.get("cookie", ""))
        except Exception:
            return None
        return jar[SESSION_COOKIE].value if SESSION_COOKIE in jar else None

    def _signin_cookie(self, headers: dict) -> str | None:
        jar = SimpleCookie()
        try:
            jar.load(headers.get("cookie", ""))
        except Exception:
            return None
        return jar[SIGNIN_COOKIE].value if SIGNIN_COOKIE in jar else None

    def handle(self, method: str, target: str, headers: dict, body: bytes = b"") -> Reply:
        headers = {k.lower(): v for k, v in headers.items()}
        url = urllib.parse.urlsplit(target)
        path, query = url.path, dict(urllib.parse.parse_qsl(url.query))
        if method not in ("GET", "HEAD") and not headers.get("content-type", "").startswith("application/json"):
            return _error(415, "Send JSON (Content-Type: application/json).")
        if len(body) > MAX_BODY:
            return _error(413, "That's too much to send at once.")
        data = {}
        if body:
            try:
                data = json.loads(body)
            except ValueError:
                return _error(400, "That isn't JSON.")
            if not isinstance(data, dict):
                return _error(400, "Send a JSON object.")
        try:
            return self._route(method, path, query, headers, data)
        except AccountError as e:
            return _error(400, str(e))
        except SignInError as e:
            return _error(400, str(e))
        except SourceError as e:
            return _error(502, f"Couldn't read a connected repo: {e}.")

    def _route(self, method, path, query, headers, data) -> Reply:
        if path == "/api/health":
            return _json(200, {"ok": True})
        if path == "/api/signin" and method == "GET":
            return _json(200, {"providers": self.signin.available()})
        m = re.fullmatch(r"/auth/(github|google|microsoft)/(start|callback)", path)
        if m and method == "GET":
            return self._start(m.group(1), query) if m.group(2) == "start" else self._callback(m.group(1), query, headers)

        token = self._token(headers)
        me = self.accounts.session_user(token)
        if path == "/auth/logout" and method == "POST":
            if token:
                self.accounts.end_session(token)
            return Reply(200, {"ok": True}, [self._cookie(SESSION_COOKIE, "", 0)])
        if me is None:
            return _error(401, "Sign in first.")

        if path == "/api/me" and method == "GET":
            return _json(200, {"user": me, "teams": self.accounts.teams_of(me["id"])})
        if path == "/api/teams" and method == "POST":
            return _json(201, self.accounts.create_team(me["id"], data.get("name", "")))
        if path == "/api/join" and method == "POST":
            return _json(200, self.accounts.join(str(data.get("code", "")), me["id"]))

        m = re.fullmatch(r"/api/teams/(t_[0-9a-f]{16})(/[a-z]+)?(?:/(c_[0-9a-f]{16}))?", path)
        if not m:
            return _error(404, "Nothing here.")
        team_id, rest, cid = m.group(1), m.group(2) or "", m.group(3)
        role = self.accounts.role(team_id, me["id"])
        if role is None:
            return _error(404, "Nothing here.")  # not on the team: it might as well not exist
        if rest == "" and method == "GET":
            return _json(200, {"team": self.accounts.team(team_id), "you": role,
                               "members": self.accounts.members(team_id),
                               "connections": self.accounts.connections(team_id)})
        if rest == "/invites" and method == "POST" and not cid:
            invite = self.accounts.invite(team_id, me["id"])
            return _json(201, {**invite, "link": f"{self.base_url}/join/{invite['code']}"})
        if rest == "/connections" and method == "POST" and not cid:
            return _json(201, self.accounts.connect(team_id, me["id"], "github", data.get("repo", "")))
        if rest == "/connections" and method == "DELETE" and cid:
            self.accounts.disconnect(team_id, me["id"], cid)
            return _json(200, {"ok": True})
        if rest == "/leave" and method == "POST" and not cid:
            self.accounts.leave(team_id, me["id"])
            return _json(200, {"ok": True})
        if rest == "/ask" and method == "POST" and not cid:
            return self._ask(team_id, me, data)
        return _error(404, "Nothing here.")

    # ------------------------------------------------------------ sign-in

    def _start(self, provider: str, query: dict) -> Reply:
        location, cookie = self.signin.start(provider, query.get("next", "/"))
        return Reply(302, None, [("Location", location), self._cookie(SIGNIN_COOKIE, cookie, 600, path="/auth")])

    def _callback(self, provider: str, query: dict, headers: dict) -> Reply:
        profile, next_path = self.signin.finish(provider, query, self._signin_cookie(headers))
        current = self.accounts.session_user(self._token(headers))
        user = self.accounts.sign_in(profile["provider"], profile["subject"], profile["name"], profile["email"],
                                     profile["login"], user_id=current["id"] if current else None)
        out = [self._cookie(SIGNIN_COOKIE, "", 0, path="/auth"), ("Location", next_path)]
        if not current:
            out.append(self._cookie(SESSION_COOKIE, self.accounts.new_session(user["id"]), 30 * 86400))
        return Reply(302, None, out)

    # ---------------------------------------------------------- the agents

    def _ask(self, team_id: str, me: dict, data: dict) -> Reply:
        question = " ".join(str(data.get("question", "")).split())
        if not question:
            return _error(400, "Ask something.")
        if len(question) > MAX_QUESTION:
            return _error(400, f"Keep it under {MAX_QUESTION} characters.")
        if not self.accounts.connections(team_id):
            return _error(409, "Connect a repo first, so the agents have something to know.")
        team = self.team_agents(team_id)
        return _json(200, team.ask(me["id"], question))

    def team_agents(self, team_id: str) -> MemberTeam:
        """The team's agents, built once and rebuilt when someone joins, leaves or connects something."""
        version = self.accounts.team(team_id)["version"]
        with self._lock:
            lock = self._building.setdefault(team_id, threading.Lock())
        with lock:  # one build per team at a time; other teams aren't held up
            built = self._built.get(team_id)
            if built and built[0] == version and self.now() - built[1] < REBUILD_AFTER:
                return built[2]
            members = []
            for m in self.accounts.members(team_id):
                logins, emails = self.accounts.handles(m["id"])
                members.append({"id": m["id"], "name": m["name"], "logins": logins, "emails": emails})
            sources = [self.source_for(c) for c in self.accounts.connections(team_id)]
            team = MemberTeam(members, sources)
            if built:
                built[2].close()
            self._built[team_id] = (version, self.now(), team)
            return team


def serve(app: App, host: str = "127.0.0.1", port: int = 8400) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        server_version = "WhoKnows"
        sys_version = ""

        def _go(self):
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            if not 0 <= length <= MAX_BODY:
                reply = _error(413, "That's too much to send at once.")
            else:
                try:
                    reply = app.handle(self.command, self.path, dict(self.headers.items()), self.rfile.read(length))
                except Exception as e:  # never a stack trace to the client
                    print(f"Request failed: {type(e).__name__}: {e}", file=sys.stderr)
                    reply = _error(500, "Something went wrong on our side.")
            data = b"" if reply.body is None else json.dumps(reply.body).encode()
            self.send_response(reply.status)
            for name, value in reply.headers:
                self.send_header(name, value)
            if reply.body is not None:
                self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        do_GET = do_POST = do_DELETE = do_HEAD = _go

        def log_message(self, fmt, *args):
            pass  # no request log: URLs carry sign-in codes

    return ThreadingHTTPServer((host, port), Handler)


def main() -> int:
    secret = os.environ.get("WHOKNOWS_SECRET", "")
    if len(secret) < 32:
        print("Set WHOKNOWS_SECRET to at least 32 random characters first.", file=sys.stderr)
        return 1
    base = os.environ.get("WHOKNOWS_BASE_URL", "http://localhost:8400")
    accounts = Accounts(os.environ.get("WHOKNOWS_ACCOUNTS_DB", "data/accounts.db"))
    signin = SignIn(base, secret.encode())
    if not signin.available():
        print("No way to sign in is set up: set WHOKNOWS_GITHUB_CLIENT_ID and _SECRET (or Google, Microsoft).",
              file=sys.stderr)
        return 1
    app = App(accounts, signin, base)
    host, port = os.environ.get("WHOKNOWS_HOST", "127.0.0.1"), int(os.environ.get("PORT", "8400"))
    server = serve(app, host, port)
    print(f"WhoKnows API on http://{host}:{port} (public address {base}). "
          f"Sign in with: {', '.join(p['name'] for p in signin.available())}.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
