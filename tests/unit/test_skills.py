"""Spec 03: brain/skills source format; only read-only root skills may be model-invocable (DESIGN 5, 14)."""
import unittest

from tests import brainfix, support
from bwlib import skills

GOOD = ("---\nname: router\ndescription: Decide whether a request touches the workspace.\n"
        "invocation: model\nread_only: true\nscope: root\ntags: [routing]\n"
        "cost_note: One short read per workspace request; prevents guessing at piece and profile.\n---\nBody.\n")
PLAYBOOK = ("---\nname: frame\ndescription: Start the framing playbook.\ninvocation: explicit\nread_only: false\n"
            "scope: piece\ntags: [playbook]\ncost_note: Runs only when named.\n---\nBody.\n")


class SkillCheckTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.root = self.tmp / "work space"
        (self.root / "brain" / "skills").mkdir(parents=True)

    def put(self, name, text):
        return brainfix.write(self.root / "brain" / "skills" / name / "SKILL.md", text)

    def test_good_skills(self):
        self.put("router", GOOD)
        self.put("frame", PLAYBOOK)
        self.assertEqual(skills.check(self.root), [])
        self.assertEqual([s["name"] for s in skills.load(self.root)], ["frame", "router"])

    def test_model_invocable_must_be_read_only_root(self):
        for field, old, new in (("read_only", "read_only: true", "read_only: false"),
                                ("scope", "scope: root", "scope: piece")):
            with self.subTest(field=field):
                self.put("router", GOOD.replace(old, new))
                got = skills.check(self.root)
                self.assertTrue(any(i.code == "skill-invocation" for i in got), got)

    def test_an_action_taking_skill_cannot_be_model_invocable(self):
        self.put("new-piece", PLAYBOOK.replace("name: frame", "name: new-piece").replace("invocation: explicit", "invocation: model"))
        self.assertTrue(any(i.code == "skill-invocation" for i in skills.check(self.root)))

    def test_required_fields(self):
        for field in ("name", "description", "invocation", "read_only", "scope", "cost_note"):
            with self.subTest(field=field):
                text = "\n".join(l for l in GOOD.splitlines() if not l.startswith(field + ":")) + "\n"
                self.put("router", text)
                self.assertTrue(any(i.code in ("skill", "rule-no-cost-note") for i in skills.check(self.root)), field)

    def test_missing_cost_note_is_a_rule_without_a_cost_note(self):
        self.put("router", "\n".join(l for l in GOOD.splitlines() if not l.startswith("cost_note:")) + "\n")
        self.assertIn("rule-no-cost-note", [i.code for i in skills.check(self.root)])

    def test_invocation_values_are_closed(self):
        self.put("router", GOOD.replace("invocation: model", "invocation: sometimes"))
        self.assertTrue(skills.check(self.root))

    def test_name_must_match_folder(self):
        self.put("router", GOOD.replace("name: router", "name: other"))
        self.assertTrue(any("folder" in i.message for i in skills.check(self.root)))

    def test_description_must_be_one_short_line(self):
        self.put("router", GOOD.replace("Decide whether a request touches the workspace.", "x" * 300))
        self.assertTrue(skills.check(self.root))

    def test_folder_without_skill_md_is_reported(self):
        (self.root / "brain" / "skills" / "empty").mkdir()
        self.assertTrue(any(i.code == "skill" for i in skills.check(self.root)))

    def test_model_invocable_names(self):
        self.put("router", GOOD)
        self.put("frame", PLAYBOOK)
        self.assertEqual(skills.model_invocable(self.root), ["router"])


class RealSkillsTests(unittest.TestCase):
    def test_real_skills_clean(self):
        self.assertEqual(skills.check(support.ROOT), [])

    def test_router_and_index_exist_and_are_the_only_model_invocable_ones(self):
        self.assertEqual(sorted(skills.model_invocable(support.ROOT)), ["index", "router"])

    def test_at_most_twelve(self):
        self.assertLessEqual(len(skills.load(support.ROOT)), 12)


if __name__ == "__main__":
    unittest.main()
