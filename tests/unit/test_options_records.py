"""Spec 07b: the record types of the options and price step (claim, option, cost line, criteria, recommendation stub, the
anonymous pricing-history entry, the fetch allowlist) and their record-level validation. Synthetic data only."""
import json
import unittest
from pathlib import Path

from tests import support, recfix
from bwlib import records

NEW_ROOM = ("source-claim", "option", "cost-line", "criteria", "recommendation", "fetch-allowlist")


class TypeTableTests(unittest.TestCase):
    def test_the_new_types_exist_with_their_directories(self):
        want = {"source-claim": ("sc", "records/claims"), "option": ("op", "records/options"),
                "cost-line": ("cx", "records/cost-lines"), "criteria": ("cr", "records/criteria"),
                "recommendation": ("rc", "records/recommendations"), "pricing": ("pr", "pricing"),
                "fetch-allowlist": ("fa", "records/allowlists")}
        for t, (prefix, d) in want.items():
            self.assertEqual((records.TYPES[t]["prefix"], records.TYPES[t]["dir"]), (prefix, d), t)

    def test_the_room_types_belong_to_a_room_and_pricing_to_the_crm(self):
        for t in NEW_ROOM:
            self.assertEqual(records.TYPES[t]["kinds"], ("room",), t)
        self.assertEqual(records.TYPES["pricing"]["kinds"], ("crm",))

    def test_only_the_allowlist_is_a_human_act_and_its_verb_is_the_approve_form(self):
        self.assertTrue(records.TYPES["fetch-allowlist"]["human_act"])
        self.assertEqual(records.TYPES["fetch-allowlist"]["verbs"], ("eng approve --domains",))
        for t in ("source-claim", "option", "cost-line", "criteria", "recommendation", "pricing"):
            self.assertFalse(records.TYPES[t]["human_act"], t)


class RoomRecordCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.room = recfix.container(self.tmp / "room dir", "room", scope="rm_00000001")

    def problems(self, level="error"):
        return [p for p in records.validate(self.room, "room") if p.level == level]

    def put(self, typ, n=1, **kw):
        return recfix.put(self.room, typ, n, **kw)


class ValidRecordsTests(RoomRecordCase):
    def test_a_valid_record_of_each_new_room_type_validates_clean(self):
        self.put("option", 1)
        self.put("source-claim", 1)
        self.put("cost-line", 1)
        self.put("criteria", 1)
        self.put("recommendation", 1)
        self.put("fetch-allowlist", 1)
        self.assertEqual([p for p in records.validate(self.room, "room", people={"jacob"}) if p.level == "error"], [])

    def test_the_new_records_load_into_their_own_buckets(self):
        self.put("option", 1)
        self.put("cost-line", 1)
        recs, probs = records.load_all(self.room, "room")
        self.assertEqual(list(recs["option"]), [recfix.rid("option", 1)])
        self.assertEqual(list(recs["cost-line"]), [recfix.rid("cost-line", 1)])
        self.assertEqual(probs, [])


class ClaimTests(RoomRecordCase):
    def test_a_claim_that_carries_a_class_field_is_rejected_because_the_class_is_derived(self):
        rec = recfix.make("source-claim", 1)
        rec["class"] = "A"
        self.put("source-claim", 1, rec=rec)
        errs = self.problems()
        self.assertTrue(any("unexpected property" in p.message for p in errs), errs)

    def test_an_unknown_source_type_or_a_non_https_url_is_rejected(self):
        self.put("source-claim", 1, source_type="hearsay")
        self.put("source-claim", 2, source_url="http://vendor.invalid/x")
        self.put("source-claim", 3, source_url="https://vendor.invalid/a b")
        self.assertEqual(len({p.path for p in self.problems()}), 3)

    def test_a_quote_over_the_word_cap_is_rejected(self):
        self.put("source-claim", 1, quote=" ".join(["word"] * 61))
        self.assertTrue(any("word cap" in p.message for p in self.problems()))

    def test_a_dependency_on_an_unknown_claim_is_a_warning_not_a_vanishing_record(self):
        rec =recfix.make("source-claim", 1, source_type="recall", depends_on=["sc_deadbeef"])
        rec.pop("source_url"), rec.pop("snapshot"), rec.pop("quote"), rec.pop("retrieved")
        self.put("source-claim", 1, rec=rec)
        warns = [p for p in records.validate(self.room, "room") if "unknown claim" in p.message]
        self.assertEqual(len(warns), 1)
        self.assertFalse(warns[0].blocks)


