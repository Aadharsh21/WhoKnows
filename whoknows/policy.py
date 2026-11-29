"""Each person's sharing rules.

Every file is in one of three tiers:
  auto   the agent may share it on its own
  ask    the agent asks its person first
  never  it never leaves, and the agent won't even say it exists

Anything a person hasn't listed is "ask". Secrets and personal folders are
always "never", whatever a person's own rules say.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from fnmatch import fnmatchcase

AUTO, ASK, NEVER = "auto", "ask", "never"

_PRIVATE_FOLDERS = (".ssh", ".gnupg", ".aws", ".kube", ".config/gcloud", "personal")

# No rule a person writes can open these up. Each one is matched against the
# whole path and against the file name alone.
ALWAYS_PRIVATE = (
    # keys
    "*id_rsa*", "*id_dsa*", "*id_ecdsa*", "*id_ed25519*", "*.pem", "*.key", "*.p12", "*.pfx",
    "*.jks", "*.keystore", "*.kdbx", "*.ovpn",
    # credential files
    ".env*", "*/.env*", "*.env", ".npmrc", ".pypirc", ".netrc", ".git-credentials", "*credential*",
    "*service-account*.json", "*token*.txt", "*token*.json", "*.token", "*.tfvars", "*.tfstate",
    "kubeconfig", "*secret*", "*password*",
    ".docker/config.json", "*/.docker/config.json",
    # whole folders
    *(f"{folder}/*" for folder in _PRIVATE_FOLDERS),
    *(f"*/{folder}/*" for folder in _PRIVATE_FOLDERS),
)


def normalize(path: str) -> str:
    path = str(path).replace("\\", "/")
    while path.startswith("./"):
        path = path[2:]
    return path


def always_private(path: str) -> bool:
    path = normalize(path).lower()
    name = path.rsplit("/", 1)[-1]
    return any(fnmatchcase(path, rule) or fnmatchcase(name, rule) for rule in ALWAYS_PRIVATE)


@dataclass
class Policy:
    auto: tuple = ()
    ask: tuple = ()
    never: tuple = ()
    # Files the person asked to approve from now on, even though their rules say "auto".
    ask_first: set = field(default_factory=set)

    @classmethod
    def from_dict(cls, rules: dict | None) -> "Policy":
        rules = rules or {}
        return cls(tuple(rules.get("auto", ())), tuple(rules.get("ask", ())), tuple(rules.get("never", ())))

    def tier(self, path: str) -> str:
        path = normalize(path)
        if always_private(path):
            return NEVER
        if any(fnmatchcase(path, rule) for rule in self.never):
            return NEVER
        if path in self.ask_first:
            return ASK
        if any(fnmatchcase(path, rule) for rule in self.auto):
            return AUTO
        return ASK
