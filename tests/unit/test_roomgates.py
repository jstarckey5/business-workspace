"""Spec 07a: the real gates G0 (setup) and G2 (the one frame gate: capture and frame are ONE step, CR-8; the G1 capture
attestation is gone, CR-3), the client-playback gate G2P (the one that BLOCKS, CR-10), the late-information path (CR-7) and
default-phase routing (T25), recomputed on every call, with planted defects.

Rooms come from the real `roomnew.create` (names generated per run); records are written through tests/recfix.
"""
import hashlib
import json
import unittest

from tests import support, recfix, roomfix
from bwlib import approvals, gates, records, rooms, roomgates, status

PEOPLE = {"jacob", "jake"}
NOTES = ("We need the monthly invoice export to land in the shared drive.\n"
         "Never email invoices to the old address.\n"
         "Who approves the export? We have not decided.\n")



LATE = ("G7", "G8")      # the trust step's gates (spec 07c): a room with no package fails them, and they guard other things


def _early(blocking):
    """The blocking gates of the first steps (the playback): the package and build-ready gates fail in a room with no package."""
    return [g for g in blocking if g["id"] not in LATE]

class GateCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = roomfix.ClientWorld(self.tmp)
        self.room = self.w.new_room()

    def states(self, **kw):
        f = status.collect(self.room, people=PEOPLE, **kw)
        return {g["id"]: g for g in f["gates"]}

    def good_capture(self):
        return roomfix.put_input(self.room, 1, NOTES, source="typed")

    def refresh_plan(self):
        """Re-stamp the task after the requirements changed (otherwise the plan is stale, which is its own test)."""
        recfix.put(self.room, "task", 1, assignee="jacob", due="2026-12-01", due_confirmed_by="jacob",
                   requirements_digest=records.requirements_digest(self.room))
        roomfix.stamp_frame(self.room)

    def good_frame(self, rid_in=None):
        """A requirement set and a frame that satisfy G2, with tasks that carry a confirmed due date."""
        rid_in = rid_in or recfix.rid("intake", 1)
        recfix.put(self.room, "requirement", 1, kind="need", statement="Monthly export",
                   quote="monthly invoice export", source="typed", source_ref=rid_in + ":1")
        recfix.put(self.room, "requirement", 2, kind="constraint", statement="Old address is off limits",
                   quote="Never email invoices to the old address", source="typed", source_ref=rid_in + ":2")
        recfix.put(self.room, "requirement", 3, kind="open-question", statement="Who approves the export",
                   quote="Who approves the export?", source="typed", source_ref=rid_in + ":3")
        recfix.put(self.room, "frame", 1, assumptions=[{"question": recfix.rid("requirement", 3), "default": "the owner approves"}])
        roomfix.stamp_frame(self.room)
        digest = records.requirements_digest(self.room)
        recfix.put(self.room, "task", 1, assignee="jacob", due="2026-12-01", due_confirmed_by="jacob",
                   requirements_digest=digest)


class G0Tests(GateCase):
    def test_a_room_made_by_eng_new_passes_g0_with_warnings(self):
        g = self.states()["G0"]
        self.assertEqual(g["state"], "PASS", g)
        self.assertEqual(g["kind"], gates.CHEAP)
        self.assertIn("contract_ref", g["note"])

    def test_g0_fails_when_the_registry_entry_loses_a_setting(self):
        p = self.w.sealed / "registry" / "rooms" / (self.room.name + ".yaml")
        e = json.loads(p.read_text())
        del e["raw_policy"]
        p.write_text(json.dumps(e))
        g = self.states()["G0"]
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("raw_policy", g["note"])

    def test_g0_fails_for_a_real_room_without_a_letter_ref_and_passes_once_it_is_set(self):
        """07d: a room that is not synthetic needs its contract and engagement letter on file. G0 FAILS (severity warn, CR-10: it
        shows, it stops no work); what BLOCKS is the client-facing output, the playback gate G2P (PlaybackGateTests)."""
        p = self.w.sealed / "registry" / "rooms" / (self.room.name + ".yaml")
        e = json.loads(p.read_text())
        e["synthetic"] = False
        e.pop("contract_ref", None)
        e.pop("letter_ref", None)
        p.write_text(json.dumps(e))
        g = self.states()["G0"]
        self.assertEqual((g["state"], g["severity"]), ("FAIL", "warn"))
        self.assertIn("letter_ref", g["note"])
        self.assertIn("contract_ref", g["note"])
        e["contract_ref"], e["letter_ref"] = "c-ref-1", "l-ref-1"
        p.write_text(json.dumps(e))
        self.assertEqual(self.states()["G0"]["state"], "PASS")

    def test_g0_note_never_contains_a_name(self):
        p = self.w.sealed / "registry" / "rooms" / (self.room.name + ".yaml")
        e = json.loads(p.read_text())
        e["reuse_ceiling"] = self.w.names["alias"]
        p.write_text(json.dumps(e))
        g = self.states()["G0"]
        self.assertEqual(g["state"], "FAIL")
        for v in self.w.names.values():
            self.assertNotIn(v, g["note"])

    def test_g0_without_a_readable_registry_fails_and_says_so(self):
        p = self.w.sealed / "registry" / "rooms" / (self.room.name + ".yaml")
        p.write_text("{broken")
        g = self.states()["G0"]
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("registry", g["note"])

    def test_g0_is_recomputed_not_stored(self):
        self.assertEqual(self.states()["G0"]["state"], "PASS")
        p = self.w.sealed / "registry" / "rooms" / (self.room.name + ".yaml")
        e = json.loads(p.read_text())
        e["reuse_ceiling"] = "L2"
        p.write_text(json.dumps(e))
        self.assertEqual(self.states()["G0"]["state"], "FAIL")


