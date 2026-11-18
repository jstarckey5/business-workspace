"""Spec 07a PR1: the room's record types: `frame` (the frame playbook's structured output), `meeting-prep` as a terminal-
created consent record, and the intake record's capture fields. Synthetic only."""
import json
import unittest

from tests import support, recfix
from bwlib import index, policy, records, status


class FrameRecordTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.r = recfix.container(self.tmp / "clients" / "rm_0a1b2c3d", "room", "rm_0a1b2c3d")

    def problems(self, level="error"):
        return [p for p in records.validate(self.r, "room") if p.level == level]

    def test_the_type_exists_for_rooms_only_and_is_not_human_act(self):
        spec = records.TYPES["frame"]
        self.assertEqual(spec["kinds"], ("room",))
        self.assertFalse(spec["human_act"])
        self.assertEqual(spec["dir"], "records/frames")
        self.assertEqual(spec["prefix"], "fr")

    def test_a_valid_frame_validates(self):
        recfix.put(self.r, "frame", 1)
        self.assertEqual(self.problems(), [])

    def test_a_frame_missing_a_field_or_with_a_wrong_shape_is_refused(self):
        base = recfix.make("frame", 1)
        for f in ("stakeholders", "dimensions", "stopping_rule", "assumptions", "falsification", "declared_lenses",
                  "lens_answers"):
            rec = {k: v for k, v in base.items() if k != f}
            recfix.put(self.r, "frame", 1, rec=rec)
            self.assertTrue(self.problems(), f)
        recfix.put(self.r, "frame", 1, rec=dict(base, stakeholders=[{"who": "x"}]))
        self.assertTrue(self.problems())
        recfix.put(self.r, "frame", 1, rec=dict(base, assumptions=[{"question": "not an id", "default": "d"}]))
        self.assertTrue(self.problems())

    def test_jargon_exceptions_are_optional_pairs_of_a_term_and_a_reason(self):
        recfix.put(self.r, "frame", 1, jargon_exceptions=[{"term": "room", "reason": "everyday English"}])
        self.assertEqual(self.problems(), [])
        recfix.put(self.r, "frame", 1, jargon_exceptions=[{"term": "room"}])
        self.assertTrue(self.problems())
        recfix.put(self.r, "frame", 1, jargon_exceptions="room")
        self.assertTrue(self.problems())

    def test_a_declared_lens_with_no_answer_is_a_warning_not_an_error(self):
        recfix.put(self.r, "frame", 1, declared_lenses=["first-principles", "delete-the-step"])
        self.assertEqual(self.problems(), [])
        warns = self.problems("warn")
        self.assertTrue(any("lens" in w.message for w in warns), warns)

    def test_a_declared_lens_with_a_blank_answer_is_a_warning(self):
        recfix.put(self.r, "frame", 1, lens_answers=[{"lens": "first-principles", "answer": "   "}])
        self.assertTrue(any("lens" in w.message for w in self.problems("warn")))

    def test_an_empty_falsification_list_is_a_warning(self):
        recfix.put(self.r, "frame", 1, falsification=[])
        self.assertTrue(any("falsification" in w.message for w in self.problems("warn")))

    def test_an_answer_for_a_lens_that_was_not_declared_is_a_warning(self):
        recfix.put(self.r, "frame", 1, lens_answers=[{"lens": "first-principles", "answer": "ok"},
                                                      {"lens": "flip-it-around", "answer": "ok"}])
        self.assertTrue(any("lens" in w.message for w in self.problems("warn")))

    def test_an_assumption_must_point_at_an_open_question_requirement(self):
        recfix.put(self.r, "requirement", 1, kind="need")
        recfix.put(self.r, "frame", 1, assumptions=[{"question": recfix.rid("requirement", 1), "default": "d"}])
        self.assertTrue(any("open-question" in p.message for p in self.problems()), self.problems())

    def test_an_assumption_pointing_at_nothing_is_an_error(self):
        recfix.put(self.r, "frame", 1, assumptions=[{"question": recfix.rid("requirement", 9), "default": "d"}])
        self.assertTrue(self.problems())

    def test_messages_never_contain_the_frames_text(self):
        recfix.put(self.r, "frame", 1, rec=recfix.canary_record("frame", 1))
        recfix.put(self.r, "frame", 2, rec=dict(recfix.canary_record("frame", 2), declared_lenses=["flip-it-around"]))
        blob = "\n".join(p.message for p in records.validate(self.r, "room"))
        self.assertNotIn(recfix.CANARY, blob)

    def test_the_card_for_a_frame_is_typed_fields_only(self):
        recfix.put(self.r, "frame", 1, rec=recfix.canary_record("frame", 1))
        cards = index.build(self.r)["cards"]
        self.assertEqual(len(cards), 1)
        self.assertNotIn(recfix.CANARY, json.dumps(cards))
        self.assertEqual(cards[0]["atomic"], "frame")

    def test_engctl_may_allocate_frame_ids_inside_the_room(self):
        from bwlib import engctl
        d = self.r / "records" / "frames"
        rid = records.new_id(d, records.TYPES["frame"]["prefix"])
        self.assertRegex(rid, r"^fr_[0-9a-f]{8}$")

    def test_the_room_wall_lets_a_session_write_frames_but_not_the_consent_record(self):
        dirs = policy.human_act_dirs("room")
        self.assertNotIn("records/frames", dirs)
        self.assertIn("records/meeting-prep", dirs)
        self.assertIn("records/approvals", dirs)


