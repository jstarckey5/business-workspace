"""Spec 07a PR4 (T27): the first client document. `what-we-heard` is rendered from the room's records into Markdown and HTML,
with NO record ids and NO internal jargon (a jargon scan with a per-document exception line and reason), never "you said"
for text that came from captions, no remote resource, no active content, byte-identical on every render. Synthetic only."""
import html.parser
import re
import unittest
from pathlib import Path

from tests import support, recfix, roomfix
from bwlib import clock, render

GOLDEN = support.ROOT / "tests" / "golden"
TODAY = "2026-11-17"
NOTES = ("We need the monthly invoice export to land in the shared drive.\n"
         "Never email invoices to the old address.\n"
         "We agreed the first export goes out on the first of December.\n"
         "Who approves the export? We have not decided.\n")
CAPTIONS = "00:01 so the export should be reviewed by two people before it goes\n00:09 and the deadline is not negotiable\n"
DIAGRAM = "# Workflow\n## Nodes\nn1: Receive invoice\nn2: Approve invoice\n## Edges\nn1 -> n2\n"


def req(room, n, kind, statement, source_ref, source="typed", **extra):
    base = {"id": recfix.rid("requirement", n), "created": "2026-11-01", "kind": kind, "statement": statement,
            "source": source, "source_ref": source_ref}
    base.update(extra)
    recfix.put(room, "requirement", n, rec=base)


class RoomCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.addCleanup(clock.set_clock, None)
        clock.set_clock(__import__("datetime").datetime(2026, 11, 17, 9, 0, tzinfo=__import__("datetime").timezone.utc))
        self.r = recfix.container(self.tmp / "clients repo" / "rm_0a1b2c3d", "room", "rm_0a1b2c3d")
        self.notes = roomfix.put_input(self.r, 1, NOTES, source="typed")
        self.caps = roomfix.put_input(self.r, 2, CAPTIONS, name="call.txt", source="asr", meeting="kickoff")
        self.diag = roomfix.put_input(self.r, 3, DIAGRAM, name="flow.md", kind="diagram", source="document",
                                      stored_as="inputs/diagrams/%s.md" % recfix.rid("intake", 3))

    def populate(self, **frame_over):
        req(self.r, 1, "need", "The monthly invoice export lands in the shared drive", self.notes + ":1",
            quote="monthly invoice export to land in the shared drive")
        req(self.r, 2, "constraint", "Invoices are never emailed to the old address", self.notes + ":2",
            quote="Never email invoices to the old address")
        req(self.r, 3, "decision-made", "The first export goes out on the first of December", self.notes + ":3",
            quote="the first export goes out on the first of December")
        req(self.r, 4, "need", "Two people review each export before it goes", self.caps + ":1", source="asr",
            quote="reviewed by two people before it goes")
        req(self.r, 5, "commitment", "Invoices are approved before they are filed", self.diag + "#n2", source="document")
        req(self.r, 6, "open-question", "Who approves the export", self.notes + ":4", quote="Who approves the export?")
        frame = dict(heading="What we heard about your invoice export",
                     stakeholders=[{"who": "The finance lead", "needs": ["The monthly invoice export lands in the shared drive",
                                                                       "A second reviewer"],
                                    "must_nevers": ["Email invoices to the old address", "Lose an invoice"]}],
                     assumptions=[{"question": recfix.rid("requirement", 6), "default": "the finance lead approves each export"}])
        frame.update(frame_over)
        recfix.put(self.r, "frame", 1, **frame)
        roomfix.stamp_frame(self.r)       # the frame is current: it records the digest and the input manifest it was built from

    def doc(self, **kw):
        return render.build(self.r, **kw)


