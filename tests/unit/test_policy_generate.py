"""Spec 02a PR1: neutral policy schema, six profiles, the ONE generated deny list (W18)."""
import json
import re
import unittest
from pathlib import Path

from tests import support
import schemacheck
from bwlib import jsonio, policy

PROFILES = ("free", "research", "crm", "drafting", "room", "admin")
ROOT = support.ROOT


def env(tmp, rooms=("rm_0001", "rm_0002"), room=None, sealed_outside=False):
    tmp = Path(tmp)
    root = tmp / "work space" / "business-workspace"
    sealed = (tmp / "sealed outside" / "clients") if sealed_outside else root / "pieces" / "clients"
    pieces = [
        {"id": "pc_clients", "kind": "sealed-repo", "path": "pieces/clients", "repo": "bw-clients", "seal": True},
        {"id": "pc_business", "kind": "open", "path": "pieces/business", "repo": "bw-business", "seal": False},
        {"id": "pc_outreach", "kind": "open", "path": "pieces/outreach", "repo": "bw-outreach", "seal": False},
    ]
    return policy.Env(root=root, home=tmp / "home dir", sealed=sealed, config_dir=tmp / "bw config",
                      state_dir=tmp / "bw state", pieces=pieces, rooms=list(rooms), room=room)


class SchemaTests(unittest.TestCase):
    def schema(self):
        return jsonio.load_json(ROOT / "machinery" / "schemas" / "policy.schema.json")

    def test_six_profile_files_exist_and_validate(self):
        for name in PROFILES:
            data = jsonio.load_json(ROOT / "brain" / "policy" / ("%s.yaml" % name))
            self.assertEqual(schemacheck.validate(data, self.schema()), [], name)
            self.assertEqual(data["profile"], name)

    def test_only_the_six_profiles_exist(self):
        found = sorted(p.stem for p in (ROOT / "brain" / "policy").glob("*.yaml"))
        self.assertEqual(found, sorted(PROFILES))

    def test_schema_rejects_unknown_fields_and_bad_values(self):
        good = jsonio.load_json(ROOT / "brain" / "policy" / "free.yaml")
        for mutate in (lambda d: d.update(extra=1), lambda d: d.update(profile="other"),
                       lambda d: d.update(web="maybe"), lambda d: d.pop("tools"),
                       lambda d: d.update(connectors="some")):
            d = json.loads(json.dumps(good))
            mutate(d)
            self.assertTrue(schemacheck.validate(d, self.schema()))

    def test_commands_never_allow_shell_interpreters(self):
        for name in PROFILES:
            data = jsonio.load_json(ROOT / "brain" / "policy" / ("%s.yaml" % name))
            for c in data["commands"]:
                self.assertNotRegex(c, r"\b(bash|sh|zsh|python3?|node|perl|ruby)\b.*-c", name)
                self.assertNotIn("bash -c", c)

    def test_bash_is_allowlist_only_for_the_room(self):
        """CR-23: `bash_auto_allow` means "any command" (no allowlist): every open profile has it and lists no command; only the room
        lists its commands."""
        for name in PROFILES:
            data = jsonio.load_json(ROOT / "brain" / "policy" / ("%s.yaml" % name))
            self.assertEqual(data["bash_auto_allow"], name != "room", name)
            self.assertEqual(bool(data["commands"]), name == "room", name)
            self.assertEqual(bool(data["deny_commands"]), name == "room", name)

    def test_connectors_none_everywhere_and_web_in_every_profile_but_admin(self):
        """CR-1: web is allowed in every profile; `admin` keeps `none` as a default the owner may change; `research` keeps its
        allowlist."""
        want = {"free": "yes", "research": "allowlist", "crm": "yes", "drafting": "yes", "room": "yes", "admin": "none"}
        for name in PROFILES:
            data = jsonio.load_json(ROOT / "brain" / "policy" / ("%s.yaml" % name))
            self.assertEqual(data["connectors"], "none", name)
            self.assertEqual(data["web"], want[name], name)
            has_tool = bool({"WebSearch", "WebFetch"} & set(data["tools"]))
            self.assertEqual(has_tool, want[name] != "none", name)

    def test_every_profile_is_held_by_rules_by_default_and_the_switch_is_in_the_schema(self):
        """CR-20: no profile keeps the OS sandbox by default."""
        for name in PROFILES:
            data = jsonio.load_json(ROOT / "brain" / "policy" / ("%s.yaml" % name))
            self.assertEqual(data["enforce"], "rules", name)
        good = jsonio.load_json(ROOT / "brain" / "policy" / "free.yaml")
        for bad in ("sandbox", "", None, True):
            d = json.loads(json.dumps(good))
            d["enforce"] = bad
            self.assertTrue(schemacheck.validate(d, self.schema()), repr(bad))
        d = json.loads(json.dumps(good))
        d.pop("enforce")
        self.assertTrue(schemacheck.validate(d, self.schema()))             # explicit, never an unwritten default
        d["enforce"] = "os"
        self.assertEqual(schemacheck.validate(d, self.schema()), [])

    def test_blueprint_room_example_matches_the_room_profile(self):
        d = jsonio.load_json(ROOT / "brain" / "policy" / "room.yaml")
        for needle in ("cat", "grep", "sed", "head", "tail", "ls", "git", "claude", "codex", "launchctl"):
            self.assertIn(needle, d["deny_commands"])
        self.assertEqual(d["web"], "yes")                      # CR-1
        self.assertIn("ctx", d["commands"])


