import json
import subprocess
import sys
import unittest

from tests import support, canary
from bwlib import sentinel

ENG = support.ROOT / "machinery" / "lib" / "eng.py"


class RepinCliTests(support.TempCase):
    def test_without_a_controlling_terminal_repin_refuses_and_writes_nothing(self):
        c = canary.build(self.tmp)
        (c.config_dir).mkdir(parents=True, exist_ok=True)
        sentinel.ensure(c.config_dir)  # the verb checks the sentinel first (spec 04b); setup.sh provisions it
        (c.config_dir / "tools.json").write_text(json.dumps({"python": {"sha256": "f" * 64}}))
        env = dict(c.env, PATH="/usr/bin:/bin")
        r = subprocess.run([sys.executable, "-I", str(c.root / "machinery" / "lib" / "eng.py"), "repin"], cwd=str(c.root),
                           env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, start_new_session=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("terminal", r.stderr)
        self.assertFalse((c.config_dir / "pin-manifest.json").exists())

    def test_unknown_arguments_are_refused(self):
        r = subprocess.run([sys.executable, "-I", str(ENG), "repin", "--yes"], capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, start_new_session=True)
        self.assertNotEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()


class RepinPtyTests(support.TempCase):
    """M3: `eng repin` completes under a REAL pty on Python 3.13 (open('/dev/tty','r+') raised). Run on a pty the test
    owns and detached from this process tree (tests/ptydrive.py), so the verb's ancestor check (spec 04b) does not
    depend on whether the test runner itself runs under an agent."""

    def test_repin_succeeds_when_the_person_types_the_digest_prefix_on_a_real_terminal(self):
        import re
        from tests import ptyrun
        if not ptyrun.can_pty_and_sandbox():
            self.skipTest("needs a pty")
        c = canary.build(self.tmp)
        c.config_dir.mkdir(parents=True, exist_ok=True)
        sentinel.ensure(c.config_dir)
        (c.config_dir / "tools.json").write_text(json.dumps({"python": {"sha256": "f" * 64}}))
        env = dict(c.env, PATH="/usr/bin:/bin")
        argv = [sys.executable, "-I", str(c.root / "machinery" / "lib" / "eng.py"), "repin"]
        first = ptyrun.run(argv, c.root, env, [("Type the first 12 characters", "")])  # read the digest, type nothing
        m = re.search(r"Type the first 12 characters of ([0-9a-f]{64})", first["output"])
        self.assertIsNotNone(m, first["output"][-400:])
        self.assertFalse((c.config_dir / "pin-manifest.json").exists())
        res = ptyrun.run(argv, c.root, env, [("Type the first 12 characters", m.group(1)[:12])])
        self.assertEqual(res["status"], 0, res["output"][-400:])
        self.assertIn("pinned.", res["output"])
        self.assertTrue((c.config_dir / "pin-manifest.json").exists())
