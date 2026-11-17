import json
import subprocess
import sys
import unittest

from tests import support, canary

ENG = support.ROOT / "machinery" / "lib" / "eng.py"


class RepinCliTests(support.TempCase):
    def test_without_a_controlling_terminal_repin_refuses_and_writes_nothing(self):
        c = canary.build(self.tmp)
        (c.config_dir).mkdir(parents=True, exist_ok=True)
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
    """M3: `eng repin` completes under a REAL pty on Python 3.13 (open('/dev/tty','r+') raised)."""

    def test_repin_succeeds_when_the_person_types_the_digest_prefix_on_a_real_terminal(self):
        import os, pty, re, select, time
        c = canary.build(self.tmp)
        c.config_dir.mkdir(parents=True, exist_ok=True)
        (c.config_dir / "tools.json").write_text(json.dumps({"python": {"sha256": "f" * 64}}))
        env = dict(c.env, PATH="/usr/bin:/bin")
        pid, fd = pty.fork()
        if pid == 0:
            os.chdir(str(c.root))
            os.execve(sys.executable, [sys.executable, "-I", str(c.root / "machinery" / "lib" / "eng.py"), "repin"], env)
        buf, deadline, sent = b"", time.time() + 30, False
        while time.time() < deadline:
            r, _, _ = select.select([fd], [], [], 0.5)
            if r:
                try:
                    data = os.read(fd, 65536)
                except OSError:
                    break
                if not data:
                    break
                buf += data
                m = re.search(rb"Type the first 12 characters of ([0-9a-f]{64})", buf)
                if m and not sent:
                    os.write(fd, m.group(1)[:12] + b"\n")
                    sent = True
        _, status = os.waitpid(pid, 0)
        self.assertTrue(sent, buf[-300:])
        self.assertEqual(os.waitstatus_to_exitcode(status), 0, buf[-400:])
        self.assertIn(b"pinned.", buf)
        self.assertTrue((c.config_dir / "pin-manifest.json").exists())
