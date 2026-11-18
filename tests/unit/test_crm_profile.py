"""Spec 08a: the `crm` profile (DESIGN 2.4) at the policy level: no web, B' readable only by `crm` and `drafting`,
a session can mint ids and validate (engctl) but cannot reach `eng`, human-act records and `brain/tombstones` are
write-denied. The same properties enforced by the real kernel sandbox, and by a live session, are in
tests/integration/test_crm_wall.py and tests/agent/test_crm_wall.py."""
import unittest
from pathlib import Path

from tests import support
from tests.unit.test_policy_generate import PROFILES, env
from bwlib import claude_adapter, jsonio, policy

ROOT = support.ROOT
WEB_TOOLS = ("WebSearch", "WebFetch")


class ProfileCase(support.TempCase):
    def wall(self, name, **kw):
        e = env(self.tmp, room="rm_0001" if name == "room" else None, **kw)
        return policy.generate(policy.load_profile(ROOT, name), e), e

    def data(self, name):
        return jsonio.load_json(ROOT / "brain" / "policy" / ("%s.yaml" % name))


class NoWebTests(ProfileCase):
    def test_the_crm_profile_has_no_web_and_no_connector_and_no_web_tool(self):
        d = self.data("crm")
        self.assertEqual((d["web"], d["connectors"]), ("none", "none"))
        self.assertFalse(set(WEB_TOOLS) & set(d["tools"]))
        w, e = self.wall("crm")
        self.assertEqual(w.web, "none")
        self.assertFalse(set(WEB_TOOLS) & set(w.tools))

    def test_the_launch_argv_of_a_crm_session_lists_no_web_tool_and_no_connector(self):
        w, e = self.wall("crm")
        argv = claude_adapter.build_argv("/opt/x/claude", w, "/s/settings.json", "/s/mcp.json", "/s/context.md",
                                         "claude-sonnet-5-5", "CRM session.")
        tools = [a for a in argv if a.startswith("--tools=")]
        self.assertEqual(len(tools), 1)
        self.assertFalse([t for t in WEB_TOOLS if t in tools[0]])
        self.assertIn("--strict-mcp-config", argv)
        settings = claude_adapter.build_settings(w, cwd=e.root / "pieces" / "business", root=e.root)
        self.assertTrue(settings["disableClaudeAiConnectors"])
        self.assertFalse(settings["sandbox"]["allowUnsandboxedCommands"])

    def test_rule_of_two_no_web_capable_profile_may_hold_b_prime_in_any_policy_file(self):
        """DESIGN 2.4: no web-capable session may hold B'. A property over every profile, so a future edit that gives
        the free or research profile a piece's B' (or the crm profile the web) fails here."""
        for name in PROFILES:
            d = self.data(name)
            if d["web"] != "none":
                self.assertEqual(d["b_prime_allowed"], [], name)
            if d["b_prime_allowed"]:
                self.assertEqual(d["web"], "none", name)
                self.assertFalse(set(WEB_TOOLS) & set(d["tools"]), name)

    def test_the_crm_session_has_no_sealed_access_and_no_other_pieces_bprime(self):
        d = self.data("crm")
        self.assertEqual(d["sealed"], "deny")
        self.assertEqual(d["b_prime_allowed"], ["pc_business"])


class BPrimeReadersTests(ProfileCase):
    def test_the_crm_folder_is_readable_only_by_crm_and_drafting_sessions(self):
        for name in PROFILES:
            w, e = self.wall(name)
            readable = str(e.root / "pieces" / "business") not in w.deny_read
            self.assertEqual(readable, name in ("crm", "drafting"), name)

    def test_where_the_crm_folder_is_denied_its_history_is_denied_too(self):
        for name in ("free", "research", "room", "admin"):
            w, e = self.wall(name)
            self.assertIn(str(e.root / "pieces" / "business" / ".git"), w.deny_read, name)

    def test_the_crm_session_may_read_its_own_history_and_nobody_elses_bprime(self):
        w, e = self.wall("crm")
        self.assertNotIn(str(e.root / "pieces" / "business" / ".git"), w.deny_read)
        for p in ("drafts", "prospect-research", "send-log"):
            self.assertIn(str(e.root / "pieces" / "outreach" / p), w.deny_read)


