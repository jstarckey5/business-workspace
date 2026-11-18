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


SLOW_BODY = textwrap.dedent("""
    import unittest
    class S(unittest.TestCase):
        def test_slow(self):
            self.fail("a slow test ran")
""")
SLOW_UNIT = "tests.unit.test_slow.S.test_slow"
SLOW_INTEGRATION = "tests.integration.test_slow.S.test_slow"


def add_slow(root, ids, unit=True, integration=False):
    """Add slow-looking tests that fail if they run, and list `ids` in tests/slow-tests.json."""
    root = Path(root)
    if unit:
        (root / "tests" / "unit" / "test_slow.py").write_text(SLOW_BODY)
    if integration:
        (root / "tests" / "integration" / "test_slow.py").write_text(SLOW_BODY)
    write_slow_file(root, ids)


def write_slow_file(root, ids):
    import json
    (Path(root) / "tests" / "slow-tests.json").write_text(json.dumps(ids) if not isinstance(ids, str) else ids)


class RunnerTierFlagsBase(support.TempCase):
    def run_runner(self, *flags):
        return support.run([sys.executable, "-I", RUNNER, "--root", self.tmp, *flags], env=self.env)

    @staticmethod
    def out(r):
        return r.stdout + r.stderr


class DurationsTests(RunnerTierFlagsBase):
    def make_many(self, n=3):
        make_project(self.tmp)
        body = "import unittest\nclass M(unittest.TestCase):\n" + "".join(
            "    def test_m%d(self):\n        pass\n" % i for i in range(n))
        (self.tmp / "tests" / "unit" / "test_many.py").write_text(body)

    def test_durations_prints_the_slowest_with_seconds(self):
        make_project(self.tmp)
        r = self.run_runner("--unit", "--durations")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertRegex(r.stdout, r"(?m)^\s*\d+\.\d{3}s\s+tests\.unit\.test_a\.T\.test_x$")
        self.assertIn("slowest", r.stdout.lower())

    def test_durations_without_the_flag_prints_no_table(self):
        make_project(self.tmp)
        self.assertNotIn("slowest", self.run_runner("--unit").stdout.lower())

    def test_durations_n_limits_the_rows(self):
        self.make_many(3)  # 4 unit tests in all
        r = self.run_runner("--unit", "--durations", "2")
        self.assertEqual(len([l for l in r.stdout.splitlines() if "tests.unit." in l]), 2, r.stdout)

    def test_durations_default_is_twenty(self):
        self.make_many(25)
        r = self.run_runner("--unit", "--durations")
        self.assertEqual(len([l for l in r.stdout.splitlines() if "tests.unit." in l]), 20, r.stdout)

    def test_durations_does_not_swallow_a_following_flag(self):
        make_project(self.tmp)
        r = self.run_runner("--durations", "--integration")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("integration: 1 test", self.out(r))
        self.assertIn("tests.integration.test_b.T.test_y", r.stdout)

    def test_durations_rows_are_sorted_slowest_first(self):
        make_project(self.tmp, unit_body="import time; time.sleep(0.3)")
        self.make_many(2)
        r = self.run_runner("--unit", "--durations", "3")
        rows = [l for l in r.stdout.splitlines() if "tests.unit." in l]
        self.assertIn("test_a.T.test_x", rows[0])
        secs = [float(l.split("s")[0]) for l in rows]
        self.assertEqual(secs, sorted(secs, reverse=True))

    def test_durations_zero_or_negative_is_refused(self):
        make_project(self.tmp)
        for bad in ("0", "-3", "x"):
            self.assertNotEqual(self.run_runner("--unit", "--durations", bad).returncode, 0, bad)

    def test_durations_with_a_failing_test_still_exits_nonzero_and_prints(self):
        make_project(self.tmp, unit_body="self.fail('boom')")
        r = self.run_runner("--unit", "--durations")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("tests.unit.test_a.T.test_x", r.stdout)

    def test_durations_with_list_runs_nothing(self):
        make_project(self.tmp, unit_body="self.fail('must not run')")
        r = self.run_runner("--unit", "--list", "--durations")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("slowest", r.stdout.lower())