class StructureTests(RoomCase):
    def test_three_sections_in_the_order_the_client_reads_them(self):
        self.populate()
        md = render.to_markdown(self.doc())
        heads = re.findall(r"^## (.+)$", md, re.M)
        self.assertEqual(heads, ["What you told us", "What we think you need", "What we are not sure about"])
        self.assertTrue(md.startswith("# What we heard about your invoice export\n"))

    def test_the_title_is_the_frames_plain_heading_or_a_fixed_fallback(self):
        self.populate(heading="  ")
        self.assertTrue(render.to_markdown(self.doc()).startswith("# What we heard\n"))

    def test_what_you_told_us_shows_your_words_with_a_plain_note_of_where_they_came_from(self):
        self.populate()
        told = render.to_markdown(self.doc()).split("## What you told us")[1].split("\n## ")[0]
        self.assertIn("“monthly invoice export to land in the shared drive”", told)
        self.assertIn("(from your notes)", told)
        self.assertIn("From the call captions (please check the wording): \u201creviewed by two people before it goes\u201d", told)
        self.assertIn("(from the workflow you shared)", told)

    def test_text_from_captions_is_never_presented_as_what_you_said(self):
        self.populate()
        md = render.to_markdown(self.doc()) + render.to_html(self.doc())
        self.assertNotRegex(md, r"(?i)\byou (said|stated|mentioned)\b")
        self.assertIn("From the call captions", render.to_markdown(self.doc()))

    def test_a_requirement_from_a_diagram_has_its_statement_and_no_quote(self):
        self.populate()
        md = render.to_markdown(self.doc())
        self.assertIn("Invoices are approved before they are filed", md)
        self.assertNotIn("Approve invoice", md)           # the diagram's own label is not quoted

    def test_personal_data_never_shows_a_quote_or_a_hash(self):
        self.populate()
        recfix.put(self.r, "requirement", 7, rec={"id": recfix.rid("requirement", 7), "created": "2026-11-01", "kind": "need",
                                                  "statement": "We use the finance lead's direct number", "source": "typed",
                                                  "source_ref": self.notes + ":1", "personal_data": True,
                                                  "quote_hash": "sha256:" + "ab" * 32,
                                                  "quote_span": {"start_line": 1, "end_line": 1}})
        md = render.to_markdown(self.doc())
        self.assertIn("We use the finance lead's direct number", md)
        self.assertNotIn("abab", md)
        self.assertNotIn("sha256", md)

    def test_what_we_think_you_need_has_needs_must_nevers_and_decisions_without_duplicates(self):
        self.populate()
        need = render.to_markdown(self.doc()).split("## What we think you need")[1].split("\n## ")[0]
        self.assertEqual(need.count("The monthly invoice export lands in the shared drive"), 1)   # frame and requirement agree
        self.assertIn("A second reviewer", need)
        self.assertIn("What must never happen", need)
        self.assertIn("Invoices are never emailed to the old address", need)
        self.assertIn("Lose an invoice", need)
        self.assertIn("What has been decided or agreed", need)
        self.assertIn("The first export goes out on the first of December", need)

    def test_open_questions_come_with_our_working_assumption_and_a_request_to_confirm(self):
        self.populate()
        unsure = render.to_markdown(self.doc()).split("## What we are not sure about")[1]
        self.assertIn("Who approves the export", unsure)
        self.assertIn("Until we hear otherwise we will assume: the finance lead approves each export", unsure)
        self.assertRegex(unsure, r"(?i)please tell us")

    def test_an_open_question_with_no_assumption_still_appears_and_says_we_have_none(self):
        self.populate(assumptions=[])
        unsure = render.to_markdown(self.doc()).split("## What we are not sure about")[1]
        self.assertIn("Who approves the export", unsure)
        self.assertIn("We have no working assumption yet", unsure)

    def test_nothing_is_invented_a_section_with_nothing_in_it_says_so(self):
        req(self.r, 1, "need", "A monthly export", self.notes + ":1", quote="monthly invoice export")
        recfix.put(self.r, "frame", 1, stakeholders=[], assumptions=[])
        md = render.to_markdown(self.doc())
        self.assertIn("Nothing to confirm yet.", md)
        self.assertIn("Nothing has been decided yet.", md)

    def test_a_footer_states_the_ai_assistance_and_asks_for_corrections(self):
        self.populate()
        md = render.to_markdown(self.doc())
        self.assertIn("Prepared with AI assistance and checked by a person.", md)
        self.assertIn("Prepared on 2026-11-17.", md)

    def test_only_validated_records_count(self):
        self.populate()
        (self.r / "records" / "requirements" / (recfix.rid("requirement", 2) + ".json")).write_text("{not json")
        md = render.to_markdown(self.doc())
        self.assertNotIn("never emailed", md)

    def test_no_requirements_means_nothing_to_render(self):
        res = render.render_room(self.r)
        self.assertEqual(res.written, [])
        self.assertIn("no requirements", res.skipped)
        self.assertFalse((self.r / "deliverables").exists())


