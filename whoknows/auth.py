"""Signing in with GitHub, Google or Microsoft.

The standard OAuth sign-in: WhoKnows sends the person to the provider, the
provider sends them back with a one-time code, and WhoKnows trades the code
for the person's name, email and (on GitHub) login. Nobody types a password
into WhoKnows, and WhoKnows keeps no provider token after sign-in.

The trip out and back is protected by a state value that's random, signed,
expires in ten minutes and must match a cookie only this browser has, so
nobody can sign someone in as themselves (login CSRF). Google and Microsoft
also get PKCE, so a stolen code is useless on its own.

Each provider is turned on by its client id and secret:

    WHOKNOWS_GITHUB_CLIENT_ID / WHOKNOWS_GITHUB_CLIENT_SECRET
    WHOKNOWS_GOOGLE_CLIENT_ID / WHOKNOWS_GOOGLE_CLIENT_SECRET
    WHOKNOWS_MICROSOFT_CLIENT_ID / WHOKNOWS_MICROSOFT_CLIENT_SECRET

and each one's redirect URL is <WHOKNOWS_BASE_URL>/auth/<provider>/callback.

Standard library only. The HTTP calls go through one function (fetch) so
tests can stand in for the providers.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

STATE_SECONDS = 600


class SignInError(RuntimeError):
    """Sign-in didn't work. The text is safe to show the person."""


@dataclass(frozen=True)
class Provider:
    name: str
    title: str
    authorize: str
    token: str
    profile: str
    scope: str
    pkce: bool


PROVIDERS = {
    "github": Provider("github", "GitHub", "https://github.com/login/oauth/authorize",
                       "https://github.com/login/oauth/access_token", "https://api.github.com/user",
                       "read:user user:email", pkce=False),
    "google": Provider("google", "Google", "https://accounts.google.com/o/oauth2/v2/auth",
                       "https://oauth2.googleapis.com/token", "https://openidconnect.googleapis.com/v1/userinfo",
                       "openid email profile", pkce=True),
    "microsoft": Provider("microsoft", "Microsoft", "https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
                          "https://login.microsoftonline.com/common/oauth2/v2.0/token",
                          "https://graph.microsoft.com/oidc/userinfo", "openid email profile", pkce=True),
}


def _fetch(method: str, url: str, headers: dict, data: bytes | None = None) -> tuple[int, object]:
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return response.status, json.loads(response.read() or b"null")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"null")
        except ValueError:
            return e.code, None
    except (urllib.error.URLError, OSError, ValueError):
        raise SignInError("Couldn't reach the sign-in provider. Try again in a minute.") from None


def safe_next(target: str, web_origin: str | None = None) -> bool:
    """Whether sending someone to target after sign-in keeps them on this site or the web app."""
    target = str(target or "")
    if target.startswith("/"):
        # "//x" and "/\\x" are both read by browsers as another site
        return not target.startswith("//") and "\\" not in target
    return bool(web_origin) and target.startswith(web_origin + "/")


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


