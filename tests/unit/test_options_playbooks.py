"""Spec 07b: the `options` and `price` playbooks (sources in brain/skills), T26 (the reasoning techniques have an output and a
check), their placement into a room's `.claude/skills/` and the slash-command first prompt. Synthetic only."""
import re
import unittest

import jsonload
from tests import support, roomfix
from bwlib import brainfiles, claude_adapter, engctl, playbooks, policy, roomkit

SCHEMAS = support.ROOT / "machinery" / "schemas" / "records"
WRITES = {"options": ("option", "source-claim", "criteria"), "price": ("cost-line", "recommendation"),
          "package": ("package", "internal-call"), "attack": ("triage",)}
LENSES = {"options": ["first-principles", "delete-the-step", "best-case-for-the-other-side"],
          "price": ["can-we-undo-it", "who-looks-after-it"],
          "package": ["best-case-for-the-other-side", "can-we-undo-it"], "attack": ["flip-it-around", "why-is-the-fence-there"]}


def section(body, name):
    m = re.search(r"^## %s\n(.*?)(?=^## |\Z)" % re.escape(name), body, re.S | re.M)
    return m.group(1) if m else ""


class PlaybookCase(unittest.TestCase):
    name = None

    def setUp(self):
        self.path = support.ROOT / "brain" / "skills" / self.name / "SKILL.md"
        self.text = self.path.read_text()
        self.fields, self.body = brainfiles.parse_frontmatter(self.text)


class SharedChecks:
    def test_front_matter_makes_it_an_explicit_only_clients_playbook(self):
        f = self.fields
        self.assertEqual((f["name"], f["invocation"], f["scope"], f["read_only"]), (self.name, "explicit", "piece", False))
        self.assertIn("clients", f["tags"])
        self.assertLessEqual(len(f["description"]), 200)
        self.assertTrue(f["cost_note"])

    def test_the_lint_of_the_nine_sections_the_lens_fields_and_the_learning_hook_passes(self):
        mine = [i for i in playbooks.check(support.ROOT) if self.name in i.where]
        self.assertEqual(mine, [])

    def test_it_declares_its_lenses_and_each_has_an_answer_field(self):
        self.assertEqual(playbooks.declared_lenses(support.ROOT, self.name), LENSES[self.name])
        for lens in LENSES[self.name]:
            self.assertEqual(playbooks.lens_fields(support.ROOT, lens)["output_field"], "lens_answers." + lens)

    def test_at_most_150_lines(self):
        self.assertLessEqual(len(self.text.rstrip("\n").split("\n")), 150)

    def test_the_output_contract_names_every_field_of_the_records_it_writes(self):
        contract = section(self.body, "Output contract") + section(self.body, "Procedure")
        for typ in WRITES[self.name]:
            schema = jsonload.load(SCHEMAS / ("%s.schema.json" % typ))
            for field in schema["properties"]:
                if field in ("id", "created"):
                    continue                      # stamped by `engctl new-id` and the writer, never typed by the session
                self.assertIn("`%s`" % field, contract, (typ, field))

    def test_every_engctl_verb_it_runs_exists_and_is_in_the_room_policy(self):
        verbs = set(re.findall(r"`engctl ([a-z-]+)", self.body))
        self.assertTrue(verbs)
        listed = policy.load_profile(support.ROOT, "room")["commands"]
        for v in verbs:
            self.assertIn(v, engctl.VERBS, v)
            self.assertIn("engctl " + v, listed, v)

    def test_a_session_never_runs_an_eng_verb_it_only_tells_the_operator_to(self):
        """`eng approve`, `eng intake`, `eng admin` and `eng open` are the operator's: every line that names one is addressed to them."""
        for line in section(self.body, "Procedure").split("\n"):
            for m in re.finditer(r"`eng ([a-z]+)", line):
                self.assertRegex(line, r"(?i)operator|tell them", (m.group(0), line))
                self.assertNotIn(m.group(1), ("open", "new"))

    def test_it_carries_no_trap_list_and_says_nothing_can_pass_a_gate(self):
        self.assertIn("never mark a gate passed", self.body)
        for h in re.findall(r"^## (.+)$", self.body, re.M):
            self.assertNotRegex(h, r"(?i)trap|gotcha|pitfall|known issue")

    def test_it_is_a_pure_baseline_playbook_the_room_places_and_the_prompt_may_start(self):
        names = [n for n, _f, _b in roomkit.skill_sources(support.ROOT)]
        self.assertIn(self.name, names)
        self.assertEqual(claude_adapter.check_prompt("/%s rm_0a1b2c3d" % self.name), "/%s rm_0a1b2c3d" % self.name)


