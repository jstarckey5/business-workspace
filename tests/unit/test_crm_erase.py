"""Spec 08a (W10): working-tree erasure of a contact, `eng admin erase-contact`, and its tombstone (salted hash only).

THIS IS NOT ERASURE and the verb says so: git history, other clones, GitHub, derived cards and ledgers, the static board,
outreach drafts and research, interaction summaries and backups keep the data. History purge and the derived-data inventory
are specs 07d, 08b and 11. What the verb does: removes the contact and everything keyed to it from the CRM working tree,
leaves a tombstone (HMAC with a per-machine secret salt outside every repository), keeps the unsubscribe and
do-not-contact entries in `consent/` (they must survive erasure), rebuilds the derived views, and reports any file that
still mentions the contact."""
import json
import os
import unittest
from pathlib import Path

from tests import support, recfix, crmfix, approvefix as fx
from tests.crmfix import CrmWorld, tok
from bwlib import approve, crm, index, sentinel, terminal, tombstone

PEOPLE = {"jacob", "jake"}
CT, OTHER = recfix.rid("contact", 1), recfix.rid("contact", 2)
OG = recfix.rid("organisation", 1)


class EraseCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = CrmWorld(self.tmp)
        self.b = self.w.crm("jacob")
        self.name = "Zed Prospect %s" % tok()
        self.addr = "zed.%s@prospect.invalid" % tok()
        self.other_addr = "pat.%s@other.invalid" % tok()
        recfix.put(self.b, "organisation", 1)
        recfix.put(self.b, "contact", 1, name=self.name, org=OG)
        recfix.put(self.b, "contact", 2, name="Pat Other", org=OG)
        recfix.put(self.b, "interaction", 1, contact=CT, direction="in", sender=self.addr, thread_pointer="<one@x.invalid>")
        recfix.put(self.b, "interaction", 2, contact=CT, direction="out", sender="jacob", thread_pointer="<two@x.invalid>")
        recfix.put(self.b, "interaction", 3, contact=OTHER, direction="in", sender=self.other_addr,
                   thread_pointer="<three@x.invalid>")
        recfix.put(self.b, "next-action", 1, contact=CT)
        recfix.put(self.b, "next-action", 2, contact=OTHER)
        crmfix.put_consent(self.b, 1, CT, at="2026-12-01T10:00:00Z")
        crmfix.put_consent(self.b, 2, CT, kind="unsubscribe", at="2026-12-05T10:00:00Z")
        crmfix.put_consent(self.b, 3, OTHER, at="2026-12-01T10:00:00Z")
        self.w.commit("jacob", "synthetic fixture")
        crm.write_board(self.b, people=PEOPLE)
        index.write(self.b, people=PEOPLE)

    def erase(self, *args, answers=None, contact=CT, **kw):
        deps = self.w.approve_deps("jacob", answers if answers is not None else [fx.digest_prefix()], **kw)
        argv = ["erase-contact", contact, "--to", str(self.b), *args]
        rc = approve.run_admin(argv, deps)
        _tty, out, err = deps.captured
        self.tty = _tty
        return rc, out.getvalue(), err.getvalue()

    def files(self, typ):
        d = self.b / ({"contact": "contacts", "interaction": "interactions", "next-action": "next-actions",
                       "consent": "consent", "organisation": "organisations"}[typ])
        return sorted(p.name for p in d.glob("*.json"))

    def tombs(self):
        return tombstone.load_all(self.w.root)[0]