class SignIn:
    def __init__(self, base_url: str, secret: bytes, env=None, fetch=None):
        env = os.environ if env is None else env
        self.base_url = base_url.rstrip("/")
        self.secret = secret
        self.fetch = fetch or _fetch
        self.clients = {}
        for name in PROVIDERS:
            cid = env.get(f"WHOKNOWS_{name.upper()}_CLIENT_ID")
            secret_value = env.get(f"WHOKNOWS_{name.upper()}_CLIENT_SECRET")
            if cid and secret_value:
                self.clients[name] = (cid, secret_value)

    def available(self) -> list[dict]:
        return [{"id": n, "name": PROVIDERS[n].title} for n in PROVIDERS if n in self.clients]

    def _redirect(self, provider: str) -> str:
        return f"{self.base_url}/auth/{provider}/callback"

    def _sign(self, payload: dict) -> str:
        raw = _b64(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode())
        return raw + "." + _b64(hmac.new(self.secret, raw.encode(), hashlib.sha256).digest())

    def _unsign(self, value: str) -> dict:
        raw, _, sig = str(value or "").partition(".")
        expected = _b64(hmac.new(self.secret, raw.encode(), hashlib.sha256).digest())
        if not raw or not hmac.compare_digest(sig, expected):
            raise SignInError("That sign-in link isn't valid. Start again.")
        try:
            payload = json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
        except ValueError:
            raise SignInError("That sign-in link isn't valid. Start again.") from None
        if not isinstance(payload, dict) or payload.get("exp", 0) < time.time():
            raise SignInError("That sign-in took too long. Start again.")
        return payload

    def start(self, provider: str, next_path: str = "/", web_origin: str | None = None) -> tuple[str, str]:
        """Where to send the person, and the cookie value this browser must bring back.

        next_path is a path on this site, or a page on web_origin (the web app) when one is set."""
        if provider not in self.clients:
            raise SignInError("That way of signing in isn't set up here.")
        p = PROVIDERS[provider]
        nonce = secrets.token_urlsafe(16)
        verifier = secrets.token_urlsafe(48) if p.pkce else None
        if not safe_next(next_path, web_origin):
            next_path = "/"  # only back to this site or the web app, never to someone else's
        cookie = self._sign({"p": provider, "n": nonce, "v": verifier, "next": next_path,
                             "exp": time.time() + STATE_SECONDS})
        params = {"client_id": self.clients[provider][0], "redirect_uri": self._redirect(provider),
                  "response_type": "code", "scope": p.scope, "state": nonce}
        if verifier:
            params["code_challenge"] = _b64(hashlib.sha256(verifier.encode()).digest())
            params["code_challenge_method"] = "S256"
        return f"{p.authorize}?{urllib.parse.urlencode(params)}", cookie

    def finish(self, provider: str, query: dict, cookie: str | None) -> tuple[dict, str]:
        """The provider's answer, checked against the cookie: the person's profile, and where to send them."""
        if query.get("error"):
            raise SignInError("Sign-in was cancelled.")
        state = self._unsign(cookie or "")
        if state.get("p") != provider or not hmac.compare_digest(str(query.get("state", "")), state.get("n", "")):
            raise SignInError("That sign-in link isn't valid. Start again.")
        code = query.get("code")
        if not code or provider not in self.clients:
            raise SignInError("That sign-in link isn't valid. Start again.")
        cid, csecret = self.clients[provider]
        form = {"client_id": cid, "client_secret": csecret, "code": code, "redirect_uri": self._redirect(provider),
                "grant_type": "authorization_code"}
        if state.get("v"):
            form["code_verifier"] = state["v"]
        status, token = self.fetch("POST", PROVIDERS[provider].token, {
            "Accept": "application/json", "Content-Type": "application/x-www-form-urlencoded"},
            urllib.parse.urlencode(form).encode())
        access = token.get("access_token") if isinstance(token, dict) else None
        if status != 200 or not access:
            # The person gets a plain message; the reason goes to the server log, where it can be fixed.
            reason = (token.get("error_description") or token.get("error")) if isinstance(token, dict) else None
            print(f"{PROVIDERS[provider].title} sign-in was refused ({status}): {reason or 'no reason given'}",
                  file=sys.stderr)
            raise SignInError("The sign-in provider turned that down. Start again.")
        return self._profile(provider, access), state.get("next", "/")

    def _profile(self, provider: str, access: str) -> dict:
        headers = {"Authorization": f"Bearer {access}", "Accept": "application/json", "User-Agent": "whoknows"}
        status, me = self.fetch("GET", PROVIDERS[provider].profile, headers)
        if status != 200 or not isinstance(me, dict):
            raise SignInError("Couldn't read your profile from the sign-in provider.")
        subject = me.get("id") if provider == "github" else me.get("sub")
        if subject in (None, ""):
            raise SignInError("Couldn't read your profile from the sign-in provider.")
        if provider == "github":
            email = me.get("email")
            if not email:  # a private address: ask for the primary one the person verified
                status, emails = self.fetch("GET", "https://api.github.com/user/emails", headers)
                if status == 200 and isinstance(emails, list):
                    email = next((e.get("email") for e in emails
                                  if isinstance(e, dict) and e.get("primary") and e.get("verified")), None)
            return {"provider": "github", "subject": str(subject), "name": me.get("name") or me.get("login"),
                    "email": email, "login": me.get("login")}
        if me.get("email_verified") is False:
            me = {**me, "email": None}  # an address the provider hasn't checked isn't one we match commits by
        return {"provider": provider, "subject": str(subject), "name": me.get("name"), "email": me.get("email"),
                "login": None}