class PersonalDataRequirementTests(support.TempCase):
    """Cold review M2: a personal-data requirement holds a hash and WHERE the span is, so the gate can recompute it."""
    HASH = "sha256:" + "ab" * 32

    def setUp(self):
        super().setUp()
        self.r = recfix.container(self.tmp / "clients" / "rm_0a1b2c3d", "room", "rm_0a1b2c3d")

    def put(self, **over):
        rec = {"id": recfix.rid("requirement", 1), "created": "2026-11-01", "kind": "need", "statement": "Use the number",
               "source": "typed", "source_ref": "in_00000001:2", "personal_data": True, "quote_hash": self.HASH,
               "quote_span": {"start_line": 2, "end_line": 3}}
        rec.update(over)
        for k in [k for k, v in rec.items() if v is None]:
            del rec[k]
        recfix.put(self.r, "requirement", 1, rec=rec)
        return [p for p in records.validate(self.r, "room") if p.level == "error"]

    def test_a_complete_personal_data_requirement_validates(self):
        self.assertEqual(self.put(), [])

    def test_it_needs_a_span_and_a_hash_and_no_quote(self):
        self.assertTrue(self.put(quote_span=None))
        self.assertTrue(self.put(quote_hash=None))
        self.assertTrue(self.put(quote="a real name"))

    def test_the_hash_must_be_a_sha256_digest_not_any_string(self):
        for bad in ("not-a-real-hash", "sha256:abc", "ab" * 32, "sha256:" + "AB" * 32, "sha256:" + "ab" * 32 + "\n"):
            self.assertTrue(self.put(quote_hash=bad), bad)

    def test_the_span_is_a_sane_line_range(self):
        for bad in ({"start_line": 0, "end_line": 1}, {"start_line": 3, "end_line": 2}, {"start_line": 1, "end_line": 22},
                    {"start_line": 1}, {"start_line": "1", "end_line": 2}, {"start_line": 1, "end_line": 2, "x": 3}, "2-3"):
            self.assertTrue(self.put(quote_span=bad), bad)
        self.assertEqual(self.put(quote_span={"start_line": 5, "end_line": 24}), [])

    def test_a_span_without_personal_data_is_refused(self):
        self.assertTrue(self.put(personal_data=None, quote_hash=None, quote="the client's words"))

    def test_messages_never_hold_the_hash_or_the_statement(self):
        errs = self.put(statement=recfix.CANARY, quote_span=None)
        blob = " ".join(p.message for p in errs)
        self.assertNotIn(recfix.CANARY, blob)
        self.assertNotIn(self.HASH, blob)


class MeetingPrepIsAHumanActTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.r = recfix.container(self.tmp / "clients" / "rm_0a1b2c3d", "room", "rm_0a1b2c3d")

    def test_it_is_a_human_act_type_created_by_intake_prep(self):
        spec = records.TYPES["meeting-prep"]
        self.assertTrue(spec["human_act"])
        self.assertEqual(spec["verbs"], ("eng intake --prep",))

    def test_the_writer_stamps_provenance(self):
        p = records.create_human_act(self.r, "meeting-prep", {"meeting": "kickoff", "participants": ["alex"],
                                                                "capture_method": "notes", "consent_line": "ok"},
                                     verb="eng intake --prep", person="jacob")
        rec = json.loads(p.read_text())
        self.assertEqual(rec["provenance"]["verb"], "eng intake --prep")
        self.assertEqual(records.validate(self.r, "room"), [])

    def test_a_meeting_prep_without_provenance_is_refused(self):
        rec = recfix.make("meeting-prep", 1)
        del rec["provenance"]
        recfix.put(self.r, "meeting-prep", 1, rec=rec)
        self.assertTrue([p for p in records.validate(self.r, "room") if p.level == "error"])

    def test_a_forged_provenance_verb_is_refused(self):
        recfix.put(self.r, "meeting-prep", 1, provenance={"verb": "hand-written", "person": "jacob", "at": "2026-11-01T10:00:00Z"})
        errs = [p for p in records.validate(self.r, "room") if p.level == "error"]
        self.assertTrue(any("provenance verb" in p.message for p in errs))

    def test_a_record_a_session_authored_is_refused_by_the_git_author_layer(self):
        recfix.put(self.r, "meeting-prep", 1)
        probs = records.validate(self.r, "room", author_of=lambda p: "jacob+session@session.bw.invalid",
                                 session_emails={"jacob+session@session.bw.invalid"})
        self.assertTrue(any("model session" in p.message for p in probs))

    def test_the_writer_is_the_only_one_that_may_create_it_through_engctl(self):
        from bwlib import engctl
        with self.assertRaises(ValueError):
            engctl.cmd_new_id(["meeting-prep"], str(self.r))


class IntakeCaptureFieldsTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.r = recfix.container(self.tmp / "clients" / "rm_0a1b2c3d", "room", "rm_0a1b2c3d")

    def errs(self):
        return [p for p in records.validate(self.r, "room") if p.level == "error"]

    def test_the_new_optional_fields_validate(self):
        recfix.put(self.r, "intake", 1, capture="transcript", meeting="kickoff", source="asr",
                   consent_prep=recfix.rid("meeting-prep", 1))
        self.assertEqual(self.errs(), [])

    def test_capture_and_source_are_closed_vocabularies(self):
        recfix.put(self.r, "intake", 1, capture="recording")
        self.assertTrue(self.errs())
        recfix.put(self.r, "intake", 1, source="oral")
        self.assertTrue(self.errs())

    def test_a_meeting_with_no_material_is_a_record_without_a_stored_file(self):
        rec = {"id": recfix.rid("intake", 1), "created": "2026-11-01", "person": "jacob", "kind": "none", "meeting": "kickoff"}
        recfix.put(self.r, "intake", 1, rec=rec)
        self.assertEqual(self.errs(), [])

    def test_none_and_failed_need_a_meeting_and_must_not_carry_a_file(self):
        base = {"id": recfix.rid("intake", 1), "created": "2026-11-01", "person": "jacob"}
        recfix.put(self.r, "intake", 1, rec=dict(base, kind="none"))
        self.assertTrue(self.errs())
        recfix.put(self.r, "intake", 1, rec=dict(base, kind="failed", meeting="m", stored_as="inputs/%s.txt" % base["id"]))
        self.assertTrue(self.errs())

    def test_a_filed_input_still_needs_its_digest_size_name_and_stored_path(self):
        for f in ("sha256", "size", "original_name", "stored_as"):
            rec = recfix.make("intake", 1)
            del rec[f]
            recfix.put(self.r, "intake", 1, rec=rec)
            self.assertTrue(self.errs(), f)

    def test_a_diagram_is_stored_under_inputs_diagrams(self):
        rid = recfix.rid("intake", 1)
        recfix.put(self.r, "intake", 1, kind="diagram", stored_as="inputs/diagrams/%s.md" % rid)
        self.assertEqual(self.errs(), [])
        recfix.put(self.r, "intake", 1, kind="diagram", stored_as="inputs/diagrams/in_00000099.md")
        self.assertTrue(self.errs())

    def test_a_stored_path_cannot_climb_or_name_another_record(self):
        for bad in ("inputs/../x.md", "inputs/diagrams/../in_00000001.md", "/etc/passwd", "inputs/in_00000002.md"):
            recfix.put(self.r, "intake", 1, stored_as=bad)
            self.assertTrue(self.errs(), bad)

    def test_the_card_for_a_meeting_with_no_material_exists_and_is_typed(self):
        rec = {"id": recfix.rid("intake", 1), "created": "2026-11-01", "person": "jacob", "kind": "failed", "meeting": recfix.CANARY}
        recfix.put(self.r, "intake", 1, rec=rec)
        cards = index.build(self.r)["cards"]
        self.assertEqual(len(cards), 1)
        self.assertNotIn(recfix.CANARY, json.dumps(cards))


if __name__ == "__main__":
    unittest.main()
