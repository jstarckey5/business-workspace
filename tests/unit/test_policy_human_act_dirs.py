"""Spec 04b (found by W16): the OS write-deny must cover the directories the record layer ACTUALLY writes.

04a writes human-act records under `<room>/records/approvals` and `<room>/records/runs`, `<crm>/consent` and
`<outreach>/send-log`; 02a's deny list named `<room>/approvals`, `<room>/client-events` and `<room>/runs`. A room
session could therefore forge `records/approvals/ap_xxxxxxxx.json`. The deny list is now derived from the record
types, so a new human-act type cannot be left uncovered."""
import unittest

from tests import support, canary
from bwlib import policy, records

PROFILES = ("free", "research", "crm", "drafting", "room", "admin")


class HumanActDirsAreDenied(support.TempCase):
    def setUp(self):
        super().setUp()
        self.c = canary.build(self.tmp)

    def wall(self, name):
        room = "rm_0001" if name == "room" else None
        return policy.generate(policy.load_profile(self.c.root, name), self.c.policy_env(room=room))

    def test_every_human_act_record_directory_is_write_denied_for_every_profile_that_can_reach_it(self):
        kinds = {"room": self.c.sealed / "rm_0001", "crm": self.c.business, "outreach": self.c.outreach}
        for name in PROFILES:
            w = self.wall(name)
            for typ, spec in records.TYPES.items():
                if not spec["human_act"]:
                    continue
                for kind in spec["kinds"]:
                    if kind == "room" and name != "room":
                        # a non-room profile never writes inside the sealed repo at all
                        self.assertIn(str(self.c.sealed), w.deny_write, (name, typ))
                        continue
                    target = str(kinds[kind] / spec["dir"])
                    self.assertIn(target, w.deny_write, (name, typ, target))

    def test_the_room_profile_denies_the_record_directories_but_still_writes_other_records(self):
        w = self.wall("room")
        room = self.c.sealed / "rm_0001"
        for rel in ("records/approvals", "records/runs", "records/client-events"):
            self.assertIn(str(room / rel), w.deny_write, rel)
        self.assertNotIn(str(room / "records"), w.deny_write)  # tasks, findings, handoffs stay writable
        self.assertNotIn(str(room / "records" / "tasks"), w.deny_write)
        self.assertEqual(w.allow_write, [str(room)])

    def test_the_room_profile_cannot_write_the_filed_inputs_provenance_or_the_raw_originals(self):
        """07a: the intake record holds the digest G2 checks a quote's input against; a session that could rewrite it (or
        add a record of its own) could make a quote exist."""
        w = self.wall("room")
        room = self.c.sealed / "rm_0001"
        for rel in ("inputs/provenance", "inputs/raw"):
            self.assertIn(str(room / rel), w.deny_write, rel)
        self.assertNotIn(str(room / "inputs"), w.deny_write)           # the summaries folder stays writable
        self.assertNotIn(str(room / "inputs" / "summaries"), w.deny_write)

    def test_the_legacy_top_level_names_stay_denied(self):
        w = self.wall("room")
        for n in ("approvals", "client-events", "runs"):
            self.assertIn(str(self.c.sealed / "rm_0001" / n), w.deny_write)

    def test_the_hand_list_and_the_record_types_cannot_drift_apart(self):
        derived = {spec["dir"] for spec in records.TYPES.values() if spec["human_act"]}
        covered = set(policy.human_act_dirs("room")) | set(policy.human_act_dirs("crm")) | set(
            policy.human_act_dirs("outreach"))
        self.assertTrue(derived <= covered, derived - covered)


if __name__ == "__main__":
    unittest.main()
