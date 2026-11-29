"""Paths that are always private, key patterns, and the entropy check."""
import tempfile
import unittest
from pathlib import Path

from whoknows.gate import Gate, looks_secret
from whoknows.policy import ASK, AUTO, NEVER, Policy
from whoknows.workspace import Workspace


class AlwaysPrivatePaths(unittest.TestCase):
    def test_paths_from_the_repro(self):
        self.assertEqual(Policy.from_dict({"auto": ["keys/*"]}).tier("keys/id_ecdsa"), NEVER)
        self.assertEqual(Policy.from_dict({}).tier(".ssh/id_ed25519"), NEVER)
        self.assertEqual(Policy.from_dict({"auto": ["notes/*"]}).tier("notes/.npmrc"), NEVER)
        self.assertEqual(Policy.from_dict({"auto": ["notes/*"]}).tier("notes/token.txt"), NEVER)

    def test_every_listed_kind_is_never_even_under_auto_everything(self):
        policy = Policy.from_dict({"auto": ["*"]})
        for path in ("id_rsa", "keys/id_dsa.pub", "deploy/id_ed25519", "certs/site.pem", "tls/server.key",
                     "certs/client.p12", "certs/client.pfx", "android/release.jks", "app.keystore",
                     "vault.kdbx", "vpn/office.ovpn", ".env", ".env.local", "config/.env.production",
                     "prod.env", "notes/.npmrc", ".pypirc", "home/.netrc", ".git-credentials",
                     "aws_credentials", "gcp/service-account-prod.json", "notes/token.txt",
                     "auth/api-token.json", "ci/deploy.token", "infra/prod.tfvars", "infra/terraform.tfstate",
                     "kubeconfig", "ops/kubeconfig", "config/secrets.yml", "my_passwords.md",
                     ".ssh/config", "home/.ssh/known_hosts", ".gnupg/pubring.kbx", ".aws/config",
                     ".kube/config", ".docker/config.json", "me/.docker/config.json",
                     ".config/gcloud/credentials.db", "personal/journal.md", "work/personal/diary.md",
                     "KEYS/ID_ECDSA", "Notes/.NPMRC"):
            self.assertEqual(policy.tier(path), NEVER, path)

    def test_code_that_mentions_tokens_keeps_its_normal_tier(self):
        policy = Policy.from_dict({"auto": ["auth/*", "docs/*"]})
        for path in ("auth/token_refresh.py", "auth/tokens.py", "docs/design-tokens.md", "auth/keys.py"):
            self.assertEqual(policy.tier(path), AUTO, path)
        self.assertEqual(Policy.from_dict({}).tier("auth/token_refresh.py"), ASK)

    def test_order_is_never_then_ask_first_then_auto(self):
        policy = Policy.from_dict({"auto": ["notes/*"], "never": ["notes/old/*"]})
        policy.ask_first.add("notes/a.md")
        self.assertEqual(policy.tier("notes/old/x.md"), NEVER)
        self.assertEqual(policy.tier("notes/a.md"), ASK)
        self.assertEqual(policy.tier("notes/b.md"), AUTO)


KEYS = {
    "anthropic": ("sk-ant-api03-" + "a" * 40, "sk-ant-short"),
    "openai project": ("sk-proj-" + "Ab3_" * 8, "sk-proj-tiny"),
    "generic sk-": ("sk-" + "Zq8" * 12, "sk-" + "Zq8" * 3),
    "google": ("AIza" + "b" * 35, "AIza" + "b" * 20),
    "discord bot": ("MTA" + "x" * 21 + ".Gabcde." + "y" * 27, "MTA" + "x" * 21 + ".Gab." + "y" * 27),
    "jwt": ("eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U",
            "eyJhbGci.eyJzdWIi.short"),
    "webhook secret": ("whsec_" + "c" * 30, "whsec_" + "c" * 10),
    "stripe restricted": ("rk_live_" + "d" * 24, "rk_live_" + "d" * 6),
    "npm": ("npm_" + "e" * 36, "npm_" + "e" * 20),
    "gitlab": ("glpat-" + "f" * 20, "glpat-" + "f" * 10),
    "slack webhook": ("https://hooks.slack.com/services/T0ABC1234/B0DEF5678/" + "g" * 24,
                      "https://hooks.slack.com/services/"),
    "private key": ("-----BEGIN OPENSSH PRIVATE KEY-----", "-----BEGIN PUBLIC KEY-----"),
}


class SecretPatterns(unittest.TestCase):
    def test_each_pattern_has_a_hit_and_a_near_miss(self):
        for name, (hit, miss) in KEYS.items():
            self.assertTrue(looks_secret(f"value: {hit}"), name)
            self.assertFalse(looks_secret(f"value: {miss}"), f"{name} near miss")

    def test_npmrc_with_an_auth_token(self):
        self.assertTrue(looks_secret("//registry.npmjs.org/:_authToken=npm_" + "Q1w2E3r4" * 4 + "Zx9y"))
        self.assertFalse(looks_secret("//registry.npmjs.org/:_authToken=${NPM_TOKEN}"))

    def test_entropy_check_on_assignments(self):
        self.assertTrue(looks_secret("SESSION_TOKEN = 'Xk29fLq0Vz7Rt3Wm8Bn1Yp5Ds'"))
        self.assertTrue(looks_secret('{"auth": "q8Zr2Lm9Xc4Vb7Nn1Ws6Ty3Hp"}'))
        self.assertFalse(looks_secret("token = aaaaaaaaaaaaaaaaaaaaaaaaaaaa"))  # long but not random
        self.assertFalse(looks_secret("idempotency_key = key"))

    def test_shas_and_uuids_in_commit_cards_pass(self):
        self.assertFalse(looks_secret("commit_key: 3f2c1e9a8b7d6c5e4f3a2b1c0d9e8f7a6b5c4d3e"))
        self.assertFalse(looks_secret("token: 3f2c1e9"))
        self.assertFalse(looks_secret("request_key: 123e4567-e89b-12d3-a456-426614174000"))
        self.assertFalse(looks_secret("diff --git a/payments/charge.py b/payments/charge.py index 3f2c1e9..a6b5c4d"))


class ContentOverridesName(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ws = Workspace(Path(self.tmp.name) / "owner")
        self.ws.write("notes/setup.md", "Run make, then set\nSTRIPE_KEY=sk_live_" + "9" * 20 + "\n")
        self.ws.write("notes/plain.md", "Run make, then open the app.\n")
        self.gate = Gate("omar", self.ws, Policy.from_dict({"auto": ["notes/*"]}))

    def test_shareable_file_holding_a_key_is_private(self):
        self.assertEqual(self.gate.tier("notes/setup.md"), NEVER)
        self.assertEqual(self.gate.tier("notes/plain.md"), AUTO)
        ok, why = self.gate.check("delivery", {"shared": [{"path": "notes/setup.md",
                                                          "text": self.ws.read("notes/setup.md")}]}, "nina")
        self.assertFalse(ok)
        self.assertEqual(why, "private file")

    def test_its_other_lines_are_protected_too(self):
        ok, _ = self.gate.check("chat", {"note": "Run make, then set"}, "nina")
        self.assertTrue(ok)  # too short to fingerprint, and harmless
        self.ws.write("notes/setup.md", "Point the checkout service at the staging gateway before the demo starts.\n"
                                        "STRIPE_KEY=sk_live_" + "9" * 20 + "\n")
        ok, _ = self.gate.check("chat", {"note": "Point the checkout service at the staging gateway"}, "nina")
        self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main()
