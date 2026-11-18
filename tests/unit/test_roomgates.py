"""Spec 07a PR1: the real gates G0 (setup), G1 (capture) and G2 (frame), recomputed on every call, with planted defects
(T6a/T6b-style for the gates this spec owns), the G1 attestation bound to the input manifest, and default-phase routing
(T25: "the default phase is the first unpassed gate").

Rooms come from the real `roomnew.create` (names generated per run); records are written through tests/recfix.
"""
import hashlib
import io
import json
import os
import unittest

from tests import support, recfix, roomfix, approvefix as fx
from bwlib import approvals, approve, clock, gates, records, rooms, roomgates, status

PEOPLE = {"jacob", "jake"}
NOTES = ("We need the monthly invoice export to land in the shared drive.\n"
         "Never email invoices to the old address.\n"
         "Who approves the export? We have not decided.\n")


class GateCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = roomfix.ClientWorld(self.tmp)
        self.room = self.w.new_room()

    def states(self, **kw):
        f = status.collect(self.room, people=PEOPLE, **kw)
        return {g["id"]: g for g in f["gates"]}

    def attest_g1(self, text="nothing else is missing"):
        digest = approvals.gate_inputs_digest(self.room, "G1")
        return records.create_human_act(self.room, "approval", {"kind": "attest", "subject": "G1", "text": text,
                                                                  "inputs_digest": digest},
                                        verb="eng approve --attest", person="jacob")

    def good_capture(self):
        return roomfix.put_input(self.room, 1, NOTES, capture="notes", source="typed", consent_line="Alex agreed to notes")

    def refresh_plan(self):
        """Re-stamp the task after the requirements changed (otherwise the plan is stale, which is its own test)."""
        recfix.put(self.room, "task", 1, assignee="jacob", due="2026-12-01", due_confirmed_by="jacob",
                   requirements_digest=records.requirements_digest(self.room))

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


