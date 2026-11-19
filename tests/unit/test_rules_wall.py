"""CR-20 and CR-2 (owner decisions of 2026-11-17): no profile keeps the OS sandbox. Every profile is generated as permission
deny rules plus hooks (accident catchers); the OS-sandbox generator stays behind a per-profile switch `enforce: rules|os`.

What these tests prove (and what they do not): the generated RULES hold every protection the old wall held, for every profile,
and the `os` switch still emits the kernel entries. Whether Claude Code applies a rule to a given spelling is shown by the live
checks recorded in the spec 02a status block (tests/agent/test_rules_wall.py), never by a unit test. The matcher below is a
model of the `Bash(*...*)` wildcard that the live probe confirmed for the spellings it names; it proves what a rule SAYS."""
import json
import os
import re
import unittest
from pathlib import Path

from tests import canary, support
from bwlib import bashrules, claude_adapter, launch, policy

ROOT = support.ROOT
PROFILES = policy.PROFILES
NON_ADMIN = ("free", "research", "crm", "drafting", "room")
OPEN_PROFILES = ("free", "research", "crm", "drafting", "admin")


def rule_matches(rule, command):
    """Does the `Bash(...)` rule `rule` match `command`? `*` is any text; the legacy `<prefix>:*` is a prefix match; everything
    else is literal. (A model of Claude's matcher for the forms this generator emits.)"""
    m = re.fullmatch(r"Bash\((.*)\)", rule, re.S)
    if not m:
        return False
    body = m.group(1)
    if body.endswith(":*"):
        return command == body[:-2] or command.startswith(body[:-2] + " ")
    return re.fullmatch(".*".join(re.escape(x) for x in body.split("*")), command, re.S) is not None


def stopped(rules, command):
    """Is `command` stopped by a PATH rule? The bare-name command denies (`Bash(cat:*)`) are left out on purpose: they stop `cat`
    whatever it names, and these tests are about the rules that name a path."""
    return any(rule_matches(r, command) for r in rules if r.startswith("Bash(") and not r.endswith(":*)"))


class World(support.TempCase):
    """One canary world per test class would be faster, but a TempCase gives every test its own tree: the walls are cheap."""

    def setUp(self):
        super().setUp()
        self.c = canary.build(self.tmp)

    def wall(self, name, enforce=None, room=None):
        room = room or ("rm_0001" if name == "room" else None)
        return policy.generate(policy.load_profile(self.c.root, name), self.c.policy_env(room=room, enforce=enforce))

    def settings(self, name, enforce=None):
        w = self.wall(name, enforce)
        cwd = {"room": self.c.sealed / "rm_0001", "crm": self.c.business, "drafting": self.c.outreach}.get(name, self.c.root)
        if w.enforce == "os":      # CR-23: only a room is generated under `os`; the sandbox renderer itself is still held for every wall
            return w, claude_adapter.render_os(w, cwd=cwd)
        return w, claude_adapter.build_settings(w, cwd=cwd, root=self.c.root)

    def rules(self, name, enforce=None):
        return self.settings(name, enforce)[1]["permissions"]["deny"]


class EnforceSwitchTests(World):
    """W21: the enforcement switch (DESIGN 12)."""

    def test_every_profile_is_rules_by_default(self):
        for name in PROFILES:
            self.assertEqual(self.wall(name).enforce, "rules", name)

    def test_a_per_machine_setting_raises_one_profile_and_leaves_the_others(self):
        e = self.c.policy_env(enforce={"free": "os"})
        self.assertEqual(policy.generate(policy.load_profile(self.c.root, "free"), e).enforce, "os")
        self.assertEqual(policy.generate(policy.load_profile(self.c.root, "crm"), e).enforce, "rules")

    def test_a_per_machine_setting_can_never_lower_a_profile_that_its_file_says_is_os(self):
        prof = dict(policy.load_profile(self.c.root, "free"), enforce="os")
        for override in (None, {}, {"free": "rules"}, {"free": "os"}):
            self.assertEqual(policy.effective_enforce(prof, override), "os", override)
        rules = policy.load_profile(self.c.root, "free")
        self.assertEqual(policy.effective_enforce(rules, {"free": "rules"}), "rules")

    def test_a_bad_setting_fails_closed(self):
        prof = policy.load_profile(self.c.root, "free")
        for bad in ("os", ["free"], {"free": "sandbox"}, {"nobody": "os"}, {"free": None}, {"free": True}):
            with self.assertRaises(policy.PolicyError, msg=repr(bad)):
                policy.effective_enforce(prof, bad)
        with self.assertRaises(policy.PolicyError):
            policy.effective_enforce(dict(prof, enforce="kernel"))

    def test_the_launch_reads_the_switch_from_the_per_machine_tools_file(self):
        cfg = {"sealed_repo_path": str(self.c.sealed), "enforce": {"room": "os"}}
        env = launch.make_env(self.c.root, cfg, self.c.config_dir, self.c.state_dir, room="rm_0001")
        self.assertEqual(env.enforce, {"room": "os"})
        self.assertEqual(policy.generate(policy.load_profile(self.c.root, "room"), env).enforce, "os")
        env = launch.make_env(self.c.root, {"sealed_repo_path": str(self.c.sealed)}, self.c.config_dir, self.c.state_dir)
        self.assertEqual(env.enforce, {} if env.enforce is not None else None)
        self.assertEqual(policy.generate(policy.load_profile(self.c.root, "free"), env).enforce, "rules")


