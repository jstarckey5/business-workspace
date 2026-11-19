"""Spec 11 (trimmed): the ritual reminders (weekly doctor, backup last verified, quarterly drills) and version pinning with a
drift warning. Dates come from arguments (the clock seam), the state directory is always a temp directory, and every file the
reminders read is treated as hostile: a missing, corrupt, oversized, symlinked or future-dated file reads as 'never', so a
forged file can only make a reminder louder, never quieter."""
import datetime as dt
import hashlib
import io
import json
import os
import stat
import unittest

from tests import support
from tests.approvefix import FakeTty
from bwlib import backup, doctor, ops, terminal

D = dt.date
TODAY = D(2026, 12, 1)


def tool(path, version, sha=None):
    return {"path": str(path), "real_path": str(path), "version": version,
            "sha256": sha or hashlib.sha256(path.read_bytes()).hexdigest()}


class StateCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.state = self.tmp / "bw state"
        self.state.mkdir()

    def put(self, name, obj):
        (self.state / name).write_text(obj if isinstance(obj, str) else json.dumps(obj))


class BackupDatesTests(StateCase):
    def test_nothing_recorded_reads_as_never(self):
        self.assertEqual(ops.backup_dates(self.state, TODAY), {"last_backup": None, "last_verified": None, "last_restore_check": None})

    def test_what_eng_backup_really_writes_is_what_the_reminders_read(self):
        # the real writer (backup.record_state) and the reader must agree on the key names (a mismatch once hid every proof)
        backup.record_state(self.state, ["last_backup", "last_verified", "last_restore_check"], today="2026-11-28")
        d = ops.backup_dates(self.state, TODAY)
        self.assertEqual(d["last_verified"], D(2026, 11, 28))
        self.assertEqual(d["last_restore_check"], D(2026, 11, 28))
        self.assertEqual(d["last_backup"], D(2026, 11, 28))

    def test_the_older_single_key_still_reads_as_last_verified(self):
        self.put("backup.json", {"verified": "2026-11-20"})
        self.assertEqual(ops.backup_dates(self.state, TODAY)["last_verified"], D(2026, 11, 20))

    def test_hostile_files_read_as_never(self):
        for junk in ("{not json", "[]", '{"last_verified": 5}', '{"last_verified": "2026-02-30"}',
                     '{"last_verified": "<script>"}', '{"last_verified": "2026-12-01\\n"}', "null", '"x"', "A" * 5000):
            with self.subTest(junk=junk[:30]):
                self.put("backup.json", junk)
                self.assertIsNone(ops.backup_dates(self.state, TODAY)["last_verified"])

    def test_a_future_date_is_never_taken_as_proof(self):
        self.put("backup.json", {"last_verified": "2099-01-01", "last_restore_check": "2026-12-02"})
        d = ops.backup_dates(self.state, TODAY)
        self.assertIsNone(d["last_verified"])
        self.assertIsNone(d["last_restore_check"])

    def test_a_symlinked_or_non_file_state_reads_as_never(self):
        target = self.tmp / "elsewhere.json"
        target.write_text(json.dumps({"last_verified": "2026-11-30"}))
        os.symlink(target, self.state / "backup.json")
        self.assertIsNone(ops.backup_dates(self.state, TODAY)["last_verified"])
        os.unlink(self.state / "backup.json")
        (self.state / "backup.json").mkdir()
        self.assertIsNone(ops.backup_dates(self.state, TODAY)["last_verified"])


