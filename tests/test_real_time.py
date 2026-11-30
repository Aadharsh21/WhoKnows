"""A team on the real time of day: the clock moves on its own, and survives a restart."""

import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

from whoknows import clock
from whoknows.clock import RealClock
from whoknows.live import Live
from whoknows.store import Journal

PHOENIX = ZoneInfo("America/Phoenix")


def at(hhmm, day=30):
    hours, minutes = map(int, hhmm.split(":"))
    return datetime(2026, 11, day, hours, minutes, tzinfo=PHOENIX).timestamp()


class RealClockTests(unittest.TestCase):
    def test_minutes_read_as_the_time_of_day(self):
        t = RealClock("America/Phoenix").minutes(at("07:45"))
        self.assertEqual(clock.fmt(t), "7:45 AM")

    def test_the_next_day_is_a_day_later(self):
        real = RealClock("America/Phoenix")
        self.assertEqual(real.minutes(datetime(2026, 12, 1, 7, 45, tzinfo=PHOENIX).timestamp()) - real.minutes(at("07:45")),
                         clock.DAY)

    def test_daylight_saving_doesnt_skew_the_time_of_day(self):
        real = RealClock("America/New_York")
        after = datetime(2026, 11, 2, 9, 0, tzinfo=ZoneInfo("America/New_York")).timestamp()  # the day after it ends
        self.assertEqual(clock.fmt(real.minutes(after)), "9:00 AM")


class RealTimeLiveTests(unittest.TestCase):
    def setUp(self):
        self.real = RealClock("America/Phoenix")
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "night.db"
        self._open = []

    def tearDown(self):
        for journal in self._open:
            journal.close()
        self._tmp.cleanup()

    def live(self, now, journal=False):
        j = None
        if journal:
            j = Journal(self.path)
            self._open.append(j)
        with mock.patch("whoknows.live.time.time", return_value=now):
            return Live(journal=j, real_time=self.real)

    def test_the_night_starts_at_the_real_time(self):
        live = self.live(at("01:07"))
        self.assertEqual(clock.fmt(live.net.t), "1:07 AM")

    def test_the_clock_moves_on_its_own_and_people_wake_on_time(self):
        live = self.live(at("01:07"))
        live.handle("user-o", "seat omar", now=at("01:08"))
        live.out.clear()
        live.tick(now=at("07:01"))
        self.assertTrue(live.net.agents["omar"].awake())
        self.assertTrue(any(o.to == "user-o" and "Good morning" in o.text for o in live.out))

    def test_nobody_can_move_a_real_clock(self):
        live = self.live(at("01:07"))
        live.handle("user-a", "seat nina", now=at("01:08"))
        self.assertIn("real time", live.handle("user-a", "skip to 7:00", now=at("01:09")))

    def test_a_quiet_hour_doesnt_start_a_real_teams_day_over(self):
        live = self.live(at("01:07"))
        live.handle("user-a", "seat nina", now=at("01:08"))
        live.handle("user-a", "status", now=at("03:00"))
        self.assertEqual(live.seats, {"nina": "user-a"})

    def test_a_restart_keeps_the_real_start_and_sends_what_was_missed(self):
        first = self.live(at("01:07"), journal=True)
        first.handle("user-o", "seat omar", now=at("01:08"))
        first.handle("user-n", "seat nina", now=at("01:09"))
        first.handle("user-n", "who knows the payments code?", now=at("01:10"))

        # The bot is down from 1:10 to 7:05. When it comes back, the night is the same one, and Omar's
        # 7:00 AM summary, which nobody sent while it was down, is waiting to go out.
        again = self.live(at("07:05"), journal=True)
        self.assertEqual(again.start, first.start)
        self.assertEqual(again.seats, first.seats)
        self.assertEqual(clock.fmt(again.net.t), "7:05 AM")
        self.assertTrue(any(o.to == "user-o" and "while you slept" in o.text for o in again.out))


if __name__ == "__main__":
    unittest.main()