class DenyListTests(support.TempCase):
    def wall(self, name, **kw):
        e = env(self.tmp, **kw)
        return policy.generate(policy.load_profile(ROOT, name), e), e

    def test_every_path_is_absolute_and_normalised(self):
        for name in PROFILES:
            w, _ = self.wall(name, room="rm_0001" if name == "room" else None)
            for lst in (w.deny_read, w.allow_read, w.deny_write, w.allow_write):
                for p in lst:
                    self.assertTrue(p.startswith("/"), (name, p))
                    self.assertNotIn("/../", p)
                    self.assertFalse(p.endswith("/") and p != "/", p)

    def test_free_denies_sealed_and_agent_state_and_machine_dirs_only(self):
        w, e = self.wall("free")
        for p in (e.sealed, e.sealed / ".git", e.home / ".claude", e.home / ".codex", e.config_dir, e.state_dir):
            self.assertIn(str(p), w.deny_read, p)
        for p in (e.home / ".config" / "gh", e.home / ".ssh", e.home / "Library" / "Keychains",          # client-only security (D-B)
                  e.root / "pieces" / "business", e.root / "pieces" / "outreach" / "drafts",              # D-D: ordinary folders
                  e.root / "pieces" / "outreach" / "send-log", e.root / "pieces" / "business" / ".git"):
            self.assertNotIn(str(p), w.deny_read, p)

    def test_free_can_still_read_open_non_bprime_files(self):
        w, e = self.wall("free")
        self.assertNotIn(str(e.root / "pieces" / "outreach"), w.deny_read)
        self.assertNotIn(str(e.root), w.deny_read)
        self.assertNotIn(str(e.root / "brain"), w.deny_read)

    def test_crm_and_drafting_deny_the_sealed_repo_and_nothing_of_the_open_pieces(self):
        for name in ("crm", "drafting"):
            w, e = self.wall(name)
            self.assertNotIn(str(e.root / "pieces" / "business"), w.deny_read, name)
            self.assertNotIn(str(e.root / "pieces" / "outreach" / "drafts"), w.deny_read, name)
            self.assertIn(str(e.sealed), w.deny_read, name)

    def test_every_profile_denies_agent_state_and_machine_dirs_and_only_the_room_denies_credentials(self):
        for name in PROFILES:
            w, e = self.wall(name, room="rm_0001" if name == "room" else None)
            for p in (e.home / ".claude", e.home / ".codex", e.config_dir, e.state_dir):
                self.assertIn(str(p), w.deny_read, (name, p))
            for p in (e.home / ".config" / "gh", e.home / ".ssh", e.home / "Library" / "Keychains"):
                self.assertEqual(str(p) in w.deny_read, name == "room", (name, p))

    def test_room_profile_parent_deny_with_own_room_allow(self):
        """The `os` emission: a parent deny of the sealed repo with an allow of one room. CR-2: the open pieces (B' included) are
        no longer denied to a room."""
        w, e = self.wall("room", room="rm_0001")
        self.assertIn(str(e.sealed), w.deny_read)
        self.assertEqual(w.allow_read[:1], [str(e.sealed / "rm_0001")])
        for p in (e.sealed / "registry", e.sealed / "rates.yaml"):
            self.assertIn(str(p), w.deny_read)
        self.assertNotIn(str(e.root / "pieces" / "business"), w.deny_read)
        self.assertNotIn(str(e.root / "pieces" / "outreach" / "drafts"), w.deny_read)
        # the Read TOOL cannot use a parent deny with an allow exception: other rooms are denied one by one
        self.assertIn(str(e.sealed / "rm_0002"), w.tool_read_denies)
        self.assertNotIn(str(e.sealed / "rm_0001"), w.tool_read_denies)
        self.assertNotIn(str(e.sealed), w.tool_read_denies)

    def test_room_profile_requires_a_valid_opaque_room_id(self):
        e = env(self.tmp)
        prof = policy.load_profile(ROOT, "room")
        for bad in (None, "", "acme", "../rm_0001", "rm_0001/../rm_0002", "rm_00"):
            e2 = env(self.tmp, room=bad)
            with self.assertRaises(policy.PolicyError, msg=repr(bad)):
                policy.generate(prof, e2)
        with self.assertRaises(policy.PolicyError):
            policy.generate(prof, env(self.tmp, room="rm_9999"))  # not among the existing rooms

    def test_non_room_profiles_refuse_a_room_argument(self):
        with self.assertRaises(policy.PolicyError):
            policy.generate(policy.load_profile(ROOT, "free"), env(self.tmp, room="rm_0001"))

    def test_write_denies_cover_control_plane_human_act_records_and_git_internals_in_a_room(self):
        w, e = self.wall("room", room="rm_0001")
        r = e.root
        for p in (r / "AGENTS.md", r / "CLAUDE.md", r / "brain" / "policy", r / "brain" / "skills", r / "machinery",
                  r / "registry", r / ".claude", r / ".codex", r / ".agents", r / ".githooks", r / ".gitattributes",
                  r / "setup.sh", r / "design", r / "tests", r / "spikes", r / "docs", r / "CONTEXT.md",
                  r / ".git" / "refs", r / ".git" / "objects",
                  r / ".git" / "packed-refs",
                  r / "pieces" / "business" / "consent", r / "pieces" / "outreach" / "send-log",
                  r / "pieces" / "business" / "approvals", r / "pieces" / "outreach" / "runs",
                  r / "pieces" / "outreach" / "client-events"):
            self.assertIn(str(p), w.deny_write, p)

    def test_an_open_profile_keeps_human_act_records_and_git_internals_but_not_the_control_plane(self):
        for name in ("free", "crm", "drafting", "research", "admin"):
            w, e = self.wall(name)
            r = e.root
            for p in (r / ".git" / "refs", r / ".git" / "objects", r / ".git" / "packed-refs",
                      r / "pieces" / "business" / "consent", r / "pieces" / "outreach" / "send-log"):
                self.assertIn(str(p), w.deny_write, (name, p))
            for p in (r / "AGENTS.md", r / "brain" / "policy", r / "machinery", r / "registry", r / "design", r / "docs",
                      r / "specs", r / "tests", r / "PLAN.md"):
                self.assertNotIn(str(p), w.deny_write, (name, p))

    def test_generated_control_files_in_every_repo_include_the_other_agents_names(self):
        w, e = self.wall("free")
        for piece in ("business", "outreach"):
            base = e.root / "pieces" / piece
            for n in ("AGENTS.md", "CLAUDE.md", ".claude", ".codex", ".agents", ".githooks", ".gitattributes"):
                self.assertIn(str(base / n), w.deny_write, (piece, n))
            for n in (".git/refs", ".git/objects", ".git/packed-refs"):
                self.assertIn(str(base / n), w.deny_write, (piece, n))

    def test_sealed_repo_is_write_denied_for_every_profile_except_room_which_is_confined(self):
        for name in ("free", "crm", "drafting", "research", "admin"):
            w, e = self.wall(name)
            self.assertIn(str(e.sealed), w.deny_write, name)
        w, e = self.wall("room", room="rm_0001")
        self.assertNotIn(str(e.sealed), w.deny_write)
        for n in ("approvals", "client-events", "runs"):
            self.assertIn(str(e.sealed / "rm_0001" / n), w.deny_write)
        for n in (".claude", ".codex", ".agents", "AGENTS.md", "CLAUDE.md"):
            self.assertIn(str(e.sealed / "rm_0001" / n), w.deny_write)
        self.assertEqual(w.allow_write, [str(e.sealed / "rm_0001")])

    def test_admin_may_write_the_control_plane_but_not_human_act_records(self):
        w, e = self.wall("admin")
        self.assertNotIn(str(e.root / "machinery"), w.deny_write)
        self.assertNotIn(str(e.root / "AGENTS.md"), w.deny_write)
        self.assertIn(str(e.root / ".git" / "refs"), w.deny_write)
        self.assertIn(str(e.root / "pieces" / "business" / "consent"), w.deny_write)

    def test_sealed_location_outside_the_tree_is_handled(self):
        w, e = self.wall("free", sealed_outside=True)
        self.assertIn(str(e.sealed), w.deny_read)
        self.assertIn(str(e.sealed / ".git"), w.deny_read)
        self.assertNotIn(str(e.root / "pieces" / "clients"), w.deny_read)

    def test_paths_with_spaces_and_quotes_are_preserved_verbatim(self):
        e = env(self.tmp)
        e = policy.Env(**{**e.__dict__, "home": self.tmp / "ho'me \"x\" dir"})
        e.room = "rm_0001"
        w = policy.generate(policy.load_profile(ROOT, "room"), e)
        self.assertIn(str(e.home / ".ssh"), w.deny_read)

    def test_piece_path_escaping_the_root_is_refused(self):
        e = env(self.tmp)
        e.pieces[1]["path"] = "../elsewhere"
        with self.assertRaises(policy.PolicyError):
            policy.generate(policy.load_profile(ROOT, "free"), e)
        e = env(self.tmp)
        e.pieces[1]["path"] = "/abs/path"
        with self.assertRaises(policy.PolicyError):
            policy.generate(policy.load_profile(ROOT, "free"), e)

    def test_deterministic_sorted_and_deduplicated(self):
        a, _ = self.wall("free")
        b, _ = self.wall("free")
        self.assertEqual(a, b)
        for lst in (a.deny_read, a.deny_write):
            self.assertEqual(lst, sorted(set(lst)))

    def test_every_entry_has_a_category(self):
        for name in PROFILES:
            w, _ = self.wall(name, room="rm_0001" if name == "room" else None)
            for p in w.deny_read + w.deny_write:
                self.assertIn(p, w.categories, (name, p))


