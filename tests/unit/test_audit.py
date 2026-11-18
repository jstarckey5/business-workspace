"""W4: the audit finds a planted contradiction, a planted map drift, a rule with no cost note, a lesson missing a field,
a spec without tests and a delta-table violation (the last two have their own files), plus dangling references, expired
lessons, budgets and client names. Every plant is a one-line change to a known-good copy of the real tree, and each
test asserts which finding appears AND that nothing unrelated fails, so a plant cannot pass by accident."""
import datetime as dt
import json
import unittest

from tests import brainfix, support
from bwlib import audit, maps

TODAY = dt.date(2026, 11, 17)
PINS = {"claude": "model-a-1"}


def lesson(**kw):
    rec = {
        "id": "ls_0a1b2c3d", "line": "Run the unit suite before every commit.",
        "cost_note": "Costs a short wait; prevents a broken commit from reaching a reviewer.",
        "piece": "any", "phase": "close", "scope": "workspace", "when": "before-close", "tags": ["tests", "process"],
        "evidence_id": "lc_4d5e6f70", "failing_case": "A commit went out with a failing test because the suite was skipped.",
        "applies_to": ["any"],
        "tested_on": [{"agent": "claude", "model": "model-a-1", "date": "2026-11-01", "verdict": "followed"}],
        "expires": "2027-05-01", "derived_into": [],
    }
    rec.update(kw)
    return rec


def fact(**kw):
    rec = {"id": "ft_0a1b2c3d", "subject": "tool-limit", "value": "limit is ten", "claim": "The tool allows ten items.",
           "source_url": "https://docs.example.invalid/limits", "quote": "At most ten items are allowed per call.",
           "as_of": "2026-11-01", "expires": "2027-02-01", "tags": ["tools"]}
    rec.update(kw)
    return rec


class World(support.TempCase):
    def setUp(self):
        super().setUp()
        self.root = brainfix.workspace(self.tmp)
        self.pcs = brainfix.pieces(self.root)
        self.clones = maps.Clones(present={p["id"] for p in self.pcs}, unregistered=[])

    def run_audit(self, names=lambda: [], pins=None, **kw):
        return audit.run(self.root, identifiers=names, today=kw.pop("today", TODAY), clones=kw.pop("clones", self.clones),
                         cfg={}, pins=PINS if pins is None else pins, **kw)

    def fails(self, **kw):
        return [i for i in self.run_audit(**kw) if i.level == "fail"]

    def codes(self, **kw):
        return sorted({i.code for i in self.fails(**kw)})

    def put_lesson(self, **kw):
        rec = lesson(**kw)
        return brainfix.put_json(self.root / "brain" / "lessons" / (rec["id"] + ".yaml"), rec)

    def put_fact(self, **kw):
        rec = fact(**kw)
        return brainfix.put_json(self.root / "brain" / "facts" / (rec["id"] + ".json"), rec)


class BaselineTests(World):
    def test_a_known_good_tree_has_no_failures(self):
        self.assertEqual([i.line() for i in self.fails()], [])

    def test_the_report_names_the_checks_it_ran(self):
        self.assertEqual(audit.CHECKS, ("content", "lessons", "contradictions", "budgets", "specs", "delta-table", "names",
                                       "generated-files"))

    def test_lessons_and_facts_that_are_fine_stay_fine(self):
        self.put_lesson()
        self.put_fact()
        self.assertEqual(self.fails(), [])


class PlantedContradictionTests(World):
    def test_two_lessons_that_contradict(self):
        self.put_lesson()
        self.put_lesson(id="ls_11111111", line="Do not run the unit suite before every commit.")
        self.assertEqual(self.codes(), ["contradiction"])

    def test_two_live_facts_with_one_subject_and_two_values(self):
        self.put_fact()
        self.put_fact(id="ft_00000002", value="limit is twenty")
        got = self.fails()
        self.assertEqual([i.code for i in got], ["contradiction"])
        self.assertIn("ft_00000002", got[0].message)

    def test_a_stated_budget_that_disagrees_with_the_enforced_one(self):
        brainfix.edit(self.root / "design" / "DESIGN.md", "**at most 120 lines and 9,000 characters**",
                      "**at most 120 lines and 12,000 characters**")
        got = self.fails()
        self.assertEqual([i.code for i in got], ["contradiction"])
        self.assertIn("design/DESIGN.md", got[0].where)

    def test_a_context_budget_that_disagrees(self):
        brainfix.edit(self.root / "design" / "DESIGN.md", "`CONTEXT.md`: at most 6,000 characters", "`CONTEXT.md`: at most 8,000 characters")
        self.assertEqual(self.codes(), ["contradiction"])

    def test_the_budget_statement_in_agents_md_itself(self):
        brainfix.edit(self.root / "AGENTS.md", "at most 120 lines and 9,000 characters", "at most 150 lines and 9,000 characters")
        self.assertIn("contradiction", self.codes())

    def test_the_same_statement_everywhere_is_not_a_contradiction(self):
        self.assertNotIn("contradiction", self.codes())


