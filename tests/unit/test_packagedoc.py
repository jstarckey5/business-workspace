"""Spec 07c: the package (the short proposal), its derived conflict block, "How sure we are" and gate G7. T6b (G7 planted defects),
T11 (honesty: the conflict block against the cost lines), T19 (COI derivation, a class never typed or relabelled), IV-A4, IV-N15.
Synthetic data only."""
import json
import subprocess
import sys
import unittest

from tests import optfix, recfix, roomfix, support, trustfix
from bwlib import gates, optionsmodel as M, packagedoc, records, render, status

IDS = {"jacob", "jake"}


class PkgCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = trustfix.TrustWorld(self.tmp)

    def gate(self, gid="G7"):
        facts = status.collect(self.w.room, people=IDS)
        return next(g for g in facts["gates"] if g["id"] == gid)

    def md(self):
        return (self.w.room / "deliverables" / "package" / "proposal.md").read_text()

    def html(self):
        return (self.w.room / "deliverables" / "package" / "proposal.html").read_text()

    def edit_proposal(self, old, new, name="proposal.md"):
        p = self.w.room / "deliverables" / "package" / name
        t = p.read_text()
        self.assertIn(old, t)
        p.write_text(t.replace(old, new, 1))


class GoodPackageTests(PkgCase):
    def test_a_good_package_renders_and_passes_g7(self):
        self.w.package()
        g = self.gate()
        self.assertEqual((g["state"], g["severity"]), ("PASS", "block"), g["note"])

    def test_the_proposal_has_every_section_and_no_internal_term_or_id(self):
        self.w.package()
        md = self.md()
        for head in ("## What we recommend", "## What we found out", "## Our judgement", "## How the options compare",
                     "## What we earn, and what you should know about it", "## How sure we are"):
            self.assertIn(head, md)
        for text in (md, self.html()):
            self.assertEqual(render.jargon_problems(text, []), [])
        self.assertNotRegex(md, r"\b[a-z]{2}_[0-9a-f]{8}\b")

    def test_the_render_is_deterministic(self):
        self.w.package()
        a = (self.md(), self.html())
        packagedoc.render_room(self.w.room)
        self.assertEqual(a, (self.md(), self.html()))

    def test_the_html_has_no_script_link_or_image_and_a_strict_policy(self):
        self.w.package()
        h = self.html()
        self.assertIn("default-src 'none'", h)
        for tag in ("<script", "<a ", "<img", "<link", "<iframe", "<object"):
            self.assertNotIn(tag, h)

    def test_every_figure_comes_from_the_cost_lines(self):
        """IV-A4: the recommended option's one-off total is computed here from its cost lines and appears in the document."""
        self.w.package()
        recs, _ = records.load_all(self.w.room, "room")
        oid = self.w.pack.option_ids["zero-custom-code"]
        t = M.option_totals(recs["cost-line"], oid)
        self.assertIn(" / ".join(M.number(v) for v in t["once"]), self.md())

    def test_the_fact_basis_is_plain_words_with_the_date_and_never_an_id(self):
        self.w.package()
        self.assertIn("confirmed on the vendor's page on %s" % optfix.TODAY, self.md())
        self.assertIn("from what you told us", self.md())

    def test_close_step_renders_the_proposal_and_says_who_signs_next(self):
        self.w.package(render=False)
        notes = packagedoc.close_step(self.w.room)
        self.assertTrue([n for n in notes if "rendered deliverables/package" in n and "eng approve --pack package" in n], notes)

    def test_no_package_means_nothing_is_rendered_and_g7_says_so(self):
        self.assertTrue(packagedoc.render_room(self.w.room).skipped)
        g = self.gate()
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("no package", g["note"])


