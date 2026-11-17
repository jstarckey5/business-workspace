"""Spec 04a PR2: record-layer additions (run and intake types, hardlink and FIFO refusal, one-read snapshots)."""
import hashlib
import os
import subprocess
import sys
import unittest
from pathlib import Path

from tests import support, recfix
from bwlib import records


class NewTypesTests(support.TempCase):
    def test_run_and_intake_types_exist_with_schemas(self):
        for t, prefix in (("run", "rn"), ("intake", "in")):
            self.assertEqual(records.TYPES[t]["prefix"], prefix)
            self.assertTrue((records.SCHEMA_DIR / ("%s.schema.json" % t)).is_file())
        self.assertTrue(records.TYPES["run"]["human_act"])
        self.assertFalse(records.TYPES["intake"]["human_act"])  # provenance is a plain record, not a human act

    def test_valid_run_and_intake_records_pass(self):
        recfix.put(self.tmp, "run")
        recfix.put(self.tmp, "intake")
        self.assertEqual([p for p in records.validate(self.tmp, "room", people={"jacob"}) if p.level == "error"], [])

    def test_a_run_needs_a_runner_stamp(self):
        bad = recfix.make("run")
        bad["provenance"]["verb"] = "echo"
        recfix.put(self.tmp, "run", rec=bad)
        self.assertTrue([p for p in records.validate(self.tmp, "room", people={"jacob"}) if p.level == "error"])

    def test_a_run_written_by_a_session_identity_is_rejected(self):
        recfix.put(self.tmp, "run")
        errs = [p for p in records.validate(self.tmp, "room", people={"jacob"},
                                            author_of=lambda p: "model@example.invalid",
                                            session_emails={"model@example.invalid"}) if p.level == "error"]
        self.assertEqual(len(errs), 1)

    def test_intake_schema_rejects_odd_stored_names_and_bad_sizes(self):
        for change in ({"stored_as": "../x"}, {"stored_as": "inputs/x y.md"}, {"size": -1}, {"size": "9"},
                       {"sha256": "abc"}, {"kind": "other"}, {"extra": 1}):
            rec = recfix.make("intake")
            rec.update(change)
            for f in (self.tmp / "inputs" / "provenance").glob("*"):
                f.unlink()
            recfix.put(self.tmp, "intake", rec=rec)
            self.assertTrue([p for p in records.validate(self.tmp, "room") if p.level == "error"], change)

    def test_intake_records_exist_in_room_and_outreach_not_crm(self):
        self.assertEqual(set(records.TYPES["intake"]["kinds"]), {"room", "outreach"})

    def test_engctl_style_allocation_helpers_know_these_are_internal(self):
        self.assertTrue(records.TYPES["intake"].get("internal"))


class ReadHardeningTests(support.TempCase):
    def errors(self, kind="room"):
        return [p for p in records.validate(self.tmp, kind) if p.level == "error"]

    def test_a_hardlinked_record_is_refused(self):
        outside = self.tmp / "outside.json"
        outside.write_text("{}")
        d = self.tmp / "records" / "tasks"
        d.mkdir(parents=True)
        os.link(outside, d / "tk_00000001.json")
        e = self.errors()
        self.assertEqual(len(e), 1)
        self.assertIn("hardlink", e[0].message)

    def test_a_fifo_in_a_record_directory_is_refused_and_never_blocks(self):
        d = self.tmp / "records" / "tasks"
        d.mkdir(parents=True)
        os.mkfifo(d / "tk_00000001.json")
        code = ("import sys; sys.path[:0]=[%r, %r]\nfrom bwlib import records\n"
                "p=[x for x in records.validate(%r,'room') if x.level=='error']\n"
                "print(len(p), p[0].message if p else '')") % (
            str(support.ROOT / "machinery" / "lib"), str(support.ROOT / "machinery" / "vendor"), str(self.tmp))
        r = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(r.stdout.startswith("1 "), r.stdout)
        self.assertIn("regular", r.stdout)

    def test_a_symlinked_record_directory_or_parent_is_never_followed(self):
        elsewhere = self.tmp / "elsewhere"
        recfix.put(elsewhere, "task", 1)
        (self.tmp / "records").mkdir()
        os.symlink(elsewhere / "records" / "tasks", self.tmp / "records" / "tasks")
        recs, probs = records.load_all(self.tmp, "room")
        self.assertEqual(recs["task"], {})
        self.assertEqual(len(probs), 1)
        self.assertIn("records/tasks", probs[0].path)
        self.assertIn("symlink", probs[0].message)
        (self.tmp / "records" / "tasks").unlink()
        (self.tmp / "records").rmdir()
        os.symlink(elsewhere / "records", self.tmp / "records")
        recs, probs = records.load_all(self.tmp, "room")
        self.assertEqual(recs["task"], {})
        self.assertTrue(probs and all("symlink" in p.message for p in probs))

    def test_a_directory_named_like_a_record_is_refused(self):
        d = self.tmp / "records" / "tasks" / "tk_00000001.json"
        d.mkdir(parents=True)
        self.assertEqual(len(self.errors()), 1)