class SlowTierTests(RunnerTierFlagsBase):
    def test_default_unit_skips_the_listed_slow_tests_with_a_notice(self):
        make_project(self.tmp)
        add_slow(self.tmp, [SLOW_UNIT])
        r = self.run_runner("--unit")
        self.assertEqual(r.returncode, 0, self.out(r))
        self.assertIn("unit: 1 test", self.out(r))
        self.assertRegex(r.stdout, r"skipped 1 slow test")
        self.assertIn("--slow", r.stdout)

    def test_no_notice_when_nothing_is_skipped(self):
        make_project(self.tmp)
        self.assertNotIn("skipped", self.out(self.run_runner("--unit")))

    def test_slow_flag_runs_only_the_slow_tests(self):
        make_project(self.tmp, unit_body="self.fail('a fast test ran')")
        add_slow(self.tmp, [SLOW_UNIT])
        r = self.run_runner("--unit", "--slow")
        self.assertNotEqual(r.returncode, 0)  # the slow test body fails on purpose
        self.assertIn("test_slow", self.out(r))
        self.assertNotIn("a fast test ran", self.out(r))
        self.assertIn("unit: 1 test", self.out(r))

    def test_slow_flag_passes_when_the_slow_tests_pass(self):
        make_project(self.tmp, unit_body="self.fail('a fast test ran')")
        add_slow(self.tmp, [SLOW_UNIT])
        (self.tmp / "tests" / "unit" / "test_slow.py").write_text(SLOW_BODY.replace('self.fail("a slow test ran")', "pass"))
        self.assertEqual(self.run_runner("--unit", "--slow").returncode, 0)

    def test_slow_flag_with_no_tier_flag_runs_both_tiers(self):
        make_project(self.tmp)
        add_slow(self.tmp, [SLOW_UNIT, SLOW_INTEGRATION], integration=True)
        for t in ("unit", "integration"):
            (self.tmp / "tests" / t / "test_slow.py").write_text(SLOW_BODY.replace('self.fail("a slow test ran")', "pass"))
        r = self.run_runner("--slow")
        self.assertEqual(r.returncode, 0, self.out(r))
        self.assertIn("unit: 1 test", self.out(r))
        self.assertIn("integration: 1 test", self.out(r))

    def test_all_runs_the_slow_tests_too(self):
        make_project(self.tmp)
        add_slow(self.tmp, [SLOW_UNIT])
        r = self.run_runner("--all")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("a slow test ran", self.out(r))
        self.assertIn("unit: 2 test", self.out(r))
        self.assertNotIn("skipped", self.out(r))

    def test_integration_tier_skips_its_slow_tests(self):
        make_project(self.tmp)
        add_slow(self.tmp, [SLOW_INTEGRATION], unit=False, integration=True)
        r = self.run_runner("--integration")
        self.assertEqual(r.returncode, 0, self.out(r))
        self.assertIn("integration: 1 test", self.out(r))
        self.assertRegex(r.stdout, r"skipped 1 slow test")

    def test_a_slow_id_of_the_other_tier_does_not_skip_here(self):
        make_project(self.tmp)
        add_slow(self.tmp, [SLOW_INTEGRATION], unit=True, integration=True)
        r = self.run_runner("--unit")  # test_slow in unit is NOT listed, so it runs and fails
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("unit: 2 test", self.out(r))
        self.assertNotIn("skipped", self.out(r))

    def test_a_tier_whose_tests_are_all_slow_is_skipped_not_empty(self):
        make_project(self.tmp)
        (self.tmp / "tests" / "unit" / "test_a.py").unlink()
        add_slow(self.tmp, [SLOW_UNIT])
        r = self.run_runner("--unit")
        self.assertEqual(r.returncode, 0, self.out(r))
        self.assertIn("skipped 1 slow test", r.stdout)

    def test_slow_flag_with_no_slow_tests_is_ok_and_says_so(self):
        make_project(self.tmp)
        r = self.run_runner("--slow")
        self.assertEqual(r.returncode, 0, self.out(r))
        self.assertIn("no slow tests", self.out(r).lower())

    def test_pattern_applies_inside_the_slow_flag(self):
        make_project(self.tmp)
        add_slow(self.tmp, [SLOW_UNIT])
        r = self.run_runner("--unit", "--slow", "-k", "no_such_text")
        self.assertEqual(r.returncode, 0, self.out(r))

    def test_pattern_still_filters_the_default_run(self):
        make_project(self.tmp, unit_body="self.fail('boom')")
        add_slow(self.tmp, [SLOW_UNIT])
        r = self.run_runner("--unit", "-k", "test_slow")
        self.assertEqual(r.returncode, 0, self.out(r))  # the only match is slow, so it is skipped

    def test_list_omits_slow_by_default_and_shows_them_with_flags(self):
        make_project(self.tmp)
        add_slow(self.tmp, [SLOW_UNIT])
        self.assertNotIn("test_slow", self.run_runner("--unit", "--list").stdout)
        self.assertEqual(self.run_runner("--unit", "--list", "--slow").stdout.split(), [SLOW_UNIT])
        self.assertIn(SLOW_UNIT, self.run_runner("--list", "--all").stdout)

    def test_list_stdout_stays_ids_only(self):
        make_project(self.tmp)
        add_slow(self.tmp, [SLOW_UNIT])
        for line in self.run_runner("--unit", "--list").stdout.split():
            self.assertTrue(line.startswith("tests."), line)

    def test_agent_tier_runs_with_an_empty_slow_list(self):
        make_project(self.tmp, agent=True)
        write_slow_file(self.tmp, [])
        r = self.run_runner("--agent")
        self.assertEqual(r.returncode, 0, self.out(r))
        self.assertIn("agent: 1 test", self.out(r))