class NoIdsNoJargonTests(RoomCase):
    ID = re.compile(r"\b[a-z]{2}_[0-9a-f]{8}\b")

    def test_the_rendered_document_has_no_record_id_room_id_hash_or_gate_name(self):
        self.populate()
        for text in (render.to_markdown(self.doc()), render.to_html(self.doc())):
            self.assertNotRegex(text, self.ID)
            self.assertNotIn("rm_", text)
            self.assertNotIn("sha256", text)
            self.assertNotRegex(text, r"\bG[0-9]\b")
            self.assertEqual(render.jargon_problems(text, []), [])

    def test_the_jargon_scan_finds_the_closed_list_of_internal_terms(self):
        for word in ("room", "gate", "requirement", "stakeholder", "attestation", "playbook", "lens", "falsification",
                     "provenance", "digest", "handoff", "intake", "sealed", "ASR"):
            probs = render.jargon_problems("We looked at the %s today." % word, [])
            self.assertTrue(probs, word)
            self.assertNotIn("looked at", " ".join(probs))                   # it names the term, never the sentence

    def test_it_finds_ids_hashes_and_gate_names_in_any_spelling(self):
        for text in ("see rq_0a1b2c3d", "RQ_0A1B2C3D", "room rm_0a1b2c3d", "G2 is red", "sha256:" + "a" * 64,
                     "the file in_00000001.md", "ap_deadbeef"):
            self.assertTrue(render.jargon_problems(text, []), text)

    def test_whole_words_only_so_bedroom_and_gated_community_pass(self):
        self.assertEqual(render.jargon_problems("The bedroom and the broomstick, a gated community.", []), [])

    def test_look_alike_and_invisible_spellings_do_not_hide_a_term(self):
        for text in ("a r​oom", "the ｒｏｏｍ", "the ROOM", "the Room"):
            self.assertTrue(render.jargon_problems(text, []), repr(text))

    def test_room_for_improvement_fails_without_an_exception_and_passes_with_one_that_has_a_reason(self):
        text = "There is room for improvement in the export."
        self.assertTrue(render.jargon_problems(text, []))
        self.assertEqual(render.jargon_problems(text, [{"term": "room", "reason": "everyday English, not our term"}]), [])
        self.assertTrue(render.jargon_problems(text, [{"term": "room", "reason": "  "}]))
        self.assertTrue(render.jargon_problems(text, [{"term": "gate", "reason": "wrong term"}]))

    def test_an_exception_never_excuses_an_id_or_a_hash(self):
        self.assertTrue(render.jargon_problems("rq_0a1b2c3d", [{"term": "rq_0a1b2c3d", "reason": "please"}]))

    def test_a_statement_with_jargon_blocks_the_whole_document(self):
        self.populate()
        req(self.r, 1, "need", "The requirement is a monthly export", self.notes + ":1", quote="monthly invoice export")
        roomfix.stamp_frame(self.r)
        res = render.render_room(self.r)
        self.assertEqual(res.written, [])
        self.assertTrue(res.problems)
        self.assertNotIn("monthly export", " ".join(res.problems))         # problems name the rule and where, never the text
        self.assertFalse((self.r / "deliverables" / "what-we-heard").exists())

    def test_the_exception_line_in_the_frame_lets_a_flagged_everyday_word_through(self):
        self.populate(jargon_exceptions=[{"term": "room", "reason": "everyday English"}])
        req(self.r, 1, "need", "There is room for a monthly export", self.notes + ":1", quote="monthly invoice export")
        roomfix.stamp_frame(self.r)
        res = render.render_room(self.r)
        self.assertEqual(res.problems, [])
        self.assertEqual(len(res.written), 2)

    def test_a_captions_requirement_that_says_you_said_blocks_the_document(self):
        self.populate()
        req(self.r, 4, "need", "You said two people review each export", self.caps + ":1", source="asr",
            quote="reviewed by two people before it goes")
        roomfix.stamp_frame(self.r)
        res = render.render_room(self.r)
        self.assertEqual(res.written, [])
        self.assertTrue(any("captions" in p for p in res.problems))

    def test_the_same_words_from_typed_notes_are_fine(self):
        self.populate()
        req(self.r, 1, "need", "You said the export is monthly", self.notes + ":1", quote="monthly invoice export")
        roomfix.stamp_frame(self.r)
        self.assertEqual(render.render_room(self.r).problems, [])

    def test_the_heading_and_the_assumptions_are_scanned_too(self):
        self.populate(heading="Our requirement review")
        self.assertTrue(render.render_room(self.r).problems)
        self.populate(assumptions=[{"question": recfix.rid("requirement", 6), "default": "the gate passes"}])
        self.assertTrue(render.render_room(self.r).problems)

    def test_a_previous_document_does_not_survive_a_failed_render(self):
        self.populate()
        self.assertEqual(len(render.render_room(self.r).written), 2)
        req(self.r, 1, "need", "A requirement again", self.notes + ":1", quote="monthly invoice export")
        roomfix.stamp_frame(self.r)
        res = render.render_room(self.r)
        self.assertTrue(res.problems)
        self.assertEqual(sorted(p.name for p in (self.r / "deliverables" / "what-we-heard").glob("*")), [])


