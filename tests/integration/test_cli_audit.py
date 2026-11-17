"""Spec 03 PR2: `eng audit`, `eng cold-review` and the weekly reminder in `eng status`, end to end in a scratch workspace
(path with a space, synthetic data, never the owner's real config or state)."""
import json
import shutil
import unittest
from pathlib import Path

from tests import brainfix, support

OWNER = "301910805+jstarckey5@users.noreply.github.com"
COST = "Cost: a longer review.\nPrevents: an unexplained rule.\nPrune: when the audit enforces it.\n"


class World(support.TempCase):
    def setUp(self):
        super().setUp()
        self.root = brainfix.workspace(self.tmp, "work space")
        shutil.copytree(support.ROOT / "machinery", self.root / "machinery", dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__", "eng", "engctl"))
        pcs = brainfix.pieces(self.root)
        for p in pcs:
            p["pending"] = True                      # nothing cloned in the scratch tree
        brainfix.put_json(self.root / "registry" / "pieces.yaml", pcs)
        support.init_repo(self.root, self.env, email=OWNER)
        self.state = Path(self.env["BW_STATE_DIR"])

    def eng(self, *args, env=None):
        return support.run([support.PYTHON, "-I", self.root / "machinery" / "lib" / "eng.py", *args],
                           cwd=self.root, env=env or self.env)

    def out(self, r):
        return r.stdout + r.stderr


class AuditVerbTests(World):
    def test_clean_tree_exits_zero_prints_a_summary_and_records_the_run(self):
        r = self.eng("audit")
        self.assertEqual(r.returncode, 0, self.out(r))
        self.assertIn("audit: 0 fail", r.stdout)
        rec = json.loads((self.state / "maintenance.json").read_text())
        self.assertEqual(rec["audit"]["fail"], 0)

    def test_a_planted_defect_exits_one_names_the_code_file_and_next_step(self):
        brainfix.edit(self.root / "brain" / "maps" / "PIECES.md", "path=pieces/business", "path=pieces/biz")
        r = self.eng("audit")
        self.assertEqual(r.returncode, 1, self.out(r))
        self.assertIn("FAIL map-drift brain/maps/PIECES.md", r.stdout)
        self.assertRegex(r.stdout, r"audit: [1-9]\d* fail")
        self.assertGreaterEqual(json.loads((self.state / "maintenance.json").read_text())["audit"]["fail"], 1)

    def test_no_record_leaves_the_state_alone(self):
        r = self.eng("audit", "--no-record")
        self.assertEqual(r.returncode, 0, self.out(r))
        self.assertFalse((self.state / "maintenance.json").exists())

    def test_budgets_prints_the_files_each_agent_loads_per_directory(self):
        r = self.eng("audit", "--budgets")
        self.assertEqual(r.returncode, 0, self.out(r))
        for part in ("claude @ .", "codex @ .", "UNVERIFIED", "AGENTS.md", "CONTEXT.md", "total"):
            self.assertIn(part, r.stdout)
        self.assertFalse((self.state / "maintenance.json").exists())          # a report, not an audit run

    def test_budgets_fails_when_a_budget_is_broken(self):
        with (self.root / "AGENTS.md").open("a") as f:
            f.write("filler\n" * 60)
        r = self.eng("audit", "--budgets")
        self.assertEqual(r.returncode, 1)
        self.assertIn("FAIL budget", r.stdout)

    def test_bad_arguments(self):
        for args in (("audit", "--bogus"), ("audit", "extra"), ("audit", "--budgets", "--no-record")):
            with self.subTest(args=args):
                self.assertEqual(self.eng(*args).returncode, 2)

    def test_an_unwritable_state_directory_does_not_hide_the_findings(self):
        blocker = self.tmp / "a file"
        blocker.write_text("x")
        env = dict(self.env, BW_STATE_DIR=str(blocker / "state"))
        brainfix.edit(self.root / "brain" / "maps" / "PIECES.md", "path=pieces/business", "path=pieces/biz")
        r = self.eng("audit", env=env)
        self.assertEqual(r.returncode, 1)
        self.assertIn("could not record", self.out(r))
        self.assertIn("FAIL map-drift", r.stdout)

    def test_sealed_repo_expected_but_missing_fails_closed(self):
        pcs = brainfix.pieces(self.root)
        for p in pcs:
            if p["id"] == "pc_clients":
                p["pending"] = False
        brainfix.put_json(self.root / "registry" / "pieces.yaml", pcs)
        r = self.eng("audit", "--no-record")
        self.assertEqual(r.returncode, 1)
        self.assertIn("identifier-scan-unavailable", r.stdout)

    def test_a_client_alias_from_the_sealed_registry_found_in_the_brain_is_never_printed(self):
        pcs = brainfix.pieces(self.root)
        for p in pcs:
            if p["id"] == "pc_clients":
                p["pending"] = False
        brainfix.put_json(self.root / "registry" / "pieces.yaml", pcs)
        sealed = self.root / "pieces" / "clients"
        support.init_repo(sealed, self.env, email=OWNER)
        brainfix.put_json(sealed / "registry" / "rooms" / "rm_7f3a.yaml",
                          {"room": "rm_7f3a", "aliases": ["Zebra Holdings"], "domains": [], "canaries": []})
        brainfix.edit(self.root / "brain" / "memory" / "wrong-account-push.md", "Cost note: One short note;",
                      "Cost note: Zebra Holdings lost one. One short note;")
        r = self.eng("audit", "--no-record")
        self.assertEqual(r.returncode, 1, self.out(r))
        self.assertIn("names-in-brain", r.stdout)
        self.assertNotIn("Zebra", self.out(r))


class ScriptTests(World):
    def test_the_audit_script_runs_without_the_eng_wrapper(self):
        r = support.run([support.PYTHON, "-I", self.root / "machinery" / "audit" / "run.py", "--no-record"], cwd=self.root, env=self.env)
        self.assertEqual(r.returncode, 0, self.out(r))
        self.assertIn("audit: 0 fail", r.stdout)

    def test_the_audit_script_passes_its_arguments_on(self):
        r = support.run([support.PYTHON, "-I", self.root / "machinery" / "audit" / "run.py", "--bogus"], cwd=self.root, env=self.env)
        self.assertEqual(r.returncode, 2)


class StatusReminderTests(World):
    def setUp(self):
        super().setUp()
        # a registered operator and a clean board need the status prerequisites the 04a tests use
        self.state.mkdir(parents=True, exist_ok=True)

    def board(self):
        r = self.eng("status")
        self.assertEqual(r.returncode, 0, self.out(r))
        return r.stdout

    def test_the_board_says_the_audit_has_never_run_with_the_next_command(self):
        self.assertIn("maintenance: weekly audit never run. Next: ./machinery/bin/eng audit", self.board())

    def test_after_an_audit_the_board_says_ok(self):
        self.assertEqual(self.eng("audit").returncode, 0)
        self.assertRegex(self.board(), r"maintenance: weekly audit ok \(last run \d{4}-\d{2}-\d{2}; next due \d{4}-\d{2}-\d{2}\)")

    def test_an_old_run_is_due(self):
        (self.state / "maintenance.json").write_text(json.dumps({"audit": {"date": "2020-01-01", "fail": 0, "warn": 0}}))
        self.assertIn("maintenance: weekly audit due (last run 2020-01-01", self.board())

    def test_a_failing_last_run_is_shown(self):
        (self.state / "maintenance.json").write_text(json.dumps({"audit": {"date": "2999-01-01", "fail": 2, "warn": 0}}))
        self.assertIn("2 failing finding(s)", self.board())

    def test_the_reminder_is_one_line_in_the_board_header_before_the_pieces(self):
        lines = self.board().splitlines()
        i = next(n for n, l in enumerate(lines) if l.startswith("maintenance:"))
        self.assertLess(i, next(n for n, l in enumerate(lines) if l.startswith("pc_")))


class ColdReviewVerbTests(World):
    def setUp(self):
        super().setUp()
        (self.root / "src").mkdir()
        (self.root / "src" / "a.txt").write_text("one\n")
        support.git(self.root, "add", "-A", env=self.env)
        support.git(self.root, "commit", "-q", "-m", "base", env=self.env)
        self.base = support.git(self.root, "rev-parse", "HEAD", env=self.env).stdout.strip()
        (self.root / "src" / "a.txt").write_text("one\ntwo\n")
        support.git(self.root, "commit", "-q", "-am", "change", env=self.env)
        self.head = support.git(self.root, "rev-parse", "HEAD", env=self.env).stdout.strip()
        self.cost = self.tmp / "cost.md"
        self.cost.write_text(COST)

    def test_builds_a_bundle_and_prints_where_it_is_and_how_to_use_it(self):
        out = self.tmp / "bundle out"
        r = self.eng("cold-review", self.base, self.head, "--cost-note", self.cost, "--reviewer", "codex", "--out", out)
        self.assertEqual(r.returncode, 0, self.out(r))
        self.assertTrue((out / "diff.patch").is_file())
        self.assertIn("two", (out / "diff.patch").read_text())
        self.assertIn(str(out), r.stdout)
        self.assertIn("fresh", r.stdout)

    def test_refusals_end_with_next(self):
        r = self.eng("cold-review", self.base, self.head, "--cost-note", self.tmp / "missing.md", "--out", self.tmp / "o")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Next:", self.out(r))

    def test_usage(self):
        self.assertEqual(self.eng("cold-review").returncode, 2)
        self.assertEqual(self.eng("cold-review", self.base).returncode, 2)


if __name__ == "__main__":
    unittest.main()
