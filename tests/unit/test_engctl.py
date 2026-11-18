import json
import os
import sys
import unittest
from pathlib import Path

from tests import support, recfix, roomfix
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

    def test_a_gap_id_is_printed_and_nothing_is_created(self):
        """CR-8: a frame gap has an opaque `gp_` id the session cannot invent; it is not a record file, so nothing is created."""
        r = self.run_engctl("new-id", "gap")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertRegex(r.stdout.strip(), r"^gp_[0-9a-f]{8}$")
        self.assertEqual([p for p in self.room.rglob("*") if p.is_file() and p.name != ".bw-container.json"], [])
        self.assertNotEqual(self.run_engctl("new-id", "gap", "--dir", "x").returncode, 0)

    def test_a_message_gets_its_id_in_messages(self):
        r = self.run_engctl("new-id", "message")
        self.assertRegex(r.stdout.strip(), r"^ms_[0-9a-f]{8}$")
        self.assertTrue((self.room / "messages" / (r.stdout.strip() + ".json")).exists())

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


class QuoteHashTests(EngctlCase):
    """`engctl quote-hash <input id> <first line> <last line>`: the hash a personal-data requirement stores (a session cannot
    compute a sha256 itself; the gate recomputes the same value from the verified input)."""
    TEXT = "First line of the notes.\nCall the finance lead on her direct line.\nThird line.\n"

    def setUp(self):
        super().setUp()
        self.rid = roomfix.put_input(self.room, 1, self.TEXT, source="typed")

    def expect(self, *folded):
        import hashlib
        return "sha256:" + hashlib.sha256(" ".join(folded).encode()).hexdigest()

    def test_it_prints_the_hash_of_the_folded_span_and_nothing_else(self):
        r = self.run_engctl("quote-hash", self.rid, "2", "2")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), self.expect("call the finance lead on her direct line"))
        self.assertEqual(r.stderr, "")

    def test_a_span_of_several_lines(self):
        r = self.run_engctl("quote-hash", self.rid, "1", "2")
        self.assertEqual(r.stdout.strip(), self.expect("first line of the notes. call the finance lead on her direct line"))

    def test_it_never_prints_the_text_even_when_it_refuses(self):
        for args in (("2", "99"), ("0", "1"), ("3", "2")):
            r = self.run_engctl("quote-hash", self.rid, *args)
            self.assertEqual(r.returncode, 2, args)
            self.assertNotIn("finance lead", r.stdout + r.stderr)

    def test_bad_arguments_unknown_inputs_and_other_containers_are_refused(self):
        for args in ((), (self.rid,), (self.rid, "2"), ("in_deadbeef", "1", "1"), (self.rid, "a", "2"), (self.rid, "1", "2", "3"),
                     ("../x", "1", "1"), (self.rid, "-1", "2"), (self.rid, "\u00b2", "2")):
            r = self.run_engctl("quote-hash", *args)
            self.assertEqual(r.returncode, 2, args)
        crm = self.tmp / "a crm"
        crm.mkdir()
        (crm / ".bw-container.json").write_text(json.dumps({"kind": "crm"}))
        self.assertEqual(self.run_engctl("quote-hash", self.rid, "1", "1", cwd=crm).returncode, 2)

    def test_a_changed_input_is_refused_not_hashed(self):
        path = self.room / "inputs" / (self.rid + ".md")
        path.write_text(path.read_text() + "More.\n")
        r = self.run_engctl("quote-hash", self.rid, "1", "1")
        self.assertEqual(r.returncode, 2)
        self.assertIn("changed", r.stderr)