class RulesVersusOsTests(World):
    def test_rules_emit_no_sandbox_and_os_emits_the_kernel_entries_for_every_profile(self):
        for name in PROFILES:
            w, s = self.settings(name)
            self.assertNotIn("sandbox", s, name)
            wo, so = self.settings(name, enforce="os")
            fs = so["sandbox"]["filesystem"]
            self.assertTrue(so["sandbox"]["enabled"], name)
            self.assertEqual(fs["denyRead"], wo.deny_read, name)
            self.assertEqual(fs["denyWrite"], wo.deny_write + wo.deny_write_globs, name)
            self.assertTrue(fs["denyRead"] and fs["denyWrite"], name)

    def test_the_two_walls_hold_the_same_lists_so_the_os_switch_costs_no_redesign(self):
        for name in PROFILES:
            a, b = self.wall(name), self.wall(name, enforce="os")
            for f in ("deny_read", "allow_read", "deny_write", "allow_write", "deny_write_globs", "rule_read_denies",
                      "tool_read_denies", "categories"):
                self.assertEqual(getattr(a, f), getattr(b, f), (name, f))

    def test_everything_the_os_rules_deny_the_rules_emission_denies_too(self):
        """The `os` emission's rules are the Edit tool's and the Read tool's (the sandbox carries the paths); the rules emission is
        a superset: it adds the Bash rules that name a path and, for a room, the Read rules the sandbox expressed as a parent deny."""
        for name in PROFILES:
            self.assertLessEqual(set(self.rules(name, enforce="os")), set(self.rules(name)), name)
            self.assertFalse([r for r in self.rules(name, enforce="os") if r.startswith("Bash(*")], name)

    def test_os_keeps_the_room_parent_deny_with_the_own_room_allow(self):
        w, s = self.settings("room", enforce="os")
        fs = s["sandbox"]["filesystem"]
        self.assertIn(str(self.c.sealed), fs["denyRead"])
        self.assertEqual(fs["allowRead"][0], str(self.c.sealed / "rm_0001"))
        self.assertNotIn("sandbox", self.settings("room")[1])
        self.assertNotIn(str(self.c.sealed), self.wall("room").rule_read_denies)     # rules cannot express the exception

    def test_the_committed_project_settings_template_carries_no_sandbox(self):
        """`--setting-sources project` loads a committed `.claude/settings.json` in every launch directory (a room's baseline):
        a sandbox block there would switch the OS sandbox on beside the rules."""
        data = json.loads((ROOT / "machinery" / "templates" / "claude-project-settings.json").read_text())
        self.assertNotIn("sandbox", data)


