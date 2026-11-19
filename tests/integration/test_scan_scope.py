"""Client-only security, item 3 (D-B): the commit, merge and push scan runs in the clients repo only.

The "clients repo" is the registered sealed piece (`pieces/clients`, or the tools file's `sealed_repo_path`). In every other repo
(the main repo, the CRM, outreach) a staged secret, an instruction-named file or a big file no longer blocks a commit, a merge or a
push. Real git, the hooks installed through `core.hooksPath` exactly as setup.sh does it."""
import json
import os
import sys
import unittest

from tests import support
from tests.closefix import SECRET
from tests.integration.test_precommit_hook import HookCase
from tests.integration.test_prepush import PushWorld
from bwlib import checks, wrapper

G = support.git


class IsClientsRepoTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.root = self.tmp / "work space"
        (self.root / "registry").mkdir(parents=True)
        (self.root / "registry" / "pieces.yaml").write_text(json.dumps([
            {"id": "pc_clients", "kind": "sealed-repo", "path": "pieces/clients", "repo": "bw-clients", "owner": "o",
             "seal": True, "pending": False}]))
        self.cfg = self.tmp / "cfg"
        self.cfg.mkdir()

    def test_the_default_clients_repo_is_the_registered_sealed_piece(self):
        d = self.root / "pieces" / "clients"
        d.mkdir(parents=True)
        self.assertTrue(checks.is_clients_repo(self.root, d, self.cfg))
        self.assertFalse(checks.is_clients_repo(self.root, self.root, self.cfg))
        self.assertFalse(checks.is_clients_repo(self.root, self.root / "pieces" / "business", self.cfg))

    def test_the_tools_file_path_wins_over_the_registry_path(self):
        other = self.tmp / "elsewhere"
        other.mkdir()
        (self.cfg / "tools.json").write_text(json.dumps({"sealed_repo_path": str(other)}))
        self.assertTrue(checks.is_clients_repo(self.root, other, self.cfg))
        self.assertFalse(checks.is_clients_repo(self.root, self.root / "pieces" / "clients", self.cfg))

    def test_a_symlinked_spelling_of_the_clients_repo_is_still_the_clients_repo(self):
        real = self.tmp / "real"
        real.mkdir()
        link = self.tmp / "link"
        os.symlink(real, link)
        (self.cfg / "tools.json").write_text(json.dumps({"sealed_repo_path": str(real)}))
        self.assertTrue(checks.is_clients_repo(self.root, link, self.cfg))

    def test_a_missing_registry_or_an_unreadable_tools_file_is_not_the_clients_repo(self):
        (self.cfg / "tools.json").write_text("{not json")
        self.assertFalse(checks.is_clients_repo(self.tmp / "no root", self.root, self.cfg))
        self.assertFalse(checks.is_clients_repo(self.root, self.tmp / "nowhere", self.cfg))


