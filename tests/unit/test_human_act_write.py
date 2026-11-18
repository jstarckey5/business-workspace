"""Spec 04b: `records.create_human_act`, the one writer of human-act records (approval, consent, send-log).

It stamps the provenance itself (verb, person, time), validates against the schema BEFORE anything is created, and
never leaves a half-written file. Messages name the rule, never a value."""
import json
import os
import unittest
from pathlib import Path

from tests import support, recfix
from bwlib import clock, records


class WriterTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.room = recfix.container(self.tmp / "room dir" / "rm_0001", "room")
        self.crm = recfix.container(self.tmp / "crm dir", "crm")

    def fields(self):
        return {"kind": "attest", "subject": "G1", "text": "nothing else is missing",
                "inputs_digest": "sha256:" + "a" * 64}

    def test_writes_a_valid_record_with_the_provenance_stamp(self):
        with clock.frozen(clock._dt.datetime(2026, 12, 1, 10, 0, 5, tzinfo=clock._UTC)):
            p = records.create_human_act(self.room, "approval", self.fields(), verb="eng approve --attest",
                                         person="jacob")
        rec = json.loads(p.read_text())
        self.assertEqual(rec["provenance"], {"verb": "eng approve --attest", "person": "jacob",
                                             "at": "2026-12-01T10:00:05Z"})
        self.assertEqual(rec["created"], "2026-12-01")
        self.assertRegex(rec["id"], r"^ap_[0-9a-f]{8}$")
        self.assertEqual(p.name, rec["id"] + ".json")
        self.assertEqual(p.parent, self.room / "records" / "approvals")
        self.assertEqual([x for x in records.validate(self.room, "room") if x.level == "error"], [])

    def test_a_consent_record_lands_in_the_crm_consent_directory(self):
        f = {"contact": recfix.rid("contact", 1), "kind": "unsubscribe", "date": "2026-12-01"}
        p = records.create_human_act(self.crm, "consent", f, verb="eng approve --consent", person="jake")
        self.assertEqual(p.parent, self.crm / "consent")

    def test_only_human_act_types_and_only_their_own_verbs(self):
        with self.assertRaises(records.RecordError):
            records.create_human_act(self.room, "task", {}, verb="eng approve", person="jacob")
        with self.assertRaises(records.RecordError):
            records.create_human_act(self.room, "approval", self.fields(), verb="runner", person="jacob")
        with self.assertRaises(records.RecordError):
            records.create_human_act(self.room, "approval", self.fields(), verb="eng approve --sent", person="jacob")
        self.assertFalse((self.room / "records" / "approvals").exists())  # a refusal creates nothing, not even the dir

    def test_a_bad_person_is_refused(self):
        for who in ("Jacob", "j", "jacob smith", "", "../x", None):
            with self.assertRaises(records.RecordError, msg=repr(who)):
                records.create_human_act(self.room, "approval", self.fields(), verb="eng approve --attest", person=who)

    def test_a_schema_violation_creates_nothing_and_echoes_no_value(self):
        bad = dict(self.fields(), kind="not-a-kind", text=3)
        with self.assertRaises(records.RecordError) as cm:
            records.create_human_act(self.room, "approval", bad, verb="eng approve --attest", person="jacob")
        self.assertNotIn("not-a-kind", str(cm.exception))
        d = self.room / "records" / "approvals"
        self.assertEqual(list(d.iterdir()) if d.exists() else [], [])

    def test_caller_cannot_inject_an_id_provenance_or_created(self):
        for key in ("id", "provenance", "created"):
            with self.assertRaises(records.RecordError, msg=key):
                records.create_human_act(self.room, "approval", dict(self.fields(), **{key: "x"}),
                                         verb="eng approve --attest", person="jacob")

    def test_a_symlinked_record_directory_is_refused(self):
        (self.room / "records").mkdir()
        (self.room / "records" / "approvals").symlink_to(self.tmp)
        with self.assertRaises(records.RecordError):
            records.create_human_act(self.room, "approval", self.fields(), verb="eng approve --attest", person="jacob")
        self.assertEqual(list(self.tmp.glob("ap_*.json")), [])

    def test_two_records_never_share_an_id_and_the_first_is_untouched(self):
        a = records.create_human_act(self.room, "approval", self.fields(), verb="eng approve --attest", person="jacob")
        first = a.read_bytes()
        b = records.create_human_act(self.room, "approval", self.fields(), verb="eng approve --attest", person="jacob")
        self.assertNotEqual(a, b)
        self.assertEqual(a.read_bytes(), first)

    def test_no_temporary_file_is_left_behind(self):
        records.create_human_act(self.room, "approval", self.fields(), verb="eng approve --attest", person="jacob")
        names = [p.name for p in (self.room / "records" / "approvals").iterdir()]
        self.assertEqual(len(names), 1)
        self.assertFalse(any(n.startswith(".") or n.endswith(".tmp") for n in names))

    def test_a_container_of_the_wrong_kind_is_refused(self):
        with self.assertRaises(records.RecordError):
            records.create_human_act(self.crm, "approval", self.fields(), verb="eng approve --attest", person="jacob")

    def test_the_record_file_is_world_readable_but_not_group_writable(self):
        p = records.create_human_act(self.room, "approval", self.fields(), verb="eng approve --attest", person="jacob")
        self.assertEqual(os.stat(p).st_mode & 0o777, 0o644)


if __name__ == "__main__":
    unittest.main()
