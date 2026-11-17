"""W4 (delta table): a row of DESIGN section 14 whose 'Where specified' cell names a file or heading that does not exist,
or a rule stated in a spec that contradicts the row's 'Replaced by', is a violation. The contradiction check is driven by
`machinery/audit/delta-checks.json` (a pattern per replaced rule, each with an example the self-test must catch)."""
import json
import re
import unittest

from tests import brainfix, support
from bwlib import delta

DESIGN = "design/DESIGN.md"


def finds(issues, text):
    return [i for i in issues if text in i.message or text in i.where]


class ParseTests(unittest.TestCase):
    def setUp(self):
        self.rows = delta.parse_table((support.ROOT / DESIGN).read_text())

    def test_the_real_table_has_every_row_with_three_cells(self):
        self.assertGreaterEqual(len(self.rows), 17)
        for r in self.rows:
            self.assertTrue(r.blueprint and r.replaced_by and r.where, r.index)

    def test_where_refs_forms(self):
        self.assertEqual(delta.where_refs("`design/DESIGN.md` 2.3"), [("design/DESIGN.md", "2.3")])
        self.assertEqual(delta.where_refs("`design/reference/README.md`"), [("design/reference/README.md", None)])
        self.assertEqual(delta.where_refs("`specs/formats.md`, `specs/02a-policy-claude-root.md`"),
                         [("specs/formats.md", None), ("specs/02a-policy-claude-root.md", None)])
        self.assertEqual(delta.where_refs("`design/DESIGN.md` 9"), [("design/DESIGN.md", "9")])

    def test_no_table_is_an_error(self):
        with self.assertRaises(delta.DeltaError):
            delta.parse_table("# design\n\n## 14. Something else\nno table\n")

    def test_section_text_matches_whole_section_numbers_only(self):
        text = "## 2. A\n### 2.3 Wanted\nalpha\n### 2.30 Other\nbeta\n### 2.4 Next\ngamma\n"
        self.assertEqual(delta.section_text(text, "2.3").strip(), "### 2.3 Wanted\nalpha")
        self.assertIsNone(delta.section_text(text, "2.9"))
        self.assertIn("beta", delta.section_text(text, "2.30"))
        self.assertIn("2.3 Wanted", delta.section_text(text, "2"))          # a parent section holds its children

    def test_a_plain_numbered_h2_heading(self):
        self.assertIn("people", delta.section_text("## 9. Two people\nbody people\n## 10. Next\n", "9"))


class RealTableTests(unittest.TestCase):
    def test_the_real_table_has_no_violations(self):
        self.assertEqual([i.line() for i in delta.check(support.ROOT) if i.level == "fail"], [])

    def test_every_row_has_a_check_entry(self):
        self.assertEqual([i for i in delta.check(support.ROOT) if i.level == "info"], [])

    def test_every_stale_pattern_catches_its_own_example_and_misses_the_real_specs(self):
        data = json.loads((support.ROOT / "machinery" / "audit" / "delta-checks.json").read_text())
        specs = "\n".join(p.read_text() for p in sorted((support.ROOT / "specs").glob("*.md")))
        n = 0
        for row in data["rows"]:
            for s in row.get("stale", []):
                n += 1
                self.assertTrue(re.search(s["pattern"], s["example"], re.I), (row["row"], s["pattern"]))
                self.assertIsNone(re.search(s["pattern"], specs, re.I), (row["row"], s["pattern"]))
        self.assertGreaterEqual(n, 10)


class PlantedTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.root = brainfix.workspace(self.tmp)
        self.design = self.root / DESIGN

    def check(self):
        return delta.check(self.root)

    def fails(self):
        return [i for i in self.check() if i.level == "fail"]

    def test_baseline_is_clean(self):
        self.assertEqual([i.line() for i in self.fails()], [])

    # --- 'Where specified' names a file or heading that does not exist -------------------------------------------------
    def test_where_names_a_file_that_does_not_exist(self):
        brainfix.edit(self.design, "| `specs/05a-context-shop-core.md` |", "| `specs/99-not-a-spec.md` |")
        got = self.fails()
        self.assertTrue(finds(got, "specs/99-not-a-spec.md"), [i.line() for i in got])
        self.assertTrue(all(i.code == "delta-table" for i in got))

    def test_where_names_a_heading_that_does_not_exist(self):
        brainfix.edit(self.design, "| `design/DESIGN.md` 6.6 |", "| `design/DESIGN.md` 6.9.9 |")
        got = self.fails()
        self.assertEqual([i.code for i in got], ["delta-table"])
        self.assertIn("6.9.9", got[0].message)

    def test_where_names_a_file_that_was_deleted(self):
        (self.root / "specs" / "formats.md").unlink()
        got = self.fails()
        self.assertTrue(finds(got, "specs/formats.md"))

    def test_where_with_no_reference_at_all(self):
        brainfix.edit(self.design, "| `design/reference/README.md` |\n| Refuse at", "| somewhere sensible |\n| Refuse at")
        self.assertTrue(any("names no file" in i.message for i in self.fails()))

    def test_a_path_that_escapes_the_repo_is_not_followed_even_when_the_file_exists(self):
        (self.tmp / "outside.md").write_text("# outside\nexpected collaborator count\n")
        brainfix.edit(self.design, "| `specs/05a-context-shop-core.md` |", "| `../outside.md` |")
        got = self.fails()
        self.assertTrue(any("outside the repo" in i.message for i in got), [i.line() for i in got])

    # --- the cited place must state the replacement --------------------------------------------------------------------
    def test_the_heading_exists_but_no_longer_states_the_replacement(self):
        text = self.design.read_text()
        self.assertIn("expected collaborator count", text)
        # remove the phrase from section 9 only (it also appears in the delta table row itself)
        head, sep, rest = text.partition("## 9. Two people and operations")
        body, sep2, tail = rest.partition("## 10. ")
        self.design.write_text(head + sep + body.replace("expected collaborator count", "number of people") + sep2 + tail)
        got = self.fails()
        self.assertTrue(finds(got, "expected collaborator count"), [i.line() for i in got])

    # --- a rule stated in a spec that contradicts the row's 'Replaced by' ---------------------------------------------
    def plant(self, sentence, spec="specs/03-brain.md"):
        with (self.root / spec).open("a") as f:
            f.write("\n" + sentence + "\n")

    def test_a_spec_states_the_replaced_collaborator_rule(self):
        self.plant("Exactly two collaborators on the repository, enforced by the hook.")
        got = self.fails()
        self.assertEqual([i.code for i in got], ["delta-table"])
        self.assertIn("specs/03-brain.md", got[0].where)
        self.assertIn("Exactly two collaborators", got[0].message)

    def test_a_spec_states_three_profiles(self):
        self.plant("There are three profiles: room, research and admin.", spec="specs/02a-policy-claude-root.md")
        self.assertTrue(finds(self.fails(), "02a-policy-claude-root.md"))

    def test_a_spec_says_no_project_skill_is_model_invocable(self):
        self.plant("No project skill is model-invocable, ever.", spec="specs/06-new-piece-skill.md")
        self.assertTrue(finds(self.fails(), "06-new-piece-skill.md"))

    def test_a_spec_says_eng_is_never_callable_from_a_room(self):
        self.plant("`eng` is never callable from a room, so ctx cannot exist.", spec="specs/05a-context-shop-core.md")
        self.assertTrue(finds(self.fails(), "05a-context-shop-core.md"))

    def test_every_registered_stale_pattern_is_caught_in_a_spec(self):
        data = json.loads((self.root / "machinery" / "audit" / "delta-checks.json").read_text())
        for row in data["rows"]:
            for s in row.get("stale", []):
                with self.subTest(row=row["row"], pattern=s["pattern"]):
                    spec = self.root / "specs" / "12-final-review.md"
                    original = spec.read_text()
                    spec.write_text(original + "\n" + s["example"] + "\n")
                    try:
                        self.assertTrue(finds(self.fails(), "12-final-review.md"))
                    finally:
                        spec.write_text(original)

    def test_the_old_rule_may_be_quoted_in_design_and_the_reference_without_a_finding(self):
        # the table itself states every old rule; the reference documents are expected to hold the old text
        with (self.root / "design" / "reference" / "README.md").open("a") as f:
            f.write("\nThree profiles (room, research, admin) were the blueprint's.\n")
        self.assertEqual([i.line() for i in self.fails()], [])

    def test_a_spec_may_not_hide_the_rule_in_another_case(self):
        self.plant("EXACTLY TWO COLLABORATORS on the repository.")
        self.assertTrue(self.fails())

    # --- the check data itself --------------------------------------------------------------------------------------
    def test_a_check_entry_that_matches_no_row_is_a_finding(self):
        brainfix.edit(self.design, "Exactly two collaborators on the repository", "A pair of collaborators on the repository")
        got = self.check()
        self.assertTrue(any(i.level == "fail" and "matches no row" in i.message for i in got), [i.line() for i in got])

    def test_a_new_row_without_a_check_entry_is_reported_as_info(self):
        brainfix.edit(self.design, "| `T0 to T3` reuse tiers |", "| A brand new override | Replaced | `design/reference/README.md` |\n| `T0 to T3` reuse tiers |")
        got = self.check()
        self.assertTrue(any(i.level == "info" and "no check entry" in i.message for i in got))
        self.assertEqual([i for i in got if i.level == "fail"], [])

    def test_missing_check_data_is_a_failure(self):
        (self.root / "machinery" / "audit" / "delta-checks.json").unlink()
        self.assertTrue(any("delta-checks.json" in i.where for i in self.fails()))

    def test_malformed_check_data_is_a_failure_not_a_crash(self):
        (self.root / "machinery" / "audit" / "delta-checks.json").write_text("{nope")
        self.assertTrue(any("delta-checks.json" in i.where for i in self.fails()))

    def test_a_bad_regular_expression_in_the_data_is_a_failure(self):
        p = self.root / "machinery" / "audit" / "delta-checks.json"
        data = json.loads(p.read_text())
        data["rows"][0]["stale"] = [{"pattern": "(unclosed", "example": "x"}]
        p.write_text(json.dumps(data))
        self.assertTrue(any("regular expression" in i.message for i in self.fails()))

    def test_a_missing_table_is_a_failure(self):
        brainfix.edit(self.design, "## 14. Overrides of the reference blueprint", "## Overrides of the reference blueprint")
        self.assertTrue(any("section 14" in i.message for i in self.fails()))

    def test_the_messages_carry_the_row_number(self):
        brainfix.edit(self.design, "| `design/DESIGN.md` 6.6 |", "| `design/DESIGN.md` 6.9.9 |")
        self.assertRegex(self.fails()[0].message, r"row \d+")


if __name__ == "__main__":
    unittest.main()