class HowSureTests(PkgCase):
    """IV-N15: no claim reaches a client without its class, its range and 'How sure we are'."""

    def test_the_section_holds_the_class_the_range_the_validity_and_the_ai_statement(self):
        self.w.package()
        sure = self.md().split("## How sure we are")[1]
        self.assertIn("confirmed on the vendor's own page", sure)
        self.assertIn("our own estimates", sure)
        self.assertRegex(sure, r"likely cost in the first year is .* and a bad day would cost")
        self.assertRegex(sure, r"Prices as of 2026-11-17, valid to 2026-12-17\.")
        self.assertIn("AI assistance", sure)

    def test_an_open_assumption_is_listed_with_its_default(self):
        self.w.package()
        fr = json.loads((self.w.room / recfix.path_of("frame", 1)).read_text())
        fr["gaps"] = [{"id": "gp_00000001", "what": "Who approves the export", "tag": "assume", "default": "the owner approves",
                       "state": "open"}]
        (self.w.room / recfix.path_of("frame", 1)).write_text(json.dumps(fr))
        optfix  # noqa: B018
        roomfix.stamp_frame(self.w.room)
        recs, _ = records.load_all(self.w.room, "room")
        self.w.package()
        self.assertIn("we assume: the owner approves", self.md())

    def test_a_page_a_person_saved_is_counted_as_what_we_could_not_load(self):
        snap = json.loads((self.w.room / recfix.path_of("intake", 9)).read_text())
        snap["captured"] = "human"
        (self.w.room / recfix.path_of("intake", 9)).write_text(json.dumps(snap))
        self.w.package()
        self.assertIn("had to be saved by a person", self.md())


class DerivedConflictBlockTests(PkgCase):
    """T11 and T19: the conflict-of-interest block is derived from the cost lines, never written; a boilerplate block fails G7."""

    def test_the_block_names_what_we_are_paid_under_each_option_from_the_cost_lines(self):
        self.w.package()
        recs, _ = records.load_all(self.w.room, "room")
        us = M.totals(recs["cost-line"], self.w.pack.option_ids["custom-build"])["us"]
        self.assertIn(" / ".join(M.number(v) for v in us["once"]), self.md().split("What we earn")[1])

    def make_pricier(self):
        """Price the recommended option's licences far above every other option, so it is NOT the cheapest."""
        xid = self.w.pack.cost_ids["zero-custom-code"]["licences"]
        n = int(xid.split("_")[1], 16)
        x = self.w.pack.rec("cost-line", n)
        x.update(low=900, likely=900, bad_day=900)
        self.w.pack.write("cost-line", n, x)

    def test_a_recommendation_that_is_not_the_cheapest_says_so_and_gives_the_why(self):
        self.make_pricier()
        self.w.package()
        block = self.md().split("What we earn")[1]
        self.assertIn("is NOT the cheapest option", block)
        self.assertIn("Why: Keeping things as they are does not meet the need", block)
        self.assertEqual(self.gate()["state"], "PASS", self.gate()["note"])

    def test_a_recommendation_that_is_the_cheapest_says_so_and_needs_no_why(self):
        self.w.package(rank_why=None)
        self.assertIn("is the cheapest of the 4 options", self.md())
        self.assertEqual(self.gate()["state"], "PASS", self.gate()["note"])

    def test_options_that_cost_the_same_share_a_rank(self):
        self.w.package()
        self.assertEqual(self.md().count("1 of 4"), 8)      # four options, joint first on both figures

    def test_the_why_is_required_when_not_cheapest_and_must_cite_a_requirement(self):
        self.make_pricier()
        self.w.package(rank_why=None, render=False)
        self.assertIn("no 'why' citing a requirement", "; ".join(packagedoc.source_problems(self.w.room, *packagedoc._valid(self.w.room))))
        self.w.package(rank_why={"text": "Because.", "requirements": ["rq_0000dead"]}, render=False)
        self.assertIn("no 'why' citing a requirement", "; ".join(packagedoc.source_problems(self.w.room, *packagedoc._valid(self.w.room))))

    def test_a_boilerplate_conflict_block_fails_g7(self):
        """T11, T19: edit the derived block into reassuring boilerplate: the file no longer equals what the cost lines render."""
        self.w.package()
        self.assertEqual(self.gate()["state"], "PASS")
        self.edit_proposal("You are free to take this proposal to anyone else to carry out, and we will not stand in the way.",
                           "We have no conflict of interest and earn nothing from any option.")
        g = self.gate()
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("differs from what the records render", g["note"])

    def test_a_disclosure_number_that_disagrees_with_the_cost_lines_fails_g7(self):
        self.w.package()
        recs, _ = records.load_all(self.w.room, "room")
        us = M.totals(recs["cost-line"], self.w.pack.option_ids["custom-build"])["us"]
        real = " / ".join(M.number(v) for v in us["once"])
        self.edit_proposal(real, "0 / 0 / 0")
        self.assertEqual(self.gate()["state"], "FAIL")

    def test_the_same_edit_to_the_html_is_caught_too(self):
        self.w.package()
        self.edit_proposal("not stand in the way", "not mind at all", name="proposal.html")
        self.assertEqual(self.gate()["state"], "FAIL")

    def test_the_session_cannot_write_a_conflict_block_into_the_package_source(self):
        """The block is derived: the package record has no field that could hold one (an extra field is a schema error)."""
        recfix.put(self.w.room, "package", 1, conflict={"text": "We earn nothing."})
        errs = [p for p in records.validate(self.w.room, "room") if p.level == "error"]
        self.assertTrue(errs and any("unexpected property" in p.message for p in errs))

    def test_vendor_paid_income_is_printed_from_the_income_lines(self):
        xid = self.w.pack.cost_ids["zero-custom-code"]["licences"]
        n = int(xid.split("_")[1], 16)
        x = self.w.pack.rec("cost-line", n)
        x["income_kind"] = "referral"
        self.w.pack.write("cost-line", n, x)
        self.w.pack.restamp_costs()
        self.attest_g5()
        self.w.package()
        self.assertIn("a vendor or reseller pays us, as referral income", self.md())

    def attest_g5(self):
        from bwlib import approve
        rc = self.w.approve("jacob", ["--attest", "G5", "the referral income is disclosed"])
        self.assertEqual(rc, 0, self.w.err.getvalue())

    def test_the_advise_against_sentence_is_derived_from_the_bad_day_and_the_alternative(self):
        self.w.package()
        self.assertRegex(self.md(), r"We would advise against our recommendation if it goes as badly as its bad-day figure|"
                                    r"Even on a bad day our recommendation")


