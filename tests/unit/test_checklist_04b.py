"""Spec 04b: the owner-run checklist and its throwaway world. The checklist is the test of the positive path at a real
terminal; here we only prove it is honest (nothing recorded, nothing marked done), safe (no real config touched) and
that the world it builds actually works with the verbs it names."""
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

from tests import support, approvefix as fx
from bwlib import approve, approvals, sentinel

ROOT = support.ROOT
CHECKLIST = ROOT / "docs" / "checklists" / "04b.md"
WORLD = ROOT / "spikes" / "owner" / "make_approve_world.py"


class ChecklistTextTests(unittest.TestCase):
    def setUp(self):
        self.text = CHECKLIST.read_text()

    def test_status_says_built_awaiting_owner_verification_and_nothing_is_recorded(self):
        self.assertIn("built, awaiting owner verification", self.text)
        rows = [l for l in self.text.splitlines() if re.match(r"^\| .+ \| *\| *\|$", l)]
        self.assertGreaterEqual(len(rows), 8)  # every recording row has an EMPTY Result and an EMPTY What-you-saw cell
        for l in self.text.splitlines():
            if l.startswith("|") and not l.startswith("|---") and "Result" not in l and "Step" not in l:
                cells = [c.strip() for c in l.strip("|").split("|")]
                self.assertEqual(cells[1:], [""] * (len(cells) - 1), l)

    def test_every_item_has_commands_and_an_expected_result(self):
        items = re.split(r"^## Item \d+", self.text, flags=re.M)[1:]
        self.assertEqual(len(items), 5)
        for body in items:
            self.assertIn("./machinery/bin/eng", body)
            self.assertRegex(body, r"(?i)expected")

    def test_no_command_touches_the_real_config_or_the_network(self):
        blocks = re.findall(r"```\n(.*?)```", self.text, re.S) + re.findall(r"`([^`\n]*machinery/bin/eng[^`\n]*)`", self.text)
        for b in blocks:
            self.assertNotRegex(b, r"~/|\$HOME|/Library/Keychains|\.ssh|\.config/gh|gh auth|git push|curl|ssh ", b)

    def test_the_throwaway_world_is_how_every_item_starts(self):
        self.assertIn("make_approve_world.py", self.text)
        self.assertIn("BW_CONFIG_DIR", self.text)

    def test_it_names_what_an_unexpected_record_means(self):
        self.assertIn("If a new record DOES exist", self.text)


class WorldTests(support.TempCase):
    def build(self):
        home = self.tmp / "home dir"
        home.mkdir(exist_ok=True)
        env = {"PATH": "/usr/bin:/bin", "HOME": str(home), "LC_ALL": "C"}
        dest = self.tmp / "dest dir"
        r = subprocess.run([sys.executable, "-I", str(WORLD), "--dest", str(dest)], env=env, capture_output=True, text=True,
                           cwd=str(self.tmp))
        return r, dest / "world", home

    def test_builds_a_usable_world_without_touching_home_or_the_network(self):
        before = sorted(p.name for p in (self.tmp / "home dir").iterdir()) if (self.tmp / "home dir").exists() else []
        r, world, home = self.build()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(sorted(p.name for p in home.iterdir()), before)  # nothing written to HOME
        self.assertIn("export BW_CONFIG_DIR=", r.stdout)
        self.assertTrue(sentinel.check(world / "config" / sentinel.NAME)[0])
        self.assertEqual(os.stat(world / "config").st_mode & 0o777, 0o700)
        for sub in ("sealed/rm_0001", "business", "outreach", "jacob-clone", "jake-clone"):
            cfg = subprocess.run(["/usr/bin/git", "config", "--local", "--get", "user.email"], cwd=str(world / sub),
                                 capture_output=True, text=True, env={"PATH": "/usr/bin:/bin", "GIT_CONFIG_GLOBAL": "/dev/null"})
            self.assertEqual(cfg.returncode, 0, sub)

    def test_the_verbs_in_the_checklist_work_in_that_world(self):
        r, world, _ = self.build()
        self.assertEqual(r.returncode, 0)
        contact = re.search(r"Contact id: (ct_[0-9a-f]{8})", r.stdout).group(1)
        draft = re.search(r"Draft id: (dr_[0-9a-f]{8})", r.stdout).group(1)
        w = fx.World(self.tmp / "aux")
        w.root = ROOT  # the real registry: the world's repos carry the address registered for jacob
        def go(argv):
            d = w.deps(answers=[fx.digest_prefix()])
            d.root = ROOT
            return approve.run(argv, d)
        self.assertEqual(go(["--to", str(world / "sealed" / "rm_0001"), "--attest", "G3", "ok"]), 0, w.err.getvalue())
        self.assertEqual(go(["--to", str(world / "sealed" / "rm_0001"), "--pack", "playback-1"]), 0, w.err.getvalue())
        self.assertEqual(go(["--to", str(world / "business"), "--consent", contact, "basis", "--basis", "legitimate-interest"]), 0,
                         w.err.getvalue())
        self.assertEqual(go(["--to", str(world / "outreach"), "--sent", draft]), 0, w.err.getvalue())
        self.assertEqual(go(["--to", str(world / "jacob-clone"), "review/jake/x1"]), 0, w.err.getvalue())

    def test_refuses_a_destination_inside_a_real_config_folder_and_an_existing_one(self):
        env = {"PATH": "/usr/bin:/bin", "HOME": str(self.tmp), "LC_ALL": "C"}
        r = subprocess.run([sys.executable, "-I", str(WORLD), "--dest", str(self.tmp / ".config" / "x")], env=env,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        (self.tmp / "exists").mkdir()
        r = subprocess.run([sys.executable, "-I", str(WORLD), "--dest", str(self.tmp / "exists")], env=env,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