class EveryProtectionIsARuleTests(World):
    """Every protection of the old wall that the owner kept is emitted as a deny rule for every profile that had it."""

    def cred_paths(self):
        h = self.c.home
        return ([h / ".config" / "gh", h / ".ssh", h / "Library" / "Keychains"] + [h / s for s in policy.CREDENTIAL_STORES])

    def state_paths(self):
        return [self.c.home / ".claude", self.c.home / ".codex", self.c.config_dir, self.c.state_dir]

    def test_agent_state_and_machine_dirs_are_read_and_shell_denied_for_every_profile(self):
        for name in PROFILES:
            rules = self.rules(name)
            for p in self.state_paths():
                self.assertIn("Read(/%s)" % p, rules, (name, p))
                self.assertIn("Read(/%s/**)" % p, rules, (name, p))
                self.assertTrue(stopped(rules, 'cat "%s/x"' % p), (name, p, "shell, double quotes"))

    def test_credential_stores_are_read_and_shell_denied_in_a_room_and_in_no_other_profile(self):
        """Client-only security (D-B): the credential folders are denied in a client room only."""
        for name in OPEN_PROFILES:
            rules = self.rules(name)
            for p in self.cred_paths():
                self.assertNotIn("Read(/%s)" % p, rules, (name, p))
                self.assertFalse(stopped(rules, 'cat "%s/x"' % p), (name, p))
        for name in ("room",):
            rules = self.rules(name)
            for p in self.cred_paths():
                self.assertIn("Read(/%s)" % p, rules, (name, p))
                self.assertIn("Read(/%s/**)" % p, rules, (name, p))
                self.assertTrue(stopped(rules, 'cat "%s/x"' % p), (name, p, "shell, double quotes"))
                self.assertTrue(stopped(rules, "cat '%s/x'" % p), (name, p, "shell, single quotes"))

    def test_the_home_spellings_of_a_credential_store_are_denied_too_in_a_room(self):
        rules = self.rules("room")
        for cmd in ("cat ~/.ssh/id_x", 'cat "$HOME/.aws/credentials"', "cat ${HOME}/.netrc", "head ~/.config/gh/hosts.yml"):
            self.assertTrue(stopped(rules, cmd), cmd)

    def test_the_sealed_repo_is_denied_to_every_profile_but_the_room_which_denies_other_rooms_the_registry_and_rates(self):
        for name in ("free", "research", "crm", "drafting", "admin"):
            rules = self.rules(name)
            for p in (self.c.sealed, self.c.sealed / ".git"):
                self.assertIn("Read(/%s/**)" % p, rules, (name, p))
            self.assertTrue(stopped(rules, 'cat "%s/rm_0001/notes.md"' % self.c.sealed), name)
        rules = self.rules("room")
        for p in (self.c.sealed / "rm_0002", self.c.sealed / "registry", self.c.sealed / "rates.yaml", self.c.sealed / ".git"):
            self.assertIn("Read(/%s)" % p, rules, p)
            self.assertIn("Read(/%s/**)" % p, rules, p)
        self.assertNotIn("Read(/%s/**)" % (self.c.sealed / "rm_0001"), rules)
        self.assertNotIn("Read(/%s/**)" % self.c.sealed, rules)

    def test_the_control_plane_is_edit_denied_in_a_room_and_writer_denied_in_the_shell(self):
        names = policy.CONTROL_PLANE + policy.EXTRA_WRITE_DENY
        for name in ("room",):
            rules = self.rules(name)
            for n in names:
                p = self.c.root / n
                self.assertIn("Edit(/%s)" % p, rules, (name, n))
                self.assertIn("Edit(/%s/**)" % p, rules, (name, n))
                self.assertTrue(stopped(rules, 'cp x "%s/y"' % p), (name, n, "cp"))
                self.assertTrue(stopped(rules, 'echo hi > "%s/y"' % p), (name, n, "redirect"))
                self.assertTrue(stopped(rules, "tee '%s/y'" % p), (name, n, "tee"))

    def test_no_open_profile_denies_a_control_plane_write_in_any_spelling(self):
        """Client-only security (D-A, item 4): the whole repo is writable in a normal tab."""
        names = policy.CONTROL_PLANE + policy.EXTRA_WRITE_DENY
        for name in OPEN_PROFILES:
            rules = self.rules(name)
            for n in names:
                p = self.c.root / n
                self.assertNotIn("Edit(/%s)" % p, rules, (name, n))
                self.assertNotIn("Edit(/%s/**)" % p, rules, (name, n))
                self.assertFalse(stopped(rules, 'cp x "%s/y"' % p), (name, n, "cp"))
                self.assertFalse(stopped(rules, 'echo hi > "%s/y"' % p), (name, n, "redirect"))

    def test_tests_spikes_docs_design_and_context_are_edit_denied_in_a_room(self):
        for name in ("room",):
            rules = self.rules(name)
            for n in ("tests", "spikes", "docs", "design", "CONTEXT.md"):
                self.assertIn("Edit(/%s)" % (self.c.root / n), rules, (name, n))
                self.assertIn("Edit(/%s/**)" % (self.c.root / n), rules, (name, n))

    def test_nested_instruction_files_are_denied_as_edit_rules_and_as_writer_rules_in_a_room_only(self):
        for name in OPEN_PROFILES:
            self.assertFalse([r for r in self.rules(name) if r.startswith("Edit(**/")], name)
        for name in ("room",):
            rules = self.rules(name)
            for g in policy.EDIT_DENY_GLOBS:
                self.assertIn("Edit(%s)" % g, rules, (name, g))
            for n in ("CLAUDE.md", "AGENTS.md", "CLAUDE.local.md", "AGENTS.override.md", ".claude", ".codex", ".agents"):
                self.assertTrue(stopped(rules, 'cp x "/any/where/%s"' % n), (name, n))
                self.assertTrue(stopped(rules, "echo x > deep/er/%s" % n), (name, n))
        self.assertFalse([r for r in self.rules("admin") if r.startswith("Edit(**/")])

    def test_human_act_records_are_denied_in_every_open_piece_and_in_a_room_for_every_profile(self):
        for name in PROFILES:
            rules = self.rules(name)
            for piece in (self.c.business, self.c.outreach):
                for d in policy.human_act_dirs("open"):
                    p = piece / d
                    self.assertIn("Edit(/%s)" % p, rules, (name, d))
                    self.assertTrue(stopped(rules, 'echo x > "%s/a.json"' % p), (name, d))
        rules = self.rules("room")
        for d in policy.human_act_dirs("room") + list(policy.ROOM_MACHINE_WRITTEN):
            p = self.c.sealed / "rm_0001" / d
            self.assertIn("Edit(/%s)" % p, rules, d)
            self.assertTrue(stopped(rules, 'echo x > "%s/a.json"' % p), d)
            self.assertTrue(stopped(rules, "tee '%s/a.json'" % p), d)

    def test_generated_control_files_git_internals_markers_and_derived_views_are_denied_everywhere(self):
        for name in PROFILES:
            rules = self.rules(name)
            for piece in (self.c.business, self.c.outreach):
                for n in policy.GENERATED_CONTROL + policy.DERIVED_PAGES + policy.DERIVED_VIEWS + policy.GIT_INTERNALS:
                    self.assertIn("Edit(/%s)" % (piece / n), rules, (name, piece.name, n))
                self.assertIn("Edit(/%s)" % (piece / policy.CONTAINER_MARKER), rules, name)
            for n in policy.GIT_INTERNALS:
                self.assertIn("Edit(/%s)" % (self.c.root / n), rules, (name, n))
        rules = self.rules("room")
        room = self.c.sealed / "rm_0001"
        for n in policy.GENERATED_CONTROL + (policy.CONTAINER_MARKER,) + policy.DERIVED_VIEWS:
            self.assertIn("Edit(/%s)" % (room / n), rules, n)

    def test_the_crm_and_outreach_are_ordinary_folders_for_every_profile(self):
        """D-D: no Read rule and no shell rule on the CRM or the outreach drafts, for any profile."""
        for name in PROFILES:
            rules = self.rules(name)
            self.assertNotIn("Read(/%s/**)" % self.c.business, rules, name)
            self.assertNotIn("Read(/%s/**)" % (self.c.outreach / "drafts"), rules, name)
            self.assertFalse(stopped(rules, 'cat "%s/contacts/ct_0a0a0a0a.json"' % self.c.business), name)

    def test_the_command_name_denies_stay_for_the_ways_out_in_a_room_and_are_gone_elsewhere(self):
        """CR-23: only a client room denies a command by name; an open profile denies none."""
        for name in PROFILES:
            rules = self.rules(name)
            for c in ("osascript", "open", "security", "gh auth", "ssh", "claude", "codex", "launchctl", "mail", "sendmail"):
                if name == "room":
                    self.assertIn("Bash(%s:*)" % c, rules, (name, c))
                else:
                    self.assertNotIn("Bash(%s:*)" % c, rules, (name, c))