class RenderedFileTests(PkgCase):
    """The rendered bytes are what is signed: G7 re-renders outside the session and compares (heads-up b)."""

    def test_an_extra_file_in_the_package_folder_fails_g7(self):
        self.w.package()
        (self.w.room / "deliverables" / "package" / "notes.txt").write_text("a side note")
        g = self.gate()
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("extra file", g["note"])

    def test_a_missing_html_fails_g7(self):
        self.w.package()
        (self.w.room / "deliverables" / "package" / "proposal.html").unlink()
        self.assertEqual(self.gate()["state"], "FAIL")

    def test_a_symlinked_proposal_fails_g7(self):
        self.w.package()
        p = self.w.room / "deliverables" / "package" / "proposal.md"
        real = self.tmp / "elsewhere.md"
        real.write_text(p.read_text())
        p.unlink()
        p.symlink_to(real)
        self.assertEqual(self.gate()["state"], "FAIL")

    def test_the_date_line_is_the_only_thing_read_from_the_file(self):
        self.w.package()
        self.edit_proposal("Prepared on", "Prepared on 2020-01-01. Prepared on")
        self.assertEqual(self.gate()["state"], "FAIL")

    def test_a_file_with_no_date_line_fails(self):
        self.w.package()
        (self.w.room / "deliverables" / "package" / "proposal.md").write_text("# Our proposal\n")
        self.assertEqual(self.gate()["state"], "FAIL")

    def test_a_proposal_rendered_from_other_records_fails_when_the_records_change(self):
        self.w.package()
        xid = self.w.pack.cost_ids["custom-build"]["reserve"]
        n = int(xid.split("_")[1], 16)
        x = self.w.pack.rec("cost-line", n)
        x["likely"] = 111
        self.w.pack.write("cost-line", n, x)
        self.assertEqual(self.gate()["state"], "FAIL")

    def test_a_held_back_package_removes_an_earlier_proposal(self):
        self.w.package()
        recfix.put(self.w.room, "requirement", 9, kind="need", statement="A late need", quote="late", source="typed",
                   source_ref="in_00000001:1")
        res = packagedoc.render_room(self.w.room)
        self.assertTrue(res.held_back)
        self.assertFalse((self.w.room / "deliverables" / "package" / "proposal.md").exists())


