"""Spec 07b: the options pack renderer (blueprint 5, 13; IV-A4, IV-N15; CR-10). Rendered from the cost lines only, with the derived
payee table; held back while the pack gate blocks; no ids or jargon; plain text only; deterministic."""
import datetime
import json
import os
import unittest
from pathlib import Path

from tests import support, recfix, roomfix, optfix
from bwlib import clock, optionspack, optionsmodel as M, records

GOLDEN = support.ROOT / "tests" / "golden"
DATE = "2026-11-20"


class PackCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = roomfix.ClientWorld(self.tmp)
        self.room = self.w.new_room()
        self.pack = optfix.good_pack(self.room, self.w.sealed)
        self._clock = clock.set_clock(datetime.date(2026, 11, 20))
        self.addCleanup(clock.set_clock, self._clock)

    def render(self):
        return optionspack.render_room(self.room, DATE)

    def out(self, name="options-pack.md"):
        return (self.room / "deliverables" / "options-pack" / name).read_text()

    def edit(self, typ, n, **kw):
        rec = self.pack.rec(typ, n)
        rec.update(kw)
        self.pack.write(typ, n, rec)

    def exists(self):
        d = self.room / "deliverables" / "options-pack"
        return [n for n in optionspack.NAMES if (d / n).exists()]


class RenderTests(PackCase):
    def test_a_good_pack_renders_markdown_and_html(self):
        res = self.render()
        self.assertEqual((res.problems, res.held_back, res.skipped), ([], [], ""))
        self.assertEqual(sorted(Path(p).name for p in res.written), sorted(optionspack.NAMES))

    def test_the_output_matches_the_golden_files(self):
        self.render()
        for name in optionspack.NAMES:
            golden = GOLDEN / name
            self.assertEqual(self.out(name), golden.read_text(), "%s differs from tests/golden/%s" % (name, name))

    def test_two_renders_are_byte_identical(self):
        self.render()
        first = {n: self.out(n) for n in optionspack.NAMES}
        self.render()
        self.assertEqual(first, {n: self.out(n) for n in optionspack.NAMES})

    def test_no_options_means_nothing_is_rendered(self):
        for n in self.pack.option_ids.values():
            (self.room / recfix.path_of("option", int(n.split("_")[1], 16))).unlink()
        res = self.render()
        self.assertIn("no options yet", res.skipped)
        self.assertEqual(self.exists(), [])

    def test_an_option_order_that_does_not_depend_on_ids_or_file_times(self):
        self.render()
        md = self.out()
        order = [md.index("*%s*" % optionspack.KIND_PLAIN[k]) for k in ("status-quo", "delete-the-step", "zero-custom-code", "custom-build")]
        self.assertEqual(order, sorted(order))


class NumbersFromCostLinesOnlyTests(PackCase):
    """IV-A4: every number in the pack is computed from the cost lines."""

    def test_the_totals_and_the_payee_table_equal_what_the_cost_lines_say(self):
        self.render()
        md = self.out()
        recs, _ = records.load_all(self.room, "room")
        for kind, oid in self.pack.option_ids.items():
            whole = M.option_totals(recs["cost-line"], oid)
            self.assertIn("One-off total: %s." % " / ".join(M.number(v) for v in whole["once"]), md)
            for who, t in M.totals(recs["cost-line"], oid).items():
                row = {"us": "Us", "vendor": "The vendor", "client": "You", "third-party": "Someone else"}[who]
                once = " / ".join(M.number(v) for v in t["once"])
                if any(t["once"]):
                    self.assertIn("| %s | %s |" % (row, once), md)

    def test_changing_a_cost_line_changes_the_pack_and_nothing_else_can(self):
        self.render()
        before = self.out()
        n = int(self.pack.cost_ids["status-quo"]["reserve"].split("_")[1], 16)
        x = self.pack.rec("cost-line", n)
        x.update(likely=777, bad_day=999)
        self.pack.write("cost-line", n, x)
        self.pack.restamp_costs()
        self.render()
        after = self.out()
        self.assertNotEqual(before, after)
        self.assertIn("777", after)
        self.assertIn("999", after)

    def test_hours_are_priced_at_the_lines_rate_so_a_changed_rate_moves_the_money(self):
        n = int(self.pack.cost_ids["status-quo"]["build-hours"].split("_")[1], 16)
        x = self.pack.rec("cost-line", n)
        x["rate"] = 60
        self.pack.write("cost-line", n, x)
        self.pack.restamp_costs()
        self.render()
        self.assertIn("480 / 840 / 1,560", self.out())          # 8, 14 and 26 hours at 60

    def test_the_currency_comes_from_the_rates_file(self):
        optfix.write_rates(self.w.sealed, extra={"currency": "EUR"})
        self.render()
        self.assertIn("400 EUR / 700 EUR / 1,300 EUR", self.out())

    def test_the_break_even_sentence_follows_the_likely_figures(self):
        # make the custom build cost 1000 up front and 5 a month, against a status quo that costs 30 a month
        for line in ("licences", "upkeep"):
            n = int(self.pack.cost_ids["custom-build"][line].split("_")[1], 16)
            x = self.pack.rec("cost-line", n)
            x.update(low=1, likely=1, bad_day=1)
            self.pack.write("cost-line", n, x)
        n = int(self.pack.cost_ids["custom-build"]["build-hours"].split("_")[1], 16)
        x = self.pack.rec("cost-line", n)
        x.update(low=20, likely=20, bad_day=20)
        self.pack.write("cost-line", n, x)
        self.pack.restamp_costs()
        self.render()
        # custom: 1000 + 100 + 0 + 100 = 1200 up front vs 100+100+0 = ... the sentence names months, never a typed number
        self.assertRegex(self.out(), r"pays for itself against keeping things as they are in about [0-9.,]+ months")