class WhatIsRemovedTests(EraseCase):
    def test_the_contact_and_everything_keyed_to_it_leave_the_working_tree(self):
        rc, out, err = self.erase()
        self.assertEqual(rc, 0, err)
        self.assertEqual(self.files("contact"), [OTHER + ".json"])
        self.assertEqual(self.files("interaction"), [recfix.rid("interaction", 3) + ".json"])
        self.assertEqual(self.files("next-action"), [recfix.rid("next-action", 2) + ".json"])
        self.assertIn("recorded", out)

    def test_the_unsubscribe_and_do_not_contact_entries_survive_and_the_basis_entries_go(self):
        self.erase()
        self.assertEqual(self.files("consent"), [recfix.rid("consent", 2) + ".json", recfix.rid("consent", 3) + ".json"])
        crmfix.put_consent(self.b, 4, OTHER, kind="do-not-contact", at="2026-12-06T10:00:00Z")
        self.w.commit("jacob")
        rc, out, err = self.erase(contact=OTHER)
        self.assertEqual(rc, 0, err)
        self.assertIn(recfix.rid("consent", 4) + ".json", self.files("consent"))
        self.assertNotIn(recfix.rid("consent", 3) + ".json", self.files("consent"))

    def test_the_surviving_suppression_still_suppresses_an_erased_contact(self):
        self.erase()
        from bwlib import records
        loaded = records.load_all(self.b, "crm")[0]
        o = crm.consent_overview(loaded["consent"], loaded["contact"])
        self.assertEqual((o["erased_suppressed"], o["missing"]), (1, []))
        self.assertEqual(crm.build(self.b, people=PEOPLE).data["consent"]["erased_suppressed"], 1)

    def test_the_organisation_stays_while_another_contact_uses_it_even_with_the_flag(self):
        rc, out, err = self.erase("--with-org")
        self.assertEqual(rc, 0, err)
        self.assertEqual(self.files("organisation"), [OG + ".json"])
        self.assertIn("still used", out)

    def test_the_organisation_goes_with_its_last_contact_only_when_asked(self):
        self.erase(contact=OTHER)
        rc, out, err = self.erase("--with-org")
        self.assertEqual(rc, 0, err)
        self.assertEqual(self.files("organisation"), [])
        recfix.put(self.b, "organisation", 1)
        recfix.put(self.b, "contact", 3, org=OG, name="Third")
        self.w.commit("jacob")
        self.erase(contact=recfix.rid("contact", 3))
        self.assertEqual(self.files("organisation"), [OG + ".json"])                  # not asked: kept

    def test_nothing_of_another_contact_is_touched(self):
        keep = [self.b / "contacts" / (OTHER + ".json"), self.b / "interactions" / (recfix.rid("interaction", 3) + ".json"),
                self.b / "next-actions" / (recfix.rid("next-action", 2) + ".json"),
                self.b / "consent" / (recfix.rid("consent", 3) + ".json"),
                self.b / "organisations" / (OG + ".json")]
        before = [p.read_bytes() for p in keep]
        self.erase()
        self.assertEqual([p.read_bytes() for p in keep], before)


class TombstoneTests(EraseCase):
    def test_a_tombstone_with_salted_digests_of_the_name_and_the_address_is_left_in_the_main_repo(self):
        self.erase()
        (t,) = self.tombs()
        self.assertEqual((t["kind"], t["subject"], t["person"]), ("contact", CT, "jacob"))
        salt = tombstone.read_salt(self.tmp / "bw config")
        self.assertEqual(t["salt_id"], tombstone.salt_id(salt))
        self.assertEqual(len(t["digests"]), 2)
        self.assertEqual(len(tombstone.hits(self.w.root, salt, "name", self.name.upper())), 1)
        self.assertEqual(len(tombstone.hits(self.w.root, salt, "address", self.addr)), 1)
        self.assertEqual(tombstone.hits(self.w.root, salt, "address", self.other_addr), [])
        self.assertEqual(tombstone.hits(self.w.root, salt, "address", "jacob"), [])    # a person id is not an address

    def test_the_tombstone_and_everything_printed_hold_no_name_no_address_no_salt(self):
        rc, out, err = self.erase()
        salt = tombstone.read_salt(self.tmp / "bw config")
        text = "\n".join(p.read_text() for p in (self.w.root / "brain" / "tombstones").glob("ts_*.json"))
        for needle in (self.name, self.addr, salt.hex(), "<one@x.invalid>"):
            self.assertNotIn(needle, text)
            self.assertNotIn(needle, out + err)

    def test_the_salt_is_made_on_first_use_outside_every_repository(self):
        self.assertFalse((self.tmp / "bw config" / tombstone.SALT_NAME).exists())
        self.erase()
        salt_file = self.tmp / "bw config" / tombstone.SALT_NAME
        self.assertEqual(os.stat(salt_file).st_mode & 0o777, 0o600)
        self.assertEqual([a for a in salt_file.resolve().parents if (a / ".git").exists()], [])

    def test_the_tombstone_is_written_before_anything_is_removed_so_a_failure_loses_nothing(self):
        d = self.w.root / "brain" / "tombstones"
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        for p in d.iterdir():
            p.unlink()
        d.rmdir()
        os.symlink(elsewhere, d)
        before = support.tree_hash(self.b)
        rc, out, err = self.erase()
        self.assertNotEqual(rc, 0)
        self.assertIn("Next:", err)
        self.assertEqual(support.tree_hash(self.b), before)
        self.assertEqual(list(elsewhere.iterdir()), [])