class LineTests(StateCase):
    def lines(self, today=TODAY):
        return ops.lines(self.state, today)

    def test_a_fresh_machine_gets_three_lines_each_with_a_next_command(self):
        ls = self.lines()
        self.assertEqual(len(ls), 3)
        self.assertTrue(ls[0].startswith("doctor: never run"), ls[0])
        self.assertTrue(ls[1].startswith("backup: none verified yet"), ls[1])
        self.assertTrue(ls[2].startswith("drills: "), ls[2])
        for line in ls:
            self.assertIn("Next: ", line)
            self.assertNotIn("\n", line)

    def test_doctor_is_ok_for_six_days_and_due_on_the_seventh(self):
        ops.record_doctor(self.state, D(2026, 11, 24), fails=0)
        self.assertIn("doctor: weekly check ok (last run 2026-11-24", self.lines(D(2026, 11, 30))[0])
        due = self.lines(D(2026, 12, 1))[0]
        self.assertIn("due", due)
        self.assertIn("7 days ago", due)
        self.assertIn("Next: ./machinery/bin/eng doctor", due)

    def test_a_doctor_run_that_failed_says_so(self):
        ops.record_doctor(self.state, D(2026, 11, 30), fails=2)
        self.assertIn("failed", self.lines()[0])
        self.assertIn("Next: ./machinery/bin/eng doctor", self.lines()[0])

    def test_backup_ok_then_due_after_a_week(self):
        backup.record_state(self.state, ["last_backup", "last_verified"], today="2026-11-28")
        self.assertIn("backup: last verified 2026-11-28 (3 days ago)", self.lines()[1])
        self.assertNotIn("Next:", self.lines()[1])
        stale = self.lines(D(2026, 12, 6))[1]
        self.assertIn("backup: last verified 2026-11-28 (8 days ago), due weekly", stale)
        self.assertIn("Next: ./machinery/bin/eng backup create --to", stale)

    def test_a_backup_made_but_never_verified_is_not_called_verified(self):
        backup.record_state(self.state, ["last_backup"], today="2026-11-30")
        line = self.lines()[1]
        self.assertIn("never verified", line)
        self.assertIn("Next: ./machinery/bin/eng backup verify", line)

    def test_quarterly_drills_are_due_until_each_one_is_recorded(self):
        line = self.lines()[2]
        for name in ("restore", "deletion", "review"):
            self.assertIn(name, line)
        self.assertIn("Next:", line)

    def test_a_restore_check_counts_for_the_restore_drill_for_a_quarter(self):
        backup.record_state(self.state, ["last_backup", "last_verified", "last_restore_check"], today="2026-09-05")
        ops.record_drill(self.state, "deletion", D(2026, 11, 1))
        ops.record_drill(self.state, "review", D(2026, 11, 1))
        self.assertIn("all three current", self.lines(D(2026, 12, 1))[2])          # 87 days: still inside the quarter
        self.assertIn("restore", self.lines(D(2026, 12, 7))[2])                     # 93 days: due
        self.assertNotIn("deletion", self.lines(D(2026, 12, 7))[2])

    def test_a_forged_future_drill_date_does_not_silence_the_reminder(self):
        self.put("ops.json", {"drills": {"deletion": "2099-01-01", "review": "2099-01-01"}})
        line = self.lines()[2]
        self.assertIn("deletion", line)
        self.assertIn("review", line)

    def test_a_backup_check_is_not_a_drill_of_the_other_kinds(self):
        backup.record_state(self.state, ["last_restore_check"], today="2026-11-30")
        line = self.lines()[2]
        self.assertNotIn("restore", line)
        self.assertIn("deletion", line)