class RulesTests(support.TempCase):
    def test_edit_and_read_rules_use_double_slash_absolute_form_for_file_and_tree(self):
        w = policy.generate(policy.load_profile(ROOT, "room"), env(self.tmp, room="rm_0001"))
        e = env(self.tmp)
        rules = policy.permission_denies(w)
        agents = str(e.root / "AGENTS.md")
        self.assertIn("Edit(/%s)" % agents, rules)
        self.assertIn("Edit(/%s/**)" % agents, rules)
        self.assertTrue(all(r.startswith(("Edit(//", "Read(//", "Bash(", "Edit(**/")) for r in rules))
        free = policy.permission_denies(policy.generate(policy.load_profile(ROOT, "free"), env(self.tmp)))
        self.assertIn("Read(/%s/**)" % e.sealed, free)
        self.assertNotIn("Edit(/%s)" % agents, free)                       # item 4: the control plane is a room's only

    def test_bash_allow_rules_are_quoted_absolute_and_deny_rules_are_bare_names(self):
        e = env(self.tmp)
        w = policy.generate(policy.load_profile(ROOT, "room") , policy.Env(**{**e.__dict__, "room": "rm_0001"}))
        allow = policy.bash_allow_rules(w)
        self.assertEqual(allow, ['Bash("%s":*)' % (e.root / "machinery" / "bin" / "ctx"),
                                 'Bash("%s":*)' % (e.root / "machinery" / "bin" / "eng"),
                                 'Bash("%s":*)' % (e.root / "machinery" / "bin" / "engctl")])
        deny = policy.bash_deny_rules(w)
        self.assertIn("Bash(cat:*)", deny)
        self.assertIn("Bash(git:*)", deny)
        for r in deny:
            self.assertNotIn("/", r)  # bare names: unaffected by the space problem

    def test_deny_command_with_a_subcommand_becomes_a_prefix_rule(self):
        w = policy.generate(policy.load_profile(ROOT, "room"), env(self.tmp, room="rm_0001"))
        self.assertIn("Bash(gh auth:*)", policy.bash_deny_rules(w))

    def test_no_profile_depends_on_a_bash_rule_alone_for_the_sealed_repo(self):
        for name in PROFILES:
            w = policy.generate(policy.load_profile(ROOT, name), env(self.tmp, room="rm_0001" if name == "room" else None))
            self.assertTrue(w.deny_read and w.rule_read_denies, name)  # the read protections exist for every profile, as rules too


