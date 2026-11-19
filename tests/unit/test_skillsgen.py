"""Spec 02b: one skill source in brain/skills, generated per agent as COPIES into `.claude/skills/` and
`.agents/skills/` (DESIGN 5; ADR 0007 cx05). Explicit-only skills carry Claude's `disable-model-invocation` and
Codex's `agents/openai.yaml` `allow_implicit_invocation: false`, each only in its own agent's copy."""
import json
import os
import unittest
from pathlib import Path

from tests import brainfix, genfix, support
from bwlib import skillsgen

CLAUDE, CODEX = ".claude/skills", ".agents/skills"


class SkillsGenCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.root = genfix.workspace(self.tmp)
        self.target = self.tmp / "a target"
        self.target.mkdir()

    def exp(self, kind="root"):
        return skillsgen.expected(self.root, kind)

    def text(self, rel, kind="root"):
        return self.exp(kind)[rel].decode()


class RenderTests(SkillsGenCase):
    def test_both_agents_get_a_copy_of_every_root_scope_skill(self):
        got = set(self.exp("root"))
        for name in ("router", "index", "new-piece"):
            self.assertIn("%s/%s/SKILL.md" % (CLAUDE, name), got)
            self.assertIn("%s/%s/SKILL.md" % (CODEX, name), got)
        self.assertNotIn(CLAUDE + "/frame/SKILL.md", got)          # a piece-scope skill is not generated at the root

    def test_a_piece_gets_only_the_piece_scope_skills(self):
        got = set(self.exp("piece"))
        self.assertEqual({p.split("/")[2] for p in got}, {"frame", "draft", "options", "price", "package", "attack"})      # `draft` is the outreach playbook (spec 09a); options and price are 07b; package and attack 07c
        self.assertIn(CLAUDE + "/frame/SKILL.md", got)
        self.assertIn(CODEX + "/frame/SKILL.md", got)

    def test_claude_explicit_only_carries_the_flag_and_codex_copy_does_not(self):
        c = self.text(CLAUDE + "/new-piece/SKILL.md")
        x = self.text(CODEX + "/new-piece/SKILL.md")
        self.assertIn("disable-model-invocation: true\n", c.split("---")[1])
        self.assertNotIn("disable-model-invocation", x)            # ADR 0007: never with Claude's flag in the Codex copy

    def test_model_invocable_skills_carry_no_flag_and_no_yaml(self):
        for agent_dir in (CLAUDE, CODEX):
            self.assertNotIn("disable-model-invocation", self.text(agent_dir + "/router/SKILL.md"))
        self.assertNotIn(CODEX + "/router/agents/openai.yaml", self.exp("root"))

    def test_codex_explicit_only_gets_the_openai_yaml_policy_and_claude_does_not(self):
        e = self.exp("root")
        self.assertEqual(e[CODEX + "/new-piece/agents/openai.yaml"], b"policy:\n  allow_implicit_invocation: false\n")
        self.assertNotIn(CLAUDE + "/new-piece/agents/openai.yaml", e)
        self.assertFalse([p for p in e if p.startswith(CLAUDE) and p.endswith(".yaml")])

    def test_front_matter_has_only_what_each_agent_needs_and_quotes_the_description(self):
        c = self.text(CLAUDE + "/new-piece/SKILL.md")
        head = c.split("---")[1].strip().splitlines()
        self.assertEqual([l.split(":")[0] for l in head], ["name", "description", "disable-model-invocation"])
        x = self.text(CODEX + "/new-piece/SKILL.md").split("---")[1].strip().splitlines()
        self.assertEqual([l.split(":")[0] for l in x], ["name", "description"])
        for line in head + x:
            if line.startswith("description: "):
                self.assertEqual(json.loads(line[len("description: "):]), "Propose a new piece; the operator runs the script.")

    def test_a_description_with_colon_and_hash_survives_as_one_quoted_scalar(self):
        brainfix.edit(self.root / "brain" / "skills" / "frame" / "SKILL.md", "Start the framing playbook: one question at a time, then stop.",
                      'Start it: "now" # not a comment')
        line = [l for l in self.text(CODEX + "/frame/SKILL.md", "piece").splitlines() if l.startswith("description: ")][0]
        self.assertEqual(json.loads(line[len("description: "):]), 'Start it: "now" # not a comment')

    def test_the_body_is_the_source_body_under_a_generated_marker(self):
        src = (self.root / "brain" / "skills" / "router" / "SKILL.md").read_text()
        body = src.split("\n---\n", 1)[1]
        for d in (CLAUDE, CODEX):
            t = self.text(d + "/router/SKILL.md")
            self.assertTrue(t.endswith(body), d)
            self.assertIn("generated from brain/skills/router/SKILL.md", t)

    def test_source_only_keys_are_not_copied_into_either_agents_front_matter(self):
        for d in (CLAUDE, CODEX):
            head = self.text(d + "/router/SKILL.md").split("---")[1]
            for key in ("invocation", "read_only", "scope", "tags", "cost_note"):
                self.assertNotIn(key + ":", head)

    def test_rendering_is_deterministic(self):
        self.assertEqual(skillsgen.expected(self.root, "root"), skillsgen.expected(self.root, "root"))

    def test_model_visible_is_the_model_invocable_skills_of_that_kind(self):
        self.assertEqual(skillsgen.model_visible(self.root, "root"), ["index", "router"])
        self.assertEqual(skillsgen.model_visible(self.root, "piece"), [])
        self.assertEqual(skillsgen.explicit_only(self.root, "root"), ["new-piece"])
        self.assertEqual(skillsgen.explicit_only(self.root, "piece"), ["attack", "draft", "frame", "options", "package", "price"])

    def test_an_invalid_source_refuses_to_generate_anything(self):
        brainfix.edit(self.root / "brain" / "skills" / "frame" / "SKILL.md", "invocation: explicit", "invocation: model")
        with self.assertRaises(skillsgen.SkillsGenError) as cm:
            skillsgen.expected(self.root, "piece")
        self.assertIn("frame", str(cm.exception))

    def test_a_missing_cost_note_refuses_to_generate(self):
        brainfix.edit(self.root / "brain" / "skills" / "frame" / "SKILL.md", "cost_note: Runs only when the operator names it.\n", "")
        with self.assertRaises(skillsgen.SkillsGenError):
            skillsgen.expected(self.root, "piece")