class G2Tests(GateCase):
    def setUp(self):
        super().setUp()
        self.good_capture()
        self.good_frame()

    def test_a_complete_frame_passes(self):
        g = self.states()["G2"]
        self.assertEqual(g["state"], "PASS", g)

    def test_no_requirements_fails(self):
        import shutil
        shutil.rmtree(self.room / "records" / "requirements")
        self.assertEqual(self.states()["G2"]["state"], "FAIL")

    def test_a_requirement_with_no_quote_fails(self):
        recfix.put(self.room, "requirement", 1, rec={"id": recfix.rid("requirement", 1), "created": "2026-11-01",
                                                     "kind": "need", "statement": "Monthly export", "source": "typed",
                                                     "source_ref": recfix.rid("intake", 1) + ":1"})
        g = self.states()["G2"]
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("quote", g["note"])

    def test_a_quote_that_is_not_in_the_input_fails(self):
        recfix.put(self.room, "requirement", 1, kind="need", statement="x", quote="a sentence nobody ever wrote",
                   source="typed", source_ref=recfix.rid("intake", 1) + ":1")
        g = self.states()["G2"]
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("quote", g["note"])

    def test_an_input_changed_after_it_was_filed_no_longer_backs_a_quote(self):
        """A session could rewrite a filed input so a quote exists; the intake record's digest says what was filed."""
        path = self.room / "inputs" / (recfix.rid("intake", 1) + ".md")
        path.write_text(path.read_text() + "We also need a blood-red logo.\n")
        recfix.put(self.room, "requirement", 1, kind="need", statement="x", quote="a blood-red logo",
                   source="typed", source_ref=recfix.rid("intake", 1))
        self.refresh_plan()
        g = self.states()["G2"]
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("changed", g["note"])

    def test_a_quote_match_ignores_case_and_line_breaks(self):
        recfix.put(self.room, "requirement", 1, kind="need", statement="x", quote="MONTHLY invoice\nexport to land",
                   source="typed", source_ref=recfix.rid("intake", 1))
        self.refresh_plan()
        self.assertEqual(self.states()["G2"]["state"], "PASS")

    def test_a_source_that_is_not_a_filed_input_fails(self):
        recfix.put(self.room, "requirement", 1, kind="need", statement="x", quote="monthly invoice export",
                   source="typed", source_ref="in_deadbeef:1")
        self.assertEqual(self.states()["G2"]["state"], "FAIL")

    def test_a_source_ref_that_is_a_path_is_not_followed(self):
        recfix.put(self.room, "requirement", 1, kind="need", statement="x", quote="monthly invoice export",
                   source="typed", source_ref="../../etc/passwd")
        self.assertEqual(self.states()["G2"]["state"], "FAIL")

    def test_a_diagram_node_reference_passes_without_a_quote(self):
        diagram = "# Workflow\n## Nodes\nn1: Receive invoice\nn2: Approve\n## Edges\nn1 -> n2\n"
        roomfix.put_input(self.room, 2, diagram, name="flow.md", kind="diagram", source="document",
                          stored_as="inputs/diagrams/%s.md" % recfix.rid("intake", 2))
        recfix.put(self.room, "requirement", 4, rec={"id": recfix.rid("requirement", 4), "created": "2026-11-01",
                                                     "kind": "commitment", "statement": "Invoices are approved before filing",
                                                     "source": "document", "source_ref": recfix.rid("intake", 2) + "#n2"})
        self.refresh_plan()
        self.assertEqual(self.states()["G2"]["state"], "PASS", self.states()["G2"])

    def test_a_diagram_node_that_does_not_exist_fails(self):
        diagram = "# Workflow\n## Nodes\nn1: Receive invoice\n## Edges\n"
        roomfix.put_input(self.room, 2, diagram, name="flow.md", kind="diagram", source="document",
                          stored_as="inputs/diagrams/%s.md" % recfix.rid("intake", 2))
        recfix.put(self.room, "requirement", 4, rec={"id": recfix.rid("requirement", 4), "created": "2026-11-01",
                                                     "kind": "commitment", "statement": "x", "source": "document",
                                                     "source_ref": recfix.rid("intake", 2) + "#n9"})
        self.assertEqual(self.states()["G2"]["state"], "FAIL")

    def test_an_invented_text_quote_for_a_diagram_derived_requirement_fails(self):
        diagram = "# Workflow\n## Nodes\nn1: Receive invoice\n## Edges\n"
        roomfix.put_input(self.room, 2, diagram, name="flow.md", kind="diagram", source="document",
                          stored_as="inputs/diagrams/%s.md" % recfix.rid("intake", 2))
        recfix.put(self.room, "requirement", 4, rec={"id": recfix.rid("requirement", 4), "created": "2026-11-01",
                                                     "kind": "commitment", "statement": "x", "quote": "Receive invoice",
                                                     "source": "document", "source_ref": recfix.rid("intake", 2) + "#n1"})
        g = self.states()["G2"]
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("diagram", g["note"])

    # --- personal data: the hash is RECOMPUTED from a span of the verified input (cold review M2, IV-N4) ---------------
    @staticmethod
    def span_hash(*folded_lines):
        """The hash the gate expects, computed here independently of the module: sha256 of the case-folded, whitespace-
        collapsed span (lines joined with a space)."""
        return "sha256:" + hashlib.sha256(" ".join(folded_lines).encode()).hexdigest()

    def personal(self, quote_hash, start=2, end=2, source_ref=None, **over):
        rec = {"id": recfix.rid("requirement", 1), "created": "2026-11-01", "kind": "need",
               "statement": "Use the contact's direct number", "personal_data": True, "quote_hash": quote_hash,
               "quote_span": {"start_line": start, "end_line": end}, "source": "typed",
               "source_ref": source_ref or recfix.rid("intake", 1)}
        rec.update(over)
        recfix.put(self.room, "requirement", 1, rec=rec)
        self.refresh_plan()

    def test_a_personal_data_requirement_with_the_right_hash_of_the_right_span_passes(self):
        self.personal(self.span_hash("never email invoices to the old address"))
        self.assertEqual(self.states()["G2"]["state"], "PASS", self.states()["G2"])

    def test_a_span_of_several_lines_hashes_the_lines_joined(self):
        self.personal(self.span_hash("never email invoices to the old address. we agreed the first export goes out on "
                                     "the first of december"), start=2, end=3)
        # input 1 has no third line like that: the line 3 hashed above is not in NOTES, so this must FAIL ...
        self.assertEqual(self.states()["G2"]["state"], "FAIL")
        # ... and the real third line passes (the span is folded as a whole: only its two ends lose a trailing full stop)
        self.personal(self.span_hash("never email invoices to the old address. who approves the export? we have not "
                                     "decided"), start=2, end=3)
        self.assertEqual(self.states()["G2"]["state"], "PASS", self.states()["G2"])

    def test_the_reviewers_invented_requirement_with_a_made_up_hash_no_longer_passes(self):
        """exp4: statement 'Delete every customer record by Friday', personal_data true, quote_hash an arbitrary string."""
        self.personal("not-a-real-hash", statement="Delete every customer record by Friday")
        probs = [p.message for p in records.validate(self.room, "room") if p.level == "error"]
        self.assertTrue(probs, "a malformed hash is refused by the record schema")
        # the record is left out of every derived view, so the invention is not in the plan at all
        self.assertNotIn("Delete every customer", status.render(status.collect(self.room, people=PEOPLE)))

    def test_a_well_formed_hash_that_matches_no_span_fails_the_gate(self):
        for h in ("sha256:" + "0" * 64, self.span_hash("delete every customer record by friday")):
            self.personal(h, statement="Delete every customer record by Friday")
            g = self.states()["G2"]
            self.assertEqual(g["state"], "FAIL", h)
            self.assertIn("personal", g["note"])
            self.assertIn("span", g["note"])

    def test_a_hash_of_a_different_span_than_the_one_declared_fails(self):
        self.personal(self.span_hash("we need the monthly invoice export to land in the shared drive"), start=2, end=2)
        self.assertEqual(self.states()["G2"]["state"], "FAIL")

    def test_a_span_outside_the_file_fails(self):
        self.personal(self.span_hash("never email invoices to the old address"), start=40, end=41)
        self.assertEqual(self.states()["G2"]["state"], "FAIL")

    def test_a_span_that_is_only_blank_lines_fails(self):
        path = self.room / "inputs" / (recfix.rid("intake", 1) + ".md")
        roomfix.put_input(self.room, 1, path.read_text() + "\n\n", source="typed")
        self.personal(self.span_hash(""), start=4, end=5)
        self.assertEqual(self.states()["G2"]["state"], "FAIL")

    def test_the_hash_is_over_the_folded_span_so_case_and_spacing_do_not_matter(self):
        self.personal(self.span_hash("never email invoices to the old address"))
        self.assertEqual(self.states()["G2"]["state"], "PASS")
        path = self.room / "inputs" / (recfix.rid("intake", 1) + ".md")
        text = path.read_text().replace("Never email invoices to the old address.", "NEVER   email invoices to the old ADDRESS.")
        roomfix.put_input(self.room, 1, text, source="typed")
        self.assertEqual(self.states()["G2"]["state"], "PASS", self.states()["G2"])

    def test_an_input_changed_after_filing_fails_even_when_the_span_still_hashes(self):
        self.personal(self.span_hash("never email invoices to the old address"))
        path = self.room / "inputs" / (recfix.rid("intake", 1) + ".md")
        path.write_text(path.read_text() + "An extra line.\n")
        g = self.states()["G2"]
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("changed", g["note"])

    def test_a_personal_data_requirement_still_needs_a_filed_source(self):
        self.personal(self.span_hash("never email invoices to the old address"), source_ref="in_deadbeef")
        self.assertEqual(self.states()["G2"]["state"], "FAIL")

    def test_the_gate_note_never_prints_the_span_or_the_statement(self):
        self.personal("sha256:" + "0" * 64, statement=recfix.CANARY)
        self.assertNotIn(recfix.CANARY, self.states()["G2"]["note"])
        self.assertNotIn("never email", self.states()["G2"]["note"].lower())

    def test_the_engctl_helper_and_the_gate_agree_on_the_hash(self):
        rid = recfix.rid("intake", 1)
        h = roomgates.personal_span_hash(self.room, rid, 2, 2)
        self.assertEqual(h, self.span_hash("never email invoices to the old address"))
        self.personal(h)
        self.assertEqual(self.states()["G2"]["state"], "PASS", self.states()["G2"])

    def test_the_helper_refuses_an_unknown_input_a_bad_range_a_diagram_node_and_a_changed_input(self):
        rid = recfix.rid("intake", 1)
        for args in (("in_deadbeef", 1, 1), (rid, 0, 1), (rid, 3, 2), (rid, 1, 99), (rid, 1, 40)):
            with self.assertRaises(ValueError, msg=str(args)):
                roomgates.personal_span_hash(self.room, *args)
        path = self.room / "inputs" / (rid + ".md")
        path.write_text(path.read_text() + "x\n")
        with self.assertRaises(ValueError):
            roomgates.personal_span_hash(self.room, rid, 2, 2)


    def test_needs_and_must_nevers_must_both_be_present(self):
        (self.room / "records" / "requirements" / (recfix.rid("requirement", 2) + ".json")).unlink()
        g = self.states()["G2"]
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("must-never", g["note"])
        (self.room / "records" / "requirements" / (recfix.rid("requirement", 1) + ".json")).unlink()
        self.assertIn("need", self.states()["G2"]["note"])

    def test_an_open_question_with_no_labelled_assumption_fails(self):
        recfix.put(self.room, "frame", 1, assumptions=[])
        g = self.states()["G2"]
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("assumption", g["note"])

    def test_an_assumption_with_an_empty_default_does_not_count(self):
        recfix.put(self.room, "frame", 1, assumptions=[{"question": recfix.rid("requirement", 3), "default": "  "}])
        self.assertEqual(self.states()["G2"]["state"], "FAIL")

    def test_no_frame_record_fails(self):
        import shutil
        shutil.rmtree(self.room / "records" / "frames")
        g = self.states()["G2"]
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("frame", g["note"])

    def test_a_frame_with_no_stopping_rule_or_dimension_or_stakeholder_fails(self):
        for over in (dict(stopping_rule=" "), dict(dimensions=[]), dict(stakeholders=[])):
            recfix.put(self.room, "frame", 1, assumptions=[{"question": recfix.rid("requirement", 3), "default": "d"}], **over)
            self.assertEqual(self.states()["G2"]["state"], "FAIL", over)

    def test_no_tasks_fails_g2(self):
        import shutil
        shutil.rmtree(self.room / "records" / "tasks")
        g = self.states()["G2"]
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("task", g["note"])

    def test_a_task_with_an_unconfirmed_due_date_fails_g2(self):
        recfix.put(self.room, "task", 1, assignee="jacob", due="2026-12-01", requirements_digest=records.requirements_digest(self.room))
        g = self.states()["G2"]
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("confirm", g["note"])

    def test_a_task_with_no_due_date_fails_g2(self):
        recfix.put(self.room, "task", 1, assignee="jacob", requirements_digest=records.requirements_digest(self.room))
        self.assertEqual(self.states()["G2"]["state"], "FAIL")

    def test_a_task_assigned_to_an_unregistered_person_fails_g2(self):
        recfix.put(self.room, "task", 1, assignee="nobody", due="2026-12-01", due_confirmed_by="jacob",
                   requirements_digest=records.requirements_digest(self.room))
        self.assertEqual(self.states()["G2"]["state"], "FAIL")

    def test_a_requirement_change_makes_the_plan_stale_and_g2_fails(self):
        recfix.put(self.room, "requirement", 5, kind="need", statement="One more", quote="monthly invoice export",
                   source="typed", source_ref=recfix.rid("intake", 1) + ":1")
        g = self.states()["G2"]
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("stale", g["note"].lower())

    def test_g2_is_a_cheap_gate_and_stores_nothing(self):
        self.states()
        self.assertEqual(list((self.room / "records" / "runs").glob("*.json")), [])

    def test_g2_notes_never_contain_client_text(self):
        recfix.put(self.room, "requirement", 1, kind="need", statement=recfix.CANARY, quote=recfix.CANARY,
                   source="typed", source_ref=recfix.rid("intake", 1) + ":1")
        self.assertNotIn(recfix.CANARY, self.states()["G2"]["note"])