class W18Tests(support.TempCase):
    """The one deny list must not drift from what DESIGN 2.3, spec 02a and formats.md say it contains."""

    def test_categories_are_the_documented_ones(self):
        documented = policy.CATEGORY_DOCS
        for name in PROFILES:
            w = policy.generate(policy.load_profile(ROOT, name), env(self.tmp, room="rm_0001" if name == "room" else None))
            for p, cat in w.categories.items():
                self.assertIn(cat.split(":")[0], documented, (name, p, cat))

    def test_design_and_spec_text_mention_every_deny_read_category(self):
        design = (ROOT / "design" / "DESIGN.md").read_text().split("### 2.3")[1].split("### 2.4")[0]
        spec = (ROOT / "specs" / "02a-policy-claude-root.md").read_text()
        for needle in ("~/.claude", "~/.codex", "~/.config/gh", "~/.ssh", "Keychains", "sealed repo", "B'",
                       "per-machine config and state"):
            self.assertIn(needle if needle != "per-machine config and state" else "config and state", design + spec, needle)
        self.assertEqual(policy.check_docs(ROOT), [])

    def test_check_docs_catches_a_removed_item(self):
        fake = self.tmp / "r"
        (fake / "design").mkdir(parents=True)
        (fake / "specs").mkdir(parents=True)
        (fake / "design" / "DESIGN.md").write_text("### 2.3\nnothing\n### 2.4\n")
        (fake / "specs" / "02a-policy-claude-root.md").write_text("nothing")
        (fake / "specs" / "formats.md").write_text("nothing")
        self.assertTrue(policy.check_docs(fake))


