"""Spec 08a: the owner-run checklist and its throwaway world. The checklist is the test of the positive path at a real
terminal (`eng approve --consent` as a person); here we only prove it is honest (nothing recorded, nothing marked done),
safe (no real config touched, no network, made-up data) and that the world it builds works with the verbs it names."""
import dataclasses
import io
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

from tests import support, approvefix as fx
from bwlib import approve, crm, crmimport, sentinel, tombstone

ROOT = support.ROOT
CHECKLIST = ROOT / "docs" / "checklists" / "08a.md"
WORLD = ROOT / "spikes" / "owner" / "make_crm_world.py"


class ChecklistTextTests(unittest.TestCase):
    def setUp(self):
        self.text = CHECKLIST.read_text()

    def test_status_says_built_awaiting_owner_verification_and_nothing_is_recorded(self):
        self.assertIn("built, awaiting owner verification", self.text)
        rows = 0
        for l in self.text.splitlines():
            if l.startswith("|") and not l.startswith("|---") and "Result" not in l and "Step" not in l:
                cells = [c.strip() for c in l.strip("|").split("|")]
                self.assertEqual(cells[1:], [""] * (len(cells) - 1), l)
                rows += 1
        self.assertGreaterEqual(rows, 10)

    def test_every_item_has_commands_and_an_expected_result(self):
        items = re.split(r"^## Item \d+", self.text, flags=re.M)[1:]
        self.assertEqual(len(items), 6)
        for body in items:
            self.assertIn("./machinery/bin/eng", body)
            self.assertRegex(body, r"(?i)expected")

    def test_the_owner_run_part_is_the_first_consent_record_at_a_real_terminal(self):
        self.assertIn("the first consent record", self.text)
        self.assertIn("--consent CONTACT basis --basis legitimate-interest", self.text)
        self.assertIn("A real terminal window", self.text)

    def test_no_command_touches_the_real_config_or_the_network(self):
        blocks = re.findall(r"```\n(.*?)```", self.text, re.S) + re.findall(r"`([^`\n]*machinery/bin/eng[^`\n]*)`", self.text)
        for b in blocks:
            self.assertNotRegex(b, r"~/|\$HOME|/Library/Keychains|\.ssh|\.config/gh|gh auth|git push|curl|ssh ", b)

    def test_it_says_the_erasure_item_leaves_one_untracked_file_to_delete(self):
        self.assertIn("brain/tombstones/ts_*.json", self.text)
        self.assertIn("delete", self.text.lower())

    def test_the_throwaway_world_is_how_every_item_starts(self):
        self.assertIn("make_crm_world.py", self.text)
        self.assertIn("BW_CONFIG_DIR", self.text)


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
        r, world, home = self.build()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(sorted(p.name for p in home.iterdir()), [])
        for line in ("export BW_CONFIG_DIR=", "export BW_STATE_DIR=", "export BW_WORLD=", "Contact id: ct_", "Organisation id: og_"):
            self.assertIn(line, r.stdout)
        self.assertTrue(sentinel.check(world / "config" / sentinel.NAME)[0])
        self.assertEqual(os.stat(world / "state" / "staging").st_mode & 0o777, 0o700)
        self.assertEqual(sorted(p.name for p in (world / "state" / "staging").iterdir()),
                         ["practice-client-thread.eml", "practice-meeting.ics", "practice-reply.eml"])

    def test_every_domain_and_name_is_made_up(self):
        r, world, _ = self.build()
        text = "\n".join(p.read_text() for p in (world / "state" / "staging").iterdir())
        for host in re.findall(r"@([A-Za-z0-9.\-]+)", text):
            self.assertTrue(host.endswith(".invalid"), host)

    def test_the_world_board_shows_the_overdue_action_the_follow_up_and_the_missing_basis(self):
        r, world, _ = self.build()
        contact = re.search(r"Contact id: (ct_[0-9a-f]{8})", r.stdout).group(1)
        d = crm.build(world / "business", people={"jacob", "jake"}).data
        self.assertEqual([len(v) for v in d["overdue"].values()], [1])
        self.assertEqual(len(d["followups_due"]), 1)
        self.assertEqual(d["consent"]["missing"], [contact])
        self.assertEqual(d["validation"]["error"], 0)

    def test_the_imports_the_checklist_names_work_in_that_world_and_the_client_thread_is_caught(self):
        r, world, _ = self.build()
        contact = re.search(r"Contact id: (ct_[0-9a-f]{8})", r.stdout).group(1)
        staging, biz = world / "state" / "staging", world / "business"
        env = {"PATH": "/usr/bin:/bin", "HOME": str(self.tmp / "home dir"), "LC_ALL": "C", "GIT_CONFIG_GLOBAL": "/dev/null",
               "BW_CONFIG_DIR": str(world / "config"), "BW_STATE_DIR": str(world / "state")}
        eng = [sys.executable, "-I", str(ROOT / "machinery" / "lib" / "eng.py")]

        def run(*a):
            return subprocess.run(eng + [str(x) for x in a], env=env, capture_output=True, text=True, cwd=str(self.tmp))
        ok = run("intake", "--eml", staging / "practice-reply.eml", "--contact", contact, "--to", biz)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertEqual(run("intake", "--eml", staging / "practice-reply.eml", "--contact", contact, "--to", biz).returncode, 1)
        ics = run("intake", "--ics", staging / "practice-meeting.ics", "--contact", contact, "--to", biz)
        self.assertEqual(ics.returncode, 0, ics.stderr)
        client = run("intake", "--eml", staging / "practice-client-thread.eml", "--contact", contact, "--to", biz)
        self.assertEqual(client.returncode, 1)
        self.assertIn("clients intake", client.stderr)
        files = sorted((biz / "interactions").glob("ix_*.json"))
        self.assertEqual(len(files), 2)
        for f in files:
            self.assertNotIn("PRACTICE", f.read_text())
        self.assertEqual(subprocess.run(["/usr/bin/grep", "-r", "PRACTICE", str(biz), "--exclude-dir=.git"], capture_output=True,
                                        text=True).stdout, "")
        self.assertTrue((world / "config" / tombstone.SALT_NAME).is_file())              # the --ics import made the salt there
        self.assertEqual(os.stat(world / "config" / tombstone.SALT_NAME).st_mode & 0o777, 0o600)

    def test_the_consent_verb_works_in_that_world_through_the_same_code_path_the_owner_will_use(self):
        r, world, _ = self.build()
        contact = re.search(r"Contact id: (ct_[0-9a-f]{8})", r.stdout).group(1)
        env = dict(support.clean_env(self.tmp))
        tty = fx.FakeTty([fx.digest_prefix()])
        out, err = io.StringIO(), io.StringIO()
        deps = approve.Deps(root=ROOT, sentinel=lambda: (True, sentinel.EXIT_OK, "PROCEED"),
                            table=lambda: {4242: (4000, "Python"), 4000: (3000, "zsh"), 3000: (1, "Terminal")}, pid=4242,
                            open_tty=lambda: tty, fetch=None, out=out, err=err, env=env, config_dir=world / "config")
        rc = approve.run(["--to", str(world / "business"), "--consent", contact, "basis", "--basis", "legitimate-interest"], deps)
        self.assertEqual(rc, 0, err.getvalue())
        self.assertEqual(crm.build(world / "business", people={"jacob", "jake"}).data["consent"]["missing"], [])


if __name__ == "__main__":
    unittest.main()