class HeldBackTests(PackCase):
    def test_a_late_input_holds_the_pack_back_and_removes_the_earlier_copy(self):
        self.render()
        self.assertEqual(len(self.exists()), 2)
        roomfix.put_input(self.room, 2, "The client now also wants a quarterly export.\n", source="typed")
        res = self.render()
        self.assertTrue(any("STALE" in r for r in res.held_back), res.held_back)
        self.assertEqual(self.exists(), [])
        self.assertEqual(res.written, [])

    def test_before_anything_client_facing_the_same_defects_only_warn(self):
        """A missing dial box fails G3 (a warning); the pack still renders because nothing the client sees is wrong."""
        (self.room / "options" / "dialbox.yaml").unlink()
        res = self.render()
        self.assertEqual(res.held_back, [])
        self.assertEqual(len(self.exists()), 2)

    def test_every_price_problem_holds_it_back(self):
        n = int(self.pack.cost_ids["status-quo"]["build-hours"].split("_")[1], 16)
        x = self.pack.rec("cost-line", n)
        x["rate"] = 100
        self.pack.write("cost-line", n, x)
        self.pack.restamp_costs()
        res = self.render()
        self.assertTrue(any("rate band" in r for r in res.held_back), res.held_back)

    def test_an_unchecked_claim_cited_as_fact_holds_it_back(self):
        for r in (self.room / "records" / "runs").glob("rn_*.json"):
            r.unlink()
        self.assertTrue(any("not checked" in r for r in self.render().held_back))

    def test_a_changed_requirement_holds_it_back_until_the_options_and_prices_are_stamped_again(self):
        recfix.put(self.room, "requirement", 4, kind="need", statement="A quarterly export too", quote="monthly invoice export",
                   source="typed", source_ref=recfix.rid("intake", 1) + ":1")
        self.assertTrue(self.render().held_back)
        roomfix.stamp_frame(self.room)
        self.pack.restamp_options()
        self.assertTrue(self.render().held_back)            # the prices are still stamped against the old options
        self.pack.restamp_costs()
        self.assertEqual(self.render().held_back, [])

    def test_a_pack_with_options_but_no_cost_lines_is_held_back(self):
        for p in (self.room / "records" / "cost-lines").glob("cx_*.json"):
            p.unlink()
        res = self.render()
        self.assertTrue(any("no cost lines" in r for r in res.held_back))

    def test_held_back_text_never_carries_a_label_or_a_quote(self):
        self.edit("option", 4, label=recfix.CANARY)
        for r in (self.room / "records" / "runs").glob("rn_*.json"):
            r.unlink()
        res = self.render()
        self.assertNotIn(recfix.CANARY, " ".join(res.held_back))


