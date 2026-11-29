"""What the same message would cost in a team group chat.

Everyone else on the team gets a notification, and everyone inside their sleep
window at that moment is woken. This is the group chat model the benchmark uses
(bench.group_chat), so the site and the benchmark agree.
"""

from __future__ import annotations

from . import clock
from .bench import awake


def group_chat_cost(people: list[dict], t: int, sender: str) -> dict:
    """Who a group chat message from sender at story time t reaches, and who it wakes."""
    others = [p for p in people if p["id"] != sender]
    woken = [p["id"] for p in others if not awake(p, t)]
    return {"t": t, "time": clock.fmt(t), "sender": sender,
            "notified": [p["id"] for p in others], "woken": woken}
