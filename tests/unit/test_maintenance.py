"""Spec 03 PR2: the weekly audit reminder shown by `eng status` (DESIGN 3.4: weekly, shown as due in status, no scheduler).
Dates come from the clock seam; the state directory is always a temp directory."""
import datetime as dt
import json
import os
import unittest

from tests import support
from bwlib import clock, maintenance, status

D = dt.date


class DueTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.state = self.tmp / "bw state"
        self.addCleanup(clock.set_clock, None)

    def test_never_run(self):
        s = maintenance.audit_state(self.state, D(2026, 11, 17))
        self.assertEqual((s.status, s.last, s.days), ("never", None, None))

    def test_recorded_run_is_ok_for_six_days_and_due_on_the_seventh(self):
        maintenance.record_audit(self.state, D(2026, 11, 10), fails=0, warns=2)
        for today, want in ((D(2026, 11, 10), "ok"), (D(2026, 11, 16), "ok"), (D(2026, 11, 17), "due"), (D(2026, 12, 25), "due")):
            with self.subTest(today=today):
                s = maintenance.audit_state(self.state, today)
                self.assertEqual(s.status, want)
        s = maintenance.audit_state(self.state, D(2026, 11, 17))
        self.assertEqual((s.last, s.days, s.fails, s.warns), (D(2026, 11, 10), 7, 0, 2))

    def test_a_date_in_the_future_never_makes_the_audit_look_due(self):
        maintenance.record_audit(self.state, D(2026, 12, 1), fails=0, warns=0)
        self.assertEqual(maintenance.audit_state(self.state, D(2026, 11, 17)).status, "ok")

    def test_line_texts_end_with_the_next_command(self):
        self.assertEqual(maintenance.line(self.state, D(2026, 11, 17)),
                         "maintenance: weekly audit never run. Next: ./machinery/bin/eng audit")
        maintenance.record_audit(self.state, D(2026, 11, 10), fails=0, warns=0)
        self.assertEqual(maintenance.line(self.state, D(2026, 11, 17)),
                         "maintenance: weekly audit due (last run 2026-11-10, 7 days ago). Next: ./machinery/bin/eng audit")
        self.assertEqual(maintenance.line(self.state, D(2026, 11, 12)),
                         "maintenance: weekly audit ok (last run 2026-11-10; next due 2026-11-17)")

    def test_a_last_run_with_failures_says_so_and_is_never_ok(self):
        maintenance.record_audit(self.state, D(2026, 11, 16), fails=3, warns=0)
        self.assertEqual(maintenance.audit_state(self.state, D(2026, 11, 17)).status, "failing")
        self.assertIn("3 failing finding(s)", maintenance.line(self.state, D(2026, 11, 17)))
        self.assertIn("Next: ./machinery/bin/eng audit", maintenance.line(self.state, D(2026, 11, 17)))

    def test_the_clock_seam_is_used_by_default(self):
        maintenance.record_audit(self.state, D(2026, 11, 10), fails=0, warns=0)
        with clock.frozen(dt.datetime(2026, 11, 20, 9, 0, tzinfo=dt.timezone.utc)):
            self.assertEqual(maintenance.audit_state(self.state).status, "due")
        with clock.frozen(dt.datetime(2026, 11, 11, 9, 0, tzinfo=dt.timezone.utc)):
            self.assertEqual(maintenance.audit_state(self.state).status, "ok")

    def test_corrupt_missing_or_hostile_state_reads_as_never_run(self):
        self.state.mkdir(mode=0o700)
        f = self.state / "maintenance.json"
        for junk in ("{nope", "[]", '{"audit": "x"}', '{"audit": {"date": "yesterday", "fail": 0, "warn": 0}}',
                     '{"audit": {"date": "2026-11-10", "fail": "many", "warn": 0}}', "x" * 10000):
            with self.subTest(junk=junk[:20]):
                f.write_text(junk)
                self.assertEqual(maintenance.audit_state(self.state, D(2026, 11, 17)).status, "never")

    def test_a_symlinked_state_file_is_not_read(self):
        self.state.mkdir(mode=0o700)
        real = self.tmp / "real.json"
        real.write_text(json.dumps({"audit": {"date": "2026-11-16", "fail": 0, "warn": 0}}))
        os.symlink(real, self.state / "maintenance.json")
        self.assertEqual(maintenance.audit_state(self.state, D(2026, 11, 17)).status, "never")


class RecordTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.state = self.tmp / "bw state"

    def test_record_creates_a_private_directory_and_file(self):
        maintenance.record_audit(self.state, D(2026, 11, 17), fails=1, warns=4)
        self.assertEqual(os.stat(self.state).st_mode & 0o777, 0o700)
        f = self.state / "maintenance.json"
        self.assertEqual(os.stat(f).st_mode & 0o777, 0o600)
        self.assertEqual(json.loads(f.read_text()), {"audit": {"date": "2026-11-17", "fail": 1, "warn": 4}})

    def test_record_replaces_the_previous_run_and_keeps_other_keys_out(self):
        maintenance.record_audit(self.state, D(2026, 11, 10), fails=0, warns=0)
        maintenance.record_audit(self.state, D(2026, 11, 17), fails=0, warns=1)
        self.assertEqual(maintenance.audit_state(self.state, D(2026, 11, 17)).last, D(2026, 11, 17))

    def test_a_symlinked_state_directory_is_refused(self):
        real = self.tmp / "elsewhere"
        real.mkdir()
        os.symlink(real, self.state)
        with self.assertRaises(maintenance.MaintenanceError):
            maintenance.record_audit(self.state, D(2026, 11, 17), fails=0, warns=0)
        self.assertEqual(list(real.iterdir()), [])

    def test_a_symlink_in_place_of_the_file_is_not_followed(self):
        self.state.mkdir(mode=0o700)
        victim = self.tmp / "victim.txt"
        victim.write_text("keep")
        os.symlink(victim, self.state / "maintenance.json")
        maintenance.record_audit(self.state, D(2026, 11, 17), fails=0, warns=0)
        self.assertEqual(victim.read_text(), "keep")

    def test_an_unusable_state_path_is_an_error_not_a_crash(self):
        blocker = self.tmp / "a file"
        blocker.write_text("x")
        with self.assertRaises(maintenance.MaintenanceError):
            maintenance.record_audit(blocker / "state", D(2026, 11, 17), fails=0, warns=0)
        self.assertEqual(blocker.read_text(), "x")

    def test_a_loosely_permissioned_state_directory_is_made_private(self):
        os.makedirs(self.state)
        os.chmod(self.state, 0o755)
        maintenance.record_audit(self.state, D(2026, 11, 17), fails=0, warns=0)
        self.assertEqual(os.stat(self.state).st_mode & 0o777, 0o700)

    def test_negative_or_non_integer_counts_are_refused(self):
        for kw in (dict(fails=-1, warns=0), dict(fails=0, warns="x"), dict(fails=True, warns=0)):
            with self.subTest(kw=kw), self.assertRaises(maintenance.MaintenanceError):
                maintenance.record_audit(self.state, D(2026, 11, 17), **kw)


class StatusHookTests(support.TempCase):
    """`bwlib/status.py` exposes the line the board prints, so the status module (not cli glue) owns the wording."""

    def test_status_module_delegates_to_maintenance(self):
        state = self.tmp / "bw state"
        self.assertEqual(status.maintenance_line(state, D(2026, 11, 17)), maintenance.line(state, D(2026, 11, 17)))

    def test_the_status_render_of_a_container_is_unchanged(self):
        # the reminder belongs to the board, never to a container's STATUS.md (which is delivered to a session as a file)
        import inspect
        self.assertNotIn("maintenance", inspect.getsource(status.render))


if __name__ == "__main__":
    unittest.main()