class ExtraFilesTests(SkillsGenCase):
    def test_other_regular_files_of_a_skill_are_copied_verbatim_to_both_agents(self):
        brainfix.write(self.root / "brain" / "skills" / "frame" / "templates" / "q.md", "Question template.\n")
        e = self.exp("piece")
        self.assertEqual(e[CLAUDE + "/frame/templates/q.md"], b"Question template.\n")
        self.assertEqual(e[CODEX + "/frame/templates/q.md"], b"Question template.\n")

    def test_a_symlink_or_an_oversize_file_in_a_skill_source_refuses(self):
        d = self.root / "brain" / "skills" / "frame"
        os.symlink("/etc/hosts", d / "link.md")
        with self.assertRaises(skillsgen.SkillsGenError):
            skillsgen.expected(self.root, "piece")
        (d / "link.md").unlink()
        (d / "big.bin").write_bytes(b"x" * (300 * 1024))
        with self.assertRaises(skillsgen.SkillsGenError):
            skillsgen.expected(self.root, "piece")

    def test_a_symlinked_folder_inside_a_skill_source_refuses_it_is_not_silently_skipped(self):
        d = self.root / "brain" / "skills" / "frame"
        (self.tmp / "elsewhere dir").mkdir()
        os.symlink(self.tmp / "elsewhere dir", d / "refs")
        with self.assertRaises(skillsgen.SkillsGenError) as cm:
            skillsgen.expected(self.root, "piece")
        self.assertIn("symlink", str(cm.exception))

    def test_a_source_file_may_not_shadow_a_generated_one(self):
        brainfix.write(self.root / "brain" / "skills" / "frame" / "agents" / "openai.yaml", "policy:\n  allow_implicit_invocation: true\n")
        with self.assertRaises(skillsgen.SkillsGenError):
            skillsgen.expected(self.root, "piece")