class SlowListValidationTests(RunnerTierFlagsBase):
    def test_a_stale_id_fails_the_run_and_names_it(self):
        make_project(self.tmp)
        write_slow_file(self.tmp, ["tests.unit.test_gone.G.test_gone"])
        r = self.run_runner("--unit")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("tests.unit.test_gone.G.test_gone", self.out(r))
        self.assertIn("no longer exists", self.out(r))

    def test_a_stale_id_is_still_caught_when_k_filters_everything_else(self):
        make_project(self.tmp)
        write_slow_file(self.tmp, ["tests.unit.test_a.T.test_renamed"])
        self.assertNotEqual(self.run_runner("--unit", "-k", "test_x").returncode, 0)

    def test_a_stale_id_of_an_unselected_tier_is_not_checked(self):
        make_project(self.tmp)
        write_slow_file(self.tmp, ["tests.integration.test_gone.G.test_gone"])
        self.assertEqual(self.run_runner("--unit").returncode, 0)
        self.assertNotEqual(self.run_runner("--integration").returncode, 0)

    def test_an_id_with_no_known_tier_is_a_problem(self):
        make_project(self.tmp)
        write_slow_file(self.tmp, ["somewhere.else.T.test_x"])
        r = self.run_runner("--unit")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("somewhere.else.T.test_x", self.out(r))

    def test_malformed_json_fails(self):
        make_project(self.tmp)
        write_slow_file(self.tmp, "{not json")
        r = self.run_runner("--unit")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("slow-tests.json", self.out(r))

    def test_wrong_shape_fails(self):
        make_project(self.tmp)
        for bad in ('{"a": 1}', '"text"', '[1, 2]', '[["tests.unit.test_a.T.test_x"]]', "null"):
            write_slow_file(self.tmp, bad)
            r = self.run_runner("--unit")
            self.assertNotEqual(r.returncode, 0, bad)
            self.assertIn("slow-tests.json", self.out(r), bad)

    def test_empty_list_is_fine(self):
        make_project(self.tmp)
        write_slow_file(self.tmp, [])
        self.assertEqual(self.run_runner("--unit").returncode, 0)

    def test_duplicate_ids_are_counted_once(self):
        make_project(self.tmp)
        add_slow(self.tmp, [SLOW_UNIT, SLOW_UNIT])
        r = self.run_runner("--unit")
        self.assertEqual(r.returncode, 0, self.out(r))
        self.assertIn("skipped 1 slow test", r.stdout)

    def test_the_list_command_does_not_fail_on_a_stale_id(self):
        make_project(self.tmp)
        write_slow_file(self.tmp, ["tests.unit.test_gone.G.test_gone"])
        self.assertEqual(self.run_runner("--unit", "--list").returncode, 0)

    def test_load_slow_missing_file_is_empty(self):
        self.assertEqual(runner.load_slow(self.tmp), [])

    def test_load_slow_reads_the_list(self):
        (self.tmp / "tests").mkdir()
        write_slow_file(self.tmp, ["a.b", "c.d"])
        self.assertEqual(runner.load_slow(self.tmp), ["a.b", "c.d"])

    def test_load_slow_rejects_bad_shape(self):
        (self.tmp / "tests").mkdir()
        write_slow_file(self.tmp, '{"x": 1}')
        with self.assertRaises(runner.SlowListError):
            runner.load_slow(self.tmp)


if __name__ == "__main__":
    unittest.main()
