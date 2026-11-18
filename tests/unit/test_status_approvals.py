"""Spec 04b: STATUS shows approvals as CURRENT or STALE (recomputed on every read, never stored) and never prints the
approval's free text."""
import unittest

from tests import support, recfix, approvefix as fx
from bwlib import status


class StatusApprovalsTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = fx.World(self.tmp)
        recfix.put(self.w.room, "requirement", 1)
        self.w.run(["--to", str(self.w.room), "--attest", "G5", "ZXCANARY free text of the attestation"],
                   answers=[fx.digest_prefix()])

    def text(self):
        facts = status.collect(self.w.room, people={"jacob", "jake"})
        return facts, status.render(facts, person="jacob")

    def test_a_current_attest_is_listed_and_the_free_text_never_is(self):
        facts, text = self.text()
        self.assertIn("## APPROVALS", text)
        self.assertIn("attest G5 CURRENT", text)
        self.assertNotIn("ZXCANARY", text)
        self.assertEqual(status.counts(facts)["approvals_stale"], 0)

    def test_the_line_flips_to_stale_when_the_requirements_change(self):
        recfix.put(self.w.room, "requirement", 2, statement="Another need")
        facts, text = self.text()
        self.assertIn("attest G5 STALE", text)
        self.assertEqual(status.counts(facts)["approvals_stale"], 1)
        line = status.board_line("rm_0001", "room", status.counts(facts))
        self.assertIn("approvals stale 1", line)

    def test_a_room_with_no_approvals_says_so(self):
        w2 = fx.World(self.tmp / "other")
        facts = status.collect(w2.room, people={"jacob", "jake"})
        self.assertIn("## APPROVALS\n  none", status.render(facts))

    def test_the_text_is_deterministic(self):
        self.assertEqual(self.text()[1], self.text()[1])


if __name__ == "__main__":
    unittest.main()
