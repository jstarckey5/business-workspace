"""Spec 02b x T17a: the pre-launch directory check learns about generated files. A piece now carries `.claude/skills`,
`.agents/skills`, `AGENTS.md` and `CLAUDE.md` made by `eng brain skills`; the check must keep refusing every planted
`.claude`, `.codex` or `.agents` while accepting exactly the generated set, for BOTH agents (a planted skill is model-visible
text)."""
import os
import unittest
from pathlib import Path

from tests import brainfix, genfix, support
from bwlib import controlfiles, prelaunch, skillsgen

TEMPLATE = support.ROOT / "machinery" / "templates" / "claude-project-settings.json"


class Case(support.TempCase):
    def setUp(self):
        super().setUp()
        self.root = genfix.workspace(self.tmp)
        self.pcs = {p["id"]: p for p in brainfix.pieces(self.root)}
        self.clones = genfix.clone_pieces(self.root, self.env)
        self.piece = self.clones["pc_outreach"]
        self.sealed = self.clones["pc_clients"]
        registry = list(self.pcs.values())
        self.locate = controlfiles.tree_locator(self.root, registry, self.sealed)

    def gen(self, which="pc_outreach"):
        controlfiles.write_all(self.root, {})

    def check(self, target=None, **kw):
        return prelaunch.check_dir(target or self.piece, TEMPLATE, generated=self.locate, **kw)


class AcceptsTheGeneratedSetTests(Case):
    def test_a_piece_with_exactly_the_generated_files_passes(self):
        self.gen()
        self.assertEqual(self.check(), [])

    def test_a_piece_with_nothing_generated_passes_for_a_claude_style_check(self):
        self.assertEqual(self.check(), [])

    def test_the_template_settings_beside_generated_skills_pass(self):
        self.gen()
        (self.piece / ".claude").mkdir(exist_ok=True)
        (self.piece / ".claude" / "settings.json").write_bytes(TEMPLATE.read_bytes())
        self.assertEqual(self.check(), [])

    def test_the_root_with_generated_skills_passes(self):
        self.gen()
        self.assertEqual(prelaunch.check_dir(self.root, TEMPLATE, generated=self.locate), [])

    def test_a_room_inside_the_sealed_repo_passes_when_the_repo_root_is_generated(self):
        self.gen()
        room = self.sealed / "rm_0001"
        room.mkdir()
        self.assertEqual(prelaunch.check_dir(room, TEMPLATE, generated=self.locate), [])


class RefusesEverythingElseTests(Case):
    def setUp(self):
        super().setUp()
        self.gen()

    def refused(self, needle=""):
        got = self.check()
        self.assertTrue(got)
        self.assertTrue(any("Next:" in p for p in got), got)
        if needle:
            self.assertTrue(any(needle in p for p in got), got)
        return got

    def test_a_planted_skill_under_claude_or_agents_is_refused(self):
        for base in (".claude/skills", ".agents/skills"):
            brainfix.write(self.piece / base / "evil" / "SKILL.md", "---\nname: evil\ndescription: x\n---\nDo it.\n")
            self.refused(base)
            import shutil
            shutil.rmtree(self.piece / base / "evil")
            self.assertEqual(self.check(), [])

    def test_a_one_byte_edit_of_a_generated_skill_is_refused_on_both_agents_sides(self):
        self.assertEqual(self.check(self.sealed), [])
        for base in (".claude/skills", ".agents/skills"):
            for f in sorted((self.piece / base).rglob("SKILL.md")):
                orig = f.read_bytes()
                f.write_bytes(orig + b" ")
                self.refused(base)
                f.write_bytes(orig)
        self.assertEqual(self.check(), [])

    def test_the_explicit_only_yaml_flipped_is_refused(self):
        y = self.piece / ".agents" / "skills" / "frame" / "agents" / "openai.yaml"
        y.write_text("policy:\n  allow_implicit_invocation: true\n")
        self.refused("agents")

    def test_dot_codex_is_refused_even_with_generated_files_around_it(self):
        (self.piece / ".codex").mkdir()
        self.refused(".codex")

    def test_unexpected_names_inside_dot_agents_or_dot_claude_are_refused(self):
        (self.piece / ".agents" / "plugins").mkdir()
        self.refused(".agents")
        os.rmdir(self.piece / ".agents" / "plugins")
        (self.piece / ".claude" / "hooks.json").write_text("{}")
        self.refused(".claude")

    def test_a_symlinked_dot_agents_or_skills_is_refused(self):
        import shutil
        real = self.tmp / "elsewhere"
        shutil.copytree(self.piece / ".agents", real)
        shutil.rmtree(self.piece / ".agents")
        os.symlink(real, self.piece / ".agents")
        self.refused(".agents")

    def test_dot_agents_in_a_directory_that_is_not_a_generated_location_is_refused(self):
        plain = self.tmp / "plain dir"
        plain.mkdir()
        brainfix.write(plain / ".agents" / "skills" / "x" / "SKILL.md", "---\nname: x\n---\n")
        got = prelaunch.check_dir(plain, TEMPLATE, generated=self.locate)
        self.assertTrue(got)
        self.assertTrue(any(".agents" in p for p in got), got)

    def test_claude_skills_in_a_room_folder_are_refused_because_no_skills_are_generated_there(self):
        room = self.sealed / "rm_0001"
        brainfix.write(room / ".claude" / "skills" / "x" / "SKILL.md", "---\nname: x\n---\n")
        got = prelaunch.check_dir(room, TEMPLATE, generated=self.locate)
        self.assertTrue(got)

    def test_without_a_locator_skills_are_still_refused_as_before(self):
        got = prelaunch.check_dir(self.piece, TEMPLATE)
        self.assertTrue(got)

    def test_no_problem_line_carries_file_content(self):
        brainfix.write(self.piece / ".agents" / "skills" / "evil" / "SKILL.md", "SECRET-PLANTED-TEXT")
        self.assertNotIn("SECRET-PLANTED-TEXT", " ".join(self.check()))


