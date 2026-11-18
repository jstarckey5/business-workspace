"""Spec 07a: the room's record types: `frame` (the frame playbook's structured output, with tagged gaps and the digests it was
built from), `message` (a draft client message, CR-17), `meeting-prep` as an ordinary note with no consent role (CR-4) and the
light intake record (no capture or consent fields). Synthetic only."""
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

    def test_the_room_wall_lets_a_session_write_frames_messages_and_prep_notes_but_not_approvals(self):
        dirs = policy.human_act_dirs("room")
        for d in ("records/frames", "messages", "records/meeting-prep"):
            self.assertNotIn(d, dirs)
        self.assertIn("records/approvals", dirs)
        self.assertIn("records/runs", dirs)

    def test_a_frame_needs_its_gaps_manifest_and_digest(self):
        base = recfix.make("frame", 1)
        for f in ("gaps", "inputs", "requirements_digest"):
            recfix.put(self.r, "frame", 1, rec={k: v for k, v in base.items() if k != f})
            self.assertTrue(self.problems(), f)

    def test_the_digest_and_the_manifest_have_a_closed_shape(self):
        for over in (dict(requirements_digest="nope"), dict(requirements_digest="sha256:" + "A" * 64),
                     dict(inputs=["not an id"]), dict(inputs="in_00000001")):
            recfix.put(self.r, "frame", 1, **over)
            self.assertTrue(self.problems(), over)
        recfix.put(self.r, "frame", 1, inputs=["in_00000001"], requirements_digest="sha256:" + "a" * 64)
        self.assertEqual(self.problems(), [])

    def test_a_manifest_that_lists_an_unfiled_input_is_a_warning(self):
        recfix.put(self.r, "frame", 1, inputs=["in_000000aa"])
        self.assertTrue(any("manifest" in w.message for w in self.problems("warn")))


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


class GapRecordTests(support.TempCase):
    """CR-8: every gap is tagged from a closed vocabulary, has an opaque id, a default and a state."""

    def setUp(self):
        super().setUp()
        self.r = recfix.container(self.tmp / "clients" / "rm_0a1b2c3d", "room", "rm_0a1b2c3d")

    def gap(self, **over):
        g = {"id": "gp_00000001", "what": "who approves invoices", "tag": "ask-client", "default": "the finance lead",
             "state": "open"}
        g.update(over)
        return g

    def errs(self, *gaps):
        recfix.put(self.r, "frame", 1, gaps=list(gaps))
        return [p for p in records.validate(self.r, "room") if p.level == "error"]

    def test_the_three_tags_validate(self):
        for i, tag in enumerate(("ask-client", "find-ourselves", "assume"), 1):
            self.assertEqual(self.errs(self.gap(id="gp_%08x" % i, tag=tag)), [], tag)

    def test_an_untagged_or_wrongly_tagged_gap_is_refused(self):
        for bad in ("", "ask", "ASK-CLIENT", "maybe"):
            self.assertTrue(self.errs(self.gap(tag=bad)), bad)
        g = self.gap()
        del g["tag"]
        self.assertTrue(self.errs(g))

    def test_state_is_open_or_resolved(self):
        self.assertEqual(self.errs(self.gap(state="resolved")), [])
        self.assertTrue(self.errs(self.gap(state="done")))

    def test_the_id_is_an_opaque_gp_id_and_two_gaps_may_not_share_one(self):
        self.assertTrue(self.errs(self.gap(id="gap-1")))
        self.assertTrue(self.errs(self.gap(), self.gap()))

    def test_a_gap_has_exactly_these_fields(self):
        self.assertTrue(self.errs(dict(self.gap(), note="x")))
        g = self.gap()
        del g["default"]
        self.assertTrue(self.errs(g))