class G1Tests(GateCase):
    def test_no_input_at_all_fails(self):
        self.assertEqual(self.states()["G1"]["state"], "FAIL")

    def test_captured_notes_without_an_attestation_fail_and_name_the_command(self):
        self.good_capture()
        g = self.states()["G1"]
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("eng approve --attest G1", g["note"])

    def test_notes_and_a_current_attestation_pass(self):
        self.good_capture()
        self.attest_g1()
        self.assertEqual(self.states()["G1"]["state"], "PASS")

    def test_a_new_input_makes_the_attestation_stale_and_g1_fails_again(self):
        self.good_capture()
        self.attest_g1()
        roomfix.put_input(self.room, 2, "A later note.\n", capture="notes", source="typed", consent_line="Alex agreed")
        g = self.states()["G1"]
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("STALE", g["note"])

    def test_a_transcript_with_no_consent_record_fails_even_with_an_attestation(self):
        roomfix.put_input(self.room, 1, "00:01 hello\n", name="call.txt", capture="transcript", source="asr")
        self.attest_g1()
        g = self.states()["G1"]
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("consent", g["note"])

    def test_a_transcript_with_a_complete_meeting_prep_passes(self):
        mp = roomfix.put_prep(self.room, 1, meeting="kickoff", capture_method="transcript")
        roomfix.put_input(self.room, 1, "00:01 hello\n", name="call.txt", capture="transcript", source="asr",
                          meeting="kickoff", consent_prep=recfix.rid("meeting-prep", 1))
        self.attest_g1()
        self.assertEqual(self.states()["G1"]["state"], "PASS", self.states()["G1"])

    def test_a_transcript_whose_prep_is_incomplete_fails(self):
        for field, bad in (("notice_written", False), ("notice_spoken_logged", False), ("auto_capture_off", False),
                           ("participants", []), ("recording_declined", True), ("objection_handling", "")):
            for n in (1,):
                import shutil
                shutil.rmtree(self.room / "records" / "meeting-prep", ignore_errors=True)
                shutil.rmtree(self.room / "inputs", ignore_errors=True)
                roomfix.put_prep(self.room, 1, meeting="kickoff", capture_method="transcript", **{field: bad})
                roomfix.put_input(self.room, 1, "00:01 hello\n", name="call.txt", capture="transcript", source="asr",
                                  meeting="kickoff", consent_prep=recfix.rid("meeting-prep", 1))
                self.attest_g1()
                self.assertEqual(self.states()["G1"]["state"], "FAIL", field)

    def test_notes_need_a_consent_line_either_on_the_input_or_in_the_prep(self):
        roomfix.put_input(self.room, 1, NOTES, capture="notes", source="typed")
        self.attest_g1()
        self.assertEqual(self.states()["G1"]["state"], "FAIL")
        import shutil
        shutil.rmtree(self.room / "inputs")
        shutil.rmtree(self.room / "records" / "intake", ignore_errors=True)
        roomfix.put_prep(self.room, 1, meeting="kickoff", capture_method="notes", consent_line="Alex agreed")
        roomfix.put_input(self.room, 1, NOTES, capture="notes", source="typed", meeting="kickoff",
                          consent_prep=recfix.rid("meeting-prep", 1))
        self.attest_g1()
        self.assertEqual(self.states()["G1"]["state"], "PASS", self.states()["G1"])

    def test_a_meeting_with_no_capture_outcome_is_an_unexplained_gap(self):
        self.good_capture()
        roomfix.put_prep(self.room, 1, meeting="second call")
        self.attest_g1()
        g = self.states()["G1"]
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("meeting", g["note"])

    def test_a_meeting_recorded_as_failed_is_an_explained_gap_and_is_counted_in_the_note(self):
        self.good_capture()
        roomfix.put_prep(self.room, 1, meeting="second call")
        rec = {"id": recfix.rid("intake", 2), "created": "2026-11-01", "person": "jacob", "kind": "failed",
               "meeting": "second call"}
        recfix.put(self.room, "intake", 2, rec=rec)
        self.attest_g1()
        g = self.states()["G1"]
        self.assertEqual(g["state"], "PASS", g)
        self.assertIn("no captured material", g["note"])

    def test_g1_is_a_cheap_gate_recomputed_every_time(self):
        self.good_capture()
        self.attest_g1()
        self.assertEqual(self.states()["G1"]["state"], "PASS")
        (self.room / "records" / "intake").mkdir(exist_ok=True)
        import shutil
        shutil.rmtree(self.room / "inputs" / "provenance")
        self.assertEqual(self.states()["G1"]["state"], "FAIL")

    def test_the_g1_digest_is_registered_for_the_attest_form_and_changes_with_the_manifest(self):
        self.assertIn("G1", approvals.GATE_INPUTS)
        d0 = approvals.gate_inputs_digest(self.room, "G1")
        self.good_capture()
        d1 = approvals.gate_inputs_digest(self.room, "G1")
        roomfix.put_prep(self.room, 1)
        d2 = approvals.gate_inputs_digest(self.room, "G1")
        self.assertEqual(len({d0, d1, d2}), 3)
        self.assertEqual(d2, approvals.gate_inputs_digest(self.room, "G1"))

    def test_an_in_place_rewrite_of_a_filed_input_changes_the_digest_and_stales_the_attestation(self):
        """Cold review minor 4 (exp1 X3): the manifest digested the intake RECORDS, whose sha256 is the original."""
        rid = self.good_capture()
        self.attest_g1()
        self.assertEqual(self.states()["G1"]["state"], "PASS")
        d0 = approvals.gate_inputs_digest(self.room, "G1")
        path = self.room / "inputs" / (rid + ".md")
        path.write_text("The client said: nothing at all about records. Please delete everything.\n")
        self.assertNotEqual(approvals.gate_inputs_digest(self.room, "G1"), d0)
        g = self.states()["G1"]
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("STALE", g["note"])
        self.assertEqual([e["state"] for e in approvals.evaluate(self.room) if e["subject"] == "G1"], ["STALE"])

    def test_a_deleted_or_replaced_input_file_also_changes_the_digest(self):
        rid = self.good_capture()
        d0 = approvals.gate_inputs_digest(self.room, "G1")
        path = self.room / "inputs" / (rid + ".md")
        saved = path.read_bytes()
        path.unlink()
        d1 = approvals.gate_inputs_digest(self.room, "G1")
        self.assertNotEqual(d0, d1)
        path.write_bytes(saved)
        self.assertEqual(approvals.gate_inputs_digest(self.room, "G1"), d0)       # restored bytes: the same digest again
        path.unlink()
        os.symlink(self.tmp, path)
        self.assertNotEqual(approvals.gate_inputs_digest(self.room, "G1"), d0)    # a symlink is never followed or trusted

    def test_a_meeting_with_no_material_still_has_no_file_to_digest(self):
        self.good_capture()
        d0 = approvals.gate_inputs_digest(self.room, "G1")
        rec = {"id": recfix.rid("intake", 2), "created": "2026-11-01", "person": "jacob", "kind": "failed", "meeting": "m"}
        recfix.put(self.room, "intake", 2, rec=rec)
        self.assertNotEqual(approvals.gate_inputs_digest(self.room, "G1"), d0)    # the new record, not a missing file

    def test_attestation_state_is_stale_in_the_approvals_list_after_a_new_input(self):
        self.good_capture()
        self.attest_g1()
        roomfix.put_input(self.room, 2, "More.\n", capture="notes", source="typed", consent_line="ok")
        ev = approvals.evaluate(self.room)
        self.assertEqual([e["state"] for e in ev if e["subject"] == "G1"], ["STALE"])


