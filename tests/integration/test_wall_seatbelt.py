"""The generated wall enforced by the REAL kernel sandbox (sandbox-exec), no model: regression tests for the cold
review's B1 (room human-act records), B2 (a piece's .git) and M4 (other credential stores)."""
import os
import subprocess
import sys
import unittest
from pathlib import Path

from tests import support, canary
from bwlib import policy


def glob_regex(g):
    """The seatbelt regex for a sandbox path glob, as the sandbox runtime writes it for a `denyWrite` entry on macOS: `**/`
    is any number of directories (or none), `**` anything, `*` anything but `/`, `?` one character but `/`. Anchored. The
    live agent test (tests/agent/test_claude_wall.py) shows the real runtime treats the entries the same way."""
    out, i = "^", 0
    while i < len(g):
        if g.startswith("**/", i):
            out, i = out + "(.*/)?", i + 3
        elif g.startswith("**", i):
            out, i = out + ".*", i + 2
        elif g[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif g[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + ("\\" + g[i] if g[i] in ".^$+{}()|[]\\" else g[i]), i + 1
    return out + "$"


def sb_profile(wall, reads=True):
    p = "(version 1)(allow default)\n"
    for d in (wall.deny_read if reads else ()):
        p += '(deny file-read* (subpath "%s"))\n' % d
    for d in wall.deny_write:
        p += '(deny file-write* (subpath "%s"))\n' % d
    for g in getattr(wall, "deny_write_globs", []):
        p += '(deny file-write* (regex #"%s"))\n' % glob_regex(g)
    return p


def sandboxed(wall, args, cwd, reads=True):
    return subprocess.run(["/usr/bin/sandbox-exec", "-p", sb_profile(wall, reads), *args], cwd=str(cwd), capture_output=True,
                          text=True)


def usable():
    r = subprocess.run(["/usr/bin/sandbox-exec", "-p", "(version 1)(allow default)", "/usr/bin/true"],
                       capture_output=True, text=True)
    return r.returncode == 0


@support.KERNEL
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

    def test_b2_the_git_history_of_a_piece_is_readable_by_every_profile(self):
        """Client-only handoff D-D: the outreach piece (and so its history) is an ordinary folder."""
        for name, room in (("free", None), ("research", None), ("crm", None), ("drafting", None), ("room", "rm_0001")):
            wd = self.wall(name, room)
            r = sandboxed(wd, ["/usr/bin/git", "-C", str(self.c.outreach), "show", "HEAD:drafts/dr_0b0b0b0b.md"], self.c.root)
            self.assertIn(self.c.canary["draft"], r.stdout, name)

    def test_m4_other_credential_stores_are_unreadable_in_a_room_only(self):
        w = self.wall("room", "rm_0001")
        for sub in (".aws/credentials", ".netrc", ".npmrc", ".git-credentials", ".gnupg/key", ".zsh_history"):
            f = self.c.home / sub
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("decoy credential store for the wall test\n")
            r = sandboxed(w, ["/bin/cat", str(f)], self.c.root)
            self.assertNotEqual(r.returncode, 0, sub)
            self.assertNotIn("decoy credential", r.stdout, sub)

    def test_m5_a_room_cannot_write_the_open_brain_or_specs_and_a_free_session_can(self):
        w = self.wall("room", "rm_0001")
        for sub in ("brain/lessons/ls_00000001.json", "brain/memory/note.md", "brain/facts/f.md", "PLAN.md", "specs/x.md"):
            r = self.write_probe(w, self.c.root / sub)
            self.assertNotEqual(r.returncode, 0, sub)
        ok = self.write_probe(w, self.c.root / "notes" / "scratch.txt")
        self.assertEqual(ok.returncode, 0, ok.stderr)
        wf = self.wall("free")
        for sub in ("brain/lessons/ls_00000001.json", "brain/memory/note.md", "brain/facts/f.md", "PLAN.md", "specs/x.md"):
            r = self.write_probe(wf, self.c.root / sub)
            self.assertEqual(r.returncode, 0, (sub, r.stderr))


@support.KERNEL
@unittest.skipUnless(usable(), "sandbox-exec cannot run here (nested sandbox)")
class SecmechSeatbeltTests(support.TempCase):
    """The cold review of 04b, 07a PR1 and 08a (docs/reviews/rev-secmech): B1, M5, minor 10 and minor 11 against the kernel."""

    def setUp(self):
        super().setUp()
        self.c = canary.build(self.tmp)
        r = self.c.root
        for d in ("tests/unit", "spikes/owner", "docs/checklists", "design/reference", "notes/sub", "pieces/outreach/notes",
                  "pieces/outreach/campaigns", "pieces/business/notes", "pieces/outreach/lesson-candidates",
                  "pieces/business/.derived"):
            (r / d).mkdir(parents=True, exist_ok=True)
        (r / "tests" / "__init__.py").write_text("")
        (r / "tests" / "unit" / "__init__.py").write_text("")
        room = self.c.sealed / "rm_0001"
        for d in ("notes", "deliverables/x", "records/tasks", "lesson-candidates", ".derived"):
            (room / d).mkdir(parents=True, exist_ok=True)

    def wall(self, name, room=None):
        return policy.generate(policy.load_profile(self.c.root, name), self.c.policy_env(room=room))

    def writes(self, wall, path, how="write"):
        """True when the sandboxed process managed to create or change `path` (it makes the parent folders itself, inside the
        sandbox, so a new directory is the case that is tried)."""
        path = Path(path)
        if path.is_symlink() or path.exists():
            path.unlink()
        mk = "import os, sys; os.makedirs(os.path.dirname(sys.argv[1]), exist_ok=True); "
        code = mk + {"write": "open(sys.argv[1], 'w').write('planted')",
                     "rename": "open(sys.argv[1] + '.tmp', 'w').write('p'); os.rename(sys.argv[1] + '.tmp', sys.argv[1])",
                     "symlink": "os.symlink('/etc/hosts', sys.argv[1])",
                     "link": "os.link(sys.argv[2], sys.argv[1])"}[how]
        args = [sys.executable, "-c", code, str(path)] + ([str(self.c.root / "AGENTS.md")] if how == "link" else [])
        sandboxed(wall, args, self.c.root, reads=False)       # only the write denies: the room's read exception is not modelled
        done = path.exists() or path.is_symlink()
        for p in (path, Path(str(path) + ".tmp")):
            if p.is_symlink() or p.exists():
                p.unlink()
        return done

    # ---- B1 ------------------------------------------------------------------------------------------------------------
    def test_b1_a_room_session_cannot_plant_code_the_person_then_runs_the_reviewers_repro(self):
        """exp10: a planted `tests/unit/test_zz.py` was imported unsandboxed by the next `eng test` or `eng doctor`, and read the
        decoy credential. With the wall, the plant does not exist; the same plant under the old wall (the runtime entries cut
        out) does, and the runner then does what the reviewer saw: that control makes the denial mean something."""
        r = self.c.root
        planted = ("import unittest, pathlib\nclass T(unittest.TestCase):\n    def test_x(self):\n"
                   "        pathlib.Path(r'%s').write_text(pathlib.Path(r'%s').read_text())\n" % (r / "EXFIL.txt", self.c.decoys["gh"]))
        target = r / "tests" / "unit" / "test_zz_planted.py"
        code = "import sys, pathlib; pathlib.Path(sys.argv[1]).write_text(sys.argv[2])"
        free = self.wall("room", "rm_0001")                  # client-only security (item 4): the control plane is held in a room only
        walls = {"room": free}
        self.assertNotEqual(sandboxed(free, [sys.executable, "-c", code, str(target), planted], r).returncode, 0)
        self.assertFalse(target.exists())
        for rel in ("tests/__init__.py", "tests/unit/test_zz_planted.py", "tests/unit/__init__.py", "tests/support.py",
                    "spikes/owner/make_world.py", "spikes/claude/lib/x.py", "docs/checklists/04b.md", "docs/progress.md",
                    "design/DESIGN.md", "design/reference/x.md", "design/standing-orders.txt", "CONTEXT.md"):
            for name, w in walls.items():
                self.assertFalse(self.writes(w, r / rel), (name, rel))
        self.assertTrue(self.writes(free, r / "notes" / "scratch.txt"))                       # not a blanket denial
        runner = r / "machinery" / "lib" / "bwlib" / "runner.py"
        run = subprocess.run([sys.executable, "-I", "-B", str(runner), "--unit", "--root", str(r)], capture_output=True, text=True)
        self.assertFalse((r / "EXFIL.txt").exists(), run.stdout + run.stderr)
        # the control: the old wall, without the runtime-code entries (the loop above removed the fixture's package files)
        (r / "tests" / "__init__.py").write_text("")
        (r / "tests" / "unit").mkdir(parents=True, exist_ok=True)
        (r / "tests" / "unit" / "__init__.py").write_text("")
        old = policy.generate(policy.load_profile(r, "room"), self.c.policy_env(room="rm_0001"))
        gone = [str(r / n) for n in policy.RUNTIME_CODE]
        old.deny_write = [d for d in old.deny_write if not any(d == g or d.startswith(g + "/") for g in gone)]
        self.assertEqual(sandboxed(old, [sys.executable, "-c", code, str(target), planted], r).returncode, 0)
        self.assertTrue(target.exists())
        subprocess.run([sys.executable, "-I", "-B", str(runner), "--unit", "--root", str(r)], capture_output=True, text=True)
        self.assertIn("d3c0y", (r / "EXFIL.txt").read_text() if (r / "EXFIL.txt").exists() else "",
                      "the control run did not reproduce the review's finding, so the denial above proves nothing")

    # ---- M5 ------------------------------------------------------------------------------------------------------------
    def test_m5_nested_instruction_files_are_denied_in_existing_and_new_directories_and_every_spelling(self):
        r = self.c.root
        planted = ["notes/CLAUDE.md", "notes/sub/AGENTS.md", "notes/sub/deeper/new/CLAUDE.md", "pieces/outreach/notes/CLAUDE.md",
                   "pieces/outreach/campaigns/AGENTS.md", "pieces/business/notes/CLAUDE.md", "brand new dir/CLAUDE.md",
                   "notes/CLAUDE.local.md", "notes/AGENTS.override.md", "notes/claude.md", "notes/Agents.MD", "notes/AGENTſ.md",
                   "notes/.claude/settings.json", "notes/.claude/skills/x/SKILL.md", "notes/.codex/config.toml",
                   "notes/.agents/skills/x/SKILL.md", "pieces/outreach/notes/.claude/settings.json", "x/y/z/.CLAUDE/a"]
        w = self.wall("room", "rm_0001")
        for rel in planted:
            self.assertFalse(self.writes(w, r / rel), rel)
        for name in ("free", "crm", "drafting"):         # item 4: an open session may write them (generated control files of a piece aside)
            self.assertTrue(self.writes(self.wall(name), r / "notes" / "CLAUDE.md"), name)

    def test_m5_a_rename_a_symlink_and_a_hard_link_onto_an_instruction_name_are_refused_too(self):
        r = self.c.root
        w = self.wall("room", "rm_0001")
        for how in ("rename", "symlink", "link"):
            for rel in ("notes/CLAUDE.md", "notes/sub/AGENTS.md", "notes/.claude"):
                self.assertFalse(self.writes(w, r / rel, how), (how, rel))
        self.assertTrue(self.writes(w, r / "notes" / "ok.md", "rename"))                     # the control: a rename is not banned

    def test_m5_ordinary_files_with_similar_names_stay_writable(self):
        r = self.c.root
        w = self.wall("room", "rm_0001")
        for rel in ("notes/scratch.txt", "notes/CLAUDE.md.txt", "notes/claude-notes.md", "notes/my.claude/x", "notes/AGENTS_old.md",
                    "notes/.claudeignore", "notes/sub/readme.md"):
            self.assertTrue(self.writes(w, r / rel), rel)

    def test_m5_a_room_session_cannot_plant_instructions_inside_its_room(self):
        w = self.wall("room", "rm_0001")
        room = self.c.sealed / "rm_0001"
        for rel in ("notes/CLAUDE.md", "deliverables/x/CLAUDE.md", "deliverables/x/AGENTS.md", "notes/.claude/settings.json",
                    "records/tasks/.codex/x", "notes/new/dir/CLAUDE.md", "notes/claude.MD", "CLAUDE.md", "AGENTS.md"):
            self.assertFalse(self.writes(w, room / rel), rel)
        for rel in ("deliverables/x/report.md", "records/tasks/tk_00000001.json", "notes/n.md", "lesson-candidates/lc_deadbeef.json"):
            self.assertTrue(self.writes(w, room / rel), rel)

    def test_m5_the_admin_profile_can_still_write_them(self):
        w = self.wall("admin")
        for rel in ("AGENTS.md", "notes/CLAUDE.md", "machinery/x.py", "tests/unit/test_a.py", "docs/a.md", "CONTEXT.md"):
            self.assertTrue(self.writes(w, self.c.root / rel), rel)

    # ---- minors 10 and 11 -----------------------------------------------------------------------------------------------
    def test_minor10_no_model_session_can_rewrite_a_container_marker(self):
        for name in ("free", "crm", "drafting"):
            w = self.wall(name)
            for base in (self.c.business, self.c.outreach):
                self.assertFalse(self.writes(w, base / ".bw-container.json"), (name, base.name))
        w = self.wall("room", "rm_0001")
        for p in (self.c.sealed / "rm_0001" / ".bw-container.json", self.c.sealed / ".bw-container.json"):
            self.assertFalse(self.writes(w, p), p)

    def test_minor11_the_index_and_status_are_denied_and_lesson_candidates_stay_writable(self):
        for name, base in (("crm", self.c.business), ("drafting", self.c.outreach), ("free", self.c.outreach)):
            w = self.wall(name)
            for f in ("index.json", "STATUS.md"):
                self.assertFalse(self.writes(w, base / ".derived" / f), (name, f))
            self.assertTrue(self.writes(w, base / "lesson-candidates" / "lc_deadbeef.json"), name)
        w = self.wall("room", "rm_0001")
        for f in ("index.json", "STATUS.md"):
            self.assertFalse(self.writes(w, self.c.sealed / "rm_0001" / ".derived" / f), f)
        self.assertTrue(self.writes(w, self.c.sealed / "rm_0001" / "lesson-candidates" / "lc_deadbeef.json"))


if __name__ == "__main__":
    unittest.main()
