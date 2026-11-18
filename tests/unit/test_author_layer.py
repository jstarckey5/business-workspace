"""Spec 04b review item 1: the git-author second layer for human-act records, wired into the verbs a person runs
(`eng close`, `eng open`, `eng status`) through `checks.author_check`. The OS write-deny stays the control: a model session
cannot commit at all under the generated wall, so this layer is for a plain session and for the future.

A human-act record whose ADDING commit was authored by a model session's identity (`<person>+session@session.bw.invalid`,
which the launcher gives every session) is a blocking validation error: it is left out of STATUS, the index and the counts,
and `eng status` shows the error. A record added by a person's own identity is unaffected."""
import unittest

from tests import support, recfix, approvefix as fx
from bwlib import checks, status

G = support.git
IDS = {"jacob", "jake"}


class AuthorLayerTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = fx.World(self.tmp)
        self.room = self.w.room
        self.repo = self.w.sealed
        recfix.put(self.room, "requirement", 1)
        G(self.repo, "add", "-A", env=self.w.env)
        G(self.repo, "commit", "-q", "-m", "seed", env=self.w.env)

    def commit_approval(self, n, email):
        recfix.put(self.room, "approval", n)
        env = dict(self.w.env, GIT_AUTHOR_EMAIL=email, GIT_COMMITTER_EMAIL=email)
        G(self.repo, "add", "-A", env=env)
        G(self.repo, "commit", "-q", "-m", "an approval", env=env)

    def collect(self, with_author=True):
        ac = checks.author_check(self.room, IDS) if with_author else None
        return status.collect(self.room, people=IDS, author_check=ac)

    def test_an_approval_added_by_a_session_identity_is_a_blocking_error_and_leaves_status(self):
        self.commit_approval(1, checks.session_email("jacob"))
        facts = self.collect()
        self.assertEqual(facts["approvals"], [])
        self.assertEqual(facts["validation"]["error"], 1)
        self.assertNotIn("ap_00000001", status.render(facts, person="jacob"))

    def test_the_same_record_added_by_a_person_is_listed(self):
        self.commit_approval(1, fx.ME)
        facts = self.collect()
        self.assertEqual([a["id"] for a in facts["approvals"]], ["ap_00000001"])
        self.assertEqual(facts["validation"]["error"], 0)

    def test_without_the_check_nothing_changes_so_existing_callers_are_unaffected(self):
        self.commit_approval(1, checks.session_email("jacob"))
        self.assertEqual(len(self.collect(with_author=False)["approvals"]), 1)

    def test_an_untracked_record_has_no_author_and_is_not_flagged_by_this_layer(self):
        """The layer reads the adding commit; a file nobody committed has none. The write-deny is what stops a session
        creating it, and `eng close` commits it under the person's name only after the person ran it."""
        recfix.put(self.room, "approval", 1)
        self.assertEqual(len(self.collect()["approvals"]), 1)

    def test_every_session_identity_of_every_registered_person_counts(self):
        self.commit_approval(1, checks.session_email("jake"))
        self.assertEqual(self.collect()["validation"]["error"], 1)

    def test_a_person_whose_email_merely_looks_like_a_session_one_is_not_a_session(self):
        self.commit_approval(1, "jacob+session@elsewhere.invalid")
        self.assertEqual(self.collect()["validation"]["error"], 0)

    def test_the_helper_gives_nothing_without_people_and_never_raises(self):
        self.assertEqual(checks.author_check(self.room, None), (None, None))
        self.assertEqual(checks.author_check(self.room, set()), (None, None))
        author_of, emails = checks.author_check(self.tmp / "no such folder", IDS)
        self.assertIsNone(author_of(self.tmp / "no such folder" / "x.json"))
        self.assertEqual(emails, checks.session_emails(IDS))

    def test_integrity_problems_and_status_agree_on_the_same_record(self):
        self.commit_approval(1, checks.session_email("jacob"))
        errs = checks.integrity_problems(self.room, "room", IDS)
        self.assertEqual(len(errs), 1)
        self.assertIn("model session", errs[0].message)
        self.assertEqual(self.collect()["validation"]["error"], 1)


if __name__ == "__main__":
    unittest.main()
