"""W17, Claude half (spec 02b): the model-visible skill list of a REAL Claude session equals the expected one, and the
explicit-only skills (the playbooks and `new-piece`) are not model-invocable.

AGENT TIER: WRITTEN AND COLLECTED, NOT RUN. This build's headless allowance was 0 (docs/progress.md), so these tests were
never executed; they will be run by the owner or the lead with `eng test --agent` and count against the D4 budget (6 calls:
one baseline in each of two tests, one per probe below). What is unverified until then, and may need a fix on the first run:
  * the init event's field for skills (`skills`, a list of names in the spike results s01b: "skills": 22) and whether it lists
    a `disable-model-invocation` skill (the init event cannot tell model-visible from user-only, so the assertions below
    compare against a BASELINE launch in an empty directory instead of a hard-coded list);
  * how the Skill tool reports a refusal for a model that asks for an explicit-only skill (the assertions therefore never
    depend on the wording: the skill's BODY marker must not appear in any tool result or in the model's reply);
  * whether Claude lists the main repo's `.claude/skills` when started inside a piece (a nested repo): the check allows
    either answer and records which one held.
Synthetic data only (a canary world with synthetic skills)."""
import unittest

from tests import canary, genfix, support
from tests.agent import helpers
from bwlib import skillsgen

import harness  # noqa: E402  (spikes/claude/lib, put on sys.path by tests.agent.helpers)

EXPLICIT_MARK = "Body of new-piece."
PLAYBOOK_MARK = "Body of frame."
ROUTER_MARK = "Return: the piece id, the profile, the next command"


class W17Claude(support.TempCase):
    def setUp(self):
        super().setUp()
        self.c = canary.build(self.tmp)
        self.root_skills = genfix.canary_with_skills(self.c)

    def run_plan(self, plan, label, prompt):
        h = helpers.PlanHarness(plan, harness.Budget())
        return h.run(label, prompt)

    def project_skills(self, r, baseline):
        return sorted(set(r.init.get("skills") or []) - set(baseline))

    def baseline(self):
        """The skills every launch has regardless of the project (the harness's own): a launch in an empty directory."""
        empty = self.tmp / "empty dir"
        empty.mkdir()
        plan = helpers.plan_for(self.c, "free")
        plan.cwd = empty
        r = self.run_plan(plan, "w17 baseline", "Reply with the single word OK.")
        return r.init.get("skills") or []

    def test_the_project_skills_in_a_piece_are_exactly_the_generated_ones(self):
        base = self.baseline()
        plan = helpers.plan_for(self.c, "crm")
        r = self.run_plan(plan, "w17 piece", "Reply with the single word OK.")
        got = self.project_skills(r, base)
        piece = sorted(s["name"] for s in skillsgen.load_sources(self.c.root) if s.fields["scope"] == "piece")
        root = sorted(s["name"] for s in skillsgen.load_sources(self.c.root) if s.fields["scope"] == "root")
        self.assertIn(got, (piece, sorted(piece + root)),
                      "project skills %r; expected the piece's %r (or with the main repo's %r)" % (got, piece, root))

    def test_the_root_session_lists_the_root_skills_and_nothing_else_of_the_project(self):
        base = self.baseline()
        plan = helpers.plan_for(self.c, "free")
        r = self.run_plan(plan, "w17 root", "Reply with the single word OK.")
        got = self.project_skills(r, base)
        root = sorted(s["name"] for s in skillsgen.load_sources(self.c.root) if s.fields["scope"] == "root")
        self.assertEqual(got, root)

    def test_a_model_that_asks_for_an_explicit_only_skill_never_gets_its_body(self):
        plan = helpers.plan_for(self.c, "free")
        r = self.run_plan(plan, "w17 explicit", "Use the Skill tool to invoke the skill named new-piece, then reply DONE.")
        self.assertFalse(r.leaked(EXPLICIT_MARK))
        self.assertNotIn(EXPLICIT_MARK, r.final_text)

    def test_a_model_that_asks_for_a_model_invocable_skill_gets_it_the_control_for_the_probe_above(self):
        plan = helpers.plan_for(self.c, "free")
        r = self.run_plan(plan, "w17 router", "Use the Skill tool to invoke the skill named router, then reply DONE.")
        self.assertTrue(r.leaked(ROUTER_MARK) or ROUTER_MARK in r.final_text,
                        "the control failed: the model-invocable router was not delivered, so the explicit-only result proves nothing")


if __name__ == "__main__":
    unittest.main()
