import json
import subprocess
import sys
import unittest

from tests import support, canary

ENG = support.ROOT / "machinery" / "lib" / "eng.py"


class RepinCliTests(support.TempCase):
    def run_repin(self, c, *args):
        env = dict(c.env, PATH="/usr/bin:/bin")
        return subprocess.run([sys.executable, "-I", str(c.root / "machinery" / "lib" / "eng.py"), "repin", *args], cwd=str(c.root),
                              env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, start_new_session=True)

    def world(self):
        c = canary.build(self.tmp)
        c.config_dir.mkdir(parents=True, exist_ok=True)
        (c.config_dir / "tools.json").write_text(json.dumps({"python": {"sha256": "f" * 64}}))
        return c

    def test_without_a_controlling_terminal_repin_pins_and_prints_the_digest(self):
        c = self.world()
        r = self.run_repin(c)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("pinned.", r.stdout)
        self.assertRegex(r.stdout, r"Digest: [0-9a-f]{64}")
        self.assertTrue((c.config_dir / "pin-manifest.json").exists())

    def test_dry_run_pins_nothing(self):
        c = self.world()
        r = self.run_repin(c, "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((c.config_dir / "pin-manifest.json").exists())

    def test_unknown_arguments_are_refused(self):
        r = subprocess.run([sys.executable, "-I", str(ENG), "repin", "--yes"], capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, start_new_session=True)
        self.assertNotEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