class HeldBackTests(RoomCase):
    """CR-10: what a client will see BLOCKS. The playback is held back (nothing written, an earlier copy removed) when a claim
    in it cannot be checked or the frame no longer matches the room; every other gate only warns."""

    def written(self):
        d = self.r / "deliverables" / "what-we-heard"
        return sorted(p.name for p in d.glob("*")) if d.exists() else []

    def test_a_current_checked_frame_renders(self):
        self.populate()
        res = render.render_room(self.r)
        self.assertEqual((res.held_back, len(res.written)), ([], 2))

    def registry(self, **over):
        """A registry entry beside the room (`<sealed>/registry/rooms/<room>.yaml`), as the sealed repo has it."""
        import json
        n = roomfix.fresh_names()
        e = {"room": "rm_0a1b2c3d", "aliases": [n["alias"], n["short"]], "domains": [n["domain"]], "canaries": [n["canary"]],
             "owner": "jacob", "partner": "jake", "sensitivity": "normal", "reuse_ceiling": "L1", "raw_policy": "summaries-only",
             "storage": "in-repo", "tags": ["practice"], "referenceable": False, "synthetic": False}
        e.update(over)
        e = {k: v for k, v in e.items() if v is not None}
        d = self.r.parent / "registry" / "rooms"
        d.mkdir(parents=True, exist_ok=True)
        (d / "rm_0a1b2c3d.yaml").write_text(json.dumps(e))

    def test_a_real_room_without_a_letter_or_contract_reference_holds_the_playback_back(self):
        """07d x CR-10: before anything the client sees, a real room needs its letter and contract on file."""
        self.populate()
        self.registry()
        res = render.render_room(self.r)
        self.assertTrue(any("letter_ref" in h for h in res.held_back), res.held_back)
        self.assertTrue(any("contract_ref" in h for h in res.held_back), res.held_back)
        self.assertEqual(self.written(), [])

    def test_a_real_room_with_both_references_renders_and_a_synthetic_one_needs_neither(self):
        self.populate()
        self.registry(contract_ref="c-1", letter_ref="l-1")
        self.assertEqual(render.render_room(self.r).held_back, [])
        self.registry(synthetic=True)
        self.assertEqual(render.render_room(self.r).held_back, [])

    def test_the_held_back_reason_names_the_field_and_never_the_reference(self):
        self.populate()
        self.registry(contract_ref="a-ref-qq7", letter_ref=None)
        held = " ".join(render.render_room(self.r).held_back)
        self.assertIn("letter_ref", held)
        self.assertNotIn("a-ref-qq7", held)

    def test_a_quote_that_is_not_in_its_input_holds_the_playback_back(self):
        self.populate()
        req(self.r, 1, "need", "The export is monthly", self.notes + ":1", quote="a sentence nobody ever wrote")
        roomfix.stamp_frame(self.r)
        res = render.render_room(self.r)
        self.assertEqual(res.written, [])
        self.assertTrue(any("quote" in h for h in res.held_back), res.held_back)
        self.assertEqual(self.written(), [])

    def test_a_requirement_changed_after_the_frame_holds_it_back_and_removes_the_earlier_copy(self):
        self.populate()
        self.assertEqual(len(render.render_room(self.r).written), 2)
        req(self.r, 1, "need", "The monthly export, now weekly", self.notes + ":1", quote="monthly invoice export")
        res = render.render_room(self.r)
        self.assertTrue(any("STALE" in h for h in res.held_back), res.held_back)
        self.assertEqual(self.written(), [])

    def test_an_input_filed_after_the_frame_holds_it_back(self):
        self.populate()
        roomfix.put_input(self.r, 9, "A late note about credit notes.\n", source="typed")
        res = render.render_room(self.r)
        self.assertTrue(any("new input" in h for h in res.held_back), res.held_back)
        self.assertEqual(res.written, [])

    def test_no_frame_holds_it_back(self):
        self.populate()
        import shutil
        shutil.rmtree(self.r / "records" / "frames")
        self.assertTrue(any("no frame" in h for h in render.render_room(self.r).held_back))

    def test_a_forged_personal_data_hash_holds_it_back(self):
        self.populate()
        recfix.put(self.r, "requirement", 7, rec={"id": recfix.rid("requirement", 7), "created": "2026-11-01", "kind": "need",
                                                  "statement": "We use the finance lead's direct number", "source": "typed",
                                                  "source_ref": self.notes, "personal_data": True,
                                                  "quote_hash": "sha256:" + "ab" * 32,
                                                  "quote_span": {"start_line": 1, "end_line": 1}})
        roomfix.stamp_frame(self.r)
        self.assertTrue(any("personal" in h for h in render.render_room(self.r).held_back))

    def test_missing_tasks_and_unconfirmed_dates_do_not_hold_the_playback_back(self):
        """They are internal: G2 warns about them, the playback gate does not look at them."""
        self.populate()
        self.assertEqual(len(render.render_room(self.r).written), 2)

    def test_the_close_step_says_why_and_ends_with_a_next_command_and_no_client_text(self):
        self.populate()
        req(self.r, 1, "need", recfix.CANARY, self.notes + ":1", quote="a sentence nobody ever wrote")
        roomfix.stamp_frame(self.r)
        notes = render.close_step(self.r)
        text = " ".join(notes)
        self.assertIn("NOT rendered", text)
        self.assertIn("Next:", text)
        self.assertNotIn(recfix.CANARY, text)
        self.assertNotIn("sentence nobody", text)

    def test_a_room_with_no_requirements_is_skipped_not_held_back(self):
        res = render.render_room(self.r)
        self.assertTrue(res.skipped)
        self.assertEqual(res.held_back, [])