class KeyNamesAreDataTests(support.TempCase):
    def test_an_unexpected_property_is_reported_without_its_name(self):
        rec = recfix.make("task", 1)
        rec["SENSITIVE-client-words"] = 1
        recfix.put(self.tmp, "task", rec=rec)
        msgs = " ".join(p.message for p in records.validate(self.tmp, "room"))
        self.assertIn("unexpected property", msgs)
        self.assertNotIn("SENSITIVE", msgs)


class RealDateTests(support.TempCase):
    """The schema pattern accepts 2026-02-30 and a trailing newline; an impossible due date must never silently
    mean 'never overdue'."""

    def errors(self):
        return [p for p in records.validate(self.tmp, "room") if p.level == "error"]

    def test_impossible_and_newline_dates_are_errors_for_every_date_field(self):
        for field, bad in (("due", "2026-02-30"), ("due", "2026-13-01"), ("created", "2026-00-10"),
                           ("due", "2026-12-01\n")):
            for f in (self.tmp / "records" / "tasks").glob("*"):
                f.unlink()
            recfix.put(self.tmp, "task", 1, **{field: bad})
            e = self.errors()
            self.assertEqual(len(e), 1, (field, bad))
            self.assertIn("calendar date", e[0].message)
            self.assertNotIn(bad.strip(), e[0].message)

    def test_real_dates_pass_including_leap_day(self):
        recfix.put(self.tmp, "task", 1, due="2028-02-29", due_confirmed_by="jacob")
        self.assertEqual(self.errors(), [])


class SnapshotTests(support.TempCase):
    def test_load_all_can_report_the_digest_and_size_of_the_bytes_it_parsed(self):
        p = recfix.put(self.tmp, "task")
        raw = {}
        recs, probs = records.load_all(self.tmp, "room", raw=raw)
        self.assertEqual(probs, [])
        digest, size = raw[("task", "tk_00000001")]
        data = p.read_bytes()
        self.assertEqual(digest, hashlib.sha256(data).hexdigest())
        self.assertEqual(size, len(data))
        self.assertIn("tk_00000001", recs["task"])

    def test_validate_can_reuse_a_loaded_snapshot(self):
        recfix.put(self.tmp, "task", 1)
        recfix.put(self.tmp, "task", 2, depends_on=[recfix.rid("task", 1)])
        loaded = records.load_all(self.tmp, "room")
        self.assertEqual(records.validate(self.tmp, "room", loaded=loaded), records.validate(self.tmp, "room"))
        # the snapshot is what is judged, not a second read of the tree
        recfix.put(self.tmp, "task", 3, depends_on=[recfix.rid("task", 3)])  # a self-cycle appears afterwards
        self.assertEqual([p for p in records.validate(self.tmp, "room", loaded=loaded) if p.level == "error"], [])
        self.assertTrue([p for p in records.validate(self.tmp, "room") if p.level == "error"])


if __name__ == "__main__":
    unittest.main()
