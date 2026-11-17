"""Spec 04a PR2: the clock seam used for overdue computations (never an environment flag)."""
import datetime as dt
import inspect
import unittest

from bwlib import clock

UTC = dt.timezone.utc


class ClockTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(clock.set_clock, None)
        clock.set_clock(None)

    def test_default_is_the_real_clock_and_aware(self):
        n = clock.now()
        self.assertIsNotNone(n.tzinfo)
        self.assertLess(abs((dt.datetime.now(UTC) - n).total_seconds()), 5)
        self.assertEqual(clock.today(), n.date())

    def test_frozen_datetime_drives_now_and_today(self):
        with clock.frozen(dt.datetime(2031, 3, 4, 23, 59, tzinfo=UTC)):
            self.assertEqual(clock.today(), dt.date(2031, 3, 4))
            self.assertEqual(clock.now().hour, 23)
        self.assertNotEqual(clock.today(), dt.date(2031, 3, 4))

    def test_frozen_restores_the_previous_source_even_when_nested_or_raising(self):
        with clock.frozen(dt.datetime(2026, 1, 1, tzinfo=UTC)):
            with self.assertRaises(RuntimeError):
                with clock.frozen(dt.datetime(2027, 1, 1, tzinfo=UTC)):
                    self.assertEqual(clock.today().year, 2027)
                    raise RuntimeError("boom")
            self.assertEqual(clock.today().year, 2026)
        self.assertGreater(clock.today().year, 2025)

    def test_callable_source_can_advance(self):
        ticks = iter([dt.datetime(2026, 11, 17, tzinfo=UTC), dt.datetime(2026, 11, 18, tzinfo=UTC)])
        clock.set_clock(lambda: next(ticks))
        self.assertEqual(clock.today(), dt.date(2026, 11, 17))
        self.assertEqual(clock.today(), dt.date(2026, 11, 18))

    def test_date_and_naive_values_are_accepted(self):
        with clock.frozen(dt.date(2026, 5, 6)):
            self.assertEqual(clock.today(), dt.date(2026, 5, 6))
            self.assertIsNotNone(clock.now().tzinfo)
        with clock.frozen(dt.datetime(2026, 5, 6, 12, 0)):
            self.assertEqual(clock.today(), dt.date(2026, 5, 6))

    def test_bad_sources_are_refused(self):
        with self.assertRaises(TypeError):
            clock.set_clock("2026-11-17")
        clock.set_clock(lambda: "nope")
        with self.assertRaises(TypeError):
            clock.now()

    def test_iso_helpers(self):
        with clock.frozen(dt.datetime(2026, 11, 17, 8, 30, 5, tzinfo=UTC)):
            self.assertEqual(clock.today_iso(), "2026-11-17")
            self.assertEqual(clock.now_iso(), "2026-11-17T08:30:05Z")

    def test_the_seam_never_reads_the_environment(self):
        src = inspect.getsource(clock)
        for word in ("environ", "getenv"):
            self.assertNotIn(word, src)


if __name__ == "__main__":
    unittest.main()