class SourceDefectTests(PkgCase):
    """T6b: planted defects, each fails G7 and names the rule."""

    def fails(self, expect, **over):
        self.w.package(render=False, **over)
        problems = "; ".join(packagedoc.source_problems(self.w.room, *packagedoc._valid(self.w.room)))
        self.assertIn(expect, problems)
        res = packagedoc.render_room(self.w.room)
        self.assertTrue(res.held_back)
        self.assertEqual(self.gate()["state"], "FAIL")

    def fact(self, text, *refs):
        return [{"text": text, "refs": list(refs)}]

    def test_a_fact_with_no_record_token_fails(self):
        self.fails("cite no record", facts=self.fact("The vendor publishes a flat price."))

    def test_a_fact_citing_a_record_that_does_not_exist_fails(self):
        self.fails("does not exist", facts=self.fact("The vendor publishes a flat price.", "sc_0000dead"))

    def test_a_fact_citing_only_an_option_fails(self):
        self.fails("only an option", facts=self.fact("The vendor publishes a flat price.", self.w.pack.option_ids["custom-build"]))

    def test_a_class_d_claim_cannot_back_a_fact_whatever_the_sentence_says(self):
        """T19: a recalled claim stays class D; the sentence claiming 'confirmed on the vendor's page' does not change it."""
        recfix.put(self.w.room, "source-claim", 5, statement="Confirmed on the vendor's page, the price is flat", source_type="recall")
        self.fails("not class A", facts=self.fact("Confirmed on the vendor's page, the price is flat.", recfix.rid("source-claim", 5)))

    def test_a_class_field_on_a_claim_is_a_schema_error_so_a_class_cannot_be_relabelled(self):
        recfix.put(self.w.room, "source-claim", 5, statement="x", source_type="recall", **{"class": "A"})
        self.assertTrue([p for p in records.validate(self.w.room, "room") if p.level == "error"])

    def test_retyping_a_recall_as_a_vendor_statement_is_still_not_class_a(self):
        """Heads-up (c): class B is not session-asserted; a vendor-statement claim with no verified snapshot cannot back a fact."""
        recfix.put(self.w.room, "source-claim", 5, statement="The vendor states the price is flat", source_type="vendor-statement",
                   source_url="https://vendor.invalid/pricing")
        self.fails("not class A", facts=self.fact("The vendor states the price is flat.", recfix.rid("source-claim", 5)))

    def test_an_opened_page_claim_without_a_verdict_is_not_class_a(self):
        recfix.put(self.w.room, "source-claim", 5, statement="The price is flat", source_type="opened-page",
                   source_url=optfix.URL, quote=optfix.QUOTE, retrieved=optfix.TODAY, snapshot=self.w.pack.snapshot)
        self.fails("not class A", facts=self.fact("The price is flat.", recfix.rid("source-claim", 5)))

    def test_a_typed_figure_fails(self):
        self.fails("break a text rule", facts=self.fact("The vendor charges 20 a month.", self.w.pack.claim))

    def test_a_spelled_out_figure_next_to_a_money_word_fails(self):
        self.fails("break a text rule", facts=self.fact("The vendor charges twenty dollars a month.", self.w.pack.claim))

    def test_a_figure_in_a_judgement_summary_or_why_fails(self):
        self.fails("break a text rule", judgements=[{"text": "We think it saves 30% of the effort."}])
        self.fails("break a text rule", summary="About 3 weeks of work.")
        self.fails("the 'why' breaks a text rule", rank_why={"text": "It costs 5 less.", "requirements": [recfix.rid("requirement", 1)]})

    def test_a_compliance_word_the_citations_do_not_hold_fails(self):
        self.fails("break a text rule", facts=self.fact("The tool is GDPR compliant.", self.w.pack.claim))

    def test_a_compliance_word_a_cited_claim_holds_is_allowed(self):
        recfix.put(self.w.room, "source-claim", 6, statement="The vendor describes the tool as GDPR compliant", source_type="opened-page",
                   source_url=optfix.URL, quote=optfix.QUOTE, retrieved=optfix.TODAY, snapshot=self.w.pack.snapshot)
        recs, _ = records.load_all(self.w.room, "room")
        claims = M.claims_by_snapshot(recs["source-claim"])[self.w.pack.snapshot]
        gates.store_run(self.w.room, M.VERIFIER_GATE, M.verifier_digest(recs["intake"][self.w.pack.snapshot], claims), "pass", "jacob",
                        subject=self.w.pack.snapshot,
                        verdicts=[{"claim": c["id"], "supports": True} for c in sorted(claims, key=lambda c: c["id"])])
        self.w.package(facts=self.fact("The tool is described as GDPR compliant.", recfix.rid("source-claim", 6)))
        self.assertEqual(self.gate()["state"], "PASS", self.gate()["note"])

    def test_a_product_name_the_citations_do_not_hold_fails(self):
        self.fails("break a text rule", facts=self.fact("We looked at ToolX for this.", self.w.pack.claim))

    def test_a_product_name_in_a_judgement_fails(self):
        self.fails("break a text rule", judgements=[{"text": "ToolX is the best fit."}])

    def test_an_internal_term_or_id_in_a_sentence_fails(self):
        self.fails("break a text rule", judgements=[{"text": "The gate passed for this requirement."}])
        self.fails("break a text rule", judgements=[{"text": "See sc_0000dead for details."}])

    def test_a_blank_sentence_fails(self):
        self.fails("break a text rule", judgements=[{"text": "   "}])

    def test_no_judgement_block_fails(self):
        self.fails("no 'Our judgement' block", judgements=[])

    def test_no_summary_fails(self):
        self.fails("no summary", summary="  ")

    def test_a_claim_with_a_query_string_url_cannot_back_a_fact(self):
        """Heads-up (d): a source address is client-facing; only a plain https address passes."""
        n = int(self.w.pack.claim.split("_")[1], 16)
        c = self.w.pack.rec("source-claim", n)
        c["source_url"] = "https://vendor.invalid/pricing?client=acme"
        self.w.pack.write("source-claim", n, c)
        self.w.package(render=False)
        problems = "; ".join(packagedoc.source_problems(self.w.room, *packagedoc._valid(self.w.room)))
        self.assertTrue("plain https address" in problems or "not class A" in problems, problems)

    def test_a_stale_package_after_a_requirement_change_fails(self):
        self.w.package()
        recfix.put(self.w.room, "requirement", 9, kind="need", statement="Another need", quote="x", source="typed",
                   source_ref="in_00000001:1")
        g = self.gate()
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("STALE", g["note"])

    def test_a_late_input_makes_the_package_stale(self):
        self.w.package()
        roomfix.put_input(self.w.room, 77, "The client wrote again.\n", source="typed")
        g = self.gate()
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("new input", g["note"])

    def test_a_package_built_on_an_older_recommendation_fails(self):
        recfix.put(self.w.room, "recommendation", 2, revision=2, option=self.w.pack.option_ids["zero-custom-code"], criteria_revision=0,
                   depends_on=[self.w.pack.claim])
        self.fails("older recommendation")

    def test_a_stale_cost_line_behind_the_package_fails(self):
        self.w.package(render=False)
        n = int(self.w.pack.option_ids["custom-build"].split("_")[1], 16)
        o = self.w.pack.rec("option", n)
        o["label"] = "Renamed after pricing"
        self.w.pack.write("option", n, o)
        self.assertIn("the options and prices behind it", "; ".join(packagedoc.source_problems(self.w.room, *packagedoc._valid(self.w.room))))

    def test_a_ruled_out_recommended_option_fails(self):
        n = int(self.w.pack.option_ids["zero-custom-code"].split("_")[1], 16)
        o = self.w.pack.rec("option", n)
        o["exclusion"] = {"basis": "fact", "reason": "a vendor limit", "claim": self.w.pack.claim}
        self.w.pack.write("option", n, o)
        self.w.package(render=False)
        self.assertTrue(packagedoc.source_problems(self.w.room, *packagedoc._valid(self.w.room)))

    def test_g7_never_raises_on_an_odd_record_it_fails_by_name(self):
        self.w.package()
        (self.w.room / recfix.path_of("package", 1)).write_text("{not json")
        g = self.gate()
        self.assertEqual(g["state"], "FAIL")