class OptionTests(RoomRecordCase):
    def test_settings_must_be_a_non_empty_map_of_plain_strings(self):
        self.put("option", 1, settings={})
        self.put("option", 2, settings={"build": 3})
        self.put("option", 3, settings={"build": ""})
        self.assertEqual(len({p.path for p in self.problems()}), 3)

    def test_a_claim_or_linchpin_support_that_does_not_exist_is_a_warning(self):
        self.put("option", 1, claims=["sc_deadbeef"], linchpins=[{"what": "it works", "supports": ["sc_cafebabe"]}])
        warns = [p for p in records.validate(self.room, "room") if p.level == "warn"]
        self.assertEqual(len(warns), 2, warns)

    def test_an_exclusion_needs_a_basis_from_the_closed_pair(self):
        self.put("option", 1, exclusion={"basis": "vibes", "reason": "no"})
        self.assertEqual(len(self.problems()), 1)
        self.put("option", 2, exclusion={"basis": "fact", "reason": "it cannot export", "claim": recfix.rid("source-claim", 1)})
        self.assertEqual(len(self.problems()), 1)   # the valid one adds nothing


class CostLineTests(RoomRecordCase):
    def test_negative_numbers_are_rejected(self):
        self.put("cost-line", 1, low=-1)
        self.put("cost-line", 2, bad_day=-0.5)
        self.put("cost-line", 3, rate=-40)
        self.assertEqual(len({p.path for p in self.problems()}), 3)

    def test_a_date_that_does_not_exist_is_an_error_not_a_crash_in_the_price_gate(self):
        """Found in review: 2026-02-30 matches the schema pattern; `as_of` is now checked as a real calendar date."""
        for bad in ("2026-02-30", "2026-13-01", "2026-00-10"):
            self.put("cost-line", 1, as_of=bad)
            self.assertTrue(any("not a real calendar date" in p.message for p in self.problems()), bad)

    def test_the_blanks_the_price_gate_names_do_not_make_the_record_vanish(self):
        """A cost line with no kind label and no numbers is a valid RECORD (the gate fails it by name), so it stays on the board."""
        self.put("cost-line", 1, rec={"id": recfix.rid("cost-line", 1), "created": "2026-11-01",
                                      "option": recfix.rid("option", 1), "line": "licences", "payee": "vendor",
                                      "unit": "currency-per-month"})
        self.assertEqual(self.problems(), [])

    def test_a_rate_source_must_be_the_rate_band_or_a_claim_id(self):
        self.put("cost-line", 1, rate_source="my gut")
        self.put("cost-line", 2, rate_source="rates:rate_band")
        self.put("cost-line", 3, rate_source=recfix.rid("source-claim", 1))
        self.assertEqual({p.path for p in self.problems()}, {recfix.path_of("cost-line", 1)})

    def test_an_unknown_line_payee_or_unit_is_rejected(self):
        self.put("cost-line", 1, line="beer")
        self.put("cost-line", 2, payee="mum")
        self.put("cost-line", 3, unit="beans")
        self.assertEqual(len({p.path for p in self.problems()}), 3)

    def test_a_dangling_option_is_a_warning(self):
        self.put("cost-line", 1)
        self.assertTrue(any("unknown option" in p.message for p in records.validate(self.room, "room")))


class CriteriaTests(RoomRecordCase):
    def test_weights_are_positive_names_are_unique_and_the_revision_is_not_negative(self):
        self.put("criteria", 1, criteria=[{"name": "cost", "weight": 0}])
        self.put("criteria", 2, criteria=[{"name": "cost", "weight": 1}, {"name": "Cost ", "weight": 2}])
        self.put("criteria", 3, revision=-1)
        self.put("criteria", 4, criteria=[])
        self.assertEqual(len({p.path for p in self.problems()}), 4)

    def test_two_records_of_one_revision_are_an_error(self):
        self.put("criteria", 1, revision=0)
        self.put("criteria", 2, revision=0)
        self.assertTrue(any("same revision" in p.message for p in self.problems()))


class RecommendationTests(RoomRecordCase):
    def test_a_stub_that_names_a_missing_option_or_dependency_warns(self):
        self.put("recommendation", 1, depends_on=["cx_deadbeef"])
        msgs = [p.message for p in records.validate(self.room, "room") if p.level == "warn"]
        self.assertEqual(len(msgs), 2, msgs)   # the option and the dependency

    def test_two_records_of_one_revision_are_an_error(self):
        self.put("recommendation", 1, revision=1)
        self.put("recommendation", 2, revision=1)
        self.assertTrue(any("same revision" in p.message for p in self.problems()))