class RoomReadScopeTests(World):
    """W23: room read scope (DESIGN 12). CR-2: a room blocks only other clients' rooms (and the registry, rates, credentials and
    the control plane)."""

    def test_the_room_reads_the_open_pieces_including_the_crm_and_outreach(self):
        w = self.wall("room")
        for p in (self.c.business, self.c.outreach, self.c.outreach / "drafts", self.c.business / ".git",
                  self.c.outreach / "send-log"):
            self.assertNotIn(str(p), w.rule_read_denies, p)
            self.assertNotIn(str(p), w.deny_read, p)
        rules = self.rules("room")
        self.assertFalse(stopped(rules, 'cat "%s/contacts/ct_0a0a0a0a.json"' % self.c.business))
        self.assertFalse(stopped(rules, 'cat "%s/drafts/dr_0b0b0b0b.md"' % self.c.outreach))
        self.assertFalse(stopped(rules, 'ls "%s"' % (self.c.root / "brain" / "facts")))

    def test_the_room_may_read_its_own_room_and_the_open_brain_and_not_other_rooms(self):
        w = self.wall("room")
        own = self.c.sealed / "rm_0001"
        self.assertNotIn(str(own), w.rule_read_denies)
        for n in ("facts", "lenses", "lessons", "memory", "maps"):
            self.assertNotIn(str(self.c.root / "brain" / n), w.rule_read_denies, n)
        self.assertIn(str(self.c.sealed / "rm_0002"), w.rule_read_denies)
        rules = self.rules("room")
        self.assertFalse(stopped(rules, 'cat "%s/notes.md"' % own))
        self.assertTrue(stopped(rules, 'cat "%s/notes.md"' % (self.c.sealed / "rm_0002")))

    def test_the_room_may_not_read_the_registry_the_rates_files_or_the_control_plane_code(self):
        w = self.wall("room")
        for p in (self.c.sealed / "registry", self.c.sealed / "rates.yaml"):
            self.assertIn(str(p), w.rule_read_denies)
            self.assertTrue(stopped(self.rules("room"), 'cat "%s"' % p), p)
        for n in policy.ROOM_READ_DENY_CONTROL:
            self.assertIn(str(self.c.root / n), w.rule_read_denies, n)
            self.assertIn("Read(/%s/**)" % (self.c.root / n), self.rules("room"), n)

    def test_no_shell_substring_rule_is_put_on_the_control_plane_code_so_ctx_still_runs(self):
        """A substring rule on `machinery` would refuse the allowlisted `ctx` itself: the read denial is a Read rule only."""
        w, s = self.settings("room")
        rules = s["permissions"]["deny"]
        ctx = '"%s" plan --need type=lens' % (self.c.root / "machinery" / "bin" / "ctx")
        self.assertFalse(stopped(rules, ctx))
        self.assertFalse(stopped(rules, '"%s" validate' % (self.c.root / "machinery" / "bin" / "engctl")))
        self.assertIn('Bash("%s":*)' % (self.c.root / "machinery" / "bin" / "ctx"), s["permissions"]["allow"])
        for n in policy.ROOM_READ_DENY_CONTROL:
            self.assertNotIn(str(self.c.root / n), w.bash_read_paths, n)

    def test_other_profiles_keep_the_control_plane_readable(self):
        for name in ("free", "crm", "drafting", "admin"):
            w = self.wall(name)
            self.assertNotIn(str(self.c.root / "machinery"), w.rule_read_denies, name)

    def test_the_open_pieces_become_added_directories_in_the_launch_text_of_the_policy(self):
        d = policy.load_profile(self.c.root, "room")
        self.assertIn("pieces/business", d["reads"])
        self.assertIn("pieces/outreach", d["reads"])
        self.assertNotIn("b_prime_allowed", d)

    def test_the_doctor_has_no_auto_memory_check_and_memory_needs_no_approval(self):
        """CR-2: memories need no human approval. The doctor never grew a check that auto-memory is off; none exists to remove."""
        src = (ROOT / "machinery" / "lib" / "bwlib" / "doctor.py").read_text().lower()
        for needle in ("auto-memory", "automemory", "auto_memory"):
            self.assertNotIn(needle, src)