class WriteTests(SkillsGenCase):
    def test_write_then_compare_is_clean_and_files_are_copies_not_links(self):
        written = skillsgen.write(self.root, self.target, "root")
        self.assertEqual(sorted(written), sorted(self.exp("root")))
        self.assertEqual(skillsgen.compare(self.root, self.target, "root"), [])
        for dirpath, dirnames, filenames in os.walk(self.target):
            for n in dirnames + filenames:
                self.assertFalse((Path(dirpath) / n).is_symlink(), n)
        self.assertEqual(genfix.tree(self.target), self.exp("root"))

    def test_write_is_idempotent_and_leaves_mtime_of_unchanged_files_alone(self):
        skillsgen.write(self.root, self.target, "root")
        f = self.target / CLAUDE / "router" / "SKILL.md"
        before = f.stat().st_mtime_ns
        skillsgen.write(self.root, self.target, "root")
        self.assertEqual(f.stat().st_mtime_ns, before)

    def test_write_removes_a_stale_generated_skill_and_keeps_unrelated_files(self):
        skillsgen.write(self.root, self.target, "root")
        (self.target / ".claude" / "settings.json").write_text("{}\n")
        brainfix.edit(self.root / "brain" / "skills" / "new-piece" / "SKILL.md", "scope: root", "scope: piece")
        skillsgen.write(self.root, self.target, "root")
        self.assertFalse((self.target / CLAUDE / "new-piece").exists())
        self.assertFalse((self.target / CODEX / "new-piece").exists())
        self.assertEqual((self.target / ".claude" / "settings.json").read_text(), "{}\n")

    def test_write_refuses_when_a_skills_root_is_a_symlink(self):
        (self.target / ".claude").mkdir()
        os.symlink(self.tmp, self.target / ".claude" / "skills")
        with self.assertRaises(skillsgen.SkillsGenError):
            skillsgen.write(self.root, self.target, "root")
        self.assertEqual(list(self.tmp.glob("router")), [])

    def test_write_refuses_when_dot_claude_or_dot_agents_is_a_symlink_or_file(self):
        os.symlink(self.tmp, self.target / ".agents")
        with self.assertRaises(skillsgen.SkillsGenError):
            skillsgen.write(self.root, self.target, "root")
        (self.target / ".agents").unlink()
        (self.target / ".claude").write_text("x")
        with self.assertRaises(skillsgen.SkillsGenError):
            skillsgen.write(self.root, self.target, "root")

    def test_an_empty_expectation_removes_a_previous_tree(self):
        skillsgen.write(self.root, self.target, "root")
        skillsgen.write(self.root, self.target, "piece")          # the piece kind has only `frame`
        self.assertFalse((self.target / CLAUDE / "router").exists())
        self.assertTrue((self.target / CLAUDE / "frame" / "SKILL.md").exists())


class CompareTests(SkillsGenCase):
    """Planted defects: the drift check fails, names the path and never prints a file's content."""

    def setUp(self):
        super().setUp()
        skillsgen.write(self.root, self.target, "root")

    def problems(self):
        return skillsgen.compare(self.root, self.target, "root")

    def assert_one(self, needle):
        got = self.problems()
        self.assertTrue(got)
        self.assertTrue(any(needle in p for p in got), got)
        for p in got:
            self.assertNotIn("Body of", p)

    def test_a_one_byte_edit_fails(self):
        f = self.target / CODEX / "router" / "SKILL.md"
        f.write_bytes(f.read_bytes() + b" ")
        self.assert_one(CODEX + "/router/SKILL.md")

    def test_a_deleted_file_fails(self):
        (self.target / CLAUDE / "index" / "SKILL.md").unlink()
        self.assert_one(CLAUDE + "/index/SKILL.md")

    def test_an_extra_file_or_skill_fails(self):
        brainfix.write(self.target / CLAUDE / "evil" / "SKILL.md", "---\nname: evil\n---\n")
        self.assert_one(CLAUDE + "/evil/SKILL.md")
        (self.target / CODEX / "router" / "notes.md").write_text("x")
        self.assert_one(CODEX + "/router/notes.md")

    def test_the_explicit_only_yaml_flipped_to_true_fails(self):
        f = self.target / CODEX / "new-piece" / "agents" / "openai.yaml"
        f.write_text("policy:\n  allow_implicit_invocation: true\n")
        self.assert_one("new-piece/agents/openai.yaml")

    def test_the_claude_flag_removed_fails(self):
        f = self.target / CLAUDE / "new-piece" / "SKILL.md"
        f.write_text(f.read_text().replace("disable-model-invocation: true\n", ""))
        self.assert_one(CLAUDE + "/new-piece/SKILL.md")

    def test_a_file_replaced_by_a_symlink_fails(self):
        f = self.target / CLAUDE / "router" / "SKILL.md"
        real = f.read_bytes()
        f.unlink()
        other = self.tmp / "elsewhere.md"
        other.write_bytes(real)
        os.symlink(other, f)                                       # same bytes, but a link, not a copy
        self.assert_one("symlink")

    def test_a_directory_replaced_by_a_symlink_fails(self):
        d = self.target / CODEX / "index"
        real = self.tmp / "moved index"
        d.rename(real)
        os.symlink(real, d)
        self.assert_one("symlink")

    def test_the_source_changing_makes_every_target_stale(self):
        brainfix.edit(self.root / "brain" / "skills" / "router" / "SKILL.md", "Return: the piece id", "Return: the room id")
        got = self.problems()
        self.assertTrue(any(CLAUDE + "/router/SKILL.md" in p for p in got))
        self.assertTrue(any(CODEX + "/router/SKILL.md" in p for p in got))

    def test_a_missing_tree_is_reported_as_not_generated_not_as_a_content_difference(self):
        import shutil
        shutil.rmtree(self.target / ".claude")
        shutil.rmtree(self.target / ".agents")
        got = self.problems()
        self.assertTrue(got)
        self.assertTrue(all("missing" in p for p in got), got)

    def test_nothing_expected_and_nothing_present_is_clean(self):
        empty_target = self.tmp / "empty target"
        empty_target.mkdir()
        for name in ("frame", "draft", "options", "price", "package", "attack"):                              # no piece-scope skill is left
            os.rename(self.root / "brain" / "skills" / name, self.tmp / (name + " moved"))
        self.assertEqual(skillsgen.expected(self.root, "piece"), {})
        self.assertEqual(skillsgen.compare(self.root, empty_target, "piece"), [])