class RecordTests(StateCase):
    def test_recording_the_doctor_keeps_the_drills_and_is_private(self):
        ops.record_drill(self.state, "deletion", D(2026, 11, 20))
        ops.record_doctor(self.state, TODAY, fails=0)
        got = json.loads((self.state / "ops.json").read_text())
        self.assertEqual(got["doctor"], {"date": "2026-12-01", "fail": 0})
        self.assertEqual(got["drills"]["deletion"], "2026-11-20")
        self.assertEqual(stat.S_IMODE(os.stat(self.state / "ops.json").st_mode), 0o600)

    def test_an_unknown_drill_and_a_bad_count_are_refused(self):
        with self.assertRaises(ops.OpsError):
            ops.record_drill(self.state, "restore", TODAY)           # only a real restore test proves the restore drill
        with self.assertRaises(ops.OpsError):
            ops.record_drill(self.state, "nonsense", TODAY)
        with self.assertRaises(ops.OpsError):
            ops.record_doctor(self.state, TODAY, fails=-1)
        with self.assertRaises(ops.OpsError):
            ops.record_doctor(self.state, TODAY, fails=True)

    def test_a_symlinked_state_folder_or_file_is_refused_and_nothing_is_followed(self):
        real = self.tmp / "real state"
        real.mkdir()
        link = self.tmp / "link state"
        os.symlink(real, link)
        with self.assertRaises(ops.OpsError):
            ops.record_doctor(link, TODAY, fails=0)
        self.assertEqual(os.listdir(real), [])
        victim = self.tmp / "victim.txt"
        victim.write_text("keep")
        os.symlink(victim, self.state / "ops.json")
        ops.record_doctor(self.state, TODAY, fails=0)               # replaces the link, never writes through it
        self.assertEqual(victim.read_text(), "keep")

    def test_a_corrupt_file_is_replaced_not_crashed_on(self):
        (self.state / "ops.json").write_text("{broken")
        ops.record_doctor(self.state, TODAY, fails=1)
        self.assertEqual(json.loads((self.state / "ops.json").read_text())["doctor"]["fail"], 1)


class DrillsVerbTests(StateCase):
    def run_verb(self, argv, answers=(), tty=True):
        t = FakeTty(list(answers))
        out, err = io.StringIO(), io.StringIO()

        def opener():
            if not tty:
                raise terminal.TerminalError("no terminal. " + terminal.NEXT_TERMINAL)
            return t
        rc = ops.drills_main(argv, state_dir=self.state, open_tty=opener, out=out, err=err, today=TODAY)
        return rc, out.getvalue(), err.getvalue(), t

    def test_no_arguments_prints_the_drill_state_and_writes_nothing(self):
        rc, out, _err, _t = self.run_verb([])
        self.assertEqual(rc, 0)
        self.assertIn("restore", out)
        self.assertIn("deletion", out)
        self.assertFalse((self.state / "ops.json").exists())

    def test_record_needs_a_terminal_and_a_typed_confirmation(self):
        rc, _o, err, _t = self.run_verb(["record", "deletion"], tty=False)
        self.assertEqual(rc, 1)
        self.assertIn("Next:", err)
        self.assertFalse((self.state / "ops.json").exists())
        rc, _o, err, _t = self.run_verb(["record", "deletion"], answers=["no"])
        self.assertEqual(rc, 1)
        self.assertFalse((self.state / "ops.json").exists())
        rc, out, _e, _t = self.run_verb(["record", "deletion"], answers=["deletion"])
        self.assertEqual(rc, 0, out)
        self.assertEqual(json.loads((self.state / "ops.json").read_text())["drills"]["deletion"], "2026-12-01")

    def test_unknown_names_and_extra_words_are_usage_errors(self):
        for argv in (["record"], ["record", "restore"], ["record", "x"], ["record", "deletion", "extra"], ["bogus"], ["-x"]):
            with self.subTest(argv=argv):
                rc, _o, err, _t = self.run_verb(argv)
                self.assertEqual(rc, 2)
                self.assertIn("usage:", err)


class VersionParsing(unittest.TestCase):
    def test_a_version_is_the_first_dotted_number_group(self):
        self.assertEqual(ops.parse_version("2.1.287 (Claude Code)"), (2, 1, 287))
        self.assertEqual(ops.parse_version("codex-cli 0.169.0"), (0, 169, 0))
        self.assertEqual(ops.parse_version("Python 3.13.5"), (3, 13, 5))
        self.assertEqual(ops.parse_version("git version 2.50.1 (Apple Git-155)"), (2, 50, 1))

    def test_nothing_parseable_is_none(self):
        for v in (None, "", "latest", 5, ["2.1.1"], "v-next"):
            self.assertIsNone(ops.parse_version(v), v)

    def test_a_pre_release_or_huge_number_is_not_trusted(self):
        self.assertIsNone(ops.parse_version("1." + "9" * 40))


