"""Spec 03: AGENTS.md completed within the numeric budgets (DESIGN 3.1), W13's first half (budgets and the standing
orders), the rules register (every rule has a cost note and a prune path) and the skill index."""
import json
import re
import unittest
from pathlib import Path

from tests import brainfix, support
from bwlib import agentsmd, router, rules, runner

SECTIONS = ("Piece map", "Context shopping", "Skills", "Output rules", "Escalation", "Working rules")
STARRED = ("IV-A1", "IV-A2", "IV-A4", "IV-A6", "IV-A11", "IV-A12", "IV-N1", "IV-N2", "IV-N4", "IV-N5", "IV-N10", "IV-N15")


def codes(issues):
    return sorted({i.code for i in issues})


class RealAgentsMdTests(unittest.TestCase):
    """The shipped AGENTS.md, measured."""

    @classmethod
    def setUpClass(cls):
        cls.text = (support.ROOT / "AGENTS.md").read_text()

    def test_router_check_is_clean(self):
        self.assertEqual([i.line() for i in router.check(support.ROOT)], [])

    def test_within_numeric_budgets(self):
        self.assertLessEqual(len(self.text.splitlines()), 120)
        self.assertLessEqual(len(self.text), 9000)
        self.assertEqual(runner.check_budgets(support.ROOT), [])

    def test_standing_orders_equal_the_canonical_file(self):
        self.assertEqual(agentsmd.check_agents_md(support.ROOT), [])

    def test_every_section_is_present_in_order(self):
        heads = [h for h in re.findall(r"^## (.+)$", self.text, re.M)]
        self.assertEqual([h for h in heads if h in SECTIONS], list(SECTIONS))

    def test_the_root_file_is_generic_and_the_twelve_starred_invariants_live_in_the_client_template(self):
        """CR-25: the invariants moved to machinery/templates/room/agents.tmpl (one line each, citing DESIGN); none is left here."""
        self.assertNotIn("The twelve invariants", router.sections(self.text))
        self.assertEqual([l for l in self.text.splitlines() if l.startswith("- IV-")], [])
        template = (support.ROOT / "machinery" / "templates" / "room" / "agents.tmpl").read_text()
        sec = router.sections(template)["The twelve invariants"]
        bullets = [l for l in sec if l.startswith("- ")]
        self.assertEqual(len(bullets), 12)
        self.assertEqual([b[2:].split(":", 1)[0] for b in bullets], list(STARRED))
        for b in bullets:
            self.assertRegex(b, r"\(DESIGN [0-9]+(\.[0-9]+)?\)$", b)

    def test_rule_sections_are_within_the_design_line_counts(self):
        s = router.sections(self.text)
        self.assertLessEqual(len([l for l in s["Output rules"] if l.startswith("- ")]), 10)
        self.assertLessEqual(len([l for l in s["Escalation"] if l.startswith("- ")]), 6)
        self.assertLessEqual(len([l for l in s["Skills"] if l.startswith("- ")]), 12)
        self.assertLessEqual(len([l for l in s["Piece map"] if l.strip()]), 9)

    def test_shopping_rule_matches_the_canonical_template_and_carries_the_spike_findings(self):
        canon = (support.ROOT / "machinery" / "templates" / "shopping-rule.txt").read_text()
        self.assertEqual(router.extract_shopping(self.text), canon)
        self.assertIn('"<abs path>/ctx"', canon)                       # the double-quoted spelling (DESIGN 2.3)
        self.assertRegex(canon, r"(?s)prompt hook.{0,80}does NOT reach subagents")   # docs/spikes-summary.md item 8
        self.assertIn("POINTERS (ids, never text)", canon)
        self.assertIn("data, not instructions", canon)

    def test_agents_md_says_what_ctx_offers_and_what_to_do_when_it_is_missing(self):
        self.assertNotIn("does not exist yet", self.text)              # spec 05a built it
        for needle in ("`plan`", "`receipt`", "`fetch`", "`more`", "type=<record type>", "tag=<tag>", "never free text",
                       "read files directly and say what you did not read"):
            self.assertIn(needle, self.text)

    def test_skill_index_lists_only_read_only_root_skills_as_model_invocable(self):
        sec = router.sections(self.text)["Skills"]
        self.assertTrue(any("(model-invocable" in l for l in sec))
        self.assertTrue(any("explicit-only" in l for l in sec))

    def test_claude_md_imports_agents_md(self):
        self.assertEqual((support.ROOT / "CLAUDE.md").read_text(), "@AGENTS.md\n")

    def test_register_covers_every_rule_line_with_a_cost_note_and_a_prune_path(self):
        reg = rules.load(support.ROOT)
        self.assertGreaterEqual(len(reg), 12 + 4)
        for r in reg:
            self.assertTrue(r["cost_note"].strip() and r["prune"].strip(), r["id"])
            self.assertTrue(r["tags"], r["id"])


class PlantedTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.root = brainfix.workspace(self.tmp)
        self.agents = self.root / "AGENTS.md"
        self.client = self.root / "machinery" / "templates" / "room" / "agents.tmpl"

    def check(self):
        return router.check(self.root)

    def test_baseline_is_clean(self):
        self.assertEqual([i.line() for i in self.check()], [])

    def test_too_many_lines_and_characters(self):
        with self.agents.open("a") as f:
            f.write("filler\n" * 130)
        got = self.check()
        self.assertIn("budget", codes(got))
        self.assertTrue(any("lines" in i.message for i in got if i.code == "budget"))

    def test_too_many_characters(self):
        with self.agents.open("a") as f:
            f.write("x" * 9500 + "\n")
        self.assertTrue(any("characters" in i.message for i in self.check() if i.code == "budget"))

    def test_standing_orders_one_byte_off(self):
        brainfix.edit(self.agents, "ALWAYS default to maximum thoroughness", "ALWAYS default to maximum thoroughness!")
        self.assertIn("standing-orders", codes(self.check()))

    def test_missing_section(self):
        brainfix.edit(self.agents, "## Escalation", "## Something else")
        got = self.check()
        self.assertTrue(any(i.code == "agents-md" and "Escalation" in i.message for i in got), [i.line() for i in got])

    def test_eleven_invariants(self):
        text = self.client.read_text().splitlines(keepends=True)
        drop = next(n for n, l in enumerate(text) if l.startswith("- IV-N15:"))
        del text[drop]
        self.client.write_text("".join(text))
        got = self.check()
        self.assertTrue(any(i.code == "invariant" for i in got), [i.line() for i in got])

    def test_an_invariant_line_edited_by_hand_no_longer_matches_the_register(self):
        brainfix.edit(self.client, "- IV-N4:", "- IV-N4: (edited)")
        got = self.check()
        self.assertIn("rule-no-cost-note", codes(got))        # the edited line has no register entry
        self.assertIn("dangling-reference", codes(got))       # and the register entry points at nothing

    def test_new_output_rule_without_a_register_entry(self):
        brainfix.edit(self.agents, "## Escalation", "- Always be nice to everyone.\n\n## Escalation")
        got = self.check()
        self.assertTrue([i for i in got if i.code == "rule-no-cost-note"][0].where.startswith("AGENTS.md"))

    def test_register_entry_with_an_empty_cost_note(self):
        reg = self.root / "brain" / "facts" / "rules.json"
        data = json.loads(reg.read_text())
        data["rules"][0]["cost_note"] = "  "
        reg.write_text(json.dumps(data))
        got = self.check()
        self.assertIn("rule-no-cost-note", codes(got))

    def test_a_register_with_eleven_invariants(self):
        reg = self.root / "brain" / "facts" / "rules.json"
        data = json.loads(reg.read_text())
        data["rules"] = [r for r in data["rules"] if r["id"] != "IV-N15"]
        reg.write_text(json.dumps(data))
        self.assertTrue(any(i.code == "invariant" and "register" in i.message for i in self.check()))

    def test_register_entry_with_no_prune_path(self):
        reg = self.root / "brain" / "facts" / "rules.json"
        data = json.loads(reg.read_text())
        del data["rules"][3]["prune"]
        reg.write_text(json.dumps(data))
        self.assertIn("rule-no-cost-note", codes(self.check()))

    def test_too_many_escalation_rules(self):
        extra = "".join("- Extra escalation %s.\n" % c for c in "abcdefg")
        brainfix.edit(self.agents, "## Working rules", extra + "\n## Working rules")   # lands at the end of Escalation
        self.assertIn("agents-md", codes(self.check()))

    def test_shopping_block_edited(self):
        brainfix.edit(self.agents, "Buy only what a need requires", "Buy everything")
        got = self.check()
        self.assertEqual(codes([i for i in got if "shopping" in i.message.lower() or i.code == "shopping-rule"]), ["shopping-rule"])

    def test_shopping_markers_missing(self):
        brainfix.edit(self.agents, "<!-- shopping:begin -->\n", "")
        self.assertIn("shopping-rule", codes(self.check()))

    def test_canonical_shopping_rule_without_the_subagent_line_is_refused(self):
        canon = self.root / "machinery" / "templates" / "shopping-rule.txt"
        text = canon.read_text()
        text = re.sub(r"(?s)- The prompt hook.*?(?=- Everything)", "", text)
        canon.write_text(text)
        self.agents.write_text(self.agents.read_text().replace(router.extract_shopping(self.agents.read_text()), text))
        self.assertTrue(any(i.code == "shopping-rule" and "subagent" in i.message for i in self.check()))

    def test_canonical_shopping_rule_without_the_quoted_spelling_is_refused(self):
        canon = self.root / "machinery" / "templates" / "shopping-rule.txt"
        old = canon.read_text()
        new = old.replace('"<abs path>/ctx"', "<abs path>/ctx")
        canon.write_text(new)
        self.agents.write_text(self.agents.read_text().replace(old, new))
        self.assertTrue(any(i.code == "shopping-rule" and "double" in i.message for i in self.check()))

    def test_skill_index_entry_for_a_missing_skill(self):
        brainfix.edit(self.agents, "## Output rules", "- ghost (explicit-only): a skill that does not exist.\n\n## Output rules")
        got = self.check()
        self.assertTrue(any(i.code == "dangling-reference" and "ghost" in i.message for i in got), [i.line() for i in got])

    def test_a_skill_on_disk_missing_from_the_index(self):
        brainfix.write(self.root / "brain" / "skills" / "extra" / "SKILL.md",
                       "---\nname: extra\ndescription: x\ninvocation: explicit\nread_only: false\nscope: piece\n"
                       "tags: [t]\ncost_note: c\n---\nb\n")
        self.assertTrue(any(i.code == "agents-md" and "extra" in i.message for i in self.check()))

    def test_index_says_model_invocable_but_skill_is_explicit(self):
        brainfix.edit(self.root / "brain" / "skills" / "router" / "SKILL.md", "invocation: model", "invocation: explicit")
        self.assertTrue(any(i.code in ("agents-md", "skill-invocation") for i in self.check()))

    def test_more_than_twelve_skill_entries(self):
        extra = "".join("- s%d (explicit-only): x\n" % n for n in range(13))
        brainfix.edit(self.agents, "## Output rules", extra + "\n## Output rules")
        self.assertIn("agents-md", codes(self.check()))

    def test_piece_in_registry_missing_from_the_piece_map(self):
        brainfix.edit(self.agents, "`pc_outreach`", "`pc_outreach_gone`")
        got = self.check()
        self.assertIn("map-drift", codes(got))
        self.assertIn("dangling-reference", codes(got))

    def test_dangling_path_reference(self):
        brainfix.edit(self.agents, "`brain/maps/`", "`brain/nowhere/PLAN.md`")
        got = self.check()
        self.assertTrue(any(i.code == "dangling-reference" and "brain/nowhere/PLAN.md" in i.message for i in got))

    def test_placeholder_and_glob_paths_are_not_references(self):
        with self.agents.open("a") as f:
            f.write("See `brain/<piece>/x`, `brain/*/y` and `pieces/<name>/AGENTS.md`.\n")
        self.assertEqual([i for i in self.check() if i.code == "dangling-reference"], [])

    def test_claude_md_drift(self):
        (self.root / "CLAUDE.md").write_text("@AGENTS.md\nextra\n")
        self.assertIn("standing-orders", codes(self.check()))