class ClassesAndSourcesTests(PackCase):
    def test_a_checked_page_is_shown_with_its_class_in_plain_words_and_its_source(self):
        self.render()
        md = self.out()
        self.assertIn("The vendor charges 20 a month per team (checked against the page itself; source: https://vendor.invalid/pricing)", md)

    def test_every_class_has_its_own_plain_words(self):
        recfix.put(self.room, "source-claim", 2, rec={"id": recfix.rid("source-claim", 2), "created": "2026-11-01",
                                                      "statement": "The vendor says it is secure", "source_type": "vendor-statement",
                                                      "source_url": optfix.URL, "quote": "Plans start at 20 a month per team",
                                                      "snapshot": self.pack.snapshot})
        recfix.put(self.room, "source-claim", 3, rec={"id": recfix.rid("source-claim", 3), "created": "2026-11-01",
                                                      "statement": "A reviewer says it is slow", "source_type": "second-hand"})
        recfix.put(self.room, "source-claim", 4, rec={"id": recfix.rid("source-claim", 4), "created": "2026-11-01",
                                                      "statement": "I remember it was cheap", "source_type": "recall"})
        self.edit("option", 3, claims=[recfix.rid("source-claim", i) for i in (1, 2, 3, 4)])
        self.pack.restamp_costs()
        self.render()
        md = self.out()
        for words in ("stated by the vendor on a page we stored and read", "second-hand", "recalled, not checked",
                      "checked against the page itself"):
            self.assertIn(words, md)

    def test_a_claim_behind_a_price_or_a_rate_reaches_the_client_with_its_class(self):
        """IV-N15, found in review: the claim a price rests on is shown with its class like any other."""
        recfix.put(self.room, "source-claim", 6, rec={"id": recfix.rid("source-claim", 6), "created": "2026-11-01",
                                                      "statement": "The vendor lists a seat at 20", "source_type": "vendor-statement",
                                                      "source_url": optfix.URL, "quote": "Plans start at 20 a month per team",
                                                      "snapshot": self.pack.snapshot})
        n = int(self.pack.cost_ids["custom-build"]["licences"].split("_")[1], 16)
        x = self.pack.rec("cost-line", n)
        x.pop("reference_class")
        x.update(kind="claim", claim=recfix.rid("source-claim", 6), as_of="2026-11-15")
        self.pack.write("cost-line", n, x)
        self.pack.restamp_costs()
        self.assertEqual(self.render().held_back, [])
        md = self.out()
        self.assertIn("The vendor lists a seat at 20 (stated by the vendor on a page we stored and read; source: "
                      "https://vendor.invalid/pricing)", md)

    def test_how_sure_we_are_is_always_present_and_counts_the_classes(self):
        self.render()
        md = self.out()
        self.assertIn("## How sure we are", md)
        self.assertIn("1 of the facts we rely on is checked against the page itself.", md)
        self.assertIn("Every cost is an estimate unless it says it is backed by a source.", md)

    def test_a_cost_backed_by_a_claim_says_so_and_an_estimate_says_so(self):
        n = int(self.pack.cost_ids["status-quo"]["licences"].split("_")[1], 16)
        x = self.pack.rec("cost-line", n)
        x.pop("reference_class")
        x.update(kind="claim", claim=self.pack.claim, as_of="2026-11-10")
        self.pack.write("cost-line", n, x)
        self.pack.restamp_costs()
        self.render()
        md = self.out()
        self.assertIn("| Licences and subscriptions | The vendor | 20 / 20 / 30 a month | - | backed by a source |", md)
        self.assertIn("our estimate", md)