class RangesFile(StateCase):
    def test_the_committed_file_parses_and_names_the_tested_builds(self):
        r = ops.load_ranges(support.ROOT)
        self.assertEqual(set(r), {"python", "claude", "codex"})
        self.assertEqual(ops.parse_version(r["claude"]["min"]), (2, 1, 287))              # the build every [V] fact was tested on
        from bwlib import codex_adapter
        want = ops.parse_version(codex_adapter.VERIFIED_BUILD)
        self.assertEqual((ops.parse_version(r["codex"]["min"]), ops.parse_version(r["codex"]["max"])), (want, want))

    def test_a_malformed_file_raises_with_a_next_line(self):
        root = self.tmp / "root"
        (root / "registry").mkdir(parents=True)
        for text in ("{", "[]", '{"tools": {"claude": {"min": "x", "max": "2.1.9"}}}',
                     '{"tools": {"claude": {"min": "2.1.9", "max": "2.1.1"}}}', '{"tools": {"claude": "2.1.1"}}',
                     '{"tools": {"claude": {"min": "1.0.0", "max": "1.0.0"}, "claude": {}}}'):
            with self.subTest(text=text):
                (root / "registry" / "tool-versions.yaml").write_text(text)
                with self.assertRaises(ops.OpsError) as cm:
                    ops.load_ranges(root)
                self.assertIn("Next:", str(cm.exception))
        (root / "registry" / "tool-versions.yaml").unlink()
        with self.assertRaises(ops.OpsError):
            ops.load_ranges(root)


class VersionChecks(StateCase):
    def setUp(self):
        super().setUp()
        self.bin = self.tmp / "tool bin"
        self.bin.mkdir()
        self.tools = {}
        for name in ("git", "gh", "jq", "claude", "codex", "python"):
            p = self.bin / name
            p.write_text("#!/bin/sh\necho %s\n" % name)
            p.chmod(0o755)
            self.tools[name] = p
        self.root = self.tmp / "root"
        (self.root / "registry").mkdir(parents=True)
        self.ranges = {"schema_version": 1, "tools": {
            "claude": {"min": "2.1.287", "max": "2.1.287"},
            "codex": {"min": "0.169.0", "max": "0.169.0"},
            "python": {"min": "3.13.0", "max": "3.13.99"}}}
        (self.root / "registry" / "tool-versions.yaml").write_text(json.dumps(self.ranges))
        self.cfg = {"git": tool(self.tools["git"], "git version 2.50.1"), "gh": tool(self.tools["gh"], "gh version 2.60.0"),
                    "jq": tool(self.tools["jq"], "jq-1.7.1"), "claude": tool(self.tools["claude"], "2.1.287 (Claude Code)"),
                    "codex": tool(self.tools["codex"], "codex-cli 0.169.0"), "python": tool(self.tools["python"], "Python 3.13.5")}

    def check(self):
        rep = doctor.Report()
        ops.check_versions(rep, self.cfg, self.root)
        return rep

    def test_everything_inside_its_range_and_unchanged_is_ok_and_not_noisy(self):
        rep = self.check()
        self.assertFalse(rep.failed)
        self.assertNotIn("WARN", rep.text())
        self.assertIn("OK   tested versions: python, claude, codex are inside their tested ranges", rep.text())

    def test_a_tool_whose_file_changed_since_setup_warns_and_names_the_fix(self):
        self.tools["gh"].write_text("#!/bin/sh\necho an update\n")
        rep = self.check()
        self.assertIn("WARN gh changed since setup (sha256 differs; recorded gh version 2.60.0)", rep.text())
        self.assertIn("Next: ./setup.sh", rep.text())
        self.assertFalse(rep.failed)

    def test_the_python_interpreter_is_left_to_the_older_check_so_it_is_not_reported_twice(self):
        self.tools["python"].write_text("#!/bin/sh\necho an update\n")
        self.assertNotIn("python changed since setup", self.check().text())

    def test_a_missing_recorded_tool_warns(self):
        self.tools["jq"].unlink()
        self.assertIn("WARN jq cannot be read at its recorded path", self.check().text())

    def test_a_version_outside_the_tested_range_warns_with_the_update_runbook(self):
        self.cfg["claude"]["version"] = "2.1.400 (Claude Code)"
        rep = self.check()
        self.assertIn("WARN claude 2.1.400 is outside the tested range 2.1.287 to 2.1.287", rep.text())
        self.assertIn("docs/runbooks/update-tools.md", rep.text())
        self.assertFalse(rep.failed)
        self.assertNotIn("are inside their tested ranges", rep.text())

    def test_an_older_version_also_warns_and_the_boundaries_are_inclusive(self):
        self.cfg["python"]["version"] = "Python 3.12.9"
        self.assertIn("python 3.12.9 is outside the tested range", self.check().text())
        for v in ("Python 3.13.0", "Python 3.13.99"):
            self.cfg["python"]["version"] = v
            self.assertNotIn("WARN", self.check().text(), v)

    def test_an_unreadable_recorded_version_warns_rather_than_passing(self):
        self.cfg["codex"]["version"] = None
        self.assertIn("WARN codex has no readable recorded version", self.check().text())
        self.cfg["codex"]["version"] = "latest"
        self.assertIn("WARN codex has no readable recorded version", self.check().text())

    def test_a_tool_that_is_not_recorded_is_not_an_error(self):
        del self.cfg["codex"]
        rep = self.check()
        self.assertNotIn("WARN", rep.text())
        self.assertFalse(rep.failed)

    def test_a_malformed_or_missing_range_file_warns_and_never_passes_silently(self):
        (self.root / "registry" / "tool-versions.yaml").write_text("{")
        rep = self.check()
        self.assertIn("WARN the tested version ranges cannot be read", rep.text())
        self.assertIn("Next:", rep.text())
        self.assertNotIn("inside their tested ranges", rep.text())
        self.assertFalse(rep.failed)

    def test_drift_is_still_reported_when_the_range_file_is_broken(self):
        (self.root / "registry" / "tool-versions.yaml").unlink()
        self.tools["git"].write_text("changed")
        self.assertIn("WARN git changed since setup", self.check().text())

    def test_a_recorded_entry_that_is_not_an_object_is_skipped_without_a_crash(self):
        self.cfg["git"] = "nonsense"
        self.cfg["gh"] = {"path": None}
        self.assertFalse(self.check().failed)