class RetainerTests(PkgCase):
    def retainer(self, **kw):
        base = dict(cost_line=self.w.pack.cost_ids["zero-custom-code"]["licences"], includes=["Fixes to what we built"],
                    exit_note="Either side may end it with a month's notice.")
        base.update(kw)
        return base

    def test_retainer_terms_render_from_a_monthly_cost_line(self):
        self.w.package(retainer=self.retainer(exit_note="Either side may end it with notice."))
        md = self.md()
        self.assertIn("## Keeping it running", md)
        self.assertRegex(md, r"Monthly fee: 20 / 20 / 30 a month")
        self.assertIn("Fixes to what we built", md)

    def test_a_retainer_citing_a_one_off_line_fails(self):
        self.w.package(render=False, retainer=self.retainer(cost_line=self.w.pack.cost_ids["zero-custom-code"]["exit"]))
        self.assertIn("monthly cost line", "; ".join(packagedoc.source_problems(self.w.room, *packagedoc._valid(self.w.room))))

    def test_a_retainer_with_a_typed_figure_fails(self):
        self.w.package(render=False, retainer=self.retainer(includes=["Up to 5 hours a month"]))
        self.assertTrue(packagedoc.source_problems(self.w.room, *packagedoc._valid(self.w.room)))


class TextSafetyTests(PkgCase):
    def test_markdown_and_html_syntax_in_the_text_is_escaped(self):
        self.w.package(summary="Use <b>plain</b> *words* and [links](x) only.")
        self.assertNotIn("<b>", self.html())
        self.assertIn("&lt;b&gt;", self.html())
        self.assertNotIn("[links](x)", self.md())

    def test_control_and_invisible_characters_never_reach_the_document(self):
        self.w.package(summary="Plain‮text​here\x07.")
        for t in (self.md(), self.html()):
            self.assertNotIn("‮", t)
            self.assertNotIn("​", t)
            self.assertNotIn("\x07", t)