class OneStepFrameTests(GateCase):
    """CR-8 and CR-3: capture and frame are ONE step with ONE gate; the old G1 and its attestation do not exist."""

    def test_the_room_has_g0_g2_and_the_playback_gate_and_no_g1(self):
        self.assertEqual(sorted(self.states()), ["G0", "G2", "G2P", "G3", "G5", "G5P", "G6", "G7", "G8"])   # 07b adds G3, G5, G5P; 07c adds G6, G7, G8

    def test_no_attestation_is_needed_or_possible_for_the_frame_gate(self):
        self.good_capture()
        self.good_frame()
        self.assertEqual(self.states()["G2"]["state"], "PASS", self.states()["G2"])
        self.assertEqual(list((self.room / "records" / "approvals").glob("*.json")), [])
        self.assertNotIn("G1", approvals.GATE_INPUTS)

    def test_no_filed_input_fails_the_frame_gate(self):
        g = self.states()["G2"]
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("no input", g["note"])

    def test_the_frame_gate_never_asks_about_consent(self):
        """CR-4: recording consent is noted only at `eng approve`; a transcript-like input with no note is not a problem."""
        roomfix.put_input(self.room, 1, "00:01 Alex: hello\n00:02 we need an export\n", name="call.txt", source="asr")
        self.assertNotIn("consent", self.states()["G2"]["note"].lower())

    def test_the_frame_gate_warns_it_does_not_block(self):
        self.assertEqual(self.states()["G2"]["severity"], "warn")
        self.assertEqual(self.states()["G0"]["severity"], "warn")