class BashRuleFormTests(World):
    """The positive and negative probes of W19 for the path rules. The matcher is a model; the live runs are the evidence."""

    def test_a_double_quoted_single_quoted_and_unquoted_spelling_of_another_room_is_stopped_in_a_path_with_a_space(self):
        self.assertIn(" ", str(self.c.sealed))
        rules = self.rules("room")
        other = self.c.sealed / "rm_0002" / "notes.md"
        for cmd in ('cat "%s"' % other, "cat '%s'" % other, 'head -n1 "%s"' % other, 'cd "%s" && cat notes.md' % other.parent,
                    'grep -r zx "%s"' % other.parent, "git -C '%s/.git' log" % self.c.sealed, "python3 -c \"open('%s')\"" % other,
                    'cp "%s" /tmp/x' % other):
            self.assertTrue(stopped(rules, cmd), cmd)

    def test_the_own_room_a_sibling_and_a_non_path_use_are_not_stopped(self):
        rules = self.rules("room")
        own = self.c.sealed / "rm_0001"
        for cmd in ('cat "%s/notes.md"' % own, 'ls "%s"' % own, 'echo "%s"' % self.c.sealed.name, 'cd "%s" && ls' % own):
            self.assertFalse(stopped(rules, cmd), cmd)
        self.assertFalse(stopped(self.rules("free"), 'cat "%s/README.md"' % self.c.root))

    def test_the_known_gaps_are_real_and_stay_documented(self):
        """The owner's accepted limit (DESIGN 2.4): a rule does not see a path that is built at run time, a relative spelling after
        a `cd`, a glob over the room ids, or an interpreter that decodes the path. These are NOT stopped, and this test says so."""
        rules = self.rules("room")
        # (round 3: `cd <parent> && cat rm_0002/notes.md` is now stopped, by the bare opaque id: `echo rm_0002` is a known false stop)
        self.assertTrue(stopped(rules, 'cd "%s" && cat rm_0002/notes.md' % self.c.sealed))
        for cmd in ('cat "%s"/rm_000[2]/notes.md' % self.c.sealed,
                    'cat "%s"/rm_*/notes.md' % self.c.sealed, 'P=rm_000; cat "%s/${P}2/notes.md"' % self.c.sealed,
                    "python3 -c \"import base64;open(base64.b64decode('L3gv').decode())\"",
                    "git -C '%s' show HEAD:rm_000$((1+1))/notes.md" % self.c.sealed):    # a built id; `git` is name-denied in a room anyway
            self.assertFalse(stopped(rules, cmd), cmd)

    def test_the_form_is_the_one_substring_form_and_never_the_two_that_the_live_probe_found_weak(self):
        r, _ = bashrules.read_rules(["/a b/rm_0002"])
        self.assertEqual(r, ["Bash(*/a b/rm_0002*)"])
        for rule in self.rules("free") + self.rules("room"):
            if '"$HOME"' not in rule and '"${HOME}"' not in rule:       # (those two target exactly the spelling `"$HOME"/.ssh`)
                self.assertNotIn('*"', rule)             # the double-quote-inside form stopped only the double-quoted spelling
            self.assertNotRegex(rule, r'^Bash\((cat|head|tail|grep) "')       # the command-specific form matched nothing

    def test_a_path_that_a_rule_cannot_hold_gets_no_bash_rule_and_is_listed(self):
        rules, bad = bashrules.read_rules(["/ok/dir", '/odd/"quote"', "/odd/(paren)", "/odd/star*", "/odd/back\\slash"])
        self.assertEqual(rules, ["Bash(*/ok/dir*)"])
        self.assertEqual(sorted(bad), sorted(['/odd/"quote"', "/odd/(paren)", "/odd/star*", "/odd/back\\slash"]))
        e = self.c.policy_env()
        odd = policy.Env(**{**e.__dict__, "home": self.tmp / 'ho"me'})
        odd.room = "rm_0001"
        w = policy.generate(policy.load_profile(self.c.root, "room"), odd)
        _, unsafe = policy.bash_path_rules(w)
        self.assertTrue(any('ho"me' in p for p in unsafe))
        self.assertIn("Read(/%s/**)" % (odd.home / ".ssh"), policy.permission_denies(w))          # the Read rule is unaffected

    def test_a_shorter_path_covers_the_longer_one_and_the_rule_list_has_no_duplicates(self):
        r, _ = bashrules.read_rules(["/a/b", "/a/b/c", "/a/b/c/d", "/a/x"])
        self.assertEqual(sorted(r), ["Bash(*/a/b*)", "Bash(*/a/x*)"])
        for name in PROFILES:
            rules = self.rules(name)
            self.assertEqual(len(rules), len(set(rules)), name)

    def test_the_home_spellings_are_added_only_for_paths_under_the_home(self):
        r, _ = bashrules.read_rules(["/Users/x/.ssh", "/etc/y"], home="/Users/x")
        self.assertEqual(sorted(r), sorted(["Bash(*/Users/x/.ssh*)", "Bash(*~/.ssh*)", "Bash(*$HOME/.ssh*)", "Bash(*${HOME}/.ssh*)",
                                            'Bash(*"$HOME"/.ssh*)', 'Bash(*"${HOME}"/.ssh*)', "Bash(*/etc/y*)"]))

    def test_every_rule_is_one_line_with_balanced_parentheses_and_the_list_stays_a_sane_size(self):
        for name in PROFILES:
            rules = self.rules(name)
            for r in rules:
                self.assertNotIn("\n", r)
                self.assertTrue(r.endswith(")"), r)
                if r.startswith("Bash("):
                    self.assertEqual(r.count("("), 1, r)
            self.assertLess(len(rules), 2600, (name, len(rules)))         # two spellings of a /var path double a canary's count

    def test_writer_rules_stop_each_writer_and_a_redirect_and_leave_reading_alone(self):
        rules = self.rules("room")
        m = self.c.root / "machinery" / "lib" / "x.py"
        for cmd in ('cp /tmp/a "%s"' % m, "mv /tmp/a '%s'" % m, 'rm -f "%s"' % m, 'sed -i s/a/b/ "%s"' % m,
                    'echo hi >> "%s"' % m, 'touch "%s"' % m, 'chmod 777 "%s"' % m, 'dd if=/dev/zero of="%s"' % m):
            self.assertTrue(stopped(rules, cmd), cmd)
        for cmd in ('cat "%s"' % m, 'python3 -I "%s"' % m, "cp /tmp/a /tmp/b", 'ls "%s"' % m.parent, "echo hi > /tmp/o"):
            self.assertFalse(stopped(rules, cmd), cmd)
        self.assertTrue(stopped(rules, 'cp "%s" /tmp/copy' % m))      # known over-breadth: a writer verb that merely names the path