class FreshProcessTests(PkgCase):
    """Heads-up (a): nothing here may depend on an import side effect: a real `eng approve` imports only cli and approve."""

    def test_signature_states_and_the_send_time_checks_are_the_same_in_a_process_that_imports_only_the_approve_verb(self):
        self.w.package()
        self.w.sign("jacob")
        want = [r["state"] for r in __import__("bwlib.approvals", fromlist=["x"]).evaluate(self.w.room)]
        code = ("import sys; sys.path[:0] = [%r, %r]\n"
                "from bwlib import approve, approvals, packagedoc\n"
                "print(','.join(r['state'] for r in approvals.evaluate(%r)))\n"
                "print(len(packagedoc.send_time_problems(%r, 'package')))\n"
                % (str(support.ROOT / "machinery" / "lib"), str(support.ROOT / "machinery" / "vendor"), str(self.w.room), str(self.w.room)))
        r = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, env={"PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual(r.returncode, 0, r.stderr)
        out = r.stdout.split()
        self.assertEqual(out[0].split(","), want)
        self.assertEqual(out[1], "0")


    def test_importing_the_approve_verb_loads_none_of_the_trust_gate_modules_and_a_package_signature_still_works_there(self):
        self.w.package()
        code = ("import sys; sys.path[:0] = [%r, %r]\n"
                "from bwlib import approve\n"
                "print(','.join(m for m in ('optionsgates', 'packagedoc', 'attack', 'messages') if 'bwlib.' + m in sys.modules))\n"
                % (str(support.ROOT / "machinery" / "lib"), str(support.ROOT / "machinery" / "vendor")))
        r = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, env={"PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual((r.returncode, r.stdout.strip()), (0, ""), r.stderr)
        self.assertEqual(self.w.sign("jacob"), 0, self.w.err.getvalue())     # the check is found by pack kind, not by an import


class _Pack:
    def __init__(self, snapshot, claim):
        self.snapshot, self.claim = snapshot, claim


if __name__ == "__main__":
    unittest.main()