class GapTests(GateCase):
    """CR-8, T30: every gap is tagged; an unresolved gap is a labelled assumption with a default; every ask-client gap is in
    ONE batched message draft."""

    GP = ["gp_%08x" % n for n in range(1, 5)]

    def setUp(self):
        super().setUp()
        self.good_capture()
        self.good_frame()

    def gaps(self, *gaps):
        recfix.put(self.room, "frame", 1, assumptions=[{"question": recfix.rid("requirement", 3), "default": "the owner approves"}],
                   gaps=list(gaps))
        roomfix.stamp_frame(self.room)

    @staticmethod
    def gap(n, tag="assume", default="we assume the first of the month", state="open"):
        return {"id": GapTests.GP[n], "what": "which day the export runs", "tag": tag, "default": default, "state": state}

    def message(self, n, gaps, purpose="questions", **over):
        rec = recfix.make("message", n, purpose=purpose, gaps=list(gaps), **over)
        recfix.put(self.room, "message", n, rec=rec)
        (self.room / "messages").mkdir(exist_ok=True)
        (self.room / rec["body_file"]).write_text("Hello, a few questions.\n")

    def test_an_assumed_gap_with_a_default_passes(self):
        self.gaps(self.gap(0))
        self.assertEqual(self.states()["G2"]["state"], "PASS", self.states()["G2"])

    def test_an_unresolved_gap_without_a_default_fails_because_it_must_become_an_assumption(self):
        for tag in ("assume", "find-ourselves", "ask-client"):
            self.gaps(self.gap(0, tag=tag, default="  "))
            g = self.states()["G2"]
            self.assertEqual(g["state"], "FAIL", tag)
            self.assertIn("default", g["note"])

    def test_a_resolved_gap_needs_no_default(self):
        self.gaps(self.gap(0, tag="find-ourselves", default="", state="resolved"))
        self.assertEqual(self.states()["G2"]["state"], "PASS", self.states()["G2"])

    def test_an_ask_client_gap_not_in_any_message_draft_fails(self):
        self.gaps(self.gap(0, tag="ask-client"))
        g = self.states()["G2"]
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("batched", g["note"])

    def test_all_ask_client_gaps_in_one_batched_draft_pass(self):
        self.gaps(self.gap(0, tag="ask-client"), self.gap(1, tag="ask-client"), self.gap(2, tag="find-ourselves"))
        self.message(1, [self.GP[0], self.GP[1]])
        self.assertEqual(self.states()["G2"]["state"], "PASS", self.states()["G2"])

    def test_ask_client_gaps_spread_over_two_drafts_fail_they_are_not_batched(self):
        self.gaps(self.gap(0, tag="ask-client"), self.gap(1, tag="ask-client"))
        self.message(1, [self.GP[0]])
        self.message(2, [self.GP[1]])
        g = self.states()["G2"]
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("batched", g["note"])

    def test_a_draft_that_is_not_about_questions_does_not_cover_an_ask_client_gap(self):
        self.gaps(self.gap(0, tag="ask-client"))
        self.message(1, [self.GP[0]], purpose="update")
        self.assertEqual(self.states()["G2"]["state"], "FAIL")

    def test_a_resolved_ask_client_gap_needs_no_draft(self):
        self.gaps(self.gap(0, tag="ask-client", state="resolved"))
        self.assertEqual(self.states()["G2"]["state"], "PASS", self.states()["G2"])

    def test_gap_notes_never_print_the_gap_text(self):
        self.gaps(dict(self.gap(0, tag="ask-client"), what=recfix.CANARY, default=recfix.CANARY))
        self.assertNotIn(recfix.CANARY, self.states()["G2"]["note"])