class GapRenderTests(RoomCase):
    """CR-8: an unresolved gap is a labelled assumption with its default, shown under what we are not sure about."""

    def gaps(self, *gaps):
        self.populate(gaps=list(gaps))

    @staticmethod
    def gap(n, what="Which day the export runs", default="the first of the month", state="open", tag="ask-client"):
        return {"id": "gp_%08x" % n, "what": what, "tag": tag, "default": default, "state": state}

    def unsure(self):
        return render.to_markdown(self.doc()).split("## What we are not sure about")[1]

    def test_an_open_gap_appears_with_its_default_as_our_working_assumption(self):
        self.gaps(self.gap(1))
        t = self.unsure()
        self.assertIn("Which day the export runs", t)
        self.assertIn("Until we hear otherwise we will assume: the first of the month", t)

    def test_every_tag_shows_when_open_and_a_resolved_gap_does_not(self):
        self.gaps(self.gap(1, what="Who signs off", tag="assume"), self.gap(2, what="Which bank", tag="find-ourselves"),
                  self.gap(3, what="Settled question", state="resolved"))
        t = self.unsure()
        self.assertIn("Who signs off", t)
        self.assertIn("Which bank", t)
        self.assertNotIn("Settled question", t)

    def test_no_tag_name_gap_id_or_internal_label_reaches_the_document(self):
        self.gaps(self.gap(1))
        out = render.to_markdown(self.doc()) + render.to_html(self.doc())
        for bad in ("ask-client", "find-ourselves", "gp_"):
            self.assertNotIn(bad, out)

    def test_jargon_in_a_gap_blocks_the_document_like_any_other_text(self):
        self.gaps(self.gap(1, what="Which gate applies"))
        roomfix.stamp_frame(self.r)
        res = render.render_room(self.r)
        self.assertEqual(res.written, [])
        self.assertTrue(res.problems)