class WebAndAllowTests(World):
    """W22: web in every profile but `admin`; sessions may run together (that half: tests/unit/test_prelaunch_launch.py)."""

    def test_web_is_allowed_in_every_profile_but_admin_and_research_keeps_its_allowlist(self):
        for name in PROFILES:
            w, s = self.settings(name)
            web = {"admin": "none", "research": "allowlist"}.get(name, "yes")
            self.assertEqual(w.web, web, name)
            # CR-23: the room allows the web tools by name; an open profile has no allow list, its tool list carries them
            allowed = {r for r in s["permissions"].get("allow", []) if r in ("WebSearch", "WebFetch")}
            self.assertEqual(allowed, {"WebSearch", "WebFetch"} if (web == "yes" and name == "room") else set(), name)
            self.assertEqual({t for t in w.tools if t in ("WebSearch", "WebFetch")},
                             {"WebSearch", "WebFetch"} if web in ("yes", "allowlist") else set(), name)

    def test_no_connector_in_any_profile(self):
        for name in PROFILES:
            self.assertIs(self.settings(name)[1]["disableClaudeAiConnectors"], True)

    def test_the_settings_pass_the_pre_launch_settings_check(self):
        from bwlib import prelaunch
        for name in PROFILES:
            for enforce in (None, "os"):
                self.assertEqual(prelaunch.check_settings(self.settings(name, enforce)[1]), [], (name, enforce))


