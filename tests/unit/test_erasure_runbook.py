"""WP5 (owner decision D1, 2026-11-18): the erasure and mail-import TOOLING is gone until the first real contact; a runbook
replaces it. What must hold afterwards:

- the modules and their verbs are gone and a person who types an old form gets a plain refusal with a `Next:` line;
- the fail-safe suppression of `consent/` is untouched (a legal duty for outreach, DESIGN 2.6);
- `eng doctor`, `eng status`, the board and the consent verb say nothing about tombstones;
- the runbook exists and names the steps a script used to hide (history purge, reference sweep, what must survive),
  and the real-data gate (07d) asks for the runbook and counsel's look (O-4), not for an erasure drill.
Synthetic data only."""
import contextlib
import importlib
import io
import re
import unittest
from pathlib import Path

from tests import support, recfix, crmfix
from tests.crmfix import CrmWorld
from bwlib import approve, cli, crm, intake, policy, status

REPO = Path(__file__).resolve().parents[2]
CT = recfix.rid("contact", 1)
GONE_MODULES = ("tombstone", "crmerase", "crmimport")
OLD_INTAKE_FORMS = ("--eml", "--ics", "--mark-client")


class RemovedCodeTests(unittest.TestCase):
    def test_the_three_modules_and_their_schema_are_gone(self):
        for name in GONE_MODULES:
            self.assertFalse((REPO / "machinery" / "lib" / "bwlib" / (name + ".py")).exists(), name)
            with self.assertRaises(ImportError, msg=name):
                importlib.import_module("bwlib." + name)
        self.assertFalse((REPO / "machinery" / "schemas" / "tombstone.schema.json").exists())

    def test_crm_no_longer_consults_tombstones(self):
        for name in ("default_tomb", "_tombstone_entries", "erased_lines", "check_tombstones", "TOMB_DAY_END"):
            self.assertFalse(hasattr(crm, name), name)
        self.assertNotIn("tomb", crm.build.__code__.co_varnames[:crm.build.__code__.co_argcount])
        self.assertNotIn("tomb", crm.write_board.__code__.co_varnames[:crm.write_board.__code__.co_argcount])
        self.assertNotIn("tomb", crm.consent_report.__code__.co_varnames[:crm.consent_report.__code__.co_argcount])
        self.assertNotIn("tomb", status.collect.__code__.co_varnames[:status.collect.__code__.co_argcount + 4])

    def test_the_session_write_deny_list_still_names_the_tombstone_folder(self):
        self.assertIn("brain/tombstones", policy.EXTRA_WRITE_DENY)           # kept: retire-piece still writes there (N-13)

    def test_no_source_file_still_imports_a_removed_module(self):
        pat = re.compile(r"\b(tombstone|crmerase|crmimport)\b")
        for sub in ("machinery/lib/bwlib", "tests"):
            for p in (REPO / sub).rglob("*.py"):
                if p.name == Path(__file__).name:
                    continue
                for n, line in enumerate(p.read_text().splitlines(), 1):
                    if re.match(r"\s*(from|import)\b", line) and pat.search(line):
                        self.fail("%s:%d still imports a removed module" % (p, n))