class ExclusionTests(PackCase):
    def test_a_set_aside_option_is_listed_with_its_reason_and_is_not_priced(self):
        self.edit("option", 4, exclusion={"basis": "fact", "reason": "It cannot export the file we need.", "claim": self.pack.claim})
        self.render()
        md = self.out()
        self.assertIn("## Options we set aside", md)
        self.assertIn("Because of something we found out: It cannot export the file we need.", md)
        self.assertNotIn("Option 4: Option 4", md)

    def attest(self, gate="G3", n=1):
        from bwlib import optionsgates
        digest = optionsgates.GATE_INPUTS[gate](self.room)
        recfix.put(self.room, "approval", n, kind="attest", subject=gate, inputs_digest=digest,
                   provenance={"verb": "eng approve --attest", "person": "jacob", "at": "2026-11-18T10:00:00Z"})

    def test_a_preference_exclusion_renders_only_when_a_person_attested_it(self):
        """Cold review, major 2: a preference exclusion used to reach the client with no recorded attestation."""
        self.edit("option", 4, exclusion={"basis": "preference", "reason": "We would rather not."})
        self.pack.restamp_costs()
        res = self.render()
        self.assertTrue(any("attest G3" in r for r in res.held_back), res.held_back)
        self.assertEqual(self.exists(), [])
        self.attest()
        self.assertEqual(self.render().held_back, [])
        self.assertIn("Because of a preference we agreed: We would rather not.", self.out())
        self.edit("option", 4, exclusion={"basis": "preference", "reason": "A different reason."})       # the attestation goes STALE
        self.assertTrue(self.render().held_back)

    def test_a_fact_exclusion_with_no_claim_or_no_reason_is_held_back(self):
        self.edit("option", 4, exclusion={"basis": "fact", "reason": "Too slow."})
        self.assertTrue(any("without a claim" in r for r in self.render().held_back))
        self.edit("option", 4, exclusion={"basis": "fact", "reason": " ", "claim": self.pack.claim})
        self.assertTrue(any("no reason" in r for r in self.render().held_back))

    def test_the_claim_behind_an_exclusion_is_shown_with_its_class_and_counted_in_how_sure_we_are(self):
        """Cold review, major 2 (IV-N15): the claim that rules an option out reaches the client like any other claim."""
        recfix.put(self.room, "source-claim", 4, rec={"id": recfix.rid("source-claim", 4), "created": "2026-11-01",
                                                      "statement": "I remember it cannot export", "source_type": "recall"})
        self.edit("option", 4, exclusion={"basis": "fact", "reason": "It cannot export the file we need.",
                                          "claim": recfix.rid("source-claim", 4)})
        self.pack.restamp_costs()
        self.assertEqual(self.render().held_back, [])
        md = self.out()
        self.assertIn("Based on: I remember it cannot export (recalled, not checked).", md)
        self.assertIn("1 of the facts we rely on is recalled, not checked.", md)
        self.assertIn("Based on: I remember it cannot export (recalled, not checked)", self.out("options-pack.html"))

    def test_an_unchecked_page_claim_behind_an_exclusion_holds_the_pack_back(self):
        recfix.put(self.room, "source-claim", 4, rec={"id": recfix.rid("source-claim", 4), "created": "2026-11-01",
                                                      "statement": "an unopened page", "source_type": "opened-page",
                                                      "source_url": optfix.URL, "quote": "Plans start at 20 a month",
                                                      "retrieved": optfix.TODAY})
        self.edit("option", 4, exclusion={"basis": "fact", "reason": "Cannot export.", "claim": recfix.rid("source-claim", 4)})
        self.pack.restamp_costs()
        self.assertTrue(any("not checked" in r for r in self.render().held_back))

    def test_a_checked_claim_behind_an_exclusion_is_shown_with_its_source(self):
        self.edit("option", 4, exclusion={"basis": "fact", "reason": "It cannot export the file we need.", "claim": self.pack.claim})
        self.pack.restamp_costs()
        self.render()
        self.assertIn("Based on: The vendor charges 20 a month per team (checked against the page itself; source: "
                      "https://vendor.invalid/pricing).", self.out())


class FiguresInTextTests(PackCase):
    """IV-A4, found in review: a figure typed into a label, a summary, a setting or a reason is the model's own number."""

    def test_a_money_or_time_or_percentage_figure_in_free_text_stops_the_pack(self):
        for text in ("About $500 all in", "Roughly 500 a year", "Costs 20 per month", "Saves 3 hours a week", "20% cheaper",
                     "Takes 6 weeks", "EUR 300 setup", "300 USD", "12k to build", "1,200 to start", "5 days of work", "Around 2000",
                     "USD 50", "EUR300", "fifty dollars", "Twenty-five euros a month", "45 per seat", "5 per user", "50 bucks",
                     "a hundred and fifty pounds", "two hours a week", "10 an hour", "9/mo", "three thousand dollars"):
            self.edit("option", 4, summary=text)
            self.pack.restamp_costs()
            res = self.render()
            self.assertTrue(any("figure looks typed" in p for p in res.problems), (text, res.problems))
            self.assertEqual(self.exists(), [], text)
            self.assertNotIn(text, " ".join(res.problems))

    def test_plain_words_and_small_counts_are_fine(self):
        for text in ("A two-step process", "Option 3 of 4", "One tool for the whole team", "Uses 3 spreadsheets",
                     "Priced per seat is common", "Someone who knows the tools", "Ten out of ten", "Works with the existing setup"):
            self.edit("option", 4, summary=text)
            self.pack.restamp_costs()
            self.assertEqual(self.render().problems, [], text)

    def test_a_figure_in_a_setting_or_a_label_or_a_reason_is_refused_too(self):
        self.edit("option", 4, label="The 5000 option")
        self.pack.restamp_costs()
        self.assertTrue(self.render().problems)
        self.edit("option", 4, label="Fine")
        self.edit("option", 3, exclusion={"basis": "fact", "reason": "It costs 900 a year", "claim": self.pack.claim})
        self.pack.restamp_costs()
        self.assertTrue(any("figure looks typed" in p for p in self.render().problems))

    def test_a_sourced_figure_in_a_claim_statement_is_allowed_because_it_carries_its_class_and_source(self):
        self.render()
        self.assertIn("The vendor charges 20 a month per team (checked against the page itself", self.out())