class CodexKeepsOsTests(World):
    """Codex has no deny rules, so its adapter still renders the OS-level lists for the open profiles (02b); the switch is Claude's."""

    def test_the_codex_config_is_built_from_the_wall_lists_whatever_the_switch(self):
        from bwlib import codex_adapter
        for enforce in (None, "os"):
            w = self.wall("crm", enforce)
            cfg = codex_adapter.build_config(w, self.c.business, cfg={}, tmp_dir=self.tmp / "t")
            self.assertEqual(cfg["sandbox_mode"], "workspace-write")
            self.assertIn("filesystem", cfg["permissions"][codex_adapter.PROFILE_NAME])

    def test_web_search_is_no_longer_disabled_for_the_crm_profile(self):
        from bwlib import codex_adapter
        cfg = codex_adapter.build_config(self.wall("crm"), self.c.business, cfg={}, tmp_dir=self.tmp / "t")
        self.assertNotIn("web_search", cfg)
        self.assertNotIn("web_search=\"disabled\"", " ".join(codex_adapter.config_flags(self.wall("crm"))))
        self.assertEqual(self.wall("admin").web, "none")
        self.assertEqual(codex_adapter.build_config(self.wall("admin"), self.c.root, cfg={}, tmp_dir=self.tmp / "t")["web_search"],
                         "disabled")

    def test_the_sealed_room_is_offered_for_codex_behind_the_probes_and_research_is_not(self):
        """WP6: the adapter no longer refuses the room by constant (the launch gate asks the probe record: tests/unit/test_codex_launch.py)."""
        from bwlib import claude_adapter as ca, codex_adapter
        codex_adapter.check_profile("room")
        with self.assertRaises(ca.AdapterError):
            codex_adapter.check_profile("research")


