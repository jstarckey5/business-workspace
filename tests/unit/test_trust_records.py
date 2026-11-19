"""Spec 07c: the record types of the trust step (the package source, the internal call, the sent record of a client message) and
the small additions to the finding, run and intake records. Synthetic data only."""
import unittest

from tests import support, recfix
from bwlib import records, policy

H = "sha256:" + "a" * 64


class TypeTableTests(unittest.TestCase):
    def test_the_new_types_exist_with_their_directories(self):
        want = {"package": ("pk", "records/packages"), "internal-call": ("ic", "records/internal-calls"),
                "sent": ("st", "records/sent")}
        for t, (prefix, d) in want.items():
            self.assertEqual((records.TYPES[t]["prefix"], records.TYPES[t]["dir"]), (prefix, d), t)
            self.assertEqual(records.TYPES[t]["kinds"], ("room",), t)

    def test_only_the_sent_record_is_a_human_act_and_its_verb_is_approve_sent(self):
        self.assertTrue(records.TYPES["sent"]["human_act"])
        self.assertEqual(records.TYPES["sent"]["verbs"], ("eng approve --sent",))
        self.assertFalse(records.TYPES["package"]["human_act"])
        self.assertFalse(records.TYPES["internal-call"]["human_act"])

    def test_the_sent_directory_is_write_denied_to_every_session(self):
        self.assertIn("records/sent", policy.human_act_dirs("room"))

    def test_there_is_no_client_event_record_type_and_no_decision_form(self):
        """T33 (CR-13): the recorded client decision is gone."""
        self.assertNotIn("client-event", records.TYPES)
        self.assertNotIn("client-decision", records.TYPES)
        self.assertEqual([t for t in records.TYPES if "client" in t and "event" in t], [])


class CardTests(unittest.TestCase):
    """`eng close` builds the compiled index from every record: a new type with no card shape would crash it (found by the 07c end-to-end test)."""

    def test_every_record_type_has_a_card_summary_and_the_new_ones_never_show_free_text(self):
        from bwlib import ctxcards, index
        for typ in records.TYPES:
            rec = recfix.canary_record(typ, 1) if typ in ("package", "internal-call", "sent") else recfix.make(typ, 1)
            summary = index.summarize(typ, rec)
            self.assertTrue(summary, typ)
            self.assertNotIn(recfix.CANARY, summary, typ)
        self.assertEqual({t: ctxcards.RECORD_DIRS[t] for t in ("package", "internal-call", "sent")},
                         {t: (records.TYPES[t]["prefix"], records.TYPES[t]["dir"]) for t in ("package", "internal-call", "sent")})


class RoomCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.room = recfix.container(self.tmp / "room dir", "room", scope="rm_00000001")

    def errors(self):
        return [p for p in records.validate(self.room, "room", people={"jacob", "jake"}) if p.level == "error"]

    def put(self, typ, n=1, **kw):
        return recfix.put(self.room, typ, n, **kw)


class PackageRecordTests(RoomCase):
    def test_a_valid_package_validates(self):
        self.put("package", 1)
        self.assertEqual(self.errors(), [])

    def test_a_class_field_is_refused_so_a_class_can_never_be_typed(self):
        """T19: a claim's class is derived, never written; relabelling one by adding a field is a schema error."""
        self.put("source-claim", 1, statement="x", source_type="recall", **{"class": "C"})
        errs = self.errors()
        self.assertTrue(errs and all("unexpected property" in e.message for e in errs), errs)

    def test_a_fact_with_a_ref_that_is_not_a_record_id_is_refused(self):
        self.put("package", 1, facts=[{"text": "A plain sentence.", "refs": ["not-an-id"]}])
        self.assertTrue(self.errors())

    def test_a_fact_with_no_refs_field_is_refused(self):
        self.put("package", 1, facts=[{"text": "A plain sentence."}])
        self.assertTrue(self.errors())

    def test_a_negative_revision_is_an_error_and_two_packages_cannot_share_one(self):
        self.put("package", 1, revision=-1)
        self.assertTrue(self.errors())

    def test_two_packages_with_the_same_revision_are_a_relation_error(self):
        self.put("package", 1, revision=1)
        self.put("package", 2, revision=1)
        probs = [p for p in records.validate(self.room, "room") if "same revision" in p.message]
        self.assertTrue(probs)

    def test_a_package_that_names_an_unknown_recommendation_warns(self):
        self.put("package", 1)
        warns = [p for p in records.validate(self.room, "room") if p.level == "warn" and "recommendation" in p.message]
        self.assertTrue(warns)


