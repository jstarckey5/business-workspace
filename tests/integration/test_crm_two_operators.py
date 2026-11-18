"""Spec 08a: W12 for the CRM (simulated): two operators, two clones, two identities, one local bare remote, concurrent work.

"Both operators can add, update and see the board", with no conflicts for work that does not overlap (every record is its
own file with a random id, and a record is one key per line so two edits of fields that are not neighbours merge) and an
honest, named conflict for work that does (the verb that merges aborts and names the file). The consent verb is used as
each operator through its real code path with a fake terminal; nothing leaves the machine. The real two-person run is
spec 11.  Cross-piece W12 for rooms is 04b's; this adds the CRM to the pieces it covers."""
import datetime as dt
import json
import unittest

from tests import support, recfix, crmfix
from tests.crmfix import CrmWorld
from bwlib import clock, crm, status

G = support.git
PEOPLE = {"jacob", "jake"}
UTC = dt.timezone.utc
NOW = dt.datetime(2026, 11, 17, 9, 0, tzinfo=UTC)
ORG, CT1, CT2 = recfix.rid("organisation", 1), recfix.rid("contact", 1), recfix.rid("contact", 2)


class TwoOperatorCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = CrmWorld(self.tmp)
        self.addCleanup(clock.set_clock, None)

    def board_bytes(self, who, today=dt.date(2026, 11, 17)):
        return crm.render_json(crm.build(self.w.crm(who), people=PEOPLE, today=today))

    def sync_both(self):
        """Each operator closes (pushes main or wip) and pulls; returns when both clones hold the same commit."""
        for who in ("jacob", "jake"):
            rc, out, err = self.w.close(who)
            self.assertEqual(rc, 0, err)
            self.w.pull(who)
        self.w.pull("jacob")
        self.w.pull("jake")


class AddUpdateSeeTests(TwoOperatorCase):
    def test_each_adds_works_apart_and_both_see_the_same_board_with_each_overdue_action_on_its_owner(self):
        with clock.frozen(NOW):
            a, b = self.w.crm("jacob"), self.w.crm("jake")
            recfix.put(a, "organisation", 1)
            recfix.put(a, "contact", 1, name="Alex One", org=ORG, owner="jacob")
            recfix.put(a, "next-action", 1, contact=CT1, owner="jacob", due="2026-11-10")            # jacob's, overdue
            rc, out, err = self.w.close("jacob")
            self.assertEqual((rc, self.w.pushed), (0, ["main"]), err)
            # jake works before he has seen jacob's push
            recfix.put(b, "organisation", 2, name="Other Ltd", domain="other.invalid")
            recfix.put(b, "contact", 2, name="Blair Two", org=recfix.rid("organisation", 2), owner="jake")
            recfix.put(b, "interaction", 2, contact=CT2, sender="jake")
            recfix.put(b, "next-action", 2, contact=CT2, owner="jake", due="2026-11-12")             # jake's, overdue
            rc, out, err = self.w.close("jake")
            self.assertEqual(rc, 0, err)
            self.assertIn("main was not pushed", out)                                               # main moved: wip, nothing lost
            self.w.pull("jake")                                                                    # merges clean: no overlap
            rc, out, err = self.w.close("jake")
            self.assertEqual(rc, 0, err)
            self.assertEqual(self.w.pushed[-1], "main")
            self.w.pull("jacob")
            self.assertEqual(self.board_bytes("jacob"), self.board_bytes("jake"))
            d = crm.build(a, people=PEOPLE, today=dt.date(2026, 11, 17)).data
            self.assertEqual({p: [i["id"] for i in items] for p, items in d["overdue"].items()},
                             {"jacob": [recfix.rid("next-action", 1)], "jake": [recfix.rid("next-action", 2)]})
            self.assertEqual(sorted(c for p in d["pipeline"] for c in p["contacts"]), [CT1, CT2])

    def test_the_status_each_operator_sees_names_their_own_actions_and_flags(self):
        with clock.frozen(NOW):
            a = self.w.crm("jacob")
            recfix.put(a, "organisation", 1)
            recfix.put(a, "contact", 1, org=ORG)
            recfix.put(a, "next-action", 1, contact=CT1, owner="jacob", due="2026-11-10")
            recfix.put(a, "next-action", 2, contact=CT1, owner="jake", due="2026-11-12", kind="call")
            self.w.close("jacob")
            self.w.pull("jake")
            for who, mine, theirs in (("jacob", 1, 2), ("jake", 2, 1)):
                facts = status.collect(self.w.crm(who), people=PEOPLE)
                text = status.render(facts, person=who)
                awaiting = text.split("## AWAITING YOU (%s)" % who)[1].split("## RECORDS")[0]
                self.assertIn(recfix.rid("next-action", mine), awaiting, who)
                self.assertNotIn(recfix.rid("next-action", theirs), awaiting, who)
                self.assertIn("no basis: %s" % CT1, text)