class PlantedDriftAndDanglingTests(World):
    def test_map_drift(self):
        brainfix.edit(self.root / "brain" / "maps" / "PIECES.md", "path=pieces/business", "path=pieces/biz")
        self.assertEqual(self.codes(), ["map-drift"])

    def test_map_drift_against_what_is_cloned(self):
        got = self.fails(clones=maps.Clones(present={p["id"] for p in self.pcs}, unregistered=["pieces/stray"]))
        self.assertEqual([i.code for i in got], ["map-drift"])

    def test_a_dangling_reference_from_the_router(self):
        brainfix.edit(self.root / "AGENTS.md", "`brain/maps/`", "`brain/nowhere/PLAN.md`")
        self.assertEqual(self.codes(), ["dangling-reference"])

    def test_a_dangling_memory_source(self):
        brainfix.edit(self.root / "brain" / "memory" / "wrong-account-push.md", "Source: PLAN.md", "Source: docs/gone.md")
        self.assertEqual(self.codes(), ["dangling-reference"])

    def test_a_dangling_piece_id_in_the_impact_matrix(self):
        brainfix.edit(self.root / "brain" / "maps" / "CHANGE-IMPACT.md", "pc_business interactions", "pc_gone interactions")
        self.assertEqual(self.codes(), ["dangling-reference"])

    def test_a_lesson_naming_a_piece_that_is_not_registered(self):
        self.put_lesson(piece="pc_gone")
        self.assertEqual(self.codes(), ["lesson"])


class PlantedRuleAndLessonTests(World):
    def test_a_rule_with_no_cost_note(self):
        reg = self.root / "brain" / "facts" / "rules.json"
        data = json.loads(reg.read_text())
        data["rules"][2]["cost_note"] = ""
        reg.write_text(json.dumps(data))
        got = self.fails()
        self.assertEqual([i.code for i in got], ["rule-no-cost-note"])

    def test_a_new_agents_md_rule_with_no_register_entry(self):
        brainfix.edit(self.root / "AGENTS.md", "## Escalation", "- Be excellent to each other.\n\n## Escalation")
        # the new rule is also copied into every piece's generated AGENTS.md, so the hash list is stale until regenerated (02b)
        self.assertEqual(self.codes(), ["generated-files", "rule-no-cost-note"])

    def test_a_skill_with_no_cost_note(self):
        p = self.root / "brain" / "skills" / "router" / "SKILL.md"
        p.write_text("\n".join(l for l in p.read_text().splitlines() if not l.startswith("cost_note:")) + "\n")
        # an invalid skill source cannot be generated either (02b): the generated files cannot be verified, so that fails too
        self.assertEqual(self.codes(), ["generated-files", "rule-no-cost-note"])

    def test_a_lens_with_no_cost_note(self):
        p = self.root / "brain" / "lenses" / "flip-it-around.md"
        p.write_text("\n".join(l for l in p.read_text().splitlines() if not l.startswith("Cost note:")) + "\n")
        self.assertEqual(self.codes(), ["lens"])

    def test_a_lesson_missing_a_field(self):
        rec = lesson()
        del rec["failing_case"]
        brainfix.put_json(self.root / "brain" / "lessons" / "ls_0a1b2c3d.yaml", rec)
        got = self.fails()
        self.assertEqual([i.code for i in got], ["lesson"])
        self.assertIn("failing_case", got[0].message)

    def test_an_expired_lesson(self):
        self.put_lesson(expires="2026-11-10")
        self.assertEqual(self.codes(), ["expired-lesson"])

    def test_a_stale_verdict_is_a_warning_not_a_failure(self):
        self.put_lesson()
        issues = self.run_audit(pins={"claude": "model-a-2"})
        self.assertEqual([(i.code, i.level) for i in issues if i.code == "stale-verdict"], [("stale-verdict", "warn")])
        self.assertEqual([i for i in issues if i.level == "fail"], [])

    def test_a_model_invocable_skill_that_is_not_read_only(self):
        brainfix.edit(self.root / "brain" / "skills" / "index" / "SKILL.md", "read_only: true", "read_only: false")
        self.assertEqual(self.codes(), ["generated-files", "skill-invocation"])


class PlantedSpecAndDeltaTests(World):
    """W4's last two plants, through the audit itself (their own files test the checks in depth)."""

    def test_a_spec_without_tests(self):
        brainfix.edit(self.root / "specs" / "03-brain.md", "## Tests (write first)", "## Checks (write first)")
        got = self.fails()
        self.assertEqual([i.code for i in got], ["spec-without-tests"])
        self.assertIn("specs/03-brain.md", got[0].where)

    def test_a_delta_table_row_naming_a_heading_that_does_not_exist(self):
        brainfix.edit(self.root / "design" / "DESIGN.md", "| `design/DESIGN.md` 6.6 |", "| `design/DESIGN.md` 6.9.9 |")
        got = self.fails()
        self.assertEqual([i.code for i in got], ["delta-table"])
        self.assertIn("6.9.9", got[0].message)

    def test_a_delta_table_row_naming_a_file_that_does_not_exist(self):
        brainfix.edit(self.root / "design" / "DESIGN.md", "| `specs/05a-context-shop-core.md` |", "| `specs/99-gone.md` |")
        self.assertEqual(self.codes(), ["delta-table"])

    def test_a_spec_that_states_a_rule_the_table_replaced(self):
        with (self.root / "specs" / "03-brain.md").open("a") as f:
            f.write("\nExactly two collaborators on the repository.\n")
        got = self.fails()
        self.assertEqual([i.code for i in got], ["delta-table"])
        self.assertIn("specs/03-brain.md", got[0].where)

    def test_a_row_whose_cited_place_no_longer_states_the_replacement(self):
        text = (self.root / "design" / "DESIGN.md").read_text()
        head, sep, rest = text.partition("## 9. Two people and operations")
        body, sep2, tail = rest.partition("## 10. ")
        (self.root / "design" / "DESIGN.md").write_text(head + sep + body.replace("expected collaborator count", "headcount") + sep2 + tail)
        self.assertEqual(self.codes(), ["delta-table"])


