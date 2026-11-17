import json
import os
import sys
import unittest
from pathlib import Path

from tests import support
from bwlib import wrapper

ENG = support.ROOT / "machinery" / "lib" / "eng.py"


class EngctlCase(support.TempCase):
    def run_engctl(self, *args, cwd=None):
        return support.run([support.PYTHON, "-I", ENG, "engctl", *args], cwd=cwd or self.room, env=self.env)

    def setUp(self):
        super().setUp()
        self.room = self.tmp / "a room"
        self.room.mkdir()
        (self.room / ".bw-container.json").write_text(json.dumps({"kind": "room"}))


class NewIdTests(EngctlCase):
    def test_new_id_creates_in_the_types_default_directory(self):
        r = self.run_engctl("new-id", "task")
        self.assertEqual(r.returncode, 0, r.stderr)
        rid = r.stdout.strip()
        self.assertRegex(rid, r"^tk_[0-9a-f]{8}$")
        self.assertTrue((self.room / "records" / "tasks" / (rid + ".json")).exists())

    def test_unknown_type_and_extra_args_refused(self):
        self.assertNotEqual(self.run_engctl("new-id", "nonsense").returncode, 0)
        self.assertNotEqual(self.run_engctl("new-id", "task", "--bogus").returncode, 0)
        self.assertNotEqual(self.run_engctl("new-id").returncode, 0)

    def test_type_of_another_container_kind_refused(self):
        self.assertNotEqual(self.run_engctl("new-id", "contact").returncode, 0)

    def test_human_act_types_cannot_be_allocated_by_engctl(self):
        r = self.run_engctl("new-id", "approval")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("terminal", r.stderr)
        self.assertFalse((self.room / "records" / "approvals").exists())

    def test_intake_provenance_and_run_records_cannot_be_allocated_by_a_session(self):
        for typ in ("intake", "run"):
            r = self.run_engctl("new-id", typ)
            self.assertNotEqual(r.returncode, 0, typ)
            self.assertIn("terminal", r.stderr)
        self.assertFalse((self.room / "inputs").exists())
        self.assertFalse((self.room / "records" / "runs").exists())

    def test_a_symlinked_marker_is_refused_not_followed(self):
        (self.room / ".bw-container.json").unlink()
        real = self.tmp / "marker.json"
        real.write_text('{"kind": "room"}')
        os.symlink(real, self.room / ".bw-container.json")
        self.assertNotEqual(self.run_engctl("new-id", "task").returncode, 0)

    def test_dir_argument_is_confined_to_the_container(self):
        for bad in ("../outside", str(self.tmp / "other"), "records/../../x"):
            r = self.run_engctl("new-id", "task", "--dir", bad)
            self.assertNotEqual(r.returncode, 0, bad)
        (self.tmp / "other").mkdir()
        os.symlink(self.tmp / "other", self.room / "escape")
        self.assertNotEqual(self.run_engctl("new-id", "task", "--dir", "escape").returncode, 0)
        self.assertEqual(list((self.tmp / "other").iterdir()), [])


class ValidateCliTests(EngctlCase):
    def test_clean_container_exit_zero(self):
        r = self.run_engctl("validate")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_errors_exit_nonzero_and_print_paths_not_values(self):
        d = self.room / "records" / "tasks"
        d.mkdir(parents=True)
        (d / "tk_00000001.json").write_text(json.dumps({"id": "tk_00000001", "created": "2026-11-01",
                                                          "outcome": "SECRET-OUTCOME", "done_when": 5}))
        r = self.run_engctl("validate")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("records/tasks/tk_00000001.json", r.stdout + r.stderr)
        self.assertNotIn("SECRET-OUTCOME", r.stdout + r.stderr)

    def test_kind_from_flag_when_no_marker(self):
        (self.room / ".bw-container.json").unlink()
        self.assertNotEqual(self.run_engctl("validate").returncode, 0)
        self.assertEqual(self.run_engctl("validate", "--kind", "crm").returncode, 0)

    def test_warnings_and_stale_do_not_fail_but_are_reported(self):
        d = self.room / "records" / "tasks"
        d.mkdir(parents=True)
        (d / "tk_00000001.json").write_text(json.dumps({
            "id": "tk_00000001", "created": "2026-11-01", "outcome": "o", "done_when": "d", "assignee": "jacob",
            "depends_on": [], "status": "open", "due": "2026-12-01"}))
        r = self.run_engctl("validate")
        self.assertEqual(r.returncode, 0)
        self.assertIn("warn", r.stdout + r.stderr)

    def test_root_argument_must_stay_inside_the_current_directory(self):
        self.assertNotEqual(self.run_engctl("validate", "--root", "..").returncode, 0)


class WrapperVerbTests(support.TempCase):
    def test_engctl_wrapper_passes_the_verb_and_works_with_empty_path(self):
        w = self.tmp / "bin dir" / "engctl"
        wrapper.write(w, support.PYTHON, str(support.ROOT), verb="engctl")
        self.assertIn(" engctl ", w.read_text())
        room = self.tmp / "room"
        room.mkdir()
        (room / ".bw-container.json").write_text('{"kind": "room"}')
        r = support.run([w, "new-id", "task"], cwd=room, env=dict(self.env, PATH=""))
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_default_wrapper_has_no_verb(self):
        self.assertNotIn(" engctl ", wrapper.render("/p/python", "/r"))


if __name__ == "__main__":
    unittest.main()
