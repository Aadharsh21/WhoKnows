"""The API end to end: sign up, make a team, invite someone, connect a repo, ask.

Sign-in goes to stand-ins for GitHub and Google (from test_auth) and the repo
is a hand-written history (from test_members), so nothing here touches the
network. The last test runs the real HTTP server on localhost.
"""

import json
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

from test_auth import ENV, FakeProviders
from test_members import SHOP, Source

from whoknows.accounts import Accounts
from whoknows.api import App, serve
from whoknows.auth import SignIn

JSON = {"Content-Type": "application/json"}


class Browser:
    """Keeps cookies the way a browser would, for one person."""

    def __init__(self, app):
        self.app, self.cookies = app, {}

    def go(self, method, target, body=None, headers=None):
        h = dict(headers or {})
        if self.cookies:
            h["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        if body is not None:
            h.update(JSON)
        elif method not in ("GET", "HEAD"):
            h.update(JSON)
        reply = self.app.handle(method, target, h, json.dumps(body).encode() if body is not None else b"")
        for name, value in reply.headers:
            if name == "Set-Cookie":
                key, _, rest = value.partition("=")
                val = rest.split(";", 1)[0]
                if "Max-Age=0" in value:
                    self.cookies.pop(key, None)
                else:
                    self.cookies[key] = val
        return reply

    def sign_in(self, provider):
        start = self.go("GET", f"/auth/{provider}/start?next=/home")
        location = dict(start.headers)["Location"]
        state = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(location).query))["state"]
        return self.go("GET", f"/auth/{provider}/callback?state={state}&code=good-code")


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.accounts = Accounts(":memory:")
        self.providers = FakeProviders()
        signin = SignIn("https://whoknows.test", b"s" * 32, env=ENV, fetch=self.providers)
        repos = {"acme/shop": SHOP}
        self.app = App(self.accounts, signin, "https://whoknows.test", source_for=lambda c: repos[c["ref"]])
        self.maya = Browser(self.app)  # signs in with GitHub as MayaC, maya@example.com
        self.sam = Browser(self.app)   # signs in with Google as sam@example.com

    def tearDown(self):
        for _, _, team in self.app._built.values():
            team.close()
        self.accounts.close()

    def team_with_both(self):
        self.maya.sign_in("github")
        self.sam.sign_in("google")
        team = self.maya.go("POST", "/api/teams", {"name": "Shop"}).body
        invite = self.maya.go("POST", f"/api/teams/{team['id']}/invites").body
        self.assertTrue(invite["link"].startswith("https://whoknows.test/join/"))
        self.assertEqual(self.sam.go("POST", "/api/join", {"code": invite["code"]}).status, 200)
        return team["id"]

    def test_signing_in_sets_a_secure_session_and_goes_back(self):
        reply = self.maya.sign_in("github")
        self.assertEqual(reply.status, 302)
        self.assertEqual(dict(reply.headers)["Location"], "/home")
        cookie = next(v for k, v in reply.headers if k == "Set-Cookie" and v.startswith("wk_session="))
        for flag in ("HttpOnly", "SameSite=Lax", "Secure"):
            self.assertIn(flag, cookie)
        me = self.maya.go("GET", "/api/me").body
        self.assertEqual(me["user"]["name"], "Maya Chen")

    def test_the_whole_way_from_sign_up_to_an_answer(self):
        team_id = self.team_with_both()
        self.assertEqual(self.maya.go("POST", f"/api/teams/{team_id}/ask", {"question": "who?"}).status, 409)
        self.assertEqual(self.maya.go("POST", f"/api/teams/{team_id}/connections", {"repo": "acme/shop"}).status, 201)
        answer = self.sam.go("POST", f"/api/teams/{team_id}/ask", {"question": "who knows the upload retry?"}).body
        self.assertEqual(answer["who"][0]["person"], "Maya Chen")
        self.assertEqual(answer["notified"], 0)

    def test_sam_signed_up_so_now_his_commits_count(self):
        team_id = self.team_with_both()
        self.maya.go("POST", f"/api/teams/{team_id}/connections", {"repo": "acme/shop"})
        before = self.maya.go("POST", f"/api/teams/{team_id}/ask", {"question": "who knows the CLI export command?"})
        self.assertEqual(before.body["who"][0]["person"], "Sam Ortiz")  # matched by his verified Google address

    def test_a_new_member_or_repo_rebuilds_the_agents(self):
        team_id = self.team_with_both()
        self.maya.go("POST", f"/api/teams/{team_id}/connections", {"repo": "acme/shop"})
        first = self.app.team_agents(team_id)
        self.assertIs(self.app.team_agents(team_id), first)
        lee = self.accounts.sign_in("github", "505", "Lee Park", "lee@example.com", "leep")
        self.accounts.join(self.maya.go("POST", f"/api/teams/{team_id}/invites").body["code"], lee["id"])
        self.assertIsNot(self.app.team_agents(team_id), first)

    def test_a_team_youre_not_on_doesnt_exist(self):
        team_id = self.team_with_both()
        outsider = self.accounts.sign_in("google", "g-999", "Out Sider", "out@example.com")
        bearer = {"Authorization": f"Bearer {self.accounts.new_session(outsider['id'])}"}
        for method, path, body in (("GET", "", None), ("POST", "/ask", {"question": "x"}), ("POST", "/invites", {})):
            with self.subTest(path=path):
                headers = {**bearer, **(JSON if method == "POST" else {})}
                raw = json.dumps(body).encode() if body is not None else b""
                self.assertEqual(self.app.handle(method, f"/api/teams/{team_id}{path}", headers, raw).status, 404)

    def test_bearer_tokens_work_for_clients_that_arent_browsers(self):
        self.maya.sign_in("github")
        token = self.maya.cookies["wk_session"]
        reply = self.app.handle("GET", "/api/me", {"Authorization": f"Bearer {token}"})
        self.assertEqual(reply.body["user"]["name"], "Maya Chen")

    def test_a_page_on_another_site_cant_act_as_you(self):
        self.maya.sign_in("github")
        cookie = "; ".join(f"{k}={v}" for k, v in self.maya.cookies.items())
        forged = self.app.handle("POST", "/api/teams", {"Cookie": cookie, "Content-Type": "text/plain"},
                                 json.dumps({"name": "Evil"}).encode())
        self.assertEqual(forged.status, 415)
        self.assertEqual(self.maya.go("GET", "/api/me").body["teams"], [])

    def test_signing_in_with_github_while_signed_in_links_it(self):
        self.sam.sign_in("google")
        sam_id = self.sam.go("GET", "/api/me").body["user"]["id"]
        self.sam.sign_in("github")
        me = self.sam.go("GET", "/api/me").body["user"]
        self.assertEqual(me["id"], sam_id)
        self.assertEqual({i["provider"] for i in me["identities"]}, {"google", "github"})

    def test_logging_out_ends_the_session(self):
        self.maya.sign_in("github")
        self.maya.go("POST", "/auth/logout")
        self.assertEqual(self.maya.go("GET", "/api/me").status, 401)

    def test_bad_input_is_a_clear_error(self):
        team_id = self.team_with_both()
        self.maya.go("POST", f"/api/teams/{team_id}/connections", {"repo": "acme/shop"})
        cases = [("POST", f"/api/teams/{team_id}/ask", {"question": ""}, 400),
                 ("POST", f"/api/teams/{team_id}/ask", {"question": "x" * 600}, 400),
                 ("POST", f"/api/teams/{team_id}/connections", {"repo": "not a repo"}, 400),
                 ("POST", "/api/join", {"code": "nope"}, 400),
                 ("GET", "/api/teams/t_nothinghere", None, 404)]
        for method, path, body, status in cases:
            with self.subTest(path=path, body=body):
                self.assertEqual(self.maya.go(method, path, body).status, status)
        self.assertEqual(self.app.handle("POST", "/api/teams", JSON, b"x" * 70000).status, 413)
        self.assertEqual(self.app.handle("POST", "/api/teams", JSON, b"[1]").status, 400)

    def test_a_repo_that_cant_be_read_is_a_502_not_a_crash(self):
        team_id = self.team_with_both()
        from whoknows.sources import SourceError

        class Broken(Source):
            def commits(self, days=1825, max_commits=None):
                raise SourceError("GitHub's rate limit is used up until 12:00 UTC")

        self.app.source_for = lambda c: Broken("broken", [])
        self.maya.go("POST", f"/api/teams/{team_id}/connections", {"repo": "acme/broken"})
        reply = self.maya.go("POST", f"/api/teams/{team_id}/ask", {"question": "who knows x?"})
        self.assertEqual(reply.status, 502)
        self.assertIn("rate limit", reply.body["error"])


class ServerTests(unittest.TestCase):
    def test_the_real_server_answers_over_http(self):
        accounts = Accounts(":memory:")
        app = App(accounts, SignIn("http://127.0.0.1", b"s" * 32, env=ENV, fetch=FakeProviders()), "http://127.0.0.1")
        server = serve(app, "127.0.0.1", 0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_address[1]}"
        try:
            with urllib.request.urlopen(base + "/api/health") as r:
                self.assertEqual(json.loads(r.read()), {"ok": True})
                self.assertEqual(r.headers["Cache-Control"], "no-store")
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(base + "/api/me")
            self.assertEqual(ctx.exception.code, 401)
        finally:
            server.shutdown()
            server.server_close()
            accounts.close()


if __name__ == "__main__":
    unittest.main()
