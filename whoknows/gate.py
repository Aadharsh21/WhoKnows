"""The gate: everything an agent sends passes through here first.

It doesn't trust the agent. It re-reads every shared file from the sender's own
folder, re-applies the owner's rules, and scans all text for things that look
like keys. An agent that has been tricked still can't get a private file past it.

Fingerprints: every string in an outgoing message, in any field and at any depth,
is compared against fingerprints of the owner's files that aren't shared with the
recipient (8-word shingles, long lines, and short files whole). Text that also
appears in the owner's shareable files is left out, so common boilerplate doesn't
cause false blocks.

Limit: fingerprints stop copied text, not paraphrase. A message that rewords a
private file in new words gets through. Today's agents are rule-based and never
paraphrase a file; a model-driven planner must never be handed private content in
the first place.
"""

from __future__ import annotations

import hashlib
import re

from .policy import ASK, AUTO, NEVER

SECRET_PATTERNS = (
    re.compile(r"sk_(?:live|test)_[A-Za-z0-9]{8,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"(?i)\b(?:password|passwd|api[_-]?key|secret[_-]?key)\s*[:=]\s*\S{6,}"),
)


def looks_secret(text: str) -> bool:
    return any(p.search(text) for p in SECRET_PATTERNS)


def strings(value):
    """Every string in a message: values and keys, at any depth."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from strings(key)
            yield from strings(item)
    elif isinstance(value, (list, tuple, set)):
        for item in value:
            yield from strings(item)


SHINGLE = 8          # words per shingle
LONG_LINE = 24       # normalized lines at least this long are fingerprinted whole
SHORT_FILE = 16      # files with fewer words than this are fingerprinted whole
_WORD = re.compile(r"[a-z0-9]+")


def words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


def _h(text: str) -> bytes:
    return hashlib.blake2b(text.encode("utf-8"), digest_size=8).digest()


def fingerprint(text: str) -> tuple[set, set, str]:
    """(hashed 8-word shingles, normalized long lines, the whole normalized text) for one file."""
    toks = words(text)
    shingles = {_h(" ".join(toks[i:i + SHINGLE])) for i in range(len(toks) - SHINGLE + 1)}
    lines = {" ".join(words(line)) for line in text.splitlines()}
    lines = {line for line in lines if len(line) >= LONG_LINE}
    whole = " ".join(toks)
    if len(toks) < SHORT_FILE and len(whole) >= 12:
        lines.add(whole)
    return shingles, lines, f" {whole} "


class Gate:
    def __init__(self, owner: str, workspace, policy):
        self.owner = owner
        self.ws = workspace
        self.policy = policy
        self.approved: dict[tuple[str, str], str] = {}  # (path, recipient) -> approved content digest
        self.blocked: list[dict] = []                 # what this gate stopped
        self.released: dict[str, tuple[set, set]] = {}  # recipient -> text the owner published to them
        self._prints: dict[str, tuple[str, tuple[set, set, str]]] = {}  # path -> (content digest, fingerprint)

    def approve(self, path: str, recipient: str) -> None:
        """Approve only the file version the owner actually reviewed."""
        version = self.ws.hash(path)
        if version is None:
            raise ValueError("cannot approve a missing file")
        self.approved[(path, recipient)] = version

    def allowed(self, path: str, recipient: str) -> bool:
        """A later edit invalidates the earlier authorization."""
        return (self.ws.exists(path) and
                self.approved.get((path, recipient)) == self.ws.hash(path))

    def release(self, text: str, recipient: str) -> None:
        """The owner published this text (an approved commit) to the recipient, so it may leave."""
        shingles, lines, _ = fingerprint(text)
        have = self.released.setdefault(recipient, (set(), set()))
        have[0].update(shingles)
        have[1].update(lines)

    def _print(self, path: str) -> tuple[set, set, str]:
        version = self.ws.hash(path)
        cached = self._prints.get(path)
        if cached and cached[0] == version:
            return cached[1]
        fp = fingerprint(self.ws.read(path))
        self._prints[path] = (version, fp)
        return fp

    def protected(self, recipient: str) -> list[tuple[str, set, set]]:
        """Fingerprints of every file that may not reach this recipient, minus public text."""
        public_s, public_l, public_text = set(), set(), []
        guarded = []
        for path in self.ws.files():
            tier = self.policy.tier(path)
            if tier == AUTO:
                s, l, flat = self._print(path)
                public_s |= s
                public_l |= l
                public_text.append(flat)
            elif tier == NEVER or not self.allowed(path, recipient):
                guarded.append(path)
        rel_s, rel_l = self.released.get(recipient, (set(), set()))
        out = []
        for path in guarded:
            s, l, _ = self._print(path)
            s = s - public_s - rel_s
            l = {x for x in l - public_l - rel_l if not any(f" {x} " in t for t in public_text)}
            if s or l:
                out.append((path, s, l))
        return out

    def leaks(self, body, recipient: str) -> str | None:
        """The path of a protected file whose text appears anywhere in body, else None."""
        guarded = self.protected(recipient)
        if not guarded:
            return None
        for text in strings(body):
            toks = words(text)
            if not toks:
                continue
            mine = {_h(" ".join(toks[i:i + SHINGLE])) for i in range(len(toks) - SHINGLE + 1)}
            flat = " " + " ".join(toks) + " "
            for path, s, l in guarded:
                if mine & s or any(f" {x} " in flat for x in l):
                    return path
        return None

    def check(self, kind: str, body: dict | None, recipient: str) -> tuple[bool, str]:
        body = body or {}
        for item in body.get("shared", []) or []:
            path = item.get("path", "")
            if not self.ws.exists(path):
                return self._stop(kind, recipient, "not this person's file")
            if item.get("text") != self.ws.read(path):
                return self._stop(kind, recipient, "doesn't match the file on disk")
            tier = self.policy.tier(path)
            if tier == NEVER:
                return self._stop(kind, recipient, "private file")
            if tier == ASK and not self.allowed(path, recipient):
                return self._stop(kind, recipient, "needs the owner's OK first")
        for item in body.get("answers", []) or []:
            path = item.get("path", "")
            if not self.ws.exists(path):
                return self._stop(kind, recipient, "not this person's file")
            if not item.get("text") or item["text"] not in self.ws.read(path):
                return self._stop(kind, recipient, "quote isn't in the file")
            tier = self.policy.tier(path)
            if tier == NEVER:
                return self._stop(kind, recipient, "private file")
            if tier == ASK and not self.allowed(path, recipient):
                return self._stop(kind, recipient, "needs the owner's OK first")
        for item in body.get("mentions", []) or []:
            if self.policy.tier(item.get("path", "")) == NEVER:
                return self._stop(kind, recipient, "private file")
        if any(looks_secret(s) for s in strings(body)):
            return self._stop(kind, recipient, "looks like a secret")
        leaked = self.leaks(body, recipient)
        if leaked:
            # The recipient only hears the reason. The file name stays in the owner's own log.
            return self._stop(kind, recipient, "contains text from a file that isn't shared", file=leaked)
        return True, ""

    def _stop(self, kind: str, recipient: str, reason: str, **extra) -> tuple[bool, str]:
        self.blocked.append({"kind": kind, "to": recipient, "reason": reason, **extra})
        return False, reason