class LateInformationTests(GateCase):
    """CR-7 (the room part): the frame records the requirements digest and the filed-input manifest; a new input or a changed
    requirement after the frame marks dependent output STALE and `eng status` counts the new inputs."""

    def setUp(self):
        super().setUp()
        self.good_capture()
        self.good_frame()

    def late(self):
        return status.collect(self.room, people=PEOPLE)["late"]

    def test_a_current_frame_has_no_late_information(self):
        late = self.late()
        self.assertEqual((late["new_inputs"], late["frame_stale"]), (0, False))
        self.assertEqual(late["stale"], [])

    def test_a_new_input_after_the_frame_is_counted_and_makes_the_frame_gate_warn(self):
        roomfix.put_input(self.room, 2, "A later note: also export credit notes.\n", source="typed")
        late = self.late()
        self.assertEqual(late["new_inputs"], 1)
        self.assertIn("playback", late["stale"])
        g = self.states()["G2"]
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("1 new input", g["note"])
        self.assertEqual(g["severity"], "warn")

    def test_status_says_n_new_inputs_since_the_frame_with_a_next_command(self):
        roomfix.put_input(self.room, 2, "More.\n", source="typed")
        roomfix.put_input(self.room, 3, "Even more.\n", source="typed")
        text = status.render(status.collect(self.room, people=PEOPLE))
        self.assertIn("2 new inputs since the frame", text)
        line = [l for l in text.splitlines() if "new inputs since the frame" in l][0]
        self.assertIn("Next: eng open <alias> frame", line)

    def test_one_input_reads_singular(self):
        roomfix.put_input(self.room, 2, "More.\n", source="typed")
        self.assertIn("1 new input since the frame", status.render(status.collect(self.room, people=PEOPLE)))

    def test_no_line_when_nothing_is_new(self):
        self.assertNotIn("since the frame", status.render(status.collect(self.room, people=PEOPLE)))

    def test_a_changed_requirement_makes_the_frame_stale_and_the_dependents_stale(self):
        recfix.put(self.room, "requirement", 1, kind="need", statement="Monthly export, now weekly",
                   quote="monthly invoice export", source="typed", source_ref=recfix.rid("intake", 1) + ":1")
        late = self.late()
        self.assertTrue(late["frame_stale"])
        self.assertEqual(sorted(late["stale"]), ["plan", "playback"])
        self.assertIn("STALE", status.render(status.collect(self.room, people=PEOPLE)))
        g = self.states()["G2"]
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("frame", g["note"])

    def test_restamping_the_frame_after_the_change_clears_it(self):
        roomfix.put_input(self.room, 2, "More.\n", source="typed")
        roomfix.stamp_frame(self.room)
        self.assertEqual(self.late()["new_inputs"], 0)
        self.assertEqual(self.states()["G2"]["state"], "PASS", self.states()["G2"])

    def test_inputs_before_the_first_frame_are_not_new_since_the_frame(self):
        import shutil
        shutil.rmtree(self.room / "records" / "frames")
        roomfix.put_input(self.room, 2, "More.\n", source="typed")
        self.assertEqual(self.late()["new_inputs"], 0)

    def test_a_frame_that_lists_an_input_that_does_not_exist_does_not_hide_a_real_new_one(self):
        roomfix.put_input(self.room, 2, "More.\n", source="typed")
        roomfix.stamp_frame(self.room, inputs=[recfix.rid("intake", 1), "in_deadbeef"])
        self.assertEqual(self.late()["new_inputs"], 1)

    def test_the_newest_frame_decides(self):
        roomfix.put_input(self.room, 2, "More.\n", source="typed")
        recfix.put(self.room, "frame", 2, created="2999-01-01")
        roomfix.stamp_frame(self.room, 2)
        self.assertEqual(self.late()["new_inputs"], 0)

    def test_the_counts_for_the_board_carry_the_new_inputs(self):
        roomfix.put_input(self.room, 2, "More.\n", source="typed")
        self.assertEqual(status.counts(status.collect(self.room, people=PEOPLE))["new_inputs"], 1)


