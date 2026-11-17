"""Spec 03 PR1: `eng brain context|lookup|check` end to end in a scratch workspace (path with a space, synthetic data
only, never the owner's real config)."""
import json
import shutil
import unittest
from pathlib import Path

from tests import brainfix, support

OWNER = "301910805+jstarckey5@users.noreply.github.com"


class World(support.TempCase):
    def setUp(self):
        super().setUp()
        self.root = brainfix.workspace(self.tmp, "work space")
        shutil.copytree(support.ROOT / "machinery", self.root / "machinery", dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__", "eng", "engctl"))
        pcs = brainfix.pieces(self.root)
        for p in pcs:
            p["pending"] = True                      # nothing is cloned in the scratch tree: no names to find yet
        brainfix.put_json(self.root / "registry" / "pieces.yaml", pcs)
        support.init_repo(self.root, self.env, email=OWNER)

    def eng(self, *args, input=None):
        return support.run([support.PYTHON, "-I", self.root / "machinery" / "lib" / "eng.py", *args],
                           cwd=self.root, env=self.env, input=input)


class ContextVerbTests(World):
    def test_check_is_clean_on_the_committed_file(self):
        r = self.eng("brain", "context", "--check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_write_repairs_a_stale_file_and_check_then_passes(self):
        (self.root / "CONTEXT.md").write_text("stale\n")
        bad = self.eng("brain", "context", "--check")
        self.assertEqual(bad.returncode, 1)
        self.assertIn("eng brain context --write", bad.stdout + bad.stderr)
        ok = self.eng("brain", "context", "--write")
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.assertEqual(self.eng("brain", "context", "--check").returncode, 0)

    def test_default_action_is_check_and_writes_nothing(self):
        (self.root / "CONTEXT.md").write_text("stale\n")
        r = self.eng("brain", "context")
        self.assertEqual(r.returncode, 1)
        self.assertEqual((self.root / "CONTEXT.md").read_text(), "stale\n")

    def test_a_client_alias_in_the_sealed_registry_is_found_in_a_hand_edited_file(self):
        pcs = brainfix.pieces(self.root)
        for p in pcs:
            if p["id"] == "pc_clients":
                p["pending"] = False
        brainfix.put_json(self.root / "registry" / "pieces.yaml", pcs)
        sealed = self.root / "pieces" / "clients"
        support.init_repo(sealed, self.env, email=OWNER)
        brainfix.put_json(sealed / "registry" / "rooms" / "rm_7f3a.yaml",
                          {"room": "rm_7f3a", "aliases": ["Zebra Holdings"], "domains": [], "canaries": []})
        with (self.root / "CONTEXT.md").open("a") as f:
            f.write("\nZebra Holdings is a client.\n")
        r = self.eng("brain", "context", "--check")
        out = r.stdout + r.stderr
        self.assertEqual(r.returncode, 1)
        self.assertIn("client identifier", out)
        self.assertNotIn("Zebra", out)                       # the value is never printed

    def test_sealed_repo_expected_but_missing_fails_closed(self):
        pcs = brainfix.pieces(self.root)
        for p in pcs:
            if p["id"] == "pc_clients":
                p["pending"] = False
        brainfix.put_json(self.root / "registry" / "pieces.yaml", pcs)
        r = self.eng("brain", "context", "--check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("identifier-scan-unavailable", r.stdout + r.stderr)

    def test_bad_arguments(self):
        for args in (("brain",), ("brain", "context", "--bogus"), ("brain", "nonsense"), ("brain", "context", "--write", "--check")):
            with self.subTest(args=args):
                self.assertEqual(self.eng(*args).returncode, 2)


class LookupVerbTests(World):
    def test_finds_the_space_in_path_note(self):
        r = self.eng("brain", "lookup", "bash", "rule", "never", "matches", "space")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Fix:", r.stdout)
        self.assertIn("0003", r.stdout)

    def test_no_match_says_so_and_fails(self):
        r = self.eng("brain", "lookup", "quantum", "entanglement")
        self.assertEqual(r.returncode, 1)
        self.assertIn("no note", r.stdout + r.stderr)

    def test_no_words_is_a_usage_error(self):
        self.assertEqual(self.eng("brain", "lookup").returncode, 2)


class CheckVerbTests(World):
    def test_clean_tree_passes(self):
        r = self.eng("brain", "check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_a_planted_lens_defect_fails_with_the_file_and_the_rule(self):
        (self.root / "brain" / "lenses" / "flip-it-around.md").write_text("# Flip it around\nQuestion: x?\n")
        r = self.eng("brain", "check")
        out = r.stdout + r.stderr
        self.assertEqual(r.returncode, 1)
        self.assertIn("FAIL lens brain/lenses/flip-it-around.md", out)


if __name__ == "__main__":
    unittest.main()