class MessageRecordTests(support.TempCase):
    """CR-17, T31a: a draft client message at any step has typed fields only, and no session can mark it sent."""

    def setUp(self):
        super().setUp()
        self.r = recfix.container(self.tmp / "clients" / "rm_0a1b2c3d", "room", "rm_0a1b2c3d")

    def put(self, n=1, with_body=True, **over):
        recfix.put(self.r, "message", n, **over)
        if with_body:
            (self.r / "messages").mkdir(exist_ok=True)
            (self.r / "messages" / (recfix.rid("message", n) + ".md")).write_text("Hello.\n")
        return [p for p in records.validate(self.r, "room") if p.level == "error"]

    def test_the_type_is_a_plain_room_record_in_messages_with_a_body_file(self):
        spec = records.TYPES["message"]
        self.assertEqual((spec["kinds"], spec["human_act"], spec["dir"], spec["prefix"]), (("room",), False, "messages", "ms"))
        self.assertEqual(self.put(), [])

    def test_a_draft_may_be_written_at_any_step(self):
        for step in ("frame", "research", "options", "price", "attack", "package", "implement", "support", "retro"):
            self.assertEqual(self.put(step=step), [], step)
        self.assertTrue(self.put(step="whenever"))

    def test_purpose_is_a_closed_vocabulary(self):
        for purpose in ("questions", "update", "logistics", "other"):
            self.assertEqual(self.put(purpose=purpose), [], purpose)
        self.assertTrue(self.put(purpose="marketing"))

    def test_a_session_can_never_write_state_sent(self):
        for state in ("draft", "reviewed"):
            self.assertEqual(self.put(state=state), [], state)
        for state in ("sent", "delivered", "Sent", ""):
            self.assertTrue(self.put(state=state), state)

    def test_no_free_text_field_exists_on_the_record(self):
        self.assertTrue(self.put(subject="a free-text subject"))
        self.assertTrue(self.put(body="the whole text in the record"))

    def test_the_body_file_must_be_this_records_own_markdown_file_under_messages(self):
        for bad in ("messages/ms_00000002.md", "../x.md", "drafts/ms_00000001.md", "messages/ms_00000001.txt",
                    "messages/ms_00000001.md\n", "/etc/passwd"):
            self.assertTrue(self.put(body_file=bad), bad)

    def test_a_missing_body_is_a_warning_not_an_error(self):
        self.assertEqual(self.put(with_body=False), [])
        self.assertTrue(any("no body" in p.message for p in records.validate(self.r, "room") if p.level == "warn"))

    def test_gaps_it_names_must_exist_in_a_frame(self):
        self.assertTrue(self.put(gaps=["gp_000000aa"]))
        recfix.put(self.r, "frame", 1, gaps=[{"id": "gp_000000aa", "what": "w", "tag": "ask-client", "default": "d",
                                              "state": "open"}])
        self.assertEqual(self.put(gaps=["gp_000000aa"]), [])
        self.assertTrue(self.put(gaps=["not an id"]))

    def test_the_card_is_typed_only(self):
        self.put(purpose="questions")
        recfix.put(self.r, "message", 2)
        cards = [c for c in index.build(self.r)["cards"] if c["atomic"] == "message"]
        self.assertEqual(len(cards), 2)
        self.assertIn("Message: questions for frame", cards[0]["summary"] + cards[1]["summary"])
        self.assertNotIn("Hello", json.dumps(cards))

    def test_the_message_directory_is_session_writable_not_human_act(self):
        self.assertNotIn("messages", policy.human_act_dirs("room"))


class MeetingPrepIsAnOrdinaryNoteTests(support.TempCase):
    """CR-4: meeting-prep keeps no consent role. It is an ordinary record any session may write, and nothing reads it for a gate."""

    def setUp(self):
        super().setUp()
        self.r = recfix.container(self.tmp / "clients" / "rm_0a1b2c3d", "room", "rm_0a1b2c3d")

    def test_it_is_not_a_human_act_type_and_has_no_provenance_verb(self):
        spec = records.TYPES["meeting-prep"]
        self.assertFalse(spec["human_act"])
        self.assertNotIn("verbs", spec)

    def test_a_session_may_allocate_one_through_engctl(self):
        from bwlib import engctl
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            engctl.cmd_new_id(["meeting-prep"], str(self.r))
        self.assertRegex(buf.getvalue().strip(), r"^mp_[0-9a-f]{8}$")

    def test_a_plain_note_validates_without_provenance(self):
        recfix.put(self.r, "meeting-prep", 1)
        self.assertEqual(records.validate(self.r, "room"), [])

    def test_the_consent_fields_are_gone_from_the_schema(self):
        for f, v in (("consent_line", "x"), ("notice_written", True), ("notice_spoken_logged", True),
                     ("auto_capture_off", True), ("objection_handling", "x"), ("recording_declined", True),
                     ("provenance", {"verb": "eng intake --prep", "person": "jacob", "at": "2026-11-01T10:00:00Z"})):
            recfix.put(self.r, "meeting-prep", 1, **{f: v})
            self.assertTrue([p for p in records.validate(self.r, "room") if p.level == "error"], f)


class LightIntakeRecordTests(support.TempCase):
    """CR-4: the intake record is light: provenance only. No capture, consent or capture-outcome fields or kinds."""

    def setUp(self):
        super().setUp()
        self.r = recfix.container(self.tmp / "clients" / "rm_0a1b2c3d", "room", "rm_0a1b2c3d")

    def errs(self):
        return [p for p in records.validate(self.r, "room") if p.level == "error"]

    def test_meeting_and_source_still_validate_as_plain_provenance(self):
        recfix.put(self.r, "intake", 1, meeting="kickoff", source="asr")
        self.assertEqual(self.errs(), [])

    def test_the_consent_flow_fields_are_refused(self):
        for over in (dict(capture="transcript"), dict(consent_line="Alex agreed"),
                     dict(consent_prep=recfix.rid("meeting-prep", 1))):
            recfix.put(self.r, "intake", 1, **over)
            self.assertTrue(self.errs(), over)

    def test_the_capture_outcome_kinds_are_gone(self):
        for kind in ("none", "failed"):
            rec = {"id": recfix.rid("intake", 1), "created": "2026-11-01", "person": "jacob", "kind": kind, "meeting": "kickoff"}
            recfix.put(self.r, "intake", 1, rec=rec)
            self.assertTrue(self.errs(), kind)

    def test_source_is_a_closed_vocabulary(self):
        recfix.put(self.r, "intake", 1, source="oral")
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

    def test_the_card_for_an_input_is_typed_and_never_carries_the_meeting_label(self):
        recfix.put(self.r, "intake", 1, meeting=recfix.CANARY)
        cards = index.build(self.r)["cards"]
        self.assertEqual(len(cards), 1)
        self.assertNotIn(recfix.CANARY, json.dumps(cards))


if __name__ == "__main__":
    unittest.main()