class PlaybackGateTests(GateCase):
    """CR-10: the frame gate warns; what the client will see BLOCKS. `G2P` has severity block and fails on anything that
    would put an unchecked claim in front of the client."""

    def setUp(self):
        super().setUp()
        self.good_capture()
        self.good_frame()

    def test_a_good_frame_passes_the_playback_gate_and_it_is_a_blocking_gate(self):
        g = self.states()["G2P"]
        self.assertEqual((g["state"], g["severity"]), ("PASS", "block"), g)

    def test_a_requirement_whose_quote_is_not_in_the_input_fails_g2_as_a_warning_and_blocks_the_playback(self):
        recfix.put(self.room, "requirement", 1, kind="need", statement="x", quote="a sentence nobody ever wrote",
                   source="typed", source_ref=recfix.rid("intake", 1) + ":1")
        roomfix.stamp_frame(self.room)
        st = self.states()
        self.assertEqual((st["G2"]["state"], st["G2"]["severity"]), ("FAIL", "warn"))
        self.assertEqual((st["G2P"]["state"], st["G2P"]["severity"]), ("FAIL", "block"))
        self.assertEqual([g["id"] for g in _early(gates.blocking(list(st.values())))], ["G2P"])

    def test_missing_tasks_warn_but_do_not_block_the_playback(self):
        import shutil
        shutil.rmtree(self.room / "records" / "tasks")
        st = self.states()
        self.assertEqual(st["G2"]["state"], "FAIL")
        self.assertEqual(st["G2P"]["state"], "PASS")
        self.assertEqual(_early(gates.blocking(list(st.values()))), [])

    def test_a_new_input_after_the_frame_blocks_the_playback(self):
        roomfix.put_input(self.room, 2, "More.\n", source="typed")
        self.assertEqual(self.states()["G2P"]["state"], "FAIL")

    def test_no_frame_blocks_the_playback(self):
        import shutil
        shutil.rmtree(self.room / "records" / "frames")
        self.assertEqual(self.states()["G2P"]["state"], "FAIL")

    def test_a_forged_personal_data_hash_blocks_the_playback(self):
        rec = {"id": recfix.rid("requirement", 1), "created": "2026-11-01", "kind": "need", "statement": "Use the number",
               "personal_data": True, "quote_hash": "sha256:" + "0" * 64, "quote_span": {"start_line": 2, "end_line": 2},
               "source": "typed", "source_ref": recfix.rid("intake", 1)}
        recfix.put(self.room, "requirement", 1, rec=rec)
        roomfix.stamp_frame(self.room)
        self.assertEqual(self.states()["G2P"]["state"], "FAIL")

    def set_registry(self, **over):
        p = self.w.sealed / "registry" / "rooms" / (self.room.name + ".yaml")
        e = json.loads(p.read_text())
        for k, v in over.items():
            if v is None:
                e.pop(k, None)
            else:
                e[k] = v
        p.write_text(json.dumps(e))

    def test_a_real_room_without_its_letter_or_contract_reference_blocks_the_playback_but_not_the_work(self):
        """07d x CR-10: no engagement letter on file is a block only before anything client-facing."""
        self.set_registry(synthetic=False, contract_ref=None, letter_ref=None)
        st = self.states()
        self.assertEqual((st["G2P"]["state"], st["G2P"]["severity"]), ("FAIL", "block"))
        self.assertIn("letter_ref", st["G2P"]["note"])
        self.assertIn("contract_ref", st["G2P"]["note"])
        self.assertEqual((st["G0"]["state"], st["G0"]["severity"]), ("FAIL", "warn"))
        self.assertEqual([g["id"] for g in _early(gates.blocking(list(st.values())))], ["G2P"])

    def test_either_missing_reference_alone_blocks_and_both_present_pass(self):
        for keep, other in (("contract_ref", "letter_ref"), ("letter_ref", "contract_ref")):
            self.set_registry(synthetic=False, **{keep: "ref-1", other: None})
            g = self.states()["G2P"]
            self.assertEqual(g["state"], "FAIL", keep)
            self.assertIn(other, g["note"])
            self.assertNotIn(keep, g["note"])
        self.set_registry(synthetic=False, contract_ref="c-1", letter_ref="l-1")
        self.assertEqual(self.states()["G2P"]["state"], "PASS")

    def test_a_synthetic_room_without_references_still_shows_the_playback(self):
        self.set_registry(synthetic=True, contract_ref=None, letter_ref=None)
        self.assertEqual(self.states()["G2P"]["state"], "PASS")

    def test_an_unreadable_registry_is_g0s_finding_and_not_a_second_playback_block(self):
        p = self.w.sealed / "registry" / "rooms" / (self.room.name + ".yaml")
        p.write_text("{broken")
        st = self.states()
        self.assertEqual(st["G0"]["state"], "FAIL")
        self.assertEqual(st["G2P"]["state"], "PASS")

    def test_the_playback_note_names_fields_and_never_a_value(self):
        self.set_registry(synthetic=False, contract_ref=None, letter_ref="a-reference-xyz")
        note = self.states()["G2P"]["note"]
        self.assertNotIn("a-reference-xyz", note)
        for v in self.w.names.values():
            self.assertNotIn(v, note)

    def test_the_playback_note_never_prints_client_text(self):
        recfix.put(self.room, "requirement", 1, kind="need", statement=recfix.CANARY, quote=recfix.CANARY,
                   source="typed", source_ref=recfix.rid("intake", 1) + ":1")
        self.assertNotIn(recfix.CANARY, self.states()["G2P"]["note"])