class RefusedFormsTests(unittest.TestCase):
    def run_intake(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = cli.cmd_intake(argv)
        return rc, out.getvalue(), err.getvalue()

    def test_each_old_mail_form_is_refused_with_a_next_line(self):
        for form in OLD_INTAKE_FORMS:
            rc, out, err = self.run_intake([form, "some-file", "--contact", CT])
            self.assertEqual(rc, 2, form)
            self.assertIn("Next:", err, form)
            self.assertIn("runbook" if form == "--mark-client" else "not built yet" if form == "--eml" else "by hand", err, form)
            self.assertEqual(out, "", form)

    def test_the_old_forms_are_refused_even_with_no_other_argument(self):
        for form in OLD_INTAKE_FORMS:
            rc, _out, err = self.run_intake([form])
            self.assertEqual(rc, 2, form)
            self.assertIn("Next:", err, form)

    def test_the_plain_file_and_paste_forms_are_still_parsed(self):
        # no container here: the point is that the form is not rejected as an unknown flag
        rc, _out, err = self.run_intake(["--paste", "--to", "/nonexistent folder"])
        self.assertNotEqual(rc, 2, err)
        self.assertNotIn("removed", err)

    def test_the_usage_line_no_longer_advertises_a_removed_form(self):
        src = (REPO / "machinery" / "lib" / "bwlib" / "cli.py").read_text()
        usage = next(l for l in src.splitlines() if "usage: eng <--version" in l)
        for word in ("--eml", "--ics", "--mark-client", "erase-contact"):
            self.assertNotIn(word, usage, word)
        self.assertNotIn("erase-contact", approve.USAGE)

    def test_the_crm_intake_refusal_no_longer_points_at_a_removed_import(self):
        src = (REPO / "machinery" / "lib" / "bwlib" / "intake.py").read_text()
        self.assertNotIn("use the CRM import for mail and calendar", src)
        self.assertIn("not built yet, CR-4b", src)


class AdminVerbTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = CrmWorld(self.tmp)
        self.b = self.w.crm("jacob")

    def admin(self, argv):
        deps = self.w.approve_deps("jacob", [])
        rc = approve.run_admin(argv, deps)
        _tty, out, err = deps.captured
        return rc, out.getvalue(), err.getvalue()

    def test_erase_contact_is_refused_points_at_the_runbook_and_writes_nothing(self):
        recfix.put(self.b, "contact", 1)
        before = sorted(p.name for p in self.b.rglob("*") if p.is_file() and ".git" not in p.parts)
        rc, out, err = self.admin(["erase-contact", CT, "--to", str(self.b)])
        self.assertEqual(rc, approve.EXIT_USAGE)
        self.assertIn("docs/runbooks/contact-erasure.md", err)
        self.assertRegex(err, r"Next: .*contact-erasure\.md")
        self.assertEqual(out, "")
        self.assertEqual(sorted(p.name for p in self.b.rglob("*") if p.is_file() and ".git" not in p.parts), before)
        self.assertEqual(list((self.w.root / "brain" / "tombstones").glob("*.json")), [])

    def test_the_admin_usage_line_lists_only_built_tasks(self):
        rc, _out, err = self.admin(["no-such-task"])
        self.assertEqual(rc, approve.EXIT_USAGE)
        self.assertNotIn("erase", err)
        self.assertIn("eng admin repin", err)


class ConsentSuppressionStillHoldsTests(support.TempCase):
    """The earlier cold review's M3: a suppression fails safe. Nothing in WP5 may weaken it."""

    def setUp(self):
        super().setUp()
        self.w = CrmWorld(self.tmp)
        self.b = self.w.crm("jacob")
        recfix.put(self.b, "organisation", 1)
        recfix.put(self.b, "contact", 1)

    def test_an_unsubscribe_suppresses_and_nobody_else_becomes_contactable(self):
        crmfix.put_consent(self.b, 1, CT, at="2026-12-01T10:00:00Z")
        crmfix.put_consent(self.b, 2, CT, kind="unsubscribe", at="2026-12-05T10:00:00Z")
        rep = crm.report_for(self.b, people={"jacob", "jake"})
        self.assertEqual(rep["states"][CT]["state"], "unsubscribed")
        self.assertEqual(rep["overview"]["contactable"], [])
        self.assertEqual(rep["overview"]["suppressed"], [CT])

    def test_a_suppression_of_a_contact_that_was_removed_by_hand_survives(self):
        # the runbook deletes the contact and keeps consent/: the entry must still count and be reported
        crmfix.put_consent(self.b, 1, "ct_0000beef", kind="do-not-contact", at="2026-12-05T10:00:00Z")
        rep = crm.report_for(self.b, people={"jacob", "jake"})
        self.assertEqual(rep["states"]["ct_0000beef"]["state"], "do-not-contact")
        self.assertEqual(rep["overview"]["erased_suppressed"], 1)

    def test_a_damaged_suppression_file_still_suppresses_and_an_unreadable_one_makes_everyone_unknown(self):
        crmfix.put_consent(self.b, 1, CT, at="2026-12-01T10:00:00Z")
        (self.b / "consent" / "cs_0000dead.json").write_text('{"kind": "do-not-contact", "contact": "%s"}' % CT)
        rep = crm.report_for(self.b, people={"jacob", "jake"})
        self.assertEqual(rep["states"][CT]["state"], "do-not-contact")
        (self.b / "consent" / "cs_0000f00d.json").write_text("not json")
        rep = crm.report_for(self.b, people={"jacob", "jake"})
        self.assertEqual(rep["overview"]["unreadable"], 1)
        self.assertEqual(rep["states"][CT]["state"], "do-not-contact")       # a real suppression stays suppressed

    def test_a_planted_tombstone_file_changes_nothing(self):
        # nothing reads brain/tombstones for a contact any more: a forged "re-added" marker cannot suppress or flag
        (self.w.root / "brain" / "tombstones").mkdir(parents=True, exist_ok=True)
        (self.w.root / "brain" / "tombstones" / "ts_deadbeef.json").write_text('{"kind": "contact", "suppression": "none"}')
        crmfix.put_consent(self.b, 1, CT, at="2026-12-01T10:00:00Z")
        rep = crm.report_for(self.b, people={"jacob", "jake"})
        self.assertEqual(rep["states"][CT]["state"], "basis")
        self.assertNotIn("tombstones", rep["overview"])
        self.assertNotIn("readded", rep["overview"])

    def test_board_and_status_text_carry_no_tombstone_line(self):
        crm.write_board(self.b, people={"jacob", "jake"})
        for name in ("board.html", "board.json"):
            self.assertNotIn("tombstone", (self.b / ".derived" / name).read_text().lower(), name)
        facts = status.collect(self.b, people={"jacob", "jake"})
        self.assertNotIn("tombstone", status.render(facts, person="jacob").lower())
        self.assertNotIn("tombstones", facts["consent"])


class RunbookTests(unittest.TestCase):
    def setUp(self):
        self.text = (REPO / "docs" / "runbooks" / "contact-erasure.md").read_text()
        self.low = self.text.lower()

    def test_the_runbook_names_every_step_the_old_script_could_not_do(self):
        for needle in ("history purge", "reference sweep", "consent/", "unsubscribe", "do-not-contact", "O-4", "raw mail",
                       "clone", "backup", "outreach", "derived"):
            self.assertIn(needle.lower(), self.low, needle)

    def test_the_runbook_says_it_replaces_the_verb_and_that_removing_files_is_not_erasure(self):
        self.assertIn("erase-contact", self.text)
        self.assertRegex(self.low, r"removing (the )?files is not erasure|not erasure")

    def test_the_runbook_keeps_names_out_and_ends_with_a_next_line(self):
        self.assertRegex(self.text.rstrip().splitlines()[-1], r"^Next: ")
        self.assertNotRegex(self.text, r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[a-z]{2,}")      # no address, not even an example

    def test_the_real_data_gate_asks_for_the_runbook_not_an_erasure_drill(self):
        spec = (REPO / "specs" / "07d-real-data-gate.md").read_text()
        self.assertIn("docs/runbooks/contact-erasure.md", spec)
        self.assertIn("O-4", spec)
        self.assertNotIn("CRM erasure drill", spec.split("## Status block")[0].replace("replaces the CRM erasure drill", ""))

    def test_the_owner_checklist_no_longer_asks_for_the_removed_verbs(self):
        text = (REPO / "docs" / "checklists" / "08a.md").read_text()
        for word in ("erase-contact", "--eml", "--ics", "--mark-client", "brain/tombstones"):
            self.assertNotIn(word, text, word)
        self.assertIn("consent", text)                                     # the owner-run consent step stays


if __name__ == "__main__":
    unittest.main()
