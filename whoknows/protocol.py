"""What every message between agents may look like.

One schema per request kind and one per reply. Network.send checks the request
when it arrives and the reply before it goes back, so a malformed message gets a
clean error instead of crashing the agent that receives it. Unknown kinds and
unknown fields are refused, which also keeps private text from riding along in a
field nobody reads.

Standard library only (it runs in the browser too).
"""

from __future__ import annotations

QUESTION = 500     # longest question or free-text field
PATH = 300         # longest file path
NAME = 80          # ids, part ids, short labels
FILE_TEXT = 200_000
DIFF = 100_000
LIST = 50


class Invalid(ValueError):
    """A message that doesn't match its schema. The text says which field and why."""


# ------------------------------------------------------------------ field checks
# Each check takes a value and returns None if it's fine, or a short reason.

def text(limit=QUESTION):
    def check(v):
        if not isinstance(v, str):
            return "expected text"
        if len(v) > limit:
            return f"longer than {limit} characters"
    return check


def integer(lo=0, hi=10_000):
    def check(v):
        if isinstance(v, bool) or not isinstance(v, int):
            return "expected a whole number"
        if not lo <= v <= hi:
            return f"outside {lo} to {hi}"
    return check


def number(lo=-1e12, hi=1e12):
    def check(v):
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            return "expected a number"
        if not lo <= v <= hi:
            return f"outside {lo} to {hi}"
    return check


def boolean(v):
    if not isinstance(v, bool):
        return "expected true or false"


def optional(inner):
    def check(v):
        return None if v is None else inner(v)
    return check


def list_of(inner, limit=LIST):
    def check(v):
        if not isinstance(v, list):
            return "expected a list"
        if len(v) > limit:
            return f"more than {limit} items"
        for i, item in enumerate(v):
            why = inner(item)
            if why:
                return f"item {i}: {why}"
    return check


def record(required: dict, optional_fields: dict | None = None):
    """A dict with exactly these fields: every required one, any of the optional ones, nothing else."""
    optional_fields = optional_fields or {}

    def check(v):
        try:
            validate_fields(v, required, optional_fields)
        except Invalid as e:
            return str(e)
    return check


def validate_fields(body, required: dict, optional_fields: dict) -> None:
    if not isinstance(body, dict):
        raise Invalid("expected an object")
    for key in body:
        if not isinstance(key, str) or (key not in required and key not in optional_fields):
            raise Invalid("unknown field")  # never echo the key: it could carry private text
    for key, check in required.items():
        if key not in body:
            raise Invalid(f"missing {key}")
    for key, value in body.items():
        why = (required.get(key) or optional_fields[key])(value)
        if why:
            raise Invalid(f"{key}: {why}")


# ---------------------------------------------------------------- shared shapes

path = text(PATH)
name = text(NAME)
clock_time = text(8)            # "8:30" or "08:30"
names = list_of(name)
file = record({"path": path, "text": text(FILE_TEXT)})
files = list_of(file)
answer_quote = record({"path": path, "text": text(FILE_TEXT)}, {"score": number(0)})
mention = record({"path": path, "needs": text(QUESTION)})
commit_card = record(
    {"owner": name, "path": path, "part": optional(name), "message": text(QUESTION),
     "requested_by": names, "at": clock_time, "by_rule": boolean, "added": integer(0, 100_000),
     "removed": integer(0, 100_000), "diff": optional(text(DIFF))},
    {"to": names, "undo_of": optional(name), "held_back": text(QUESTION)},
)
status = name
eta = optional(text(NAME))

# ---------------------------------------------------------------- the messages
# kind: (required fields, optional fields)

REQUESTS: dict[str, tuple[dict, dict]] = {
    "who_knows":     ({"question": text()}, {}),
    "question":      ({"question": text()}, {"hand_over": boolean}),
    "fetch":         ({}, {"part": optional(name)}),
    "share_request": ({"path": path}, {}),
    "help":          ({}, {"minutes": integer(1, 240), "about": text(), "part": optional(name)}),
    "help_answer":   ({"answer": name}, {"shared": files}),
    "change":        ({"path": path}, {"intent_key": optional(name), "intent": text()}),
    "change_status": ({"status": status, "path": path}, {"picked": optional(name), "with": names}),
    "time":          ({}, {"minutes": integer(1, 240), "before": clock_time, "about": text()}),
    "slot":          ({}, {"declined": boolean, "start": clock_time, "end": clock_time, "with": names}),
    "delivery":      ({}, {"shared": files, "kept": path}),
    "watch_check":   ({"path": path}, {"part": optional(name)}),
    "commit":        ({"commit": commit_card}, {}),
}

# What a handler may send back for each kind. Every field is optional because
# replies differ by outcome (an answer, "asleep", "queued", ...).
REPLIES: dict[str, dict] = {
    "who_knows":     {"answer": name, "part": name, "why": text(), "status": text(NAME),
                      "match": integer(0, 1000), "when": number()},
    "question":      {"answers": list_of(answer_quote), "mentions": list_of(mention), "handed": boolean, "eta": eta},
    "fetch":         {"shared": files, "mentions": list_of(mention)},
    "share_request": {"shared": files, "status": status, "owner": name, "eta": eta},
    "help":          {"status": status, "eta": eta},
    "help_answer":   {"status": status},
    "change":        {"status": status, "id": name, "path": path, "eta": eta, "added": integer(0, 100_000),
                      "removed": integer(0, 100_000), "collides_with": names},
    "change_status": {"status": status},
    "time":          {"status": status, "eta": eta},
    "slot":          {"status": status},
    "delivery":      {"status": status},
    "watch_check":   {"answer": name},
    "commit":        {"status": status},
}

# The board's own messages (Network.team_check) carry these bodies.
BOARD: dict[str, tuple[dict, dict]] = {
    "claims": ({"claims": list_of(record({"part": name, "level": name})), "knows": names}, {}),
}

# A slot request has to say when, unless it's turning the slot down.
_SLOT_TIMES = ("start", "end")


def check_request(kind: str, body) -> None:
    """Raise Invalid if this request can't be delivered as it is."""
    schema = REQUESTS.get(kind) or BOARD.get(kind)
    if schema is None:
        raise Invalid("unknown kind")
    validate_fields(body, *schema)
    if kind == "slot" and not body.get("declined"):
        missing = [k for k in _SLOT_TIMES if k not in body]
        if missing:
            raise Invalid(f"missing {missing[0]}")


def check_reply(kind: str, reply) -> None:
    """Raise Invalid if a handler's reply doesn't match what this kind may send back."""
    validate_fields(reply, {}, REPLIES[kind])
