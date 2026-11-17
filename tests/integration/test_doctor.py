import json
import os
import unittest
from pathlib import Path

from tests import support
from tests.integration.test_setup_sh import SetupCase
from tests.unit.test_runner import make_project


class DoctorCase(SetupCase):
    def doctor(self, *args, env=None):
        e = dict(self.env)
        e.update(env or {})
        return support.run([self.root / "machinery" / "bin" / "eng", "doctor", "--skip-tests", *args],
                           cwd=self.root, env=e)

    def provision(self):
        r = self.setup("--yes", "--no-clone")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class DoctorBeforeSetup(DoctorCase):
    def test_fails_with_next_line_when_not_set_up(self):
        # a wrapper must exist to run doctor at all; generate only that
        from bwlib import wrapper
        wrapper.write(self.root / "machinery" / "bin" / "eng", support.PYTHON, str(self.root))
        r = self.doctor()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("FAIL", r.stdout)
        self.assertIn("Next: ./setup.sh", r.stdout)


class DoctorAfterSetup(DoctorCase):
    def test_all_green_and_proves_hook_fires_and_blocks(self):
        self.provision()
        r = self.doctor()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("FAIL", r.stdout)
        self.assertIn("pre-commit hook fired", r.stdout)
        self.assertIn("pre-commit hook blocked a planted secret", r.stdout)
        self.assertIn("pc_clients", r.stdout)  # pending pieces listed
        self.assertIn("pending", r.stdout)

    def test_python_sha_change_warns_but_passes(self):
        self.provision()
        t = json.loads((self.cfg / "tools.json").read_text())
        t["python"]["sha256"] = "0" * 64
        (self.cfg / "tools.json").write_text(json.dumps(t))
        r = self.doctor()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("WARN", r.stdout)
        self.assertIn("Next: ./setup.sh", r.stdout)

    def test_missing_hook_executable_bit_fails(self):
        self.provision()
        (self.root / ".githooks" / "pre-commit").chmod(0o644)
        r = self.doctor()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("FAIL", r.stdout)

    def test_hook_that_does_nothing_fails_the_proof(self):
        self.provision()
        hook = self.root / ".githooks" / "pre-commit"
        hook.write_text("#!/bin/bash\nexit 0\n")
        hook.chmod(0o755)
        r = self.doctor()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("hook", r.stdout)

    def test_hook_that_fires_but_never_blocks_fails_the_proof(self):
        self.provision()
        hook = self.root / ".githooks" / "pre-commit"
        hook.write_text('#!/bin/bash\n[ -n "${BW_HOOK_MARKER:-}" ] && echo "pre-commit fired" >> "$BW_HOOK_MARKER"\nexit 0\n')
        hook.chmod(0o755)
        r = self.doctor()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("did NOT block", r.stdout)

    def test_wrong_identity_fails(self):
        self.provision()
        support.git(self.root, "config", "--local", "user.email", "jstarcke5@gmail.com", env=self.env)
        r = self.doctor()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("identity", r.stdout)

    def test_wrong_identity_in_a_sub_repo_fails(self):
        self.make_remote("bw-business")
        self.assertEqual(self.setup("--yes", "--remote-base", self.remote_base).returncode, 0)
        biz = self.root / "pieces" / "business"
        support.git(biz, "config", "--local", "user.email", "x@example.invalid", env=self.env)
        r = self.doctor()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("pieces/business", r.stdout)

    def test_vendor_tamper_fails(self):
        self.provision()
        v = self.root / "machinery" / "vendor" / "jsonload.py"
        v.write_text(v.read_text() + "\n# tampered\n")
        r = self.doctor()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("vendor", r.stdout)

    def test_agents_md_over_budget_fails(self):
        self.provision()
        (self.root / "AGENTS.md").write_text("x\n" * 500)
        r = self.doctor()
        self.assertNotEqual(r.returncode, 0)

    def test_broad_config_permissions_warn(self):
        self.provision()
        os.chmod(self.cfg, 0o755)
        r = self.doctor()
        self.assertIn("WARN", r.stdout)

    def test_runs_the_unit_tests_by_default(self):
        self.provision()
        # replace the fixture's tests with a tiny project so the nested run is fast and exact
        import shutil
        shutil.rmtree(self.root / "tests")
        make_project(self.root)
        (self.root / "AGENTS.md").write_text((support.ROOT / "AGENTS.md").read_text())
        r = support.run([self.root / "machinery" / "bin" / "eng", "doctor"], cwd=self.root, env=self.env)
        self.assertIn("unit: 1 test(s)", r.stdout + r.stderr)

    def test_failing_unit_tests_fail_doctor(self):
        self.provision()
        import shutil
        shutil.rmtree(self.root / "tests")
        make_project(self.root, unit_body="self.fail('boom')")
        r = support.run([self.root / "machinery" / "bin" / "eng", "doctor"], cwd=self.root, env=self.env)
        self.assertNotEqual(r.returncode, 0)

    def test_doctor_is_read_only_for_the_tree_and_config(self):
        self.provision()
        tree, cfg = support.tree_hash(self.root), support.tree_hash(self.cfg)
        self.doctor()
        self.assertEqual(support.tree_hash(self.root), tree)
        self.assertEqual(support.tree_hash(self.cfg), cfg)

    def test_scratch_repo_is_cleaned_up(self):
        self.provision()
        import tempfile
        before = set(os.listdir(tempfile.gettempdir()))
        self.doctor(env={"TMPDIR": str(self.tmp)})
        leftovers = [n for n in os.listdir(self.tmp) if n.startswith("bw doctor")]
        self.assertEqual(leftovers, [])


if __name__ == "__main__":
    unittest.main()