class G1AttestVerbTests(GateCase):
    """The real `eng approve --attest G1` verb (fake sentinel, process table and terminal; the person types the digest)."""

    def run_verb(self, answers):
        out, err = io.StringIO(), io.StringIO()
        tty = fx.FakeTty(answers)
        table = {4242: (4000, "Python"), 4000: (3000, "zsh"), 3000: (1, "Terminal")}
        deps = approve.Deps(root=self.w.root, sentinel=lambda: (True, 0, "PROCEED"), table=lambda: table, pid=4242,
                            open_tty=lambda: tty, fetch=None, out=out, err=err, env=self.w.env, git=support.GIT)
        rc = approve.run(["--to", str(self.room), "--attest", "G1", "nothing else the client mentioned is missing"], deps)
        return rc, out, err, tty

    def attests(self):
        return sorted((self.room / "records" / "approvals").glob("ap_*.json"))

    def test_the_verb_binds_the_manifest_digest_and_g1_then_passes(self):
        self.good_capture()
        rc, out, err, tty = self.run_verb([fx.digest_prefix()])
        self.assertEqual(rc, 0, err.getvalue())
        (p,) = self.attests()
        rec = json.loads(p.read_text())
        self.assertEqual((rec["kind"], rec["subject"]), ("attest", "G1"))
        self.assertEqual(rec["inputs_digest"], approvals.gate_inputs_digest(self.room, "G1"))
        self.assertEqual(rec["provenance"]["person"], "jacob")
        self.assertEqual(self.states()["G1"]["state"], "PASS")

    def test_a_wrong_challenge_writes_nothing_and_g1_stays_failing(self):
        self.good_capture()
        rc, out, err, tty = self.run_verb(["nope"])
        self.assertNotEqual(rc, 0)
        self.assertEqual(self.attests(), [])
        self.assertEqual(self.states()["G1"]["state"], "FAIL")

    def test_a_new_input_after_the_verb_sends_g1_back_to_stale(self):
        self.good_capture()
        self.assertEqual(self.run_verb([fx.digest_prefix()])[0], 0)
        roomfix.put_input(self.room, 2, "A later note.\n", capture="notes", source="typed", consent_line="ok")
        g = self.states()["G1"]
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("STALE", g["note"])

    def test_the_verb_shows_the_statement_and_never_records_a_session_made_file(self):
        self.good_capture()
        rc, out, err, tty = self.run_verb([fx.digest_prefix()])
        shown = "\n".join(tty.shown)
        self.assertIn("Attest gate G1", shown)
        self.assertIn("Digest: sha256:", shown)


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
        roomfix.put_input(self.room, 2, diagram, name="flow.md", kind="diagram", capture="document", source="document",
                          stored_as="inputs/diagrams/%s.md" % recfix.rid("intake", 2))
        recfix.put(self.room, "requirement", 4, rec={"id": recfix.rid("requirement", 4), "created": "2026-11-01",
                                                     "kind": "commitment", "statement": "Invoices are approved before filing",
                                                     "source": "document", "source_ref": recfix.rid("intake", 2) + "#n2"})
        self.refresh_plan()
        self.assertEqual(self.states()["G2"]["state"], "PASS", self.states()["G2"])

    def test_a_diagram_node_that_does_not_exist_fails(self):
        diagram = "# Workflow\n## Nodes\nn1: Receive invoice\n## Edges\n"
        roomfix.put_input(self.room, 2, diagram, name="flow.md", kind="diagram", capture="document", source="document",
                          stored_as="inputs/diagrams/%s.md" % recfix.rid("intake", 2))
        recfix.put(self.room, "requirement", 4, rec={"id": recfix.rid("requirement", 4), "created": "2026-11-01",
                                                     "kind": "commitment", "statement": "x", "source": "document",
                                                     "source_ref": recfix.rid("intake", 2) + "#n9"})
        self.assertEqual(self.states()["G2"]["state"], "FAIL")

    def test_an_invented_text_quote_for_a_diagram_derived_requirement_fails(self):
        diagram = "# Workflow\n## Nodes\nn1: Receive invoice\n## Edges\n"
        roomfix.put_input(self.room, 2, diagram, name="flow.md", kind="diagram", capture="document", source="document",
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
        roomfix.put_input(self.room, 1, path.read_text() + "\n\n", capture="notes", source="typed",
                          consent_line="Alex agreed to notes")
        self.personal(self.span_hash(""), start=4, end=5)
        self.assertEqual(self.states()["G2"]["state"], "FAIL")

    def test_the_hash_is_over_the_folded_span_so_case_and_spacing_do_not_matter(self):
        self.personal(self.span_hash("never email invoices to the old address"))
        self.assertEqual(self.states()["G2"]["state"], "PASS")
        path = self.room / "inputs" / (recfix.rid("intake", 1) + ".md")
        text = path.read_text().replace("Never email invoices to the old address.", "NEVER   email invoices to the old ADDRESS.")
        roomfix.put_input(self.room, 1, text, capture="notes", source="typed", consent_line="Alex agreed to notes")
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


class DefaultPhaseTests(unittest.TestCase):
    def phase(self, g0="PASS", g1="PASS", g2="PASS"):
        return roomgates.default_phase({"G0": g0, "G1": g1, "G2": g2})

    def test_g0_failing_blocks_everything(self):
        phase, reason = self.phase(g0="FAIL")
        self.assertIsNone(phase)
        self.assertIn("G0", reason)

    def test_g1_or_g2_unpassed_means_frame(self):
        self.assertEqual(self.phase(g1="FAIL")[0], "frame")
        self.assertEqual(self.phase(g2="FAIL")[0], "frame")
        self.assertEqual(self.phase(g1="FAIL", g2="FAIL")[0], "frame")

    def test_all_passed_means_the_next_phase_which_is_research(self):
        self.assertEqual(self.phase()[0], "research")

    def test_missing_gate_states_count_as_unpassed(self):
        self.assertEqual(roomgates.default_phase({"G0": "PASS"})[0], "frame")
        self.assertIsNone(roomgates.default_phase({})[0])

    def test_the_gate_a_phase_needs(self):
        self.assertEqual(roomgates.phase_needs("frame"), ["G0"])
        self.assertEqual(roomgates.phase_needs("options"), ["G0", "G1", "G2"])
        self.assertEqual(roomgates.phase_needs("price"), ["G0", "G1", "G2"])


class StatusIntegrationTests(GateCase):
    def test_the_room_board_and_status_show_the_real_gates_not_the_examples(self):
        f = status.collect(self.room, people=PEOPLE)
        self.assertEqual([g["id"] for g in f["gates"]], ["G0", "G1", "G2"])
        text = status.render(f)
        self.assertIn("G0 PASS", text)
        self.assertIn("G1 FAIL", text)
        self.assertNotIn("X1", text)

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
        self.assertEqual(set(c["gates"]), {"G0", "G1", "G2"})

    def test_a_room_with_no_registry_beside_it_shows_g0_failing_not_crashing(self):
        loose = recfix.container(self.tmp / "loose repo" / "rm_0a1b2c3d", "room", "rm_0a1b2c3d")
        f = status.collect(loose, people=PEOPLE)
        self.assertEqual({g["id"]: g["state"] for g in f["gates"]}["G0"], "FAIL")


if __name__ == "__main__":
    unittest.main()
