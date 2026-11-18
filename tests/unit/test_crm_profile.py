"""Spec 08a: the `crm` profile (DESIGN 2.4) at the policy level: web allowed (CR-1), B' readable by `crm`, `drafting` and `room`,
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


class WebAllowedTests(ProfileCase):
    """CR-1: web is allowed in every profile (`crm` included); connectors stay off. The earlier "no web in policy, argv, live"
    tests are inverted here (W22)."""

    def test_the_crm_profile_has_web_and_no_connector(self):
        d = self.data("crm")
        self.assertEqual((d["web"], d["connectors"]), ("yes", "none"))
        self.assertEqual(set(WEB_TOOLS) & set(d["tools"]), set(WEB_TOOLS))
        w, e = self.wall("crm")
        self.assertEqual(w.web, "yes")
        self.assertEqual(set(WEB_TOOLS) & set(w.tools), set(WEB_TOOLS))

    def test_the_launch_argv_of_a_crm_session_lists_the_web_tools_and_no_connector(self):
        w, e = self.wall("crm")
        argv = claude_adapter.build_argv("/opt/x/claude", w, "/s/settings.json", "/s/mcp.json", "/s/context.md",
                                         "claude-sonnet-5-5", "CRM session.")
        tools = [a for a in argv if a.startswith("--tools=")]
        self.assertEqual(len(tools), 1)
        self.assertEqual([t for t in WEB_TOOLS if t in tools[0]], list(WEB_TOOLS))
        self.assertIn("--strict-mcp-config", argv)
        settings = claude_adapter.build_settings(w, cwd=e.root / "pieces" / "business", root=e.root)
        self.assertTrue(settings["disableClaudeAiConnectors"])
        self.assertNotIn("sandbox", settings)                      # CR-20: rules, not the OS sandbox
        self.assertIn("WebFetch", settings["permissions"]["allow"])

    def test_b_prime_readers_and_the_web_are_independent_in_every_policy_file(self):
        """The earlier "rule of two" (no web-capable profile holds B') is dropped (CR-1, CR-20). What stays a property: `free`
        and `research` keep the B' deny rules as accident catchers (RP-2 item 2), and the three profiles that hold B' hold
        exactly the pieces their work needs."""
        want = {"free": [], "research": [], "admin": [], "crm": ["pc_business"], "drafting": ["pc_outreach", "pc_business"],
                "room": ["pc_business", "pc_outreach"]}
        for name in PROFILES:
            self.assertEqual(self.data(name)["b_prime_allowed"], want[name], name)

    def test_the_crm_session_has_no_sealed_access_and_no_other_pieces_bprime(self):
        d = self.data("crm")
        self.assertEqual(d["sealed"], "deny")
        self.assertEqual(d["b_prime_allowed"], ["pc_business"])


class BPrimeReadersTests(ProfileCase):
    def test_the_crm_folder_is_readable_by_crm_drafting_and_room_sessions(self):
        """CR-2: a room reads the open pieces, the CRM and outreach included."""
        for name in PROFILES:
            w, e = self.wall(name)
            readable = str(e.root / "pieces" / "business") not in w.rule_read_denies
            self.assertEqual(readable, name in ("crm", "drafting", "room"), name)

    def test_where_the_crm_folder_is_denied_its_history_is_denied_too(self):
        for name in ("free", "research", "admin"):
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