class DoctorIntegration(StateCase):
    def test_doctor_uses_the_real_writers_key_for_the_backup_line(self):
        backup.record_state(self.state, ["last_backup", "last_verified"], today="2026-11-28")
        rep = doctor.Report()
        doctor.check_maintenance(rep, self.state, today=D(2026, 12, 1))
        self.assertIn("OK   backup: last verified 2026-11-28 (3 days ago)", rep.text())

    def test_doctor_warns_at_the_weekly_interval_not_two_weeks(self):
        backup.record_state(self.state, ["last_backup", "last_verified"], today="2026-11-20")
        rep = doctor.Report()
        doctor.check_maintenance(rep, self.state, today=D(2026, 12, 1))
        self.assertIn("WARN backup: last verified 2026-11-20 (11 days ago)", rep.text())

    def test_the_doctor_records_each_run_and_a_failed_run_is_remembered_as_failed(self):
        rep = doctor.Report()
        rep.fail("x", "y")
        doctor.record_run(rep, self.state, today=TODAY)
        self.assertEqual(json.loads((self.state / "ops.json").read_text())["doctor"], {"date": "2026-12-01", "fail": 1})

    def test_a_state_folder_that_cannot_be_written_never_fails_the_doctor(self):
        rep = doctor.Report()
        blocked = self.tmp / "a file where the folder should be"
        blocked.write_text("x")
        doctor.record_run(rep, blocked, today=TODAY)
        self.assertFalse(rep.failed)
        self.assertIn("WARN", rep.text())


if __name__ == "__main__":
    unittest.main()