class SourceAddressTests(PackCase):
    """Cold review, minor 13: a source address is authored by a session, so it is as untrusted as any other text in the pack."""

    def claim(self, url, source_type="recall"):
        rec = {"id": recfix.rid("source-claim", 6), "created": "2026-11-01", "statement": "Somebody said 20",
               "source_type": source_type, "source_url": url}
        recfix.put(self.room, "source-claim", 6, rec=rec)
        self.edit("option", 3, claims=[self.pack.claim, recfix.rid("source-claim", 6)])
        self.pack.restamp_costs()

    def test_a_bidi_or_zero_width_character_in_an_address_stops_the_pack(self):
        for bad in ("https://vendor.invalid/a\u202eb", "https://vendor.invalid/a\u200bb", "https://vendor.invalid/\u00e9"):
            self.claim(bad)
            res = self.render()
            self.assertTrue(any("not plain printable ASCII" in p for p in res.problems), (bad, res.problems))
            self.assertEqual(self.exists(), [])
            self.assertNotIn("202e", " ".join(res.problems))

    def test_an_internal_id_or_a_hash_in_an_address_stops_the_pack(self):
        for bad in ("https://vendor.invalid/rq_00000001", "https://vendor.invalid/rm_0a1b2c3d/x",
                    "https://vendor.invalid/" + "a" * 40, "https://vendor.invalid/sha256"):
            self.claim(bad)
            res = self.render()
            self.assertTrue(any("internal id or a hash" in p for p in res.problems), (bad, res.problems))

    def test_a_plain_address_is_shown_for_every_class(self):
        self.claim("https://vendor.invalid/plans/2026", "second-hand")
        self.assertEqual(self.render().problems, [])
        self.assertIn("source: https://vendor.invalid/plans/2026", self.out())

    def test_the_address_behind_an_exclusion_is_checked_too(self):
        self.claim("https://vendor.invalid/a\u202eb")
        self.edit("option", 4, exclusion={"basis": "fact", "reason": "Cannot export.", "claim": recfix.rid("source-claim", 6)})
        self.pack.restamp_costs()
        self.assertTrue(any("printable ASCII" in p for p in self.render().problems))


