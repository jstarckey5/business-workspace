"""Spec 04b: the `eng approve` and `eng admin` entry points as a real process, and what setup.sh provisions for them
(the sentinel file in the per-machine config directory and the separate human-act wrapper)."""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from tests import support, approvefix as fx, recfix
from tests.integration.test_setup_sh import SetupCase
from bwlib import sentinel

ENG = support.ROOT / "machinery" / "lib" / "eng.py"


class SetupProvisionsTests(SetupCase):
    def test_setup_creates_the_sentinel_once_and_the_human_act_wrapper(self):
        r = self.setup("--yes", "--no-clone")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        f = self.cfg / sentinel.NAME
        self.assertTrue(f.is_file())
        self.assertEqual(f.stat().st_mode & 0o777, 0o600)
        self.assertTrue(sentinel.check(f)[0])
        first = f.read_text()
        self.assertEqual(self.setup("--yes", "--no-clone").returncode, 0)
        self.assertEqual(f.read_text(), first)  # never regenerated
        wrapper = self.root / "machinery" / "bin" / "eng-approve"
        self.assertTrue(os.access(wrapper, os.X_OK))
        text = wrapper.read_text()
        self.assertIn("approve", text)
        self.assertIn(support.PYTHON, text)

    def test_the_human_act_wrapper_is_untracked_like_the_other_generated_wrappers(self):
        ignored = (support.ROOT / ".gitignore").read_text()
        self.assertIn("machinery/bin/eng-approve", ignored)


class CliTests(support.TempCase):
    def run_eng(self, argv, env=None, cwd=None):
        e = dict(self.env, PATH="/usr/bin:/bin")
        e.update(env or {})
        return subprocess.run([sys.executable, "-I", str(ENG), *argv], cwd=str(cwd or self.tmp), env=e,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, start_new_session=True,
                              timeout=60)

    def test_help_lists_the_new_verbs(self):
        r = self.run_eng(["--help"])
        self.assertIn("approve", r.stdout)
        self.assertIn("admin", r.stdout)

    def test_a_run_with_no_sentinel_and_no_terminal_records(self):
        """Owner decision 2026-11-18: no sentinel, no terminal and no ancestry check; the verb gets as far as the author identity (unit tests prove the record)."""
        w = fx.World(self.tmp)
        recfix.put(w.room, "requirement", 1)
        r = self.run_eng(["approve", "--to", str(w.room), "--attest", "G3", "x"])
        # the only refusal left is the author identity (a check that still applies): this process's tool root has its own registry
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("registry/people.yaml", r.stderr)
        self.assertEqual(w.records(w.room, "approval"), [])
        self.assertNotIn("agent session", r.stderr)
        self.assertNotIn("sentinel", r.stderr)

    def test_unknown_options_and_verbs_are_usage_errors(self):
        for argv in (["approve", "--sentinel", "/x"], ["admin"], ["admin", "no-such-task"]):
            r = self.run_eng(argv)
            self.assertEqual(r.returncode, 2, (argv, r.stdout, r.stderr))

    def test_the_old_repin_verb_is_the_same_code_path_and_takes_only_dry_run(self):
        r = self.run_eng(["repin", "--yes"])
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertNotIn("sentinel", r.stderr)

    def test_the_room_profile_allowlists_the_eng_binary_and_no_other_profile_needs_to(self):
        """Owner decision 2026-11-18: a room session runs the eng verbs. The human-act record folders stay write-denied to its
        Edit and Bash (tests/unit/test_policy_human_act_dirs.py), so a record exists only through the verb."""
        room = json.loads((support.ROOT / "brain" / "policy" / "room.yaml").read_text())
        self.assertIn("eng", room["commands"])
        self.assertNotIn("eng-approve", room["commands"])
        for name in ("free", "research", "crm", "drafting", "admin"):     # these allow any command (or none): nothing to add
            data = json.loads((support.ROOT / "brain" / "policy" / ("%s.yaml" % name)).read_text())
            self.assertNotIn("eng-approve", [c.split(" ")[0] for c in data["commands"]], name)


if __name__ == "__main__":
    unittest.main()