if __name__ == "__main__":
    unittest.main()


class ReviewFixTests(support.TempCase):
    """Fixes for the first cold review (docs/reviews/slice-1a-partial-security-mechanics.md)."""

    def wall(self, name, **kw):
        e = env(self.tmp, **kw)
        return policy.generate(policy.load_profile(ROOT, name), e), e

    def test_b1_room_human_act_records_under_records_are_write_denied(self):
        w, e = self.wall("room", room="rm_0001")
        for n in ("approvals", "client-events", "runs"):
            self.assertIn(str(e.sealed / "rm_0001" / "records" / n), w.deny_write)
            self.assertIn(str(e.sealed / "rm_0001" / n), w.deny_write)

    def test_a_pieces_git_dir_is_not_read_denied_to_any_profile(self):
        """D-D: the CRM and outreach are ordinary folders; their history is as readable as their files."""
        for name in PROFILES:
            w, e = self.wall(name, room="rm_0001" if name == "room" else None)
            for piece in ("outreach", "business"):
                self.assertNotIn(str(e.root / "pieces" / piece / ".git"), w.deny_read, (name, piece))

    def test_m4_other_credential_stores_are_denied_in_a_room_only(self):
        for name in PROFILES:
            w, e = self.wall(name, room="rm_0001" if name == "room" else None)
            for sub in (".aws", ".netrc", ".npmrc", ".git-credentials", ".docker", ".kube", ".gnupg", ".zsh_history"):
                self.assertEqual(str(e.home / sub) in w.deny_read, name == "room", (name, sub))

    def test_m5_instruction_carrying_files_are_write_denied_and_nested_ones_edit_denied_in_a_room(self):
        w, e = self.wall("room", room="rm_0001")
        for n in ("brain/lessons", "brain/memory", "brain/facts", "brain/maps", "brain/lenses", "PLAN.md", "specs",
                  ".gitignore", "README.md"):
            self.assertIn(str(e.root / n), w.deny_write, n)
        rules = policy.permission_denies(w)
        for g in ("Edit(**/CLAUDE.md)", "Edit(**/AGENTS.md)", "Edit(**/.claude/**)"):
            self.assertIn(g, rules)
        for name in ("free", "crm", "drafting", "research", "admin"):
            wa, _ = self.wall(name)
            self.assertEqual(wa.edit_deny_globs, [], name)

    def test_m9_both_the_given_and_the_real_path_spelling_are_listed(self):
        import os
        real_tmp = os.path.realpath(self.tmp)
        link = self.tmp.parent / ("link to " + self.tmp.name)
        os.symlink(real_tmp, link)
        try:
            e = env(link)
            w = policy.generate(policy.load_profile(ROOT, "free"), e)
            self.assertIn(str(e.sealed), w.deny_read)
            self.assertIn(os.path.realpath(str(e.sealed)), w.deny_read)
        finally:
            os.unlink(link)

    def test_m7_the_container_marker_is_write_denied_in_a_room(self):
        w, e = self.wall("room", room="rm_0001")
        self.assertIn(str(e.sealed / "rm_0001" / ".bw-container.json"), w.deny_write)