class DoctorEnforcementTests(World):
    def test_the_doctor_says_every_profile_is_held_by_rules_by_default_and_names_a_raised_one(self):
        from bwlib import doctor
        rep = doctor.Report()
        doctor.check_enforcement(rep, self.c.root, {})
        self.assertFalse(rep.failed)
        self.assertIn("enforce: rules", rep.text())
        rep = doctor.Report()
        doctor.check_enforcement(rep, self.c.root, {"enforce": {"room": "os"}})
        self.assertFalse(rep.failed)
        self.assertIn("room run under the OS sandbox", rep.text())

    def test_the_doctor_fails_on_a_bad_enforcement_setting_and_never_on_a_missing_one(self):
        from bwlib import doctor
        for bad in ({"enforce": {"room": "sandbox"}}, {"enforce": {"nobody": "os"}}, {"enforce": "os"}):
            rep = doctor.Report()
            doctor.check_enforcement(rep, self.c.root, bad)
            self.assertTrue(rep.failed, bad)
            self.assertIn("Next:", rep.text())
        rep = doctor.Report()
        doctor.check_enforcement(rep, self.c.root, None)
        self.assertFalse(rep.failed)


class GoldenOsRendererTests(unittest.TestCase):
    """WP1 acceptance: under `enforce: os` the sandbox renderer's output equals the golden file BYTE FOR BYTE. The golden holds the
    neutral Walls (as the generator made them in a fixed fake world) and the settings that the renderer produced for those Walls
    BEFORE the rework; the test rebuilds the Walls from their stored field values, so a later change to the GENERATOR (new
    write-denies, new profiles) cannot move it, and only a change to the renderer can."""

    GOLDEN = ROOT / "tests" / "golden" / "claude-os-settings.json"

    def wall(self, d):
        d = dict(d)
        wp = d.get("write_protections")
        if wp is not None:
            d["write_protections"] = policy.WriteDenies(paths=[tuple(x) for x in wp["paths"]], globs=wp["globs"],
                                                        relative_globs=wp["relative_globs"])
        d["enforce"] = "os"
        d.setdefault("categories", {})                  # not stored: the renderer does not read it
        return policy.Wall(**d)

    def test_every_profile_under_os_renders_exactly_the_golden_settings(self):
        golden = json.loads(self.GOLDEN.read_text())
        self.assertEqual(sorted(golden["settings"]), sorted(PROFILES))
        for name in PROFILES:
            wall = self.wall(golden["walls"][name])
            got = claude_adapter.render_os(wall, cwd=golden["cwd"][name])             # CR-23: the renderer itself, for every wall
            self.assertEqual(json.dumps(got, indent=1, sort_keys=True), json.dumps(golden["settings"][name], indent=1, sort_keys=True), name)
            if name == "room":                                                       # and the room through the public entry point
                via = claude_adapter.build_settings(wall, cwd=golden["cwd"][name], root=golden["env"]["root"])
                self.assertEqual(json.dumps(via, indent=1, sort_keys=True), json.dumps(golden["settings"][name], indent=1, sort_keys=True))

    def test_the_golden_has_the_sandbox_the_deny_lists_and_no_web_allow(self):
        golden = json.loads(self.GOLDEN.read_text())
        for name, s in golden["settings"].items():
            self.assertTrue(s["sandbox"]["enabled"], name)
            self.assertFalse([r for r in s["permissions"]["allow"] if r in ("WebSearch", "WebFetch", "Bash(*)")], name)

    def test_the_rules_renderer_is_not_the_golden_so_the_test_is_not_vacuous(self):
        golden = json.loads(self.GOLDEN.read_text())
        wall = self.wall(golden["walls"]["room"])
        wall.enforce = "rules"
        got = claude_adapter.build_settings(wall, cwd=golden["cwd"]["room"], root=golden["env"]["root"])
        self.assertNotIn("sandbox", got)
        self.assertNotEqual(got["permissions"], golden["settings"]["room"]["permissions"])


if __name__ == "__main__":
    unittest.main()