class WriteDenyTests(ProfileCase):
    def test_a_crm_session_cannot_write_consent_nor_the_generated_control_files_and_can_write_records(self):
        w, e = self.wall("crm")
        biz = e.root / "pieces" / "business"
        self.assertIn(str(biz / "consent"), w.deny_write)
        for n in ("AGENTS.md", "CLAUDE.md", ".claude", ".codex", ".agents", ".githooks", ".gitattributes"):
            self.assertIn(str(biz / n), w.deny_write, n)
        for n in ("contacts", "organisations", "interactions", "next-actions"):
            self.assertNotIn(str(biz / n), w.deny_write, n)
        rules = policy.permission_denies(w)
        self.assertIn("Edit(/%s/**)" % (biz / "consent"), rules)


class DerivedBoardTests(ProfileCase):
    """`.derived/board.html` is a page a person opens in a browser, built by an unsandboxed verb. A session handles untrusted
    imports, so it must not be able to write that file (or its data twin): it would be planting markup for the browser."""

    def test_no_session_may_write_the_board_page_or_its_data_in_any_piece(self):
        for name in PROFILES:
            w, e = self.wall(name)
            for piece in ("business", "outreach"):
                for f in ("board.html", "board.json"):
                    path = str(e.root / "pieces" / piece / ".derived" / f)
                    self.assertIn(path, w.deny_write, (name, piece, f))
                    self.assertIn("Edit(/%s)" % path, policy.permission_denies(w), (name, piece, f))

    def test_the_index_and_status_are_denied_too_the_folder_stays_buildable_and_unpinned(self):
        """Cold review minor 11, decided in tests/unit/test_wall_secmech.py: the index and STATUS.md are rebuilt by unsandboxed
        verbs and no session writes them, so a session-writable copy would only be an instruction channel."""
        w, e = self.wall("crm")
        self.assertNotIn(str(e.root / "pieces" / "business" / ".derived"), w.deny_write)
        for f in ("index.json", "STATUS.md"):
            self.assertIn(str(e.root / "pieces" / "business" / ".derived" / f), w.deny_write)

    def test_the_denied_paths_are_documented_with_an_existing_category(self):
        w, e = self.wall("crm")
        cat = w.categories[str(e.root / "pieces" / "business" / ".derived" / "board.html")]
        self.assertIn(cat, policy.CATEGORY_DOCS)


class CommandTests(ProfileCase):
    def test_a_crm_session_may_run_ctx_and_engctl_only(self):
        d = self.data("crm")
        self.assertEqual(sorted(d["commands"]), ["ctx", "engctl new-id", "engctl validate"])
        self.assertFalse(d["bash_auto_allow"])
        w, e = self.wall("crm")
        self.assertEqual(w.allow_commands, sorted(str(e.root / "machinery" / "bin" / b) for b in ("ctx", "engctl")))
        rules = policy.bash_allow_rules(w)
        self.assertEqual(len(rules), 2)
        for r in rules:
            self.assertTrue(r.startswith('Bash("%s' % (e.root / "machinery" / "bin")), r)
        for forbidden in ("eng", "eng-approve"):                  # the human-act and intake verbs are never allowlisted
            self.assertFalse([r for r in rules if r.endswith("/%s\":*)" % forbidden)], forbidden)

    def test_crm_denies_the_ways_out_and_the_content_printing_shortcuts_by_name(self):
        d = self.data("crm")
        for c in ("osascript", "open", "security", "gh auth", "ssh", "claude", "codex", "launchctl", "mail", "sendmail",
                  "cat", "grep", "git"):
            self.assertIn(c, d["deny_commands"], c)


if __name__ == "__main__":
    unittest.main()