class InternalCallTests(RoomCase):
    def test_a_valid_internal_call_validates(self):
        self.put("internal-call", 1)
        self.assertEqual(self.errors(), [])

    def test_two_positions_by_one_person_are_an_error(self):
        pos = [{"person": "jacob", "stance": "for", "reason": "a"}, {"person": "jacob", "stance": "against", "reason": "b"}]
        self.put("internal-call", 1, positions=pos)
        self.assertTrue([p for p in self.errors() if "one person" in p.message])

    def test_an_outcome_by_someone_who_took_no_position_is_an_error(self):
        self.put("internal-call", 1, outcome={"decided_by": "jake", "decision": "go ahead", "dissent": "none"})
        self.assertTrue([p for p in self.errors() if "decided" in p.message])

    def test_a_decision_over_a_dissent_must_say_it_acknowledged_or_overrode_it(self):
        pos = [{"person": "jacob", "stance": "for", "reason": "a"}, {"person": "jake", "stance": "against", "reason": "b"}]
        self.put("internal-call", 1, positions=pos, outcome={"decided_by": "jacob", "decision": "go", "dissent": "none"})
        self.assertTrue([p for p in self.errors() if "dissent" in p.message])

    def test_a_decision_naming_the_dissent_validates(self):
        pos = [{"person": "jacob", "stance": "for", "reason": "a"}, {"person": "jake", "stance": "against", "reason": "b"}]
        self.put("internal-call", 1, positions=pos, outcome={"decided_by": "jacob", "decision": "go", "dissent": "overridden"})
        self.assertEqual(self.errors(), [])

    def test_a_call_past_its_needed_by_date_with_no_outcome_warns(self):
        self.put("internal-call", 1, needed_by="2020-01-01")
        warns = [p for p in records.validate(self.room, "room") if p.level == "warn" and "needed" in p.message]
        self.assertTrue(warns)


class SentRecordTests(RoomCase):
    def test_a_sent_record_is_human_act_with_the_approve_sent_verb(self):
        self.put("sent", 1)
        self.assertEqual(self.errors(), [])
        bad = recfix.make("sent", 2)
        bad["provenance"]["verb"] = "eng approve --consent"
        self.put("sent", 2, rec=bad)
        self.assertTrue([p for p in self.errors() if "terminal verb" in p.message])

    def test_only_the_client_message_kind_exists(self):
        self.put("sent", 1, kind="client-decision")
        self.assertTrue(self.errors())


class SmallAdditionsTests(RoomCase):
    def test_a_finding_may_carry_the_attack_digest_and_an_evidence_id(self):
        self.put("finding", 1, attack_digest=H, evidence_id="the cost table")
        self.assertEqual(self.errors(), [])

    def test_a_run_may_carry_a_role_as_its_subject_and_token_counts(self):
        self.put("run", 1, gate="G6A", subject="fidelity-cost", tokens={"input": 10, "output": 5})
        self.assertEqual(self.errors(), [])

    def test_a_run_subject_that_is_neither_an_input_nor_a_role_is_refused(self):
        self.put("run", 1, gate="G6A", subject="Not A Role!")
        self.assertTrue(self.errors())

    def test_intake_accepts_the_client_approval_kind(self):
        rec = recfix.make("intake", 1, kind="client-approval")
        self.put("intake", 1, rec=rec)
        self.assertEqual([p for p in self.errors()], [])


if __name__ == "__main__":
    unittest.main()
