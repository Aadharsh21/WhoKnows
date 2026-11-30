"""Story time: minutes since midnight, shown the way a phone shows it.

The demo's night runs on story time that people move with "skip to 7:00".
RealClock runs a team on the real time instead, in the team's time zone, as
minutes since midnight on ORIGIN, so day two of a team is minute 1440 onward
and every rule that reads a time of day (who's asleep) keeps working.
"""

from __future__ import annotations

from datetime import date, datetime

DAY = 24 * 60


def parse(hhmm: str) -> int:
    hours, minutes = hhmm.split(":")
    return int(hours) * 60 + int(minutes)


def valid(hhmm) -> bool:
    """True for a time a clock can show, 00:00 to 23:59. "99:00" and "7:99" aren't."""
    try:
        hours, minutes = str(hhmm).split(":")
        return 0 <= int(hours) < 24 and 0 <= int(minutes) < 60
    except ValueError:
        return False


def fmt(t: int) -> str:
    hours, minutes = divmod(t % DAY, 60)
    suffix = "AM" if hours < 12 else "PM"
    return f"{hours % 12 or 12}:{minutes:02d} {suffix}"


def in_window(t: int, start: str, end: str) -> bool:
    """True when t falls in [start, end). The window may wrap past midnight."""
    s, e, x = parse(start), parse(end), t % DAY
    return s <= x < e if s <= e else (x >= s or x < e)


class RealClock:
    """Engine minutes for a wall-clock time, in one time zone (an IANA name, or None for this machine's)."""

    ORIGIN = date(2026, 1, 1)

    def __init__(self, tz: str | None = None):
        self.zone = tz
        if tz:
            from zoneinfo import ZoneInfo  # only when asked for: the browser build may have no tz database
            self.tz = ZoneInfo(tz)
        else:
            self.tz = None

    def minutes(self, epoch: float) -> int:
        local = datetime.fromtimestamp(epoch, self.tz) if self.tz else datetime.fromtimestamp(epoch).astimezone()
        return (local.date() - self.ORIGIN).days * DAY + local.hour * 60 + local.minute  # by date, so DST can't skew it