class PlantedBudgetAndNameTests(World):
    def test_agents_md_over_budget(self):
        with (self.root / "AGENTS.md").open("a") as f:
            f.write("filler\n" * 60)
        self.assertEqual(self.codes(), ["budget"])

    def test_standing_orders_edited(self):
        brainfix.edit(self.root / "AGENTS.md", "ALWAYS default to maximum thoroughness", "ALWAYS default to maximum haste")
        self.assertEqual(self.codes(), ["standing-orders"])

    def test_a_client_name_in_the_brain_is_found_without_being_printed(self):
        brainfix.edit(self.root / "brain" / "memory" / "wrong-account-push.md", "Cost note: One short note;",
                      "Cost note: Zebra Holdings lost one. One short note;")
        got = self.fails(names=lambda: ["Zebra Holdings"])
        self.assertEqual([i.code for i in got], ["names-in-brain"])
        self.assertIn("wrong-account-push.md", got[0].where)
        for i in got:
            self.assertNotIn("Zebra", i.line())

    def test_a_client_name_in_the_map(self):
        with (self.root / "brain" / "maps" / "FLOWS.md").open("a") as f:
            f.write("\nNote: Zebra Holdings uses the room profile.\n")
        self.assertEqual(self.codes(names=lambda: ["zebra holdings"]), ["names-in-brain"])

    def test_the_identifier_provider_failing_is_a_failure_not_a_silent_pass(self):
        def boom():
            raise OSError("registry unreadable")
        got = self.fails(names=boom)
        self.assertEqual(sorted({i.code for i in got}), ["identifier-scan-unavailable"])
        self.assertEqual(len([i for i in got if i.code == "identifier-scan-unavailable"]), 1)

    def test_short_alias_matches_whole_words_only(self):
        self.assertEqual(self.codes(names=lambda: ["zq"]), [])


class OrchestrationTests(World):
    def test_findings_are_sorted_with_failures_first(self):
        self.put_lesson(expires="2026-11-10")
        self.put_lesson(id="ls_11111111", line="Check the plan twice.", expires="2027-02-01", tested_on=[])
        order = [i.level for i in self.run_audit(pins={"claude": "model-a-2"})]
        self.assertEqual(order, sorted(order, key=lambda l: {"fail": 0, "warn": 1, "info": 2}[l]))

    def test_summary_counts(self):
        self.put_lesson(expires="2026-11-10")
        s = audit.summary(self.run_audit())
        self.assertEqual(s["fail"], 1)
        self.assertIn("lessons", s["checks"])

    def test_an_unreadable_map_file_is_a_finding_not_a_crash(self):
        (self.root / "brain" / "maps" / "PIECES.md").write_bytes(b"\xff\xfe")
        got = self.fails()
        self.assertTrue(got)
        self.assertEqual({i.code for i in got}, {"map-drift"})

    def test_a_check_that_raises_is_a_failure_not_a_silent_pass(self):
        from unittest import mock
        with mock.patch.object(audit.budgets, "check", side_effect=RuntimeError("boom")):
            got = self.fails()
        self.assertEqual([i.code for i in got], ["audit-error"])
        self.assertIn("budgets", got[0].where)
        self.assertNotIn("boom", got[0].line())

    def test_the_same_failure_from_two_checks_is_reported_once(self):
        brainfix.edit(self.root / "AGENTS.md", "ALWAYS default to maximum thoroughness", "ALWAYS default to maximum haste")
        got = [i for i in self.fails() if i.code == "standing-orders" and i.where == "AGENTS.md"]
        self.assertEqual(len(got), 1)


class RealRepoTests(unittest.TestCase):
    def test_the_committed_tree_audits_clean(self):
        import json as _json
        pcs = _json.loads((support.ROOT / "registry" / "pieces.yaml").read_text())
        clones = maps.Clones(present={p["id"] for p in pcs}, unregistered=[])
        got = audit.run(support.ROOT, identifiers=lambda: [], today=TODAY, clones=clones, cfg={}, pins={})
        self.assertEqual([i.line() for i in got if i.level == "fail"], [])


if __name__ == "__main__":
    unittest.main()