class ResidueAndDerivedTests(EraseCase):
    def test_the_derived_views_are_rebuilt_and_the_name_is_in_none_of_them(self):
        self.assertTrue(crmfix.anywhere(self.b / ".derived", self.name))               # non-vacuity: the board held it
        self.erase()
        self.assertEqual(crmfix.anywhere(self.b, self.name), [])
        for f in ("board.json", "board.html", "index.json"):
            self.assertTrue((self.b / ".derived" / f).is_file(), f)
        self.assertFalse((self.b / ".derived" / "STATUS.md").exists())                 # rebuilt at the next open or close
        # the id appears only in the surviving unsubscribe entry and its card (opaque, and meant to stay)
        self.assertEqual(sorted(crmfix.anywhere(self.b, CT)),
                         sorted([os.path.join("consent", recfix.rid("consent", 2) + ".json"),
                                 os.path.join(".derived", "index.json")]))

    def test_a_mention_in_a_free_text_note_of_another_record_is_reported_by_path_and_never_hidden(self):
        recfix.put(self.b, "interaction", 3, contact=OTHER, note="spoke to %s about pricing" % self.name,
                   direction="in", sender=self.other_addr, thread_pointer="<three@x.invalid>")
        rc, out, err = self.erase()
        self.assertEqual(rc, 1)
        self.assertIn(os.path.join("interactions", recfix.rid("interaction", 3) + ".json"), err)
        self.assertNotIn(self.name, out + err)
        self.assertEqual(self.files("contact"), [OTHER + ".json"])                     # the removal itself was done
        self.assertEqual(len(self.tombs()), 1)

    def test_a_clean_run_reports_no_residue(self):
        rc, out, err = self.erase()
        self.assertEqual(rc, 0)
        self.assertIn("residue: none", out)


class AdversarialResidueTests(EraseCase):
    def test_a_name_that_json_stores_as_an_escape_is_still_found_as_residue(self):
        name = "Zo\u00eb Prospekt %s" % tok()
        recfix.put(self.b, "contact", 1, name=name, org=OG)
        recfix.put(self.b, "interaction", 3, contact=OTHER, note="called %s today" % name, direction="in",
                   sender=self.other_addr, thread_pointer="<three@x.invalid>")
        self.assertIn("\\u00eb", (self.b / "interactions" / (recfix.rid("interaction", 3) + ".json")).read_text())
        rc, out, err = self.erase()
        self.assertEqual(rc, 1)
        self.assertIn(os.path.join("interactions", recfix.rid("interaction", 3) + ".json"), err)

    def test_another_contact_with_the_same_name_is_reported_as_residue_for_a_person_to_judge(self):
        recfix.put(self.b, "contact", 2, name=self.name, org=OG)
        rc, out, err = self.erase()
        self.assertEqual(rc, 1)
        self.assertIn(os.path.join("contacts", OTHER + ".json"), err)
        self.assertEqual(self.files("contact"), [OTHER + ".json"])

    def test_a_name_of_two_letters_is_not_searched_for_but_the_id_still_is(self):
        recfix.put(self.b, "contact", 1, name="Al", org=OG)
        recfix.put(self.b, "next-action", 2, contact=CT)                              # another record keyed to the id
        rc, out, err = self.erase()
        self.assertEqual(rc, 0, err)
        self.assertEqual(self.files("next-action"), [])


