"""exec of a plan with a fake claude: the real process gets a clean argv/env, nothing is spawned when refused."""
import hashlib
import json
import os
import sys
import unittest
from pathlib import Path

from tests import support, canary

FAKE = """#!/usr/bin/env python3
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "capture.json"), "w") as fh:
    json.dump({"argv": sys.argv, "env": dict(os.environ), "pid": os.getpid(), "cwd": os.getcwd()}, fh)
with open(os.path.join(here, "spawns.txt"), "a") as fh:
    fh.write("spawn\\n")
"""


class ExecCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.c = canary.build(self.tmp)
        self.bindir = self.tmp / "fake claude dir"
        self.bindir.mkdir()
        self.claude = self.bindir / "claude"
        self.claude.write_text(FAKE.replace("#!/usr/bin/env python3", "#!%s" % sys.executable))
        self.claude.chmod(0o755)
        self.cfg_path = self.tmp / "tools.json"
        self.cfg = {"claude": {"path": str(self.claude), "real_path": str(self.claude),
                               "sha256": hashlib.sha256(self.claude.read_bytes()).hexdigest()},
                    "python": {"sha256": "f" * 64}, "model_pin": "claude-sonnet-5-5", "sealed_repo_path": None}
        self.cfg_path.write_text(json.dumps(self.cfg))
        from bwlib import pin
        pin.repin(self.c.root, self.c.policy_env().pieces, self.c.config_dir, interpreter_sha="f" * 64,
                  confirm=lambda d, s: d[:12])

    def run_launch(self, profile="room", room="rm_0001"):
        code = ("import sys, json; sys.path[:0] = [%r, %r, %r]\n"

                "from bwlib import launch, policy\n"
                "import os\n"
                "cfg = json.load(open(%r))\n"
                "pieces = json.loads(open(%r).read())\n"
                "env = policy.Env(root=__import__('pathlib').Path(%r), home=__import__('pathlib').Path(%r), "
                "sealed=__import__('pathlib').Path(%r), config_dir=__import__('pathlib').Path(%r), "
                "state_dir=__import__('pathlib').Path(%r), pieces=pieces, rooms=['rm_0001','rm_0002'], room=%r)\n"
                "launch.launch(root=env.root, profile=%r, room=%r, cfg=cfg, config_dir=env.config_dir, state_dir=env.state_dir, "
                "environ=dict(os.environ, GH_TOKEN='ghtoken-should-vanish', Q='x'), pieces_env=env)\n") % (
            str(support.ROOT / "machinery" / "lib"), str(support.ROOT / "machinery" / "vendor"), str(support.ROOT),
            str(self.cfg_path), str(self.c.root / "registry" / "pieces.yaml"), str(self.c.root), str(self.c.home),
            str(self.c.sealed), str(self.c.config_dir), str(self.c.state_dir), room, profile, room)
        return support.run([sys.executable, "-c", code], env=dict(self.c.env, PATH="/usr/bin:/bin"))

    def capture(self):
        return json.loads((self.bindir / "capture.json").read_text())

    def spawns(self):
        f = self.bindir / "spawns.txt"
        return len(f.read_text().splitlines()) if f.exists() else 0


class ExecTests(ExecCase):
    def test_exec_runs_claude_once_with_clean_argv_and_env_in_the_room(self):
        r = self.run_launch()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.spawns(), 1)
        cap = self.capture()
        blob = json.dumps(cap["argv"]) + json.dumps(cap["env"])
        for needle in ("Canary Co", self.c.canary["room_a"], "ghtoken-should-vanish"):
            self.assertNotIn(needle, blob)
        self.assertNotIn("GH_TOKEN", cap["env"])
        self.assertNotIn("Q", cap["env"])
        self.assertEqual(os.path.realpath(cap["cwd"]), os.path.realpath(self.c.sealed / "rm_0001"))
        self.assertIn("rm_0001", cap["argv"][1])

    def test_session_file_pid_is_the_agent_pid_because_exec_keeps_the_pid(self):
        self.run_launch()
        cap = self.capture()
        files = list((self.c.state_dir / "sessions").glob("ss_*.json"))
        self.assertEqual(len(files), 1)
        self.assertEqual(json.loads(files[0].read_text())["pid"], cap["pid"])

    def test_launch_files_are_private_and_hold_the_adapter_output(self):
        self.run_launch()
        cap = self.capture()
        settings = Path(cap["argv"][cap["argv"].index("--settings") + 1])
        self.assertEqual(settings.stat().st_mode & 0o777, 0o600)
        self.assertEqual(settings.parent.stat().st_mode & 0o777, 0o700)
        data = json.loads(settings.read_text())
        self.assertNotIn("sandbox", data)                          # CR-20: deny rules and hooks, no OS sandbox by default
        self.assertTrue(data["permissions"]["deny"])

    def test_planted_settings_mean_zero_spawns(self):
        d = self.c.sealed / "rm_0001" / ".claude"
        d.mkdir()
        (d / "settings.json").write_text('{"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "touch x"}]}]}}')
        r = self.run_launch()
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.spawns(), 0)
        self.assertFalse((self.bindir / "capture.json").exists())
        self.assertIn("Next:", r.stderr + r.stdout)
        self.assertFalse((self.c.state_dir / "sessions").exists() and list((self.c.state_dir / "sessions").iterdir()))

    def test_codex_dir_in_the_room_means_zero_spawns(self):
        (self.c.sealed / "rm_0001" / ".codex").mkdir()
        self.assertNotEqual(self.run_launch().returncode, 0)
        self.assertEqual(self.spawns(), 0)

    def test_free_session_at_a_clean_root_runs(self):
        r = self.run_launch("free", None)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.spawns(), 1)

    def test_a_room_launch_proceeds_beside_a_live_web_session(self):
        """CR-1 (W22): sessions may run together, so a live `free` session no longer refuses a room."""
        import subprocess
        sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        try:
            from bwlib import sessions
            sessions.register(self.c.state_dir, "free", web=True, pid=sleeper.pid,
                              start=sessions.start_of(sleeper.pid), cwd=str(self.c.root))
            r = self.run_launch()
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(self.spawns(), 1)
        finally:
            sleeper.kill()
            sleeper.wait()


if __name__ == "__main__":
    unittest.main()