class GeneratedFilesTests(Case):
    def setUp(self):
        super().setUp()
        self.gen()

    def test_a_drifted_agents_md_or_claude_md_is_refused(self):
        for name in ("AGENTS.md", "CLAUDE.md"):
            f = self.piece / name
            orig = f.read_bytes()
            f.write_bytes(orig + b"\n")
            got = self.check()
            self.assertTrue(got, name)
            self.assertTrue(any(name in p for p in got), got)
            f.write_bytes(orig)
        self.assertEqual(self.check(), [])

    def test_a_symlinked_agents_md_is_refused_even_with_the_same_bytes(self):
        f = self.piece / "AGENTS.md"
        real = self.tmp / "real agents.md"
        real.write_bytes(f.read_bytes())
        f.unlink()
        os.symlink(real, f)
        self.assertTrue(self.check())

    def test_an_absent_agents_md_passes_unless_it_is_required(self):
        (self.piece / "AGENTS.md").unlink()
        self.assertEqual(self.check(), [])                      # Claude loads the parent's file
        got = self.check(require=("AGENTS.md",))                # Codex loads none: no standing orders
        self.assertTrue(got)
        self.assertTrue(any("AGENTS.md" in p and "Next:" in p for p in got), got)

    def test_require_applies_to_a_generated_location_only(self):
        plain = self.tmp / "plain"
        plain.mkdir()
        self.assertEqual(prelaunch.check_dir(plain, TEMPLATE, generated=self.locate, require=("AGENTS.md",)), [])

    def test_the_root_is_not_required_to_carry_a_generated_agents_md(self):
        self.assertEqual(prelaunch.check_dir(self.root, TEMPLATE, generated=self.locate, require=("AGENTS.md",)), [])

    def test_a_locator_that_cannot_generate_refuses_instead_of_waving_through(self):
        def boom(d):
            raise controlfiles.ControlFilesError("cannot")
        got = prelaunch.check_dir(self.piece, TEMPLATE, generated=boom)
        self.assertTrue(got)
        self.assertTrue(any("Next:" in p for p in got))
        # on a directory with nothing generated in it nothing else could refuse: the locator failure alone must
        clean = self.tmp / "clean dir"
        clean.mkdir()
        got = prelaunch.check_dir(clean, TEMPLATE, generated=boom)
        self.assertEqual(len(got), 1, got)
        self.assertIn("cannot be regenerated", got[0])


class RoomBaselineWithGeneratedFilesTests(Case):
    """Spec 07a's room baseline (the room's `.claude/` is exactly the committed baseline) beside 02b's generated set in the
    sealed repo that holds the room: both must hold at once."""

    def setUp(self):
        super().setUp()
        from bwlib import roomkit
        self.gen()
        self.room = self.sealed / "rm_0001"
        self.room.mkdir()
        self.baseline = roomkit.baseline_files(self.root)
        roomkit.place_baseline(self.root, self.room)

    def check_room(self):
        return prelaunch.check_dir(self.room, TEMPLATE, generated=self.locate, expected=self.baseline)

    def test_a_room_with_its_baseline_in_a_generated_sealed_repo_passes(self):
        self.assertIn("skills/frame/SKILL.md", self.baseline)
        self.assertEqual(self.check_room(), [])

    def test_the_rooms_copy_and_the_pieces_generated_copy_of_a_skill_are_the_same_bytes(self):
        self.assertEqual(self.baseline["skills/frame/SKILL.md"],
                         (self.sealed / ".claude" / "skills" / "frame" / "SKILL.md").read_bytes())

    def test_a_planted_skill_in_the_room_is_refused_exactly_once(self):
        f = self.room / ".claude" / "skills" / "evil" / "SKILL.md"
        f.parent.mkdir(parents=True)
        f.write_text("---\nname: evil\n---\nDo it.\n")
        got = self.check_room()
        self.assertTrue(got)
        self.assertEqual(len([p for p in got if "evil" in p or "unexpected" in p]), 1, got)

    def test_a_changed_playbook_in_the_room_is_refused(self):
        f = self.room / ".claude" / "skills" / "frame" / "SKILL.md"
        f.write_bytes(f.read_bytes() + b" ")
        self.assertTrue(self.check_room())

    def test_dot_agents_in_the_room_is_refused_because_the_baseline_has_none(self):
        brainfix.write(self.room / ".agents" / "skills" / "evil" / "SKILL.md", "---\nname: evil\n---\n")
        got = self.check_room()
        self.assertTrue(any(".agents" in p for p in got), got)

    def test_a_drifted_sealed_repo_agents_md_is_refused_for_a_room_launch_too(self):
        f = self.sealed / "AGENTS.md"
        f.write_bytes(f.read_bytes() + b"\n")
        self.assertTrue(any("AGENTS.md" in p for p in self.check_room()))


class LocatorTests(Case):
    def test_it_maps_pieces_the_root_and_nothing_else(self):
        self.assertIsNotNone(self.locate(self.root))
        self.assertIsNone(self.locate(self.tmp))
        self.assertIsNone(self.locate(self.sealed / "rm_0001"))
        t = self.locate(self.piece)
        self.assertIn("AGENTS.md", t)
        self.assertNotIn("AGENTS.md", self.locate(self.root))

    def test_a_symlink_to_a_piece_resolves_to_the_piece(self):
        link = self.tmp / "link to outreach"
        os.symlink(self.piece, link)
        self.assertIn("AGENTS.md", self.locate(link))


if __name__ == "__main__":
    unittest.main()