class ConcurrentEditTests(TwoOperatorCase):
    def setUp(self):
        super().setUp()
        a = self.w.crm("jacob")
        recfix.put(a, "organisation", 1)
        recfix.put(a, "contact", 1, org=ORG, stage="lead", owner="jacob")
        self.w.close("jacob")
        self.w.pull("jake")

    def edit(self, who, **changes):
        p = self.w.crm(who) / "contacts" / (CT1 + ".json")
        rec = json.loads(p.read_text())
        rec.update(changes)
        p.write_text(json.dumps(rec, indent=1) + "\n")                 # key order kept: an edit changes one line only

    def test_two_edits_of_different_fields_of_one_contact_merge_clean(self):
        self.edit("jacob", stage="contacted")
        self.assertEqual(self.w.close("jacob")[0], 0)
        self.edit("jake", name="Alex One Renamed")
        self.w.commit("jake", "name change")
        G(self.w.crm("jake"), "pull", "-q", "--no-rebase", "--no-edit", "origin", "main", env=self.w.env)
        rec = json.loads((self.w.crm("jake") / "contacts" / (CT1 + ".json")).read_text())
        self.assertEqual((rec["stage"], rec["name"]), ("contacted", "Alex One Renamed"))

    def test_edits_of_two_ADJACENT_fields_conflict_because_keys_are_sorted_one_per_line_a_limit_to_know(self):
        """A finding, not a feature: a record is one key per line, and git treats changes to NEIGHBOURING lines as one
        conflict (stage and owner sit next to each other). The merge stops and names the file; nothing is merged silently."""
        self.edit("jacob", stage="contacted")
        self.assertEqual(self.w.close("jacob")[0], 0)
        self.edit("jake", owner="jake")
        self.w.commit("jake", "owner change")
        r = G(self.w.crm("jake"), "pull", "-q", "--no-rebase", "--no-edit", "origin", "main", env=self.w.env, check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("contacts/%s.json" % CT1, r.stdout + r.stderr)
        G(self.w.crm("jake"), "merge", "--abort", env=self.w.env)

    def test_two_edits_of_the_same_field_conflict_and_the_merge_names_the_file_it_never_picks_a_side(self):
        self.edit("jacob", stage="proposal")
        self.assertEqual(self.w.close("jacob")[0], 0)
        self.edit("jake", stage="not-now")
        self.w.commit("jake", "stage change")
        r = G(self.w.crm("jake"), "pull", "-q", "--no-rebase", "--no-edit", "origin", "main", env=self.w.env, check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("contacts/%s.json" % CT1, r.stdout + r.stderr)
        G(self.w.crm("jake"), "merge", "--abort", env=self.w.env)

    def test_the_conflict_is_exactly_the_one_record_edited_twice(self):
        # (the open verb's own merge-pull conflict handling is tested on a room in 04b; this is the same git behaviour on a CRM)
        self.edit("jacob", stage="proposal")
        self.w.close("jacob")
        self.edit("jake", stage="closed")
        self.w.commit("jake", "stage change")
        G(self.w.crm("jake"), "fetch", "-q", "origin", env=self.w.env)
        r = G(self.w.crm("jake"), "merge", "--no-edit", "origin/main", env=self.w.env, check=False)
        self.assertNotEqual(r.returncode, 0)
        names = G(self.w.crm("jake"), "diff", "--name-only", "--diff-filter=U", env=self.w.env).stdout.split()
        self.assertEqual(names, ["contacts/%s.json" % CT1])
        G(self.w.crm("jake"), "merge", "--abort", env=self.w.env)


class ConsentFromTwoOperatorsTests(TwoOperatorCase):
    """Consent entries are separate files and append-only, so two operators recording at once never conflict; the merged
    state is the same on both clones and errs to the safer kind."""

    def setUp(self):
        super().setUp()
        a = self.w.crm("jacob")
        recfix.put(a, "organisation", 1)
        recfix.put(a, "contact", 1, org=ORG)
        self.w.close("jacob")
        self.w.pull("jake")

    def record(self, who, at, *args):
        with clock.frozen(at):
            rc, out, err = self.w.consent(who, CT1, *args)
        self.assertEqual(rc, 0, err)

    def merged_state(self, who):
        return crm.build(self.w.crm(who), people=PEOPLE, today=dt.date(2026, 11, 17)).data["consent"]

    def both_push(self):
        """Jacob closes (main), Jake closes (main moved, so wip), Jake merge-pulls and closes again (main), Jacob pulls."""
        self.assertEqual(self.w.close("jacob")[0], 0)
        self.assertEqual(self.w.close("jake")[0], 0)
        self.w.pull("jake")
        self.assertEqual(self.w.close("jake")[0], 0)
        self.w.pull("jacob")

    def test_a_basis_and_an_unsubscribe_recorded_at_the_same_time_merge_without_conflict_and_suppress(self):
        self.record("jacob", dt.datetime(2026, 11, 17, 10, 0, 0, tzinfo=UTC), "basis", "--basis", "legitimate-interest")
        self.record("jake", dt.datetime(2026, 11, 17, 10, 0, 5, tzinfo=UTC), "unsubscribe")
        self.both_push()
        for who in ("jacob", "jake"):
            self.assertEqual(len(list((self.w.crm(who) / "consent").glob("cs_*.json"))), 2, who)
        self.assertEqual(self.merged_state("jacob"), self.merged_state("jake"))
        self.assertEqual(self.merged_state("jacob")["suppressed"], [CT1])
        self.assertEqual(self.board_bytes("jacob"), self.board_bytes("jake"))

    def test_the_other_order_is_the_same_rule_the_later_stamp_wins_and_a_relist_is_flagged(self):
        self.record("jake", dt.datetime(2026, 11, 17, 10, 0, 0, tzinfo=UTC), "unsubscribe")
        self.record("jacob", dt.datetime(2026, 11, 17, 10, 0, 5, tzinfo=UTC), "basis", "--basis", "consent")
        self.both_push()
        c = self.merged_state("jacob")
        self.assertEqual((c["suppressed"], c["relisted"], c["ok"]), ([], [CT1], 1))
        self.assertEqual(self.merged_state("jacob"), self.merged_state("jake"))


class EngctlTests(TwoOperatorCase):
    def test_engctl_never_mints_a_consent_id_for_a_session(self):
        from bwlib import engctl
        import io
        import contextlib
        import os
        cwd = os.getcwd()
        os.chdir(self.w.crm("jacob"))
        try:
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc = engctl.main(["new-id", "consent"])
            self.assertEqual(rc, 2)
            self.assertIn("terminal verbs", err.getvalue())
            self.assertEqual(list((self.w.crm("jacob") / "consent").glob("cs_*.json")), [])
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(engctl.main(["new-id", "contact"]), 0)
            self.assertRegex(out.getvalue().strip(), r"^ct_[0-9a-f]{8}$")
        finally:
            os.chdir(cwd)


if __name__ == "__main__":
    unittest.main()