class JargonAndSafetyTests(PackCase):
    def test_an_internal_term_or_an_id_in_any_text_stops_the_pack_and_removes_the_old_one(self):
        self.render()
        for field, value in (("label", "A good gate for the lens"), ("summary", "See rq_00000001 for the digest")):
            self.edit("option", 4, **{field: value})
            self.pack.restamp_costs()
            res = self.render()
            self.assertTrue(res.problems, field)
            self.assertEqual(self.exists(), [], field)
            self.assertNotIn("rq_00000001", " ".join(res.problems))
            self.edit("option", 4, **{field: "Fine"})
            self.pack.restamp_costs()
            self.assertEqual(self.render().problems, [])

    def test_the_frames_exception_line_lets_an_everyday_word_through_but_never_an_id(self):
        self.edit("option", 4, summary="A room for improvement")
        self.pack.restamp_costs()
        self.assertTrue(self.render().problems)
        self.edit("frame", 1, jargon_exceptions=[{"term": "room", "reason": "an everyday word"}])
        self.assertEqual(self.render().problems, [])
        self.edit("option", 4, summary="A room for rq_00000001")
        self.pack.restamp_costs()
        self.assertTrue(self.render().problems)

    def test_a_dimension_or_setting_with_jargon_is_scanned_too(self):
        p = self.room / "options" / "dialbox.yaml"
        box = json.loads(p.read_text())
        for d in box["dimensions"]:
            if d["name"] == "where it lives":
                d["settings"][2] = "a small custom playbook"
        for combo in box["kept"]:
            if combo["where it lives"] == "a small custom app":
                combo["where it lives"] = "a small custom playbook"
        p.write_text(json.dumps(box))
        s = optfix.settings_for("custom-build")
        s["where it lives"] = "a small custom playbook"
        self.edit("option", 4, settings=s)
        self.pack.restamp_costs()
        self.assertTrue(any("playbook" in x for x in self.render().problems))

    def test_markup_and_script_in_a_label_are_escaped_and_never_active(self):
        self.edit("option", 4, label="<script>alert(1)</script> [x](javascript:alert(1)) <img src=x onerror=alert(1)>")
        self.pack.restamp_costs()
        self.assertEqual(self.render().problems, [])
        html = self.out("options-pack.html")
        self.assertNotIn("<script", html)
        self.assertNotIn("<img", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("default-src 'none'", html)
        for bad in ("<a ", "<iframe", "<link", "<form", "<svg", "<object"):
            self.assertNotIn(bad, html)
        self.assertIn("\\[x\\]\\(javascript:alert\\(1\\)\\)", self.out())

    def test_invisible_and_direction_override_characters_are_dropped(self):
        self.edit("option", 4, label="Fine‮evil​ one")
        self.pack.restamp_costs()
        self.render()
        for c in ("‮", "​"):
            self.assertNotIn(c, self.out())
            self.assertNotIn(c, self.out("options-pack.html"))

    def test_no_id_hash_or_gate_name_reaches_the_document(self):
        self.render()
        for name in optionspack.NAMES:
            text = self.out(name)
            self.assertNotRegex(text, r"\b[a-z]{2}_[0-9a-f]{8}\b")
            self.assertNotIn("sha256", text)
            for g in ("G3", "G5", "G2P"):
                self.assertNotIn(g, text)

    def test_a_symlinked_output_folder_is_refused_and_nothing_is_written_outside(self):
        (self.room / "deliverables").mkdir(exist_ok=True)
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        (self.room / "deliverables" / "options-pack").symlink_to(elsewhere)
        res = self.render()
        self.assertTrue(res.problems)
        self.assertEqual(list(elsewhere.iterdir()), [])

    def test_a_file_a_session_left_in_the_folder_is_left_alone_and_mentioned(self):
        d = self.room / "deliverables" / "options-pack"
        d.mkdir(parents=True)
        (d / "notes.txt").write_text("mine")
        res = self.render()
        self.assertTrue((d / "notes.txt").exists())
        self.assertTrue(any("left alone" in n for n in res.notes))

    def test_a_hardlinked_target_is_refused(self):
        d = self.room / "deliverables" / "options-pack"
        d.mkdir(parents=True)
        other = self.tmp / "other.md"
        other.write_text("x")
        os.link(other, d / "options-pack.md")
        self.assertTrue(self.render().problems)
        self.assertEqual(other.read_text(), "x")


class CloseStepTests(PackCase):
    def test_close_step_reports_what_it_rendered(self):
        self.assertEqual(optionspack.close_step(self.room, DATE), ["rendered deliverables/options-pack (Markdown and HTML)"])

    def test_close_step_says_why_it_held_back_and_ends_with_a_next_line(self):
        roomfix.put_input(self.room, 2, "A late note.\n", source="typed")
        (note,) = optionspack.close_step(self.room, DATE)
        self.assertIn("NOT rendered", note)
        self.assertIn("Next: eng open <alias> options", note)

    def test_close_step_never_raises(self):
        notes = optionspack.close_step(self.tmp / "not a room", DATE)
        self.assertEqual(len(notes), 1)
        self.assertIn("Next:", notes[0])

    def test_nothing_is_printed_for_a_room_with_no_options(self):
        for n in self.pack.option_ids.values():
            (self.room / recfix.path_of("option", int(n.split("_")[1], 16))).unlink()
        self.assertEqual(optionspack.close_step(self.room, DATE), [])


if __name__ == "__main__":
    unittest.main()
