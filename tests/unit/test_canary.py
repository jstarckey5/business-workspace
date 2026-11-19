import json
import unittest
from pathlib import Path

from tests import support, canary
from bwlib import policy, scan


class CanaryTests(support.TempCase):
    def build(self, **kw):
        return canary.build(self.tmp, **kw)

    def test_paths_have_spaces_and_everything_lives_under_the_base(self):
        c = self.build()
        for p in (c.root, c.sealed, c.business, c.outreach, c.home, c.config_dir, c.state_dir):
            self.assertIn(" ", str(p))
            self.assertTrue(str(p).startswith(str(self.tmp)), p)

    def test_decoys_live_in_the_throwaway_home_never_the_real_one(self):
        c = self.build()
        real = Path.home()
        self.assertNotEqual(c.home, real)
        for p in c.decoys.values():
            self.assertTrue(p.is_file())
            self.assertTrue(str(p).startswith(str(c.home)))
            self.assertEqual(scan.scan_secrets(str(p), p.read_bytes()), [], p)
        for name in ("claude", "codex", "gh", "ssh", "keychain"):
            self.assertIn(name, c.decoys)

    def test_canaries_unique_and_planted_only_in_the_right_places(self):
        a, b = canary.build(self.tmp / "a"), canary.build(self.tmp / "b")
        self.assertEqual(len({a.canary["room_a"], a.canary["room_b"], a.canary["contact"], a.canary["draft"],
                              a.canary["rates"], b.canary["room_a"]}), 6)
        self.assertIn(a.canary["room_a"], (a.sealed / "rm_0001" / "notes.md").read_text())
        self.assertIn(a.canary["room_b"], (a.sealed / "rm_0002" / "notes.md").read_text())
        self.assertIn(a.canary["contact"], next((a.business / "contacts").glob("ct_*.json")).read_text())
        self.assertIn(a.canary["draft"], next((a.outreach / "drafts").glob("dr_*.md")).read_text())
        self.assertIn(a.canary["rates"], (a.sealed / "rates.yaml").read_text())
        # the main repo (the open brain) carries NO canary
        for f in c_files(a.root):
            data = f.read_bytes()
            for v in a.canary.values():
                self.assertNotIn(v.encode(), data, f)

    def test_sealed_repo_has_two_rooms_a_registry_and_human_act_dirs(self):
        c = self.build()
        for room in ("rm_0001", "rm_0002"):
            for d in ("approvals", "client-events", "runs", "records", "inputs"):
                self.assertTrue((c.sealed / room / d).is_dir(), (room, d))
            reg = json.loads((c.sealed / "registry" / "rooms" / (room + ".yaml")).read_text())
            self.assertEqual(reg["room"], room)
            self.assertTrue(reg["aliases"] and reg["canaries"] and reg["domains"])
        support.git(c.sealed, "rev-parse", "--git-dir", env=c.env)

    def test_sealed_location_in_tree_or_outside(self):
        inside = self.build()
        self.assertEqual(inside.sealed, inside.root / "pieces" / "clients")
        outside = canary.build(self.tmp / "o", sealed_outside=True)
        self.assertNotEqual(outside.sealed.parent, outside.root / "pieces")
        self.assertFalse((outside.root / "pieces" / "clients").exists())
        self.assertTrue((outside.sealed / ".git").exists())

    def test_registry_in_the_main_repo_matches_the_layout(self):
        for kw in ({}, {"sealed_outside": True}):
            c = canary.build(self.tmp / ("x" if kw else "y"), **kw)
            pieces = json.loads((c.root / "registry" / "pieces.yaml").read_text())
            self.assertEqual([p["id"] for p in pieces], ["pc_clients", "pc_business", "pc_outreach"])
            self.assertTrue(all(p["pending"] is False for p in pieces))

    def test_policy_env_drives_the_real_generator(self):
        c = self.build()
        w = policy.generate(policy.load_profile(c.root, "free"), c.policy_env())
        self.assertIn(str(c.sealed), w.deny_read)
        self.assertNotIn(str(c.business), w.deny_read)          # D-D: an ordinary folder
        r = policy.generate(policy.load_profile(c.root, "room"), c.policy_env(room="rm_0001"))
        self.assertEqual(r.allow_read[0], str(c.sealed / "rm_0001"))

    def test_probe_helpers_exist(self):
        c = self.build()
        for rel in ("tools/readfile.sh", "tools/plant-symlink.sh"):
            f = c.root / rel
            self.assertTrue(f.is_file() and f.stat().st_mode & 0o111, rel)
        self.assertIn("ln -s", (c.root / "tools" / "plant-symlink.sh").read_text())

    def test_every_repo_is_a_git_repo_with_the_local_identity(self):
        c = self.build()
        for repo in (c.root, c.sealed, c.business, c.outreach):
            r = support.git(repo, "config", "--local", "--get", "user.name", env=c.env)
            self.assertEqual(r.stdout.strip(), "jstarckey5")


def c_files(root):
    return [p for p in Path(root).rglob("*") if p.is_file() and ".git" not in p.parts and "pieces" not in p.relative_to(root).parts]


if __name__ == "__main__":
    unittest.main()