class RealTreeTests(unittest.TestCase):
    """The committed brain/skills: the router and index are the only model-visible skills; `new-piece` (spec 06's skill text,
    written here) is explicit-only on both agents."""
    ROOT = support.ROOT

    def test_only_the_router_and_the_index_are_model_visible_at_the_root(self):
        self.assertEqual(skillsgen.model_visible(self.ROOT, "root"), ["index", "router"])
        self.assertEqual(skillsgen.explicit_only(self.ROOT, "root"), ["new-piece"])
        self.assertEqual(skillsgen.model_visible(self.ROOT, "piece"), [])

    def test_new_piece_is_explicit_only_on_both_agents_with_each_agents_own_form(self):
        e = skillsgen.expected(self.ROOT, "root")
        self.assertIn("disable-model-invocation: true\n", e[CLAUDE + "/new-piece/SKILL.md"].decode().split("---")[1])
        self.assertNotIn("disable-model-invocation", e[CODEX + "/new-piece/SKILL.md"].decode())
        self.assertEqual(e[CODEX + "/new-piece/agents/openai.yaml"], skillsgen.OPENAI_YAML)
        self.assertNotIn(CLAUDE + "/new-piece/agents/openai.yaml", e)

    def test_the_new_piece_text_runs_the_command_only_with_an_explicit_yes_after_the_operator_agrees(self):
        text = (self.ROOT / "brain" / "skills" / "new-piece" / "SKILL.md").read_text()
        for needle in ("eng admin new-piece", "eng admin split-piece", "eng admin retire-piece", "--yes", "operator",
                       "eng brain skills --write", "eng repin"):
            self.assertIn(needle, text)
        self.assertIn("never create", text)
        self.assertNotRegex(text, r"(?m)^\s*(?:run|execute)\s+`")

    def test_the_committed_skill_sources_generate_cleanly(self):
        for kind in ("root", "piece"):
            skillsgen.expected(self.ROOT, kind)

    def test_w17_the_codex_visible_list_is_exactly_the_expected_one_for_every_profile_location(self):
        """WP6: what Codex is offered is the model-invocable set of the location's kind and NOTHING else, for every profile Codex
        launches (the root for free and admin, a piece for crm and drafting, the sealed piece for a room), and every explicit-only
        skill of the real brain is written for Codex with the yaml that hides it, so no explicit-only skill can become visible."""
        from bwlib import codex_adapter
        want = {"free": ["index", "router"], "admin": ["index", "router"], "crm": [], "drafting": [], "room": []}
        kinds = {"free": "root", "admin": "root", "crm": "piece", "drafting": "piece", "room": "piece"}
        self.assertEqual(set(want), set(codex_adapter.PROFILES))
        for profile, names in want.items():
            self.assertEqual(skillsgen.model_visible(self.ROOT, kinds[profile]), names, profile)
        for kind in ("root", "piece"):
            tree = skillsgen.expected(self.ROOT, kind)
            for name in skillsgen.explicit_only(self.ROOT, kind):
                self.assertEqual(tree[CODEX + "/%s/agents/openai.yaml" % name], skillsgen.OPENAI_YAML, name)
            for name in skillsgen.model_visible(self.ROOT, kind):
                self.assertNotIn(CODEX + "/%s/agents/openai.yaml" % name, tree, name)

    def test_every_real_skill_is_either_model_visible_or_explicit_only_never_both_or_neither(self):
        for kind in ("root", "piece"):
            vis, exp = set(skillsgen.model_visible(self.ROOT, kind)), set(skillsgen.explicit_only(self.ROOT, kind))
            self.assertEqual(vis & exp, set())
            self.assertEqual({s.name for s in skillsgen.load_sources(self.ROOT) if s.fields["scope"] == kind}, vis | exp)


if __name__ == "__main__":
    unittest.main()
