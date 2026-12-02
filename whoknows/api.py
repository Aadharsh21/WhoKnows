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
    POST   /api/session                        {"code"}: the web app trades its one-time code for a token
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

The web app lives on another site, so the browser won't send it this site's
cookie. When WHOKNOWS_WEB_ORIGIN is set, that one origin may call the API with
a Bearer token (never with cookies, so the rule above still holds). It gets
the token by sending people to /auth/github/start?next=<a page of the web
app>; they come back to that page with ?wk_code=..., a one-time code that's
good for a minute, which the page trades at POST /api/session.

Each person can only do so much in a while (LIMITS), so one account can't use
up the server's GitHub allowance or its hosting budget. WHOKNOWS_ALLOW, when
set, is who may sign in at all: GitHub logins, email addresses, and @domains.

    WHOKNOWS_SECRET=<at least 32 random characters>
    WHOKNOWS_BASE_URL=https://whoknows.example.com
    WHOKNOWS_GITHUB_CLIENT_ID=... WHOKNOWS_GITHUB_CLIENT_SECRET=...   (and/or Google, Microsoft)
    WHOKNOWS_WEB_ORIGIN=https://app.example.com    optional: the web app, if it's on another site
    WHOKNOWS_ALLOW=maya,sam@example.com,@example.com   optional: only these people may sign in
    GITHUB_TOKEN=...            optional: a higher GitHub rate limit (keep it to public repos)
    python3 -m whoknows.api     listens on PORT (default 8400)

Standard library only. Not part of the browser bundle.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import sys
import threading
import time
import urllib.parse
from collections import deque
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
HANDOFF_SECONDS = 60     # how long the web app has to trade its one-time code

# How many times one person may do each thing, and in how many seconds.
LIMITS = {
    "ask": (30, 10 * 60),          # questions
    "team": (5, 24 * 60 * 60),     # new teams
    "invite": (20, 60 * 60),       # invite links
    "connect": (20, 60 * 60),      # connecting or disconnecting repos (each one rebuilds the agents)
    "join": (10, 10 * 60),         # tries at an invite code
}


class Reply:
    def __init__(self, status: int, body=None, headers: list | None = None):
        self.status, self.body, self.headers = status, body, headers or []


def _json(status: int, body) -> Reply:
    return Reply(status, body)


def _error(status: int, message: str) -> Reply:
    return Reply(status, {"error": message})


class Limits:
    """How often each person has done each thing lately, in memory. A restart forgets, which is fine."""

    def __init__(self, rules: dict | None = None, now=time.time):
        self.rules = LIMITS if rules is None else rules
        self.now = now
        self._seen: dict[tuple, deque] = {}
        self._lock = threading.Lock()

    def wait(self, action: str, who: str) -> int:
        """0 if who may do action now (and it's counted), or how many seconds until they may."""
        most, window = self.rules[action]
        now = self.now()
        with self._lock:
            seen = self._seen.setdefault((action, who), deque())
            while seen and seen[0] <= now - window:
                seen.popleft()
            if len(seen) >= most:
                return max(1, int(seen[0] + window - now))
            seen.append(now)
            if len(self._seen) > 50_000:  # forget people who've gone quiet
                self._seen = {k: v for k, v in self._seen.items() if v and v[-1] > now - 24 * 60 * 60}
            return 0


def allow_list(text: str | None) -> set[str]:
    """WHOKNOWS_ALLOW as a set: logins, emails and @domains, lowercase. Empty means everyone."""
    return {part.strip().lower() for part in re.split(r"[,\s]+", text or "") if part.strip()}


def web_origin(text: str | None) -> str | None:
    """WHOKNOWS_WEB_ORIGIN checked: https, a host, and nothing after it."""
    text = (text or "").strip().rstrip("/")
    if not text:
        return None
    if not re.fullmatch(r"https://[A-Za-z0-9.-]+(:\d+)?", text):
        raise ValueError(f"WHOKNOWS_WEB_ORIGIN should look like https://app.example.com, not {text!r}")
    return text