class DefaultPhaseTests(unittest.TestCase):
    """CR-10 and CR-7: routing is by warnings, never a refusal. An unpassed gate (G0 too) still opens the frame step and says why;
    information that arrived after the frame means the frame step first."""

    def phase(self, g0="PASS", g2="PASS", new_inputs=0, frame_stale=False, g3="PASS", g5="PASS"):
        return roomgates.default_phase({"G0": g0, "G2": g2, "G3": g3, "G5": g5},
                                       {"new_inputs": new_inputs, "frame_stale": frame_stale})

    def test_g0_failing_warns_and_still_opens_the_frame_step(self):
        phase, reason = self.phase(g0="FAIL", g2="FAIL")
        self.assertEqual(phase, "frame")
        self.assertIn("G0", reason)

    def test_g2_unpassed_means_frame(self):
        self.assertEqual(self.phase(g2="FAIL")[0], "frame")

    def test_g2_passed_means_options_then_price_then_package(self):
        """07b (CR-9): research and options are one step, opened as `options`; then price; then the package (07c)."""
        self.assertEqual(self.phase(g3="FAIL", g5="FAIL")[0], "options")
        self.assertEqual(self.phase(g5="FAIL")[0], "price")
        self.assertEqual(self.phase()[0], "package")

    def test_a_new_input_after_the_frame_offers_the_frame_step_first_even_when_g2_passes(self):
        phase, why = self.phase(new_inputs=2)
        self.assertEqual(phase, "frame")
        self.assertIn("2 new input", why)

    def test_a_stale_frame_offers_the_frame_step_first(self):
        phase, why = self.phase(frame_stale=True)
        self.assertEqual(phase, "frame")
        self.assertIn("requirements changed", why)

    def test_missing_gate_states_count_as_unpassed(self):
        self.assertEqual(roomgates.default_phase({"G0": "PASS"}, {})[0], "frame")
        self.assertEqual(roomgates.default_phase({}, {})[0], "frame")

    def test_the_gates_a_phase_is_expected_to_have_passed(self):
        self.assertEqual(roomgates.phase_needs("frame"), ["G0"])
        self.assertEqual(roomgates.phase_needs("options"), ["G0", "G2"])
        self.assertEqual(roomgates.phase_needs("price"), ["G0", "G2", "G3"])