class RecommendationReasoningTests(RoomRecordCase):
    """T26: the price playbook's reasoning output lives in the recommendation stub, an obligation a person samples (warnings)."""

    def test_a_stub_with_no_reasoning_fields_warns_about_nothing(self):
        self.put("recommendation", 1, option=recfix.rid("option", 1))
        self.put("option", 1)
        self.assertEqual([p for p in records.validate(self.room, "room") if p.level == "warn"], [])

    def test_an_empty_falsification_list_an_unanswered_lens_and_an_undeclared_answer_each_warn(self):
        self.put("option", 1)
        self.put("recommendation", 1, declared_lenses=["can-we-undo-it", "who-looks-after-it"],
                 lens_answers=[{"lens": "can-we-undo-it", "answer": "yes, in a day"}, {"lens": "flip-it-around", "answer": "x"}],
                 falsification=[])
        msgs = sorted(p.message for p in records.validate(self.room, "room") if p.level == "warn")
        self.assertEqual(len(msgs), 3, msgs)
        self.assertTrue(any("falsification" in m for m in msgs))
        self.assertTrue(any("no answer" in m for m in msgs))
        self.assertTrue(any("not declared" in m for m in msgs))

    def test_a_complete_one_is_clean(self):
        self.put("option", 1)
        self.put("recommendation", 1, declared_lenses=["can-we-undo-it"],
                 lens_answers=[{"lens": "can-we-undo-it", "answer": "yes"}],
                 falsification=[{"claim_id": "cx_00000001", "attempt": "looked for a cheaper rate", "result": "none"}])
        self.assertEqual([p for p in records.validate(self.room, "room") if p.level == "warn"], [])


class PricingEntryTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.crm = recfix.container(self.tmp / "crm dir", "crm", scope="pc_business")

    def problems(self):
        return [p for p in records.validate(self.crm, "crm") if p.level == "error"]

    def test_a_valid_entry_validates(self):
        recfix.put(self.crm, "pricing", 1)
        self.assertEqual(self.problems(), [])

    def test_no_field_can_hold_a_room_id_free_text_or_an_exact_date(self):
        for extra in ({"room": "rm_7f3a2b1c"}, {"note": "for Example Co"}, {"date": "2026-11-03"}, {"client": "x"},
                      {"source": "rm_00000001"}):
            rec = recfix.make("pricing", 1)
            rec.update(extra)
            recfix.put(self.crm, "pricing", 1, rec=rec)
            self.assertTrue(any("unexpected property" in p.message for p in self.problems()), extra)

    def test_a_task_class_outside_the_closed_list_and_a_non_quarter_are_rejected(self):
        recfix.put(self.crm, "pricing", 1, task_class="Example Co migration")
        recfix.put(self.crm, "pricing", 2, quarter="2026-11-03")
        recfix.put(self.crm, "pricing", 3, quarter="2026-Q5")
        self.assertEqual(len({p.path for p in self.problems()}), 3)

    def test_hours_must_be_ordered_and_not_negative_and_actual_hours_too(self):
        recfix.put(self.crm, "pricing", 1, hours={"low": 20, "likely": 10, "bad_day": 30})
        recfix.put(self.crm, "pricing", 2, hours={"low": -1, "likely": 2, "bad_day": 3})
        recfix.put(self.crm, "pricing", 3, actual_hours=-4)
        self.assertEqual(len({p.path for p in self.problems()}), 3)

    def test_hours_are_quarter_hours_so_the_numbers_cannot_carry_an_identifying_mark(self):
        """Found in review: a long fraction is a covert channel for a client's identity into the shared pricing history."""
        recfix.put(self.crm, "pricing", 1, hours={"low": 8.0, "likely": 14.25, "bad_day": 26.5})
        recfix.put(self.crm, "pricing", 2, hours={"low": 8.123456, "likely": 14, "bad_day": 26})
        recfix.put(self.crm, "pricing", 3, actual_hours=17.33)
        recfix.put(self.crm, "pricing", 4, hours={"low": 8, "likely": 14, "bad_day": 10001})
        self.assertEqual({p.path for p in self.problems()}, {recfix.path_of("pricing", n) for n in (2, 3, 4)})

    def test_a_pricing_entry_does_not_belong_in_a_room(self):
        room = recfix.container(self.tmp / "room2", "room", scope="rm_00000002")
        self.assertNotIn("pricing", records.load_all(room, "room")[0])


class ObjectTagTests(RoomRecordCase):
    def test_a_record_file_containing_a_yaml_object_tag_is_rejected_as_not_a_record(self):
        p = Path(self.room) / recfix.path_of("option", 1)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("!!python/object/apply:os.system ['true']\n")
        self.assertTrue(any("not a valid JSON record" in e.message for e in self.problems()))

    def test_a_tag_smuggled_inside_a_json_string_is_just_text_and_never_executed(self):
        self.put("option", 1, label="!!python/object/apply:os.system ['true']")
        self.assertEqual(self.problems(), [])


if __name__ == "__main__":
    unittest.main()
