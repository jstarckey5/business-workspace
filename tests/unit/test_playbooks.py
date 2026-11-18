"""Spec 07a PR3: the playbook shape lint (BH-PB-01..05: the same nine sections, at most 150 lines, declared lenses that
exist and have an answer field, one learning-hook line, no per-playbook trap lists, never model-invocable). The lint runs
over `brain/skills` as part of `eng brain check` / `eng audit`. Fixtures are made-up playbooks in a temp tree."""
import shutil
import unittest

from tests import support
from bwlib import brain, playbooks, skills

GOOD = """---
name: sample
description: A made-up playbook that has every section.
invocation: explicit
read_only: false
scope: piece
tags: [clients, playbook]
cost_note: One short file read only when someone types its name; keeps the nine sections the same everywhere.
---
# Sample

## Purpose
Do the sample thing.

## Inputs
- the status file

## Procedure
1. Read it.
2. Write the record.

## Lens passes
- first-principles
- flip-it-around

## Output contract
A record with `outcome`.

## Falsification output
At least three entries `{claim_id, attempt, result}`.

## Gate
G1 is computed.

## Stop conditions
- every declared lens has an answer.

## Learning hook
If this step produced a surprise or a defect, run `eng close --trap`.
"""


class Fixture(support.TempCase):
    def setUp(self):
        super().setUp()
        self.root = self.tmp / "tool root"
        shutil.copytree(support.ROOT / "brain" / "lenses", self.root / "brain" / "lenses")
        self.write(GOOD)

    def write(self, text, name="sample"):
        d = self.root / "brain" / "skills" / name
        d.mkdir(parents=True, exist_ok=True)
        (d / "SKILL.md").write_text(text)

    def codes(self):
        return [i.message for i in playbooks.check(self.root) if i.level == "fail"]


class ShapeTests(Fixture):
    def test_a_complete_playbook_has_no_findings(self):
        self.assertEqual(playbooks.check(self.root), [])

    def test_every_missing_section_is_named(self):
        for sec in playbooks.REQUIRED_SECTIONS:
            self.write(GOOD.replace("## %s\n" % sec, "## Something else\n"))
            self.assertTrue(any(sec in m for m in self.codes()), sec)

    def test_sections_must_come_in_the_standard_order(self):
        swapped = GOOD.replace("## Inputs", "## TMP").replace("## Procedure", "## Inputs").replace("## TMP", "## Procedure")
        self.write(swapped)
        self.assertTrue(any("order" in m for m in self.codes()))

    def padded(self, total):
        n = len(GOOD.rstrip("\n").split("\n"))
        return GOOD.replace("2. Write the record.\n", "2. Write the record.\n" + "".join("- pad\n" for _ in range(total - n)))

    def test_over_150_lines_fails(self):
        self.write(self.padded(151))
        self.assertTrue(any("150" in m for m in self.codes()))

    def test_exactly_150_lines_passes(self):
        self.write(self.padded(150))
        self.assertEqual(self.codes(), [])

    def test_the_learning_hook_line_is_exact(self):
        self.write(GOOD.replace("If this step produced a surprise or a defect, run `eng close --trap`.", "Maybe note a trap."))
        self.assertTrue(any("learning" in m.lower() for m in self.codes()))

    def test_no_per_playbook_trap_list(self):
        self.write(GOOD.replace("## Gate", "## Known traps\n- a trap\n\n## Gate"))
        self.assertTrue(any("trap" in m.lower() for m in self.codes()))

    def test_a_model_invocable_playbook_is_refused_by_the_skill_check_and_not_linted_as_one(self):
        self.write(GOOD.replace("invocation: explicit", "invocation: model"))
        names = [s for s in playbooks.playbook_names(self.root)]
        self.assertEqual(names, [])           # model-invocable skills are not playbooks
        self.assertTrue(any(i.code == "skill-invocation" for i in skills.check(self.root)))


class LensTests(Fixture):
    def test_declared_lenses_are_the_bullets_of_the_lens_passes_section(self):
        self.assertEqual(playbooks.declared_lenses(self.root, "sample"), ["first-principles", "flip-it-around"])

    def test_a_declared_lens_that_does_not_exist_fails(self):
        self.write(GOOD.replace("- flip-it-around", "- no-such-lens"))
        self.assertTrue(any("no-such-lens" in m for m in self.codes()))

    def test_no_declared_lens_fails(self):
        self.write(GOOD.replace("- first-principles\n- flip-it-around\n", ""))
        self.assertTrue(any("lens" in m for m in self.codes()))

    def test_a_lens_declared_twice_fails(self):
        self.write(GOOD.replace("- flip-it-around", "- first-principles"))
        self.assertTrue(any("twice" in m for m in self.codes()))

    def test_a_lens_file_without_its_answer_field_cannot_be_declared(self):
        (self.root / "brain" / "lenses" / "first-principles.md").write_text(
            "# First principles\nQuestion: What is true?\nStop condition: x\nCost note: y\n")
        self.assertTrue(any("first-principles" in m for m in self.codes()))

    def test_the_answer_field_name_is_the_one_the_frame_record_uses(self):
        lens = playbooks.lens_fields(self.root, "first-principles")
        self.assertEqual(lens["output_field"], "lens_answers.first-principles")


class RealRepoTests(unittest.TestCase):
    def test_the_real_playbooks_pass_the_lint(self):
        fails = [i.line() for i in playbooks.check(support.ROOT) if i.level == "fail"]
        self.assertEqual(fails, [])

    def test_the_frame_playbook_exists_and_is_explicit_only(self):
        self.assertIn("frame", playbooks.playbook_names(support.ROOT))

    def test_the_lint_is_part_of_the_brain_check(self):
        import inspect
        self.assertIn("playbooks", inspect.getsource(brain.content_issues))


if __name__ == "__main__":
    unittest.main()
