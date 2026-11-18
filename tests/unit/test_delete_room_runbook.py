"""Spec 07d (owner-approved scope decision, 2026-11-18): deleting a client room is a MANUAL runbook, not an `eng admin delete-room`
verb with epoch and tombstone checks (same treatment as contact erasure, handoff decision D1: nothing is built until a real
failure cites it). What must hold:

- `docs/runbooks/delete-room.md` exists and names the steps a script used to hide: freeze, the sealed registry entry (the one
  place a client name lives), reference sweep over every tree and derived file, history purge on a fresh mirror clone, the
  fresh-clone-never-merge rule for the other operator, local agent data, backups, the epoch and purged-SHA record, what must
  survive, and what the runbook cannot do;
- `eng admin delete-room` is refused with a `Next:` line that points at the runbook and writes nothing;
- the admin usage line does not advertise the verb; the spec and the test table say "runbook".
Synthetic data only."""
import re
import unittest
from pathlib import Path

from tests import support
from tests.crmfix import CrmWorld
from bwlib import approve

REPO = Path(__file__).resolve().parents[2]
RUNBOOK = REPO / "docs" / "runbooks" / "delete-room.md"


class RunbookTests(unittest.TestCase):
    def setUp(self):
        self.text = RUNBOOK.read_text(encoding="utf-8") if RUNBOOK.is_file() else ""
        self.low = self.text.lower()

    def test_the_runbook_exists_and_is_not_a_stub(self):
        self.assertTrue(RUNBOOK.is_file())
        self.assertGreater(len(self.text), 4000)

    def test_it_names_the_steps_a_script_would_have_hidden(self):
        for needle in ("freeze", "registry", "reference sweep", "history purge", "mirror", "filter-repo", "fresh clone",
                       "never a merge", "force-push", "reflog", "backup", "transcripts", "epoch", "decisions.md",
                       "what must survive", "what this runbook cannot do"):
            self.assertIn(needle, self.low, needle)

    def test_it_says_removing_files_is_not_deletion(self):
        self.assertRegex(self.low, r"removing files is not (erasure|deletion)")

    def test_it_requires_two_people_and_a_terminal_outside_any_agent_session(self):
        self.assertIn("two people", self.low)
        self.assertRegex(self.low, r"outside any agent session")

    def test_the_client_name_is_never_to_be_typed_into_a_session_or_commit(self):
        self.assertRegex(self.low, r"never (paste|type)[^.]*(agent session|commit message)")

    def test_it_ends_with_a_next_line_for_counsel(self):
        last = [l for l in self.text.strip().splitlines() if l.strip()][-1]
        self.assertTrue(last.startswith("Next:"), last)
        self.assertIn("counsel", last.lower())

    def test_it_holds_no_real_looking_name_address_or_secret(self):
        self.assertIsNone(re.search(r"[A-Za-z0-9._-]+@[A-Za-z0-9-]+\.[a-z]{2,}", self.text), "an address")
        self.assertIsNone(re.search(r"\brm_[0-9a-f]{4,8}\b", self.text), "a real-looking room id (use <room id>)")


class VerbTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = CrmWorld(self.tmp)
        self.b = self.w.crm("jacob")

    def admin(self, argv):
        deps = self.w.approve_deps("jacob", [])
        rc = approve.run_admin(argv, deps)
        _tty, out, err = deps.captured
        return rc, out.getvalue(), err.getvalue()

    def test_delete_room_is_refused_points_at_its_runbook_and_writes_nothing(self):
        before = sorted(p.name for p in self.b.rglob("*") if p.is_file() and ".git" not in p.parts)
        rc, out, err = self.admin(["delete-room", "rm_0001"])
        self.assertEqual(rc, approve.EXIT_USAGE)
        self.assertRegex(err, r"Next: .*docs/runbooks/delete-room\.md")
        self.assertNotIn("not built yet", err)
        self.assertEqual(out, "")
        self.assertEqual(sorted(p.name for p in self.b.rglob("*") if p.is_file() and ".git" not in p.parts), before)

    def test_the_contact_erasure_refusal_still_points_at_its_own_runbook(self):
        rc, _out, err = self.admin(["erase-contact", "ct_00000001"])
        self.assertEqual(rc, approve.EXIT_USAGE)
        self.assertIn("docs/runbooks/contact-erasure.md", err)
        self.assertNotIn("delete-room", err)

    def test_the_usage_line_does_not_advertise_delete_room(self):
        self.assertNotIn("delete-room", approve.USAGE)

    def test_the_spec_and_the_test_table_say_runbook(self):
        spec = (REPO / "specs" / "07d-real-data-gate.md").read_text(encoding="utf-8")
        self.assertIn("docs/runbooks/delete-room.md", spec)
        self.assertNotRegex(spec, r"`eng admin delete-room` tested on a fixture")
        tests = (REPO / "specs" / "TESTS.md").read_text(encoding="utf-8")
        line = next(l for l in tests.splitlines() if l.startswith("| T22a"))
        self.assertIn("runbook", line)


if __name__ == "__main__":
    unittest.main()
