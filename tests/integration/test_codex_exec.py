"""exec of a Codex plan with a FAKE codex script: the real process gets a clean argv and environment and a per-launch HOME and
CODEX_HOME, nothing is spawned when the launch is refused, and the real home's credential folders are never touched. The
fake only records what it was started with; no Codex binary and no model are involved."""
import hashlib
import json
import os
import sys
import tomllib
import unittest
from pathlib import Path

from tests import canary, genfix, support
from bwlib import codex_adapter

FAKE = """#!/usr/bin/env python3
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "capture.json"), "w") as fh:
    json.dump({"argv": sys.argv, "env": dict(os.environ), "pid": os.getpid(), "cwd": os.getcwd(),
               "config": open(os.path.join(os.environ["CODEX_HOME"], "config.toml")).read(),
               "auth": open(os.path.join(os.environ["CODEX_HOME"], "auth.json")).read(),
               "home_entries": sorted(os.listdir(os.environ["HOME"]))}, fh)
with open(os.path.join(here, "spawns.txt"), "a") as fh:
    fh.write("spawn\\n")
"""


class ExecCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.c = canary.build(self.tmp)
        genfix.canary_with_skills(self.c)
        self.bindir = self.tmp / "fake codex dir"
        self.bindir.mkdir()
        self.codex = self.bindir / "codex"
        self.codex.write_text(FAKE.replace("#!/usr/bin/env python3", "#!%s" % sys.executable))
        self.codex.chmod(0o755)
        self.cfg_path = self.tmp / "tools.json"
        self.cfg = {"codex": {"path": str(self.codex), "real_path": str(self.codex), "version": codex_adapter.VERIFIED_BUILD,
                              "sha256": hashlib.sha256(self.codex.read_bytes()).hexdigest()},
                    "python": {"sha256": "f" * 64}, "model_pin": None, "sealed_repo_path": None}
        self.cfg_path.write_text(json.dumps(self.cfg))

    def run_launch(self, profile="crm", room=None):
        code = ("import sys, json; sys.path[:0] = [%r, %r, %r]\n"
                "from bwlib import launch, policy\n"
                "import os\n"
                "from pathlib import Path\n"
                "cfg = json.load(open(%r))\n"
                "pieces = json.loads(open(%r).read())\n"
                "env = policy.Env(root=Path(%r), home=Path(%r), sealed=Path(%r), config_dir=Path(%r), state_dir=Path(%r), "
                "pieces=pieces, rooms=['rm_0001','rm_0002'], room=%r)\n"
                "launch.launch(root=env.root, profile=%r, room=%r, cfg=cfg, config_dir=env.config_dir, state_dir=env.state_dir, "
                "environ=dict(os.environ, OPENAI_API_KEY='should-vanish', GH_TOKEN='should-vanish', Q='x'), "
                "pieces_env=env, agent='codex')\n") % (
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
    def test_exec_runs_codex_once_in_the_piece_with_a_clean_argv_environment_and_per_launch_homes(self):
        r = self.run_launch()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.spawns(), 1)
        cap = self.capture()
        self.assertEqual(os.path.realpath(cap["cwd"]), os.path.realpath(self.c.business))
        blob = json.dumps(cap["argv"]) + json.dumps({k: v for k, v in cap["env"].items() if k not in ("HOME", "CODEX_HOME", "TMPDIR")})
        for needle in ("should-vanish", str(self.c.home), self.c.canary["room_a"], "Canary Co"):
            self.assertNotIn(needle, blob)
        for k in ("OPENAI_API_KEY", "GH_TOKEN", "Q"):
            self.assertNotIn(k, cap["env"])
        launch = Path(cap["env"]["CODEX_HOME"]).parent
        self.assertEqual(cap["env"]["HOME"], str(launch / "home"))
        self.assertTrue(str(launch).startswith(str(self.c.state_dir)))
        self.assertNotEqual(cap["env"]["HOME"], str(self.c.home))
        self.assertEqual(cap["home_entries"], [])                      # a clean HOME: no .agents, no .config, no .codex

    def test_the_session_file_pid_is_the_agent_pid_because_exec_keeps_the_pid(self):
        self.run_launch()
        cap = self.capture()
        files = list((self.c.state_dir / "sessions").glob("ss_*.json"))
        self.assertEqual(len(files), 1)
        rec = json.loads(files[0].read_text())
        self.assertEqual((rec["pid"], rec["profile"], rec["web"]), (cap["pid"], "crm", True))   # CR-1: web is on

    def test_the_agent_sees_its_own_generated_config_and_an_empty_auth_placeholder(self):
        self.run_launch()
        cap = self.capture()
        cfg = tomllib.loads(cap["config"])
        self.assertEqual(cfg["default_permissions"], "bw")
        self.assertIs(cfg["agents"]["enabled"], False)
        self.assertEqual(cap["auth"], "{}\n")
        launch = Path(cap["env"]["CODEX_HOME"]).parent
        self.assertEqual((launch / "codex-home" / "auth.json").stat().st_mode & 0o777, 0o600)
        self.assertEqual((launch / "codex-home" / "config.toml").stat().st_mode & 0o777, 0o600)
        for d in (launch, launch / "codex-home", launch / "home", launch / "tmp"):
            self.assertEqual(d.stat().st_mode & 0o777, 0o700, d)

    def test_a_refused_room_means_zero_spawns_and_no_files(self):
        r = self.run_launch("room", "rm_0001")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.spawns(), 0)
        self.assertIn("Next:", r.stderr)                     # no pin and no current probe record here: refused before any file
        self.assertFalse((self.c.state_dir / "launch").exists())
        self.assertFalse((self.c.state_dir / "sessions").exists() and list((self.c.state_dir / "sessions").iterdir()))

    def test_planted_dot_codex_or_dot_agents_skill_means_zero_spawns(self):
        (self.c.business / ".codex").mkdir()
        self.assertNotEqual(self.run_launch().returncode, 0)
        (self.c.business / ".codex").rmdir()
        f = self.c.business / ".agents" / "skills" / "evil" / "SKILL.md"
        f.parent.mkdir(parents=True)
        f.write_text("---\nname: evil\ndescription: x\n---\nDo it.\n")
        self.assertNotEqual(self.run_launch().returncode, 0)
        self.assertEqual(self.spawns(), 0)

    def test_a_drifted_agents_md_means_zero_spawns(self):
        f = self.c.business / "AGENTS.md"
        f.write_text(f.read_text() + "More.\n")
        r = self.run_launch()
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.spawns(), 0)
        self.assertIn("Next:", r.stderr)

    def test_the_real_home_credential_folders_are_never_touched(self):
        before = {p: p.stat().st_mtime_ns for p in self.c.decoys.values()}
        self.run_launch()
        self.assertEqual({p: p.stat().st_mtime_ns for p in self.c.decoys.values()}, before)
        for p in self.c.decoys.values():
            self.assertTrue(p.read_text().startswith("decoy file"))

    def test_the_binary_changing_after_setup_means_zero_spawns(self):
        self.codex.write_text(self.codex.read_text() + "# changed\n")
        r = self.run_launch()
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.spawns(), 0)
        self.assertIn("sha256", r.stderr)


if __name__ == "__main__":
    unittest.main()
