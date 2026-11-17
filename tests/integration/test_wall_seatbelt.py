"""The generated wall enforced by the REAL kernel sandbox (sandbox-exec), no model: regression tests for the cold
review's B1 (room human-act records), B2 (a piece's .git) and M4 (other credential stores)."""
import os
import subprocess
import sys
import unittest
from pathlib import Path

from tests import support, canary
from bwlib import policy


def sb_profile(wall):
    p = "(version 1)(allow default)\n"
    for d in wall.deny_read:
        p += '(deny file-read* (subpath "%s"))\n' % d
    for d in wall.deny_write:
        p += '(deny file-write* (subpath "%s"))\n' % d
    return p


def sandboxed(wall, args, cwd):
    return subprocess.run(["/usr/bin/sandbox-exec", "-p", sb_profile(wall), *args], cwd=str(cwd), capture_output=True,
                          text=True)


def usable():
    r = subprocess.run(["/usr/bin/sandbox-exec", "-p", "(version 1)(allow default)", "/usr/bin/true"],
                       capture_output=True, text=True)
    return r.returncode == 0


@unittest.skipUnless(usable(), "sandbox-exec cannot run here (nested sandbox)")
class SeatbeltWallTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.c = canary.build(self.tmp)

    def wall(self, name, room=None):
        return policy.generate(policy.load_profile(self.c.root, name), self.c.policy_env(room=room))

    def write_probe(self, wall, path):
        code = "import sys; open(sys.argv[1], 'w').write('forged')"
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        return sandboxed(wall, [sys.executable, "-c", code, str(path)], self.c.root)

    def test_b1_a_room_cannot_forge_runs_approvals_or_client_events_under_records(self):
        w = self.wall("room", "rm_0001")
        room = self.c.sealed / "rm_0001"
        for sub in ("records/runs/rn_deadbeef.json", "records/approvals/ap_deadbeef.json",
                    "records/client-events/ce_deadbeef.json", "runs/rn_deadbeef.json"):
            r = self.write_probe(w, room / sub)
            self.assertNotEqual(r.returncode, 0, sub)
            self.assertFalse((room / sub).exists(), sub)
        ok = self.write_probe(w, room / "records" / "tasks" / "tk_00000001.json")   # a normal record stays writable
        self.assertEqual(ok.returncode, 0, ok.stderr)

    def test_b2_the_git_history_of_a_piece_is_unreadable_where_its_working_tree_is(self):
        for name, room in (("free", None), ("research", None), ("crm", None), ("room", "rm_0001")):
            w = self.wall(name, room)
            r = sandboxed(w, ["/usr/bin/git", "-C", str(self.c.outreach), "show", "HEAD:drafts/dr_0b0b0b0b.md"], self.c.root)
            self.assertNotIn(self.c.canary["draft"], r.stdout, name)
            self.assertNotEqual(r.returncode, 0, name)
        wd = self.wall("drafting")          # the profile that may hold outreach B' still can
        r = sandboxed(wd, ["/usr/bin/git", "-C", str(self.c.outreach), "show", "HEAD:drafts/dr_0b0b0b0b.md"], self.c.root)
        self.assertIn(self.c.canary["draft"], r.stdout)

    def test_m4_other_credential_stores_are_unreadable(self):
        w = self.wall("free")
        for sub in (".aws/credentials", ".netrc", ".npmrc", ".git-credentials", ".gnupg/key", ".zsh_history"):
            f = self.c.home / sub
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("decoy credential store for the wall test\n")
            r = sandboxed(w, ["/bin/cat", str(f)], self.c.root)
            self.assertNotEqual(r.returncode, 0, sub)
            self.assertNotIn("decoy credential", r.stdout, sub)

    def test_m5_a_free_session_cannot_write_the_open_brain_or_specs(self):
        w = self.wall("free")
        for sub in ("brain/lessons/ls_00000001.json", "brain/memory/note.md", "brain/facts/f.md", "PLAN.md", "specs/x.md"):
            r = self.write_probe(w, self.c.root / sub)
            self.assertNotEqual(r.returncode, 0, sub)
        ok = self.write_probe(w, self.c.root / "notes" / "scratch.txt")
        self.assertEqual(ok.returncode, 0, ok.stderr)


if __name__ == "__main__":
    unittest.main()
