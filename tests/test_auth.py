"""Signing in: the trip out to the provider and back, with stand-ins for GitHub, Google and Microsoft."""

import io
import unittest
import urllib.parse
from unittest import mock

from whoknows.auth import SignIn, SignInError

ENV = {"WHOKNOWS_GITHUB_CLIENT_ID": "gh-id", "WHOKNOWS_GITHUB_CLIENT_SECRET": "gh-secret",
       "WHOKNOWS_GOOGLE_CLIENT_ID": "go-id", "WHOKNOWS_GOOGLE_CLIENT_SECRET": "go-secret"}


class FakeProviders:
    def __init__(self, github_email="maya@example.com", verified=True):
        self.calls = []
        self.github_email = github_email
        self.verified = verified

    def __call__(self, method, url, headers, data=None):
        self.calls.append((method, url, headers, data))
        if url.endswith("/access_token") or url.endswith("/token"):
            form = urllib.parse.parse_qs(data.decode())
            if form.get("code") != ["good-code"]:
                return 400, {"error": "bad_verification_code"}
            return 200, {"access_token": "tok-" + form["client_id"][0]}
        if url == "https://api.github.com/user":
            return 200, {"id": 101, "login": "MayaC", "name": "Maya Chen", "email": self.github_email}
        if url == "https://api.github.com/user/emails":
            return 200, [{"email": "other@x.com", "primary": False, "verified": True},
                         {"email": "maya@private.dev", "primary": True, "verified": True}]
        if "openidconnect.googleapis.com" in url:
            return 200, {"sub": "g-202", "name": "Sam Ortiz", "email": "sam@example.com",
                         "email_verified": self.verified}
        return 404, None


class SignInTests(unittest.TestCase):
    def setUp(self):
        self.providers = FakeProviders()
        self.signin = SignIn("https://whoknows.test/", b"k" * 32, env=ENV, fetch=self.providers)

    def round_trip(self, provider, code="good-code", next_path="/teams"):
        url, cookie = self.signin.start(provider, next_path)
        query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        return url, query, cookie, self.signin.finish(provider, {"state": query["state"], "code": code}, cookie)

    def test_only_configured_providers_are_offered(self):
        self.assertEqual([p["id"] for p in self.signin.available()], ["github", "google"])
        with self.assertRaisesRegex(SignInError, "isn't set up"):
            self.signin.start("microsoft")

    def test_github_round_trip(self):
        url, query, cookie, (profile, back) = self.round_trip("github")
        self.assertTrue(url.startswith("https://github.com/login/oauth/authorize?"))
        self.assertEqual(query["redirect_uri"], "https://whoknows.test/auth/github/callback")
        self.assertEqual(profile, {"provider": "github", "subject": "101", "name": "Maya Chen",
                                   "email": "maya@example.com", "login": "MayaC"})
        self.assertEqual(back, "/teams")

    def test_a_private_github_address_uses_the_verified_primary(self):
        self.providers.github_email = None
        profile = self.round_trip("github")[3][0]
        self.assertEqual(profile["email"], "maya@private.dev")

    def test_google_uses_pkce(self):
        url, query, cookie, (profile, _) = self.round_trip("google")
        self.assertEqual(query["code_challenge_method"], "S256")
        token_call = next(c for c in self.providers.calls if c[1].endswith("/token"))
        form = urllib.parse.parse_qs(token_call[3].decode())
        self.assertIn("code_verifier", form)
        self.assertEqual(profile["subject"], "g-202")

    def test_an_unverified_address_isnt_kept(self):
        self.providers.verified = False
        self.assertIsNone(self.round_trip("google")[3][0]["email"])

    def test_the_state_must_match_this_browsers_cookie(self):
        url, cookie = self.signin.start("github")
        _, other_cookie = self.signin.start("github")
        query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        with self.assertRaisesRegex(SignInError, "isn't valid"):
            self.signin.finish("github", {"state": query["state"], "code": "good-code"}, other_cookie)
        with self.assertRaisesRegex(SignInError, "isn't valid"):
            self.signin.finish("github", {"state": query["state"], "code": "good-code"}, None)
        with self.assertRaisesRegex(SignInError, "isn't valid"):
            self.signin.finish("github", {"state": query["state"], "code": "good-code"}, cookie[:-2] + "xx")

    def test_a_slow_sign_in_expires(self):
        url, cookie = self.signin.start("github")
        query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        with mock.patch("whoknows.auth.time.time", return_value=10 ** 12):
            with self.assertRaisesRegex(SignInError, "too long"):
                self.signin.finish("github", {"state": query["state"], "code": "good-code"}, cookie)

    def test_a_cookie_for_one_provider_doesnt_work_for_another(self):
        url, cookie = self.signin.start("github")
        query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        with self.assertRaises(SignInError):
            self.signin.finish("google", {"state": query["state"], "code": "good-code"}, cookie)

    def test_a_bad_code_or_a_cancel_is_a_clear_error(self):
        with self.assertRaisesRegex(SignInError, "turned that down"):
            self.round_trip("github", code="stolen")
        with self.assertRaisesRegex(SignInError, "cancelled"):
            self.signin.finish("github", {"error": "access_denied"}, None)

    def test_it_only_sends_people_back_to_this_site(self):
        for target in ("https://evil.example/", "//evil.example/", "/\\evil.example/", "javascript:alert(1)",
                       "https://app.example.com.evil.example/"):
            with self.subTest(target=target):
                self.assertEqual(self.round_trip("github", next_path=target)[3][1], "/")

    def test_the_web_app_is_the_one_other_place_it_goes_back_to(self):
        location, cookie = self.signin.start("github", "https://app.example.com/teams", "https://app.example.com")
        state = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(location).query))["state"]
        _, next_path = self.signin.finish("github", {"state": state, "code": "good-code"}, cookie)
        self.assertEqual(next_path, "https://app.example.com/teams")
        location, cookie = self.signin.start("github", "https://app.example.com.evil.example/", "https://app.example.com")
        state = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(location).query))["state"]
        self.assertEqual(self.signin.finish("github", {"state": state, "code": "good-code"}, cookie)[1], "/")

    def test_why_the_provider_said_no_goes_to_the_log(self):
        location, cookie = self.signin.start("github")
        state = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(location).query))["state"]
        with mock.patch("sys.stderr", new_callable=io.StringIO) as log:
            with self.assertRaisesRegex(SignInError, "turned that down"):
                self.signin.finish("github", {"state": state, "code": "bad"}, cookie)
        self.assertIn("bad_verification_code", log.getvalue())

    def test_secrets_never_go_in_a_url(self):
        self.round_trip("github")
        for method, url, headers, data in self.providers.calls:
            self.assertNotIn("gh-secret", url)
            self.assertNotIn("tok-", url)


if __name__ == "__main__":
    unittest.main()
