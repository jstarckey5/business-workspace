"""Spec 04a PR2, changed by the owner decision of 2026-11-18 ("no terminal use"): only the room profile has an allowlist, and it names the
`eng` binary (so a room session runs every verb), `ctx` and the `engctl` forms; no profile lists the separate `eng-approve` wrapper or
narrows `eng` to one verb form (DESIGN 4.1)."""
import unittest
from pathlib import Path

from tests import support
from bwlib import jsonio, policy

PROFILES = ("free", "research", "crm", "drafting", "room", "admin")


class NotAllowlistedTests(support.TempCase):
    def test_only_the_room_lists_eng_and_only_as_the_whole_binary(self):
        for name in PROFILES:
            data = jsonio.load_json(support.ROOT / "brain" / "policy" / ("%s.yaml" % name))
            self.assertEqual("eng" in data["commands"], name == "room", name)
            for cmd in data["commands"]:
                self.assertNotEqual(cmd.split(" ")[0], "eng-approve", (name, cmd))
                if cmd.split(" ")[0] == "eng":
                    self.assertEqual(cmd, "eng", (name, cmd))
                self.assertNotIn("status", cmd.split(" ")[1:], (name, cmd))
                self.assertNotIn("intake", cmd.split(" ")[1:], (name, cmd))
                self.assertNotIn("index", cmd.split(" ")[1:], (name, cmd))

    def test_generated_allow_rules_name_eng_only_in_the_room_and_never_eng_approve(self):
        root = self.tmp / "work space" / "business-workspace"
        pcs = [{"id": "pc_clients", "kind": "sealed-repo", "path": "pieces/clients", "repo": "bw-clients", "seal": True},
               {"id": "pc_business", "kind": "open", "path": "pieces/business", "repo": "bw-business", "seal": False}]
        for name in PROFILES:
            prof = policy.load_profile(support.ROOT, name)
            env = policy.Env(root=root, home=self.tmp / "home dir", sealed=root / "pieces" / "clients",
                             config_dir=self.tmp / "cfg", state_dir=self.tmp / "state", pieces=pcs,
                             rooms=["rm_0001"], room="rm_0001" if name == "room" else None)
            wall = policy.generate(prof, env)
            for rule in policy.bash_allow_rules(wall):
                self.assertNotIn("/eng-approve\"", rule)
                if name != "room":
                    self.assertNotRegex(rule, r"/eng\b", (name, rule))
            if name == "room":
                self.assertIn('Bash("%s":*)' % (root / "machinery" / "bin" / "eng"), policy.bash_allow_rules(wall))


if __name__ == "__main__":
    unittest.main()
