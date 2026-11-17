"""Spec 04a PR2: `eng status` and `eng intake` are model-uncallable by policy: no profile allowlists `eng`
(DESIGN 4.1; only `ctx` and the two `engctl` forms are ever allowed to a session)."""
import unittest
from pathlib import Path

from tests import support
from bwlib import jsonio, policy

PROFILES = ("free", "research", "crm", "drafting", "room", "admin")


class NotAllowlistedTests(support.TempCase):
    def test_no_profile_lists_eng_or_a_form_of_it_as_an_allowed_command(self):
        for name in PROFILES:
            data = jsonio.load_json(support.ROOT / "brain" / "policy" / ("%s.yaml" % name))
            for cmd in data["commands"]:
                self.assertNotEqual(cmd.split(" ")[0], "eng", (name, cmd))
                self.assertNotIn("status", cmd.split(" ")[1:], (name, cmd))
                self.assertNotIn("intake", cmd.split(" ")[1:], (name, cmd))
                self.assertNotIn("index", cmd.split(" ")[1:], (name, cmd))

    def test_generated_allow_rules_never_name_eng(self):
        root = self.tmp / "work space" / "business-workspace"
        pcs = [{"id": "pc_clients", "kind": "sealed-repo", "path": "pieces/clients", "repo": "bw-clients", "seal": True},
               {"id": "pc_business", "kind": "open", "path": "pieces/business", "repo": "bw-business", "seal": False,
                "b_prime": ["**"]}]
        for name in PROFILES:
            prof = policy.load_profile(support.ROOT, name)
            env = policy.Env(root=root, home=self.tmp / "home dir", sealed=root / "pieces" / "clients",
                             config_dir=self.tmp / "cfg", state_dir=self.tmp / "state", pieces=pcs,
                             rooms=["rm_0001"], room="rm_0001" if name == "room" else None)
            wall = policy.generate(prof, env)
            for rule in policy.bash_allow_rules(wall):
                self.assertNotRegex(rule, r"/eng\b", (name, rule))
                self.assertNotIn("/eng\"", rule)


if __name__ == "__main__":
    unittest.main()