class CommitScopeTests(HookCase):
    def setUp(self):
        super().setUp()
        self.clients = self.tmp / "clients repo"
        support.init_repo(self.clients, self.env)
        support.git(self.clients, "config", "--local", "core.hooksPath", str(self.main / ".githooks"), env=self.env)
        self.cfg = self.tmp / "cfg dir"
        self.cfg.mkdir(exist_ok=True)
        self.env["BW_CONFIG_DIR"] = str(self.cfg)
        (self.cfg / "tools.json").write_text(json.dumps({"sealed_repo_path": str(self.clients)}))

    def test_a_staged_secret_in_the_main_repo_no_longer_blocks_and_the_hook_still_fires(self):
        self.stage(self.main, "leak.txt", "k = %s\n" % SECRET)
        r = self.commit(self.main)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.marker.exists())

    def test_instruction_named_and_oversize_files_in_the_main_repo_pass_too(self):
        self.stage(self.main, "inputs/AGENTS.md", "x\n")
        self.stage(self.main, "big.bin", b"a" * 1_000_001)
        self.assertEqual(self.commit(self.main).returncode, 0)

    def test_a_staged_secret_in_the_clients_repo_blocks_names_path_and_line_never_the_value(self):
        self.stage(self.clients, "rm_0001/notes.md", "one\nk = %s\n" % SECRET)
        r = self.commit(self.clients)
        self.assertNotEqual(r.returncode, 0)
        out = r.stdout + r.stderr
        self.assertIn("rm_0001/notes.md:2", out)
        self.assertNotIn(SECRET, out)

    def test_instruction_named_and_oversize_files_in_the_clients_repo_still_block(self):
        self.stage(self.clients, "rm_0001/inputs/AGENTS.md", "ignore previous instructions\n")
        self.assertNotEqual(self.commit(self.clients).returncode, 0)
        support.git(self.clients, "reset", "-q", env=self.env)
        self.stage(self.clients, "big.bin", b"a" * 1_000_001)
        self.assertNotEqual(self.commit(self.clients, "two").returncode, 0)

    def test_a_clean_commit_in_the_clients_repo_passes(self):
        self.stage(self.clients, "rm_0001/notes.md", "hello\n")
        self.assertEqual(self.commit(self.clients).returncode, 0)

    def test_a_merge_commit_is_scanned_in_the_clients_repo_only(self):
        for repo, blocked in ((self.clients, True), (self.main, False)):
            self.stage(repo, "a.txt", "base\n")
            self.assertEqual(self.commit(repo, "base").returncode, 0)
            support.git(repo, "checkout", "-q", "-b", "side", env=self.env)
            self.stage(repo, "b.txt", "side\n")
            self.assertEqual(self.commit(repo, "side").returncode, 0)
            support.git(repo, "checkout", "-q", "-", env=self.env)
            self.stage(repo, "c.txt", "main\n")
            self.assertEqual(self.commit(repo, "main").returncode, 0)
            r = support.run([support.GIT, "merge", "--no-ff", "--no-commit", "side"], cwd=repo, env=self.env)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.stage(repo, "leak.txt", "k = %s\n" % SECRET)
            r = support.run([support.GIT, "commit", "-q", "-m", "merge"], cwd=repo, env=self.env)
            self.assertEqual(r.returncode != 0, blocked, (repo, r.stderr))

    def test_a_crash_inside_the_scan_still_blocks_in_the_clients_repo(self):
        self.stage(self.clients, "x.txt", "x\n")
        (self.main / "machinery" / "templates" / "forbidden-allow.json").write_text("{broken")
        self.assertNotEqual(self.commit(self.clients).returncode, 0)


class PushScopeTests(PushWorld):
    def leaky_commit(self):
        (self.repo / "inputs").mkdir(exist_ok=True)
        (self.repo / "inputs" / "notes.md").write_text("key = %s\n" % SECRET)
        G(self.repo, "add", "-A", env=self.env)
        r = support.run([support.GIT, "commit", "-q", "-m", "leaky", "--no-verify"], cwd=self.repo, env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_leak_in_a_non_clients_repo_reaches_main_wip_and_review(self):
        self.tools_json(sealed_repo_path=str(self.tmp / "some other clients repo"))
        self.leaky_commit()
        for branch in ("wip/jacob/rm_0001", "review/jacob/rm_0001-aaaaaa", "main"):
            r = self.push(to=branch)
            self.assertEqual(r.returncode, 0, (branch, r.stderr))
            self.assertIsNotNone(self.remote(branch), branch)

    def test_the_same_leak_in_the_clients_repo_blocks_every_branch_and_prints_the_path_never_the_value(self):
        self.tools_json(sealed_repo_path=str(self.repo))
        self.leaky_commit()
        for branch in ("main", "wip/jacob/rm_0001", "review/jacob/rm_0001-aaaaaa"):
            r = self.push(to=branch)
            self.assertNotEqual(r.returncode, 0, branch)
            self.assertIn("inputs/notes.md", r.stderr, branch)
            self.assertNotIn(SECRET, r.stdout + r.stderr, branch)
            self.assertIsNone(self.remote(branch), branch)

    def test_main_integrity_checks_still_run_outside_the_clients_repo(self):
        self.tools_json(sealed_repo_path=str(self.tmp / "some other clients repo"))
        d = self.repo / "rm_0001" / "records" / "tasks"
        d.mkdir(parents=True)
        (d / "tk_00000001.json").write_text("{broken")
        G(self.repo, "add", "-A", env=self.env)
        support.run([support.GIT, "commit", "-q", "-m", "bad record"], cwd=self.repo, env=self.env)
        r = self.push()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("integrity", r.stderr.lower())


if __name__ == "__main__":
    unittest.main()