class Plain(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.text, self.tags, self.attrs = [], [], []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attrs += attrs

    def handle_data(self, data):
        self.text.append(data)


class SafetyTests(RoomCase):
    def test_html_is_escaped_and_has_no_script_link_image_or_remote_resource(self):
        self.populate()
        req(self.r, 1, "need", "A <script>alert(1)</script> & <img src=x onerror=y> export", self.notes + ":1",
            quote="monthly invoice export")
        h = render.to_html(self.doc())
        self.assertNotIn("<script", h)
        self.assertNotIn("<img", h)
        self.assertIn("&lt;script&gt;", h)
        p = Plain()
        p.feed(h)
        self.assertNotIn("script", p.tags)
        self.assertNotIn("img", p.tags)
        self.assertNotIn("a", p.tags)
        names = {k for k, _v in p.attrs}
        self.assertFalse(names & {"href", "src", "onerror", "onclick", "onload"})
        self.assertNotRegex(h, r"https?://")
        self.assertIn("default-src 'none'", h)

    def test_the_html_and_the_markdown_say_the_same_things(self):
        self.populate()
        p = Plain()
        p.feed(render.to_html(self.doc()))
        text = " ".join(" ".join(p.text).split())
        md = re.sub(r"[#*_>`\\]", "", render.to_markdown(self.doc()))
        for fragment in ("Who approves the export", "A second reviewer", "From the call captions", "Prepared on 2026-11-17."):
            self.assertIn(fragment, text)
            self.assertIn(fragment, " ".join(md.split()))

    def test_invisible_and_direction_override_characters_are_dropped_from_the_document(self):
        self.populate()
        req(self.r, 1, "need", "A monthly\u200b export \u202eto the drive", self.notes + ":1", quote="monthly invoice export")
        for text in (render.to_markdown(self.doc()), render.to_html(self.doc())):
            self.assertNotIn("\u200b", text)
            self.assertNotIn("\u202e", text)
            self.assertIn("A monthly export to the drive", text)

    def test_markdown_syntax_in_a_statement_cannot_become_structure(self):
        self.populate()
        req(self.r, 1, "need", "# Heading\n- a list item [link](x) *bold*", self.notes + ":1", quote="monthly invoice export")
        md = render.to_markdown(self.doc())
        self.assertEqual(re.findall(r"^# .+$", md, re.M), ["# What we heard about your invoice export"])
        self.assertNotRegex(md, r"\]\(")

    def test_output_is_deterministic_and_matches_the_golden_files(self):
        self.populate()
        a, b = render.to_markdown(self.doc()), render.to_markdown(self.doc())
        self.assertEqual(a, b)
        self.assertEqual(render.to_html(self.doc()), render.to_html(self.doc()))
        self.assertEqual(a, (GOLDEN / "what-we-heard.md").read_text(encoding="utf-8"))
        self.assertEqual(render.to_html(self.doc()), (GOLDEN / "what-we-heard.html").read_text(encoding="utf-8"))

    def test_creation_order_of_the_records_does_not_change_the_document(self):
        self.populate()
        first = render.to_markdown(self.doc())
        import os
        for i, p in enumerate(sorted((self.r / "records" / "requirements").glob("*.json"), reverse=True)):
            os.utime(p, (i + 1, i + 1))
        self.assertEqual(render.to_markdown(self.doc()), first)

    def test_render_room_writes_exactly_two_plain_files_atomically(self):
        self.populate()
        res = render.render_room(self.r)
        d = self.r / "deliverables" / "what-we-heard"
        self.assertEqual(sorted(p.name for p in d.iterdir()), ["what-we-heard.html", "what-we-heard.md"])
        self.assertEqual(sorted(res.written), sorted(str(p) for p in d.iterdir()))
        self.assertEqual(render.render_room(self.r).written, res.written)         # idempotent

    def test_a_symlinked_output_folder_or_file_is_refused_and_nothing_leaves_the_room(self):
        self.populate()
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        (self.r / "deliverables").mkdir()
        import os
        os.symlink(elsewhere, self.r / "deliverables" / "what-we-heard")
        res = render.render_room(self.r)
        self.assertEqual(res.written, [])
        self.assertTrue(res.problems)
        self.assertEqual(list(elsewhere.iterdir()), [])
        os.unlink(self.r / "deliverables" / "what-we-heard")
        (self.r / "deliverables" / "what-we-heard").mkdir()
        target = self.tmp / "target.html"
        target.write_text("keep")
        os.symlink(target, self.r / "deliverables" / "what-we-heard" / "what-we-heard.html")
        res = render.render_room(self.r)
        self.assertTrue(res.problems)
        self.assertEqual(target.read_text(), "keep")

    def test_a_hardlinked_output_file_is_refused(self):
        self.populate()
        d = self.r / "deliverables" / "what-we-heard"
        d.mkdir(parents=True)
        import os
        keep = self.tmp / "keep.md"
        keep.write_text("keep")
        os.link(keep, d / "what-we-heard.md")
        res = render.render_room(self.r)
        self.assertTrue(res.problems)
        self.assertEqual(keep.read_text(), "keep")

    def test_a_file_a_session_left_in_the_folder_is_not_deleted_but_is_mentioned(self):
        self.populate()
        d = self.r / "deliverables" / "what-we-heard"
        d.mkdir(parents=True)
        (d / "notes-from-the-session.txt").write_text("x")
        res = render.render_room(self.r)
        self.assertTrue((d / "notes-from-the-session.txt").exists())
        self.assertTrue(any("other file" in n for n in res.notes))

    def test_a_container_that_is_not_a_room_is_refused(self):
        crm = recfix.container(self.tmp / "crm", "crm")
        with self.assertRaises(render.RenderError):
            render.render_room(crm)


if __name__ == "__main__":
    unittest.main()
