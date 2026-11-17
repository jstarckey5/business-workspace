import sys
import textwrap
import unittest
from pathlib import Path

from tests import support
from bwlib import runner

RUNNER = support.ROOT / "machinery" / "lib" / "bwlib" / "runner.py"


def make_project(root, unit_body="pass", integration_body="pass", agent=False, agents_md=True):
    root = Path(root)
    for tier in ("unit", "integration", "agent"):
        (root / "tests" / tier).mkdir(parents=True, exist_ok=True)
        (root / "tests" / tier / "__init__.py").write_text("")
    (root / "tests" / "__init__.py").write_text("")
    (root / "tests" / "unit" / "test_a.py").write_text(textwrap.dedent("""
        import unittest
        class T(unittest.TestCase):
            def test_x(self):
                %s
    """) % unit_body)
    (root / "tests" / "integration" / "test_b.py").write_text(textwrap.dedent("""
        import unittest
        class T(unittest.TestCase):
            def test_y(self):
                %s
    """) % integration_body)
    if agent:
        (root / "tests" / "agent" / "test_c.py").write_text(textwrap.dedent("""
            import unittest
            class T(unittest.TestCase):
                def test_z(self):
                    pass
        """))
    if agents_md:
        (root / "AGENTS.md").write_text("short\n")
    return root


class BudgetTests(support.TempCase):
    def test_ok(self):
        (self.tmp / "AGENTS.md").write_text("x\n" * 120)
        self.assertEqual(runner.check_budgets(self.tmp), [])

    def test_too_many_lines(self):
        (self.tmp / "AGENTS.md").write_text("x\n" * 121)
        probs = runner.check_budgets(self.tmp)
        self.assertEqual(len(probs), 1)
        self.assertIn("lines", probs[0])

    def test_too_many_characters(self):
        (self.tmp / "AGENTS.md").write_text("x" * 9001 + "\n")
        probs = runner.check_budgets(self.tmp)
        self.assertTrue(any("characters" in p for p in probs))

    def test_exactly_at_the_limits_passes(self):
        (self.tmp / "AGENTS.md").write_text(("x" * 74 + "\n") * 120)  # 9000 chars, 120 lines
        self.assertEqual(len(("x" * 74 + "\n") * 120), 9000)
        self.assertEqual(runner.check_budgets(self.tmp), [])

    def test_context_md_budget(self):
        (self.tmp / "AGENTS.md").write_text("x\n")
        (self.tmp / "CONTEXT.md").write_text("y" * 6000)
        self.assertEqual(runner.check_budgets(self.tmp), [])
        (self.tmp / "CONTEXT.md").write_text("y" * 6001)
        self.assertEqual(len(runner.check_budgets(self.tmp)), 1)

    def test_missing_agents_md_is_a_problem(self):
        self.assertEqual(len(runner.check_budgets(self.tmp)), 1)

    def test_counts_characters_not_bytes(self):
        (self.tmp / "AGENTS.md").write_text("é" * 8000 + "\n")  # 8001 chars, 16001 bytes
        self.assertEqual(runner.check_budgets(self.tmp), [])


class RunnerCliTests(support.TempCase):
    def run_runner(self, root, *flags):
        return support.run([sys.executable, "-I", RUNNER, "--root", root, *flags], env=self.env)

    def test_passing_unit_tier_exits_zero(self):
        make_project(self.tmp)
        r = self.run_runner(self.tmp, "--unit")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("unit: 1 test", r.stdout + r.stderr)

    def test_failing_test_exits_nonzero(self):
        make_project(self.tmp, unit_body="self.fail('boom')")
        r = self.run_runner(self.tmp, "--unit")
        self.assertNotEqual(r.returncode, 0)

    def test_default_is_unit_only(self):
        make_project(self.tmp, integration_body="self.fail('integration must not run')")
        self.assertEqual(self.run_runner(self.tmp).returncode, 0)

    def test_integration_flag_runs_integration(self):
        make_project(self.tmp, integration_body="self.fail('boom')")
        self.assertNotEqual(self.run_runner(self.tmp, "--integration").returncode, 0)

    def test_all_means_unit_and_integration_not_agent(self):
        make_project(self.tmp, agent=True)
        r = self.run_runner(self.tmp, "--all")
        self.assertEqual(r.returncode, 0, r.stderr)
        out = r.stdout + r.stderr
        self.assertIn("unit: 1 test", out)
        self.assertIn("integration: 1 test", out)
        self.assertNotIn("agent:", out)

    def test_agent_tier_only_when_asked(self):
        make_project(self.tmp, agent=True)
        r = self.run_runner(self.tmp, "--agent")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("agent: 1 test", r.stdout + r.stderr)

    def test_empty_unit_tier_is_a_failure(self):
        make_project(self.tmp)
        (self.tmp / "tests" / "unit" / "test_a.py").unlink()
        self.assertNotEqual(self.run_runner(self.tmp, "--unit").returncode, 0)

    def test_empty_agent_tier_is_allowed(self):
        make_project(self.tmp)
        self.assertEqual(self.run_runner(self.tmp, "--agent").returncode, 0)

    def test_budget_failure_fails_the_run(self):
        make_project(self.tmp)
        (self.tmp / "AGENTS.md").write_text("x\n" * 500)
        r = self.run_runner(self.tmp, "--unit")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("lines", r.stdout + r.stderr)

    def test_unknown_flag_fails(self):
        make_project(self.tmp)
        self.assertNotEqual(self.run_runner(self.tmp, "--bogus").returncode, 0)

    def test_list_flag_lists_without_running(self):
        make_project(self.tmp, unit_body="self.fail('must not run')")
        r = self.run_runner(self.tmp, "--unit", "--list")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("test_x", r.stdout)


if __name__ == "__main__":
    unittest.main()
