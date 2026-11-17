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