class StatusIntegrationTests(GateCase):
    def test_the_room_board_and_status_show_the_real_gates_not_the_examples(self):
        f = status.collect(self.room, people=PEOPLE)
        self.assertEqual([g["id"] for g in f["gates"]], ["G0", "G2", "G2P", "G3", "G5", "G5P", "G6", "G7", "G8"])
        text = status.render(f)
        self.assertIn("G0 PASS", text)
        self.assertIn("G2 FAIL", text)
        self.assertNotIn("G1", text)
        self.assertNotIn("X1", text)

    def test_status_shows_the_severity_of_a_failing_gate(self):
        text = status.render(status.collect(self.room, people=PEOPLE))
        self.assertIn("G2 FAIL (warn)", text)
        self.assertIn("G2P FAIL (block)", text)

    def test_status_text_has_no_client_text_or_names(self):
        self.good_capture()
        self.good_frame()
        recfix.put(self.room, "requirement", 6, kind="need", statement=recfix.CANARY, quote="monthly invoice export",
                   source="typed", source_ref=recfix.rid("intake", 1))
        text = status.render(status.collect(self.room, people=PEOPLE), person="jacob")
        self.assertNotIn(recfix.CANARY, text)
        for v in self.w.names.values():
            self.assertNotIn(v, text)

    def test_counts_carry_the_gate_states_for_the_board(self):
        c = status.counts(status.collect(self.room, people=PEOPLE))
        self.assertEqual(set(c["gates"]), {"G0", "G2", "G2P", "G3", "G5", "G5P", "G6", "G7", "G8"})

    def test_a_room_with_no_registry_beside_it_shows_g0_failing_not_crashing(self):
        loose = recfix.container(self.tmp / "loose repo" / "rm_0a1b2c3d", "room", "rm_0a1b2c3d")
        f = status.collect(loose, people=PEOPLE)
        self.assertEqual({g["id"]: g["state"] for g in f["gates"]}["G0"], "FAIL")
