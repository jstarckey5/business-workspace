"""Spec 04b: the `eng approve` and `eng admin` entry points as a real process, and what setup.sh provisions for them
(the sentinel file in the per-machine config directory and the separate human-act wrapper)."""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from tests import support, approvefix as fx, recfix, ptyrun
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

    def test_a_run_without_a_sentinel_refuses_and_writes_nothing(self):
        w = fx.World(self.tmp)
        recfix.put(w.room, "requirement", 1)
        before = w.tree(w.room)
        r = self.run_eng(["approve", "--to", str(w.room), "--attest", "G1", "x"])
        self.assertEqual(r.returncode, sentinel.EXIT_UNSURE, r.stdout + r.stderr)
        self.assertIn("Next:", r.stderr)
        self.assertEqual(w.tree(w.room), before)

    def test_with_a_sentinel_but_no_terminal_it_still_refuses_and_writes_nothing(self):
        w = fx.World(self.tmp)
        recfix.put(w.room, "requirement", 1)
        sentinel.ensure(Path(self.env["BW_CONFIG_DIR"]))
        before = w.tree(w.room)
        r = self.run_eng(["approve", "--to", str(w.room), "--attest", "G1", "x"])
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)  # no tty (or an agent ancestor, in an agent session)
        self.assertEqual(w.tree(w.room), before)

    @unittest.skipUnless(ptyrun.can_pty_and_sandbox(), "needs a pty")
    def test_unknown_options_and_verbs_are_usage_errors(self):
        """Run detached on its own pty so the real ancestry check (which would say 3 under an agent session, as in a
        build session) cannot hide the usage error."""
        sentinel.ensure(Path(self.env["BW_CONFIG_DIR"]))
        env = dict(self.env, PATH="/usr/bin:/bin")
        for argv in (["approve", "--sentinel", "/x"], ["admin"], ["admin", "no-such-task"]):
            res = ptyrun.run([sys.executable, "-I", str(ENG), *argv], self.tmp, env)
            self.assertEqual(res["status"], 2, (argv, res["output"]))

    def test_the_old_repin_verb_goes_through_the_same_guard(self):
        r = self.run_eng(["repin"])  # no sentinel in this fresh config dir
        self.assertEqual(r.returncode, sentinel.EXIT_UNSURE, r.stdout + r.stderr)

    def test_no_session_profile_allowlists_the_human_act_wrappers(self):
        for name in ("free", "research", "crm", "drafting", "room", "admin"):
            data = json.loads((support.ROOT / "brain" / "policy" / ("%s.yaml" % name)).read_text())
            for cmd in data["commands"]:
                self.assertNotIn(cmd.split(" ")[0], ("eng", "eng-approve"), (name, cmd))
                self.assertNotIn("approve", cmd.split(" "), (name, cmd))
                self.assertNotIn("admin", cmd.split(" "), (name, cmd))


if __name__ == "__main__":
    unittest.main()