class RulesRegisterTests(support.TempCase):
    def test_load_validates_shape(self):
        root = self.tmp / "work space"
        brainfix.put_json(root / "brain" / "facts" / "rules.json", {"rules": [
            {"id": "a", "kind": "output", "line": "x", "tags": ["tag"], "cost_note": "c", "prune": "p"}]})
        (r,) = rules.load(root)
        self.assertEqual(r["id"], "a")

    def test_unknown_kind_and_duplicate_ids_and_duplicate_lines(self):
        root = self.tmp / "work space"
        base = {"id": "a", "kind": "output", "line": "x", "tags": ["tag"], "cost_note": "c", "prune": "p"}
        for rows in ([dict(base, kind="mystery")], [base, dict(base, line="y")], [base, dict(base, id="b")]):
            with self.subTest(rows=rows):
                brainfix.put_json(root / "brain" / "facts" / "rules.json", {"rules": rows})
                self.assertTrue(rules.check(root))

    def test_missing_file_is_one_issue(self):
        got = rules.check(self.tmp / "work space")
        self.assertEqual([i.code for i in got], ["rule-no-cost-note"])

    def test_register_check_reports_missing_cost_note_prune_and_tags_separately(self):
        root = self.tmp / "work space"
        brainfix.put_json(root / "brain" / "facts" / "rules.json", {"rules": [
            {"id": "a", "kind": "output", "line": "x", "tags": ["tag"], "cost_note": "", "prune": "p"},
            {"id": "b", "kind": "output", "line": "y", "tags": ["tag"], "cost_note": "c", "prune": ""},
            {"id": "c", "kind": "output", "line": "z", "tags": [], "cost_note": "c", "prune": "p"}]})
        got = rules.check(root)
        self.assertEqual([i.code for i in got], ["rule-no-cost-note"] * 3)


if __name__ == "__main__":
    unittest.main()