class App:
    """Every route, as a plain function of the request, so tests can call it without a socket."""

    def __init__(self, accounts: Accounts, signin: SignIn, base_url: str, source_for=None, now=time.time,
                 limits: Limits | None = None, allow: set | None = None, web: str | None = None):
        self.accounts = accounts
        self.signin = signin
        self.base_url = base_url.rstrip("/")
        self.secure = self.base_url.startswith("https://")
        self.source_for = source_for or (lambda c: GitHub(c["ref"]))
        self.now = now
        self.limits = limits or Limits(now=now)
        self.allow = allow or set()
        self.web = web
        self._handoffs: dict[str, tuple] = {}  # one-time code -> (session token, good until)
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
        reply = self._handle(method, target, headers, body)
        if self.web and headers.get("origin") == self.web:
            # The web app may read the answer. No Allow-Credentials: it signs in with a Bearer token,
            # so cookies never ride along on a request from another site.
            reply.headers += [("Access-Control-Allow-Origin", self.web), ("Vary", "Origin")]
        return reply

    def _handle(self, method: str, target: str, headers: dict, body: bytes) -> Reply:
        if method == "OPTIONS":  # the browser asking first, before the web app sends JSON
            if not self.web or headers.get("origin") != self.web:
                return Reply(403, None)
            return Reply(204, None, [("Access-Control-Allow-Methods", "GET, POST, DELETE"),
                                     ("Access-Control-Allow-Headers", "Authorization, Content-Type"),
                                     ("Access-Control-Max-Age", "600")])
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

        if path == "/api/session" and method == "POST":
            return self._trade(data)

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
            if wait := self.limits.wait("team", me["id"]):
                return _slow_down(wait)
            return _json(201, self.accounts.create_team(me["id"], data.get("name", "")))
        if path == "/api/join" and method == "POST":
            if wait := self.limits.wait("join", me["id"]):
                return _slow_down(wait)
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
        action = {"/invites": "invite", "/connections": "connect", "/ask": "ask"}.get(rest)
        if action and method in ("POST", "DELETE"):
            if wait := self.limits.wait(action, me["id"]):
                return _slow_down(wait)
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
        location, cookie = self.signin.start(provider, query.get("next", "/"), self.web)
        return Reply(302, None, [("Location", location), self._cookie(SIGNIN_COOKIE, cookie, 600, path="/auth")])

    def _callback(self, provider: str, query: dict, headers: dict) -> Reply:
        profile, next_path = self.signin.finish(provider, query, self._signin_cookie(headers))
        if not self._allowed(profile):
            return Reply(403, {"error": "WhoKnows is invite-only for now. Ask whoever runs it to add you."},
                         [self._cookie(SIGNIN_COOKIE, "", 0, path="/auth")])
        if not next_path.startswith("/"):
            return self._hand_off(profile, next_path)
        current = self.accounts.session_user(self._token(headers))
        user = self.accounts.sign_in(profile["provider"], profile["subject"], profile["name"], profile["email"],
                                     profile["login"], user_id=current["id"] if current else None)
        out = [self._cookie(SIGNIN_COOKIE, "", 0, path="/auth"), ("Location", next_path)]
        if not current:
            out.append(self._cookie(SESSION_COOKIE, self.accounts.new_session(user["id"]), 30 * 86400))
        return Reply(302, None, out)

    def _allowed(self, profile: dict) -> bool:
        if not self.allow:
            return True
        login = (profile.get("login") or "").lower()
        email = (profile.get("email") or "").lower()
        return (login and login in self.allow) or (email and (email in self.allow or
                                                              "@" + email.rpartition("@")[2] in self.allow))

    def _hand_off(self, profile: dict, page: str) -> Reply:
        """Back to the web app with a one-time code, never the token itself: URLs end up in history."""
        user = self.accounts.sign_in(profile["provider"], profile["subject"], profile["name"], profile["email"],
                                     profile["login"])
        code = secrets.token_urlsafe(24)
        with self._lock:
            now = self.now()
            self._handoffs = {c: h for c, h in self._handoffs.items() if h[1] > now}
            self._handoffs[code] = (self.accounts.new_session(user["id"]), now + HANDOFF_SECONDS)
        page, _, fragment = page.partition("#")
        page += ("&" if "?" in page else "?") + "wk_code=" + code + ("#" + fragment if fragment else "")
        return Reply(302, None, [self._cookie(SIGNIN_COOKIE, "", 0, path="/auth"), ("Location", page)])

    def _trade(self, data: dict) -> Reply:
        with self._lock:
            handoff = self._handoffs.pop(str(data.get("code", "")), None)
        if not handoff or handoff[1] < self.now():
            return _error(400, "That sign-in code is used up or too old. Sign in again.")
        return _json(200, {"token": handoff[0], "expires_in": 30 * 86400})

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


def _slow_down(seconds: int) -> Reply:
    minutes = (seconds + 59) // 60
    when = f"{minutes} minute{'s' if minutes != 1 else ''}" if minutes < 120 else f"{(minutes + 59) // 60} hours"
    return Reply(429, {"error": f"That's a lot at once. Try again in {when}."}, [("Retry-After", str(seconds))])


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

        do_GET = do_POST = do_DELETE = do_HEAD = do_OPTIONS = _go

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
    if not base.startswith(("https://", "http://localhost", "http://127.0.0.1")):
        print(f"WHOKNOWS_BASE_URL should start with https:// (it's {base!r}), or sign-in can't come back.",
              file=sys.stderr)
        return 1
    try:
        web = web_origin(os.environ.get("WHOKNOWS_WEB_ORIGIN"))
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    allow = allow_list(os.environ.get("WHOKNOWS_ALLOW"))
    app = App(accounts, signin, base, allow=allow, web=web)
    host, port = os.environ.get("WHOKNOWS_HOST", "127.0.0.1"), int(os.environ.get("PORT", "8400"))
    server = serve(app, host, port)
    print(f"WhoKnows API on http://{host}:{port} (public address {base}). "
          f"Sign in with: {', '.join(p['name'] for p in signin.available())}. "
          f"{f'Only {len(allow)} people or domains may sign in.' if allow else 'Anyone may sign up.'}"
          f"{f' Web app: {web}.' if web else ''}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