class HonestyTests(EraseCase):
    def test_it_says_this_is_not_erasure_and_names_what_still_holds_the_data(self):
        rc, out, err = self.erase()
        for needle in ("NOT erasure", "history", "clones", "GitHub", "backups", "07d", "08b", "derived"):
            self.assertIn(needle, out, needle)

    def test_git_history_still_holds_the_contact_after_the_run_which_is_why_the_statement_is_needed(self):
        self.erase()
        log = support.git(self.b, "log", "-p", "--all", env=self.w.env).stdout
        self.assertIn(self.name, log)

    def test_the_terminal_shows_the_name_so_the_person_can_check_it_but_stdout_never_does(self):
        rc, out, err = self.erase()
        self.assertIn(self.name, "\n".join(self.tty.shown))
        self.assertNotIn(self.name, out + err)

    def test_it_tells_the_person_to_commit_the_tombstone_and_the_crm_change(self):
        rc, out, err = self.erase()
        self.assertIn("Next:", out)
        self.assertIn("brain/tombstones", out)
        self.assertIn("eng close", out)


class RefusalTests(EraseCase):
    def refuse(self, expect, **kw):
        before = (support.tree_hash(self.b), support.tree_hash(self.w.root))
        rc, out, err = self.erase(**kw)
        self.assertEqual(rc, expect, out + err)
        self.assertEqual((support.tree_hash(self.b), support.tree_hash(self.w.root)), before)
        self.assertFalse((self.tmp / "bw config" / tombstone.SALT_NAME).exists())
        return err

    def test_inside_a_sandbox_the_sentinel_refuses(self):
        err = self.refuse(sentinel.EXIT_SANDBOXED, sentinel_result=(False, sentinel.EXIT_SANDBOXED, "REFUSED: sandboxed"))
        self.assertIn("REFUSED", err)

    def test_under_an_agent_session_it_refuses(self):
        self.refuse(approve.EXIT_AGENT, table={4242: (4000, "Python"), 4000: (3000, "claude"), 3000: (1, "Terminal")})

    def test_without_a_terminal_it_refuses(self):
        self.refuse(approve.EXIT_NO_TTY, tty_error=terminal.TerminalError("no terminal. Next: run it in a window"))

    def test_a_wrong_confirmation_changes_nothing(self):
        err = self.refuse(approve.EXIT_NOT_CONFIRMED, answers=["00000000"])
        self.assertIn("not confirmed", err)

    def test_an_unknown_or_malformed_contact_is_a_usage_error_with_next(self):
        for c in ("ct_ffffffff", "not-an-id", "og_00000001", "../x"):
            err = self.refuse(approve.EXIT_USAGE, contact=c)
            self.assertIn("Next:", err)

    def test_only_a_crm_container_takes_it(self):
        room = recfix.container(self.tmp / "a room", "room", "rm_7f3a")
        deps = self.w.approve_deps("jacob", [fx.digest_prefix()])
        rc = approve.run_admin(["erase-contact", CT, "--to", str(room)], deps)
        self.assertEqual(rc, approve.EXIT_USAGE)

    def test_a_second_run_for_the_same_contact_is_refused_it_is_gone(self):
        self.erase()
        rc, out, err = self.erase()
        self.assertEqual(rc, approve.EXIT_USAGE)
        self.assertEqual(len(self.tombs()), 1)

    def test_usage_without_a_contact_or_with_an_unknown_flag(self):
        for argv in (["erase-contact"], ["erase-contact", CT, "--everything"], ["erase-contact", CT, CT]):
            deps = self.w.approve_deps("jacob", [])
            self.assertEqual(approve.run_admin(argv + ["--to", str(self.b)], deps), approve.EXIT_USAGE, argv)


if __name__ == "__main__":
    unittest.main()
