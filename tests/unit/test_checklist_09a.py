"""Spec 09a: the owner-run checklist (docs/checklists/09a.md) is honest (built, awaiting owner verification, no Result filled in), safe
(throwaway world, no real config, no network, no mail) and its steps do what it predicts in the world it names (the 04b practice
world, whose outreach folder holds one ready draft). The first send record at a REAL terminal is the owner's: here the verbs are
driven through injected seams only."""
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

from tests import support, approvefix as fx
from bwlib import approve, outreachrules

ROOT = support.ROOT
CHECKLIST = ROOT / "docs" / "checklists" / "09a.md"
WORLD = ROOT / "spikes" / "owner" / "make_approve_world.py"


class ChecklistTextTests(unittest.TestCase):
    def setUp(self):
        self.text = CHECKLIST.read_text()

    def test_it_says_built_awaiting_owner_verification_and_no_result_is_filled_in(self):
        self.assertIn("built, awaiting owner verification", self.text)
        self.assertIn("Nothing is sent by any step", self.text)
        rows = [l for l in self.text.splitlines() if l.startswith("|") and not l.startswith("|---") and "Result" not in l]
        self.assertGreaterEqual(len(rows), 10)
        for l in rows:
            cells = [c.strip() for c in l.strip("|").split("|")]
            self.assertEqual(cells[1:], [""] * (len(cells) - 1), l)

    def test_every_item_has_commands_and_an_expected_result(self):
        items = re.split(r"^## Item \d+", self.text, flags=re.M)[1:]
        self.assertEqual(len(items), 4)
        for body in items:
            self.assertIn("eng", body)
            self.assertRegex(body, r"(?i)expected")

    def test_no_command_touches_the_real_config_the_network_or_a_mailbox(self):
        blocks = re.findall(r"```\n(.*?)```", self.text, re.S) + re.findall(r"`([^`\n]*machinery/bin/eng[^`\n]*)`", self.text)
        for b in blocks:
            self.assertNotRegex(b, r"~/|\$HOME|/Library/Keychains|\.ssh|\.config/gh|gh auth|git push|curl|ssh |sendmail|mail ", b)

    def test_it_starts_from_the_throwaway_world_and_says_what_is_not_covered(self):
        self.assertIn("make_approve_world.py", self.text)
        self.assertIn("BW_CONFIG_DIR", self.text)
        self.assertIn("NOT covered", self.text)


class WorldWalkthroughTests(support.TempCase):
    def setUp(self):
        super().setUp()
        env = {"PATH": "/usr/bin:/bin", "HOME": str(self.tmp / "home dir"), "LC_ALL": "C"}
        (self.tmp / "home dir").mkdir(exist_ok=True)
        r = subprocess.run([sys.executable, "-I", str(WORLD), "--dest", str(self.tmp / "dest dir")], env=env, capture_output=True,
                           text=True, cwd=str(self.tmp))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.world = self.tmp / "dest dir" / "world"
        self.contact = re.search(r"Contact id: (ct_[0-9a-f]{8})", r.stdout).group(1)
        self.draft = re.search(r"Draft id: (dr_[0-9a-f]{8})", r.stdout).group(1)
        self.w = fx.World(self.tmp / "aux")
        self.w.root = ROOT                       # the real registry: the world's repos carry the address registered for jacob
        self.body = self.world / "outreach" / "drafts" / (self.draft + ".md")
        self.keep = self.body.read_text()

    def go(self, argv):
        d = self.w.deps(answers=[fx.digest_prefix()])
        d.root = ROOT
        return approve.run(argv, d), self.w.err.getvalue()

    def sent(self, *extra):
        return self.go(["--to", str(self.world / "outreach"), "--sent", self.draft, *extra])

    def records(self):
        return (sorted((self.world / "outreach" / "send-log").glob("*.json")) if (self.world / "outreach" / "send-log").is_dir() else [],
                sorted((self.world / "business" / "interactions").glob("*.json")) if (self.world / "business" / "interactions").is_dir() else [])

    def test_item_1_the_draft_is_blocked_until_a_basis_is_recorded(self):
        rc, err = self.sent()
        self.assertEqual(rc, 1)
        self.assertIn("consent-none", err)
        self.assertIn("eng approve", err)
        self.assertEqual(self.records(), ([], []))

    def test_items_2_and_3_other_blocks_then_the_first_send_record_with_its_interaction(self):
        rc, err = self.go(["--to", str(self.world / "business"), "--consent", self.contact, "basis", "--basis", "legitimate-interest"])
        self.assertEqual(rc, 0, err)
        edits = {"unsubscribe-line": self.keep.replace(outreachrules.load().unsubscribe_lines[0], ""),
                 "unmarked-personal-claim": self.keep + "Congratulations on the new office in 2025.\n",
                 "link-blocked": self.keep + "See https://evil.invalid/page?id=7.\n",
                 "image-blocked": self.keep + "![logo](https://evil.invalid/a.png)\n"}
        for rule, text in edits.items():
            self.body.write_text(text)
            self.w.err.truncate(0)
            self.w.err.seek(0)
            rc, err = self.sent()
            self.assertEqual(rc, 1, rule)
            self.assertIn(rule, err)
            self.assertNotIn("evil.invalid", err)
            self.assertNotIn("2025", err)
            self.assertEqual(self.records(), ([], []), rule)
        self.body.write_text(self.keep)
        self.w.err.truncate(0)
        self.w.err.seek(0)
        rc, err = self.sent("--thread", "<practice-1@mail.invalid>")
        self.assertEqual(rc, 0, err)
        sends, inter = self.records()
        self.assertEqual((len(sends), len(inter)), (1, 1))
        self.assertIn("mid:", inter[0].read_text())
        self.assertNotIn("practice-1", inter[0].read_text())
        self.assertEqual(self.sent()[0], 1)                          # step 6: a second record is refused
        self.assertEqual(tuple(len(x) for x in self.records()), (1, 1))

    def test_item_4_an_unsubscribe_blocks_the_next_draft(self):
        self.go(["--to", str(self.world / "business"), "--consent", self.contact, "basis", "--basis", "legitimate-interest"])
        rc, err = self.go(["--to", str(self.world / "business"), "--consent", self.contact, "unsubscribe"])
        self.assertEqual(rc, 0, err)
        self.w.err.truncate(0)
        self.w.err.seek(0)
        rc, err = self.sent()
        self.assertEqual(rc, 1)
        self.assertIn("do-not-contact", err)
        self.assertEqual(self.records(), ([], []))


if __name__ == "__main__":
    unittest.main()