class OptionsPlaybookTests(SharedChecks, PlaybookCase):
    name = "options"

    def test_research_and_options_are_one_loop_and_research_runs_only_on_confirmed_domains(self):
        self.assertIn("ONE step", self.body)
        self.assertIn("eng approve --domains", self.body)
        self.assertIn("engctl snapshot", self.body)

    def test_the_class_is_never_written_and_the_verifier_is_the_operators(self):
        self.assertIn("Never write a class", self.body)
        self.assertIn("eng admin verify-claims", self.body)

    def test_the_dial_box_techniques_each_have_a_field_to_check(self):
        for field in ("dimensions", "inconsistent", "kept", "context_needs", "lens_answers", "falsification"):
            self.assertIn("`%s`" % field, self.body)

    def test_criteria_come_before_any_cost_line(self):
        self.assertRegex(self.body, r"(?s)criteria.*revision 0.*before any cost line")


class PricePlaybookTests(SharedChecks, PlaybookCase):
    name = "price"

    def test_every_number_comes_from_a_cost_line_and_totals_are_a_scripts(self):
        self.assertIn("you never type a total", self.body)
        self.assertIn("IV-A4", self.body)

    def test_it_names_the_rate_band_the_reference_class_and_the_digest_it_must_stamp(self):
        for needle in ("engctl rates", "engctl reference", "engctl digest option", "rates:rate_band", "priced_against"):
            self.assertIn(needle, self.body)

    def test_the_six_lines_and_the_same_lines_for_every_option(self):
        for line in ("build-hours", "client-time", "licences", "upkeep", "exit", "reserve"):
            self.assertIn("`%s`" % line, self.body)
        self.assertIn("same six cost lines", self.body)

    def test_the_task_classes_it_lists_are_the_closed_list(self):
        from bwlib import optionsmodel
        listed = re.search(r"\(a closed list: ([^)]+)\)", self.body).group(1).split(", ")
        self.assertEqual(listed, list(optionsmodel.TASK_CLASSES))


class PackagePlaybookTests(SharedChecks, PlaybookCase):
    """Spec 07c."""
    name = "package"

    def test_no_figure_class_or_conflict_block_is_typed_and_the_source_is_what_is_written(self):
        self.assertIn("You never write a number, a class, a total or the conflict-of-interest block", self.body)
        self.assertIn("IV-A4", self.body)

    def test_a_claim_backs_a_sentence_only_when_it_is_class_a(self):
        self.assertIn("only if its class is A", self.body)

    def test_it_stamps_the_three_digests_and_names_the_signature_step_as_the_operators(self):
        for needle in ("engctl digest requirements", "engctl digest options", "engctl digest costs", "eng approve --pack package"):
            self.assertIn(needle, self.body)
        self.assertIn("An outcome never replaces the second signature", self.body)

    def test_a_cheaper_option_is_never_hidden(self):
        self.assertIn("Do not hide a cheaper option", self.body)


class AttackPlaybookTests(SharedChecks, PlaybookCase):
    name = "attack"

    def test_the_reviewers_run_outside_the_room_and_the_session_does_not_run_them(self):
        self.assertIn("Do not run it yourself", self.body)
        self.assertIn("eng admin attack", self.body)

    def test_a_person_decides_every_finding_and_a_fix_needs_a_fresh_reviewer(self):
        self.assertIn("only the operator's word closes one", self.body)
        self.assertIn("a reviewer other than the one who raised it", self.body)

    def test_it_never_writes_a_finding_or_a_run(self):
        self.assertIn("a finding and a run come only from the reviewers' import", self.body)


class PlacementTests(support.TempCase):
    def test_a_new_room_gets_all_three_playbooks_in_its_baseline_and_the_pre_launch_check_accepts_them(self):
        w = roomfix.ClientWorld(self.tmp)
        room = w.new_room()
        for name in ("frame", "options", "price", "package", "attack"):
            p = room / ".claude" / "skills" / name / "SKILL.md"
            self.assertTrue(p.is_file(), name)
            self.assertIn("disable-model-invocation: true", p.read_text())
        from bwlib import prelaunch
        tpl = w.root / roomkit.TEMPLATE
        self.assertEqual(prelaunch.check_dir(room, tpl, expected=roomkit.baseline_files(w.root)), [])


if __name__ == "__main__":
    unittest.main()
