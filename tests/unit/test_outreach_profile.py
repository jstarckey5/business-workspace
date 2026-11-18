"""Spec 09a: the `drafting` profile and the outreach B' set at the policy level (DESIGN 2.4).

`drafting`: reads the outreach piece and the CRM (B'), writes the outreach piece but NOT the CRM (the CRM is
a read-only `--add-dir`: the interaction after a send is written by the terminal verb, never by a session), can mint ids,
validate and read a fenced page (`engctl`), and cannot reach `eng`. Filed inputs and their provenance are written only by
`eng intake` at a terminal, so a session cannot invent the page a claim is checked against. The same properties in a live
session are in tests/agent/test_outreach_wall.py (no kernel-level denial is assumed: rules plus hooks, CR-20)."""
import json
import unittest
from pathlib import Path

from tests import support
from tests.unit.test_policy_generate import PROFILES, env
from bwlib import claude_adapter, jsonio, launch, pieces, policy
import schemacheck

ROOT = support.ROOT
WEB_TOOLS = ("WebSearch", "WebFetch")


class Case(support.TempCase):
    def wall(self, name, **kw):
        e = env(self.tmp, room="rm_0001" if name == "room" else None, **kw)
        e.pieces = json.loads((ROOT / "registry" / "pieces.yaml").read_text())     # the REAL registry's B' sets
        for p in e.pieces:
            p.setdefault("seal", p["kind"] == "sealed-repo")
        return policy.generate(policy.load_profile(ROOT, name), e), e

    def data(self, name):
        return jsonio.load_json(ROOT / "brain" / "policy" / ("%s.yaml" % name))


class ProfileFileTests(Case):
    def test_drafting_has_no_connector_no_sealed_access_and_reads_outreach_and_the_crm(self):
        # whether the profile has web is the owner's decision CR-1 (web in every profile): nothing here assumes either answer
        d = self.data("drafting")
        self.assertEqual((d["connectors"], d["sealed"]), ("none", "deny"))
        self.assertEqual(d["b_prime_allowed"], ["pc_outreach", "pc_business"])

    def test_drafting_has_no_command_allowlist_cr23(self):
        """CR-23: outreach is an open working context: no allowlist (it was ctx, engctl new-id, validate and page), no command-name deny."""
        d = self.data("drafting")
        self.assertEqual(d["commands"], [])
        self.assertEqual(d["deny_commands"], [])
        self.assertTrue(d["bash_auto_allow"])

    def test_the_crm_is_a_read_only_piece_for_drafting_and_the_policy_schema_knows_the_key(self):
        d = self.data("drafting")
        self.assertEqual(d["read_only_pieces"], ["pc_business"])
        schema = jsonio.load_json(ROOT / "machinery" / "schemas" / "policy.schema.json")
        self.assertEqual(schemacheck.validate(d, schema), [])
        bad = json.loads(json.dumps(d))
        bad["read_only_pieces"] = ["business"]
        self.assertTrue(schemacheck.validate(bad, schema))
        for name in PROFILES:
            if name != "drafting":
                self.assertNotIn("read_only_pieces", self.data(name), name)

    def test_research_has_no_b_prime_and_the_drafting_and_research_profiles_are_two_different_files(self):
        self.assertEqual(self.data("research")["b_prime_allowed"], [])
        self.assertNotEqual(self.data("research"), self.data("drafting"))


class WallTests(Case):
    def test_a_drafting_session_cannot_write_anywhere_in_the_crm_but_can_read_it(self):
        w, e = self.wall("drafting")
        biz = e.root / "pieces" / "business"
        self.assertIn(str(biz), w.deny_write)
        self.assertNotIn(str(biz), w.deny_read)
        self.assertIn("Edit(/%s/**)" % biz, policy.permission_denies(w))
        w2, _ = self.wall("crm")
        self.assertNotIn(str(biz), w2.deny_write)               # the crm profile owns the CRM: its own writes stay open

    def test_a_drafting_session_writes_the_outreach_piece_except_its_human_act_and_machine_written_folders(self):
        w, e = self.wall("drafting")
        out = e.root / "pieces" / "outreach"
        for n in ("send-log", "inputs", "AGENTS.md", ".claude", ".gitattributes", ".derived/board.html", ".derived/board.json"):
            self.assertIn(str(out / n), w.deny_write, n)
        for n in ("drafts", "prospect-research", "prospect-research/claims", "campaigns", "content", "voice"):
            self.assertNotIn(str(out / n), w.deny_write, n)

    def test_filed_inputs_are_not_writable_by_any_session_but_readable_by_drafting(self):
        for name in PROFILES:
            w, e = self.wall(name)
            out = e.root / "pieces" / "outreach"
            if name == "admin":
                continue
            self.assertIn(str(out / "inputs"), w.deny_write, name)
        w, e = self.wall("drafting")
        self.assertNotIn(str(e.root / "pieces" / "outreach" / "inputs"), w.deny_read)

    def test_the_outreach_b_prime_set_covers_filed_pages_claims_and_the_derived_views(self):
        reg = json.loads((ROOT / "registry" / "pieces.yaml").read_text())
        out = next(p for p in reg if p["id"] == "pc_outreach")
        for pat in ("drafts/**", "prospect-research/**", "send-log/**", "inputs/**", ".derived/**"):
            self.assertIn(pat, out["b_prime"], pat)
        self.assertEqual(pieces.validate(reg), [])
        default = next(p for p in pieces.default_pieces() if p["id"] == "pc_outreach")
        self.assertEqual(default["b_prime"], out["b_prime"])

    def test_every_profile_that_may_not_hold_b_prime_cannot_read_drafts_claims_pages_or_derived_views(self):
        for name in ("free", "research", "crm", "admin"):
            w, e = self.wall(name)
            out = e.root / "pieces" / "outreach"
            for sub in ("drafts", "prospect-research", "send-log", "inputs", ".derived", ".git"):
                self.assertIn(str(out / sub), w.deny_read, (name, sub))
        w, e = self.wall("room")                         # CR-2: a room reads the open pieces, outreach included
        for sub in ("drafts", "prospect-research", "send-log", "inputs", ".derived", ".git"):
            self.assertNotIn(str(e.root / "pieces" / "outreach" / sub), w.rule_read_denies, sub)

    def test_the_denials_are_deny_rules_a_session_is_handed_not_an_assumption_about_the_kernel(self):
        """Read and Edit deny rules in the generated permissions (rules plus hooks, CR-20): free and crm cannot Read the outreach
        B' paths; no profile can Edit `send-log/` or filed inputs; drafting cannot Edit the CRM; drafting can Edit drafts."""
        for name in ("free", "crm", "research", "admin"):
            w, e = self.wall(name)
            rules = policy.permission_denies(w)
            out = e.root / "pieces" / "outreach"
            for sub in ("drafts", "prospect-research", "send-log", "inputs", ".derived"):
                self.assertIn("Read(/%s/**)" % (out / sub), rules, (name, sub))
        w, e = self.wall("drafting")
        rules = policy.permission_denies(w)
        out = e.root / "pieces" / "outreach"
        for sub in ("send-log", "inputs"):
            self.assertIn("Edit(/%s/**)" % (out / sub), rules, sub)
        self.assertIn("Edit(/%s/**)" % (e.root / "pieces" / "business"), rules)
        for sub in ("drafts", "prospect-research"):
            self.assertNotIn("Edit(/%s/**)" % (out / sub), rules, sub)
            self.assertNotIn("Read(/%s/**)" % (out / sub), rules, sub)

    def test_the_new_denials_use_documented_categories(self):
        for name in PROFILES:
            w, e = self.wall(name)
            for cat in w.categories.values():
                self.assertIn(cat, policy.CATEGORY_DOCS, (name, cat))


class LaunchTests(Case):
    def plan_dirs(self, profile):
        from tests import canary
        c = canary.build(self.tmp)
        data = policy.load_profile(c.root, profile)
        return launch.extra_read_dirs(c.root, c.policy_env().pieces, data), c

    def test_a_drafting_launch_adds_the_crm_as_a_read_only_directory_and_no_other_profile_does(self):
        dirs, c = self.plan_dirs("drafting")
        self.assertEqual(dirs, [str(c.root / "pieces" / "business")])
        for name in ("free", "research", "crm", "admin"):
            self.assertEqual(self.plan_dirs(name)[0], [], name)

    def test_an_unknown_read_only_piece_is_refused_not_ignored(self):
        from tests import canary
        c = canary.build(self.tmp)
        data = dict(policy.load_profile(c.root, "drafting"), read_only_pieces=["pc_nope"])
        with self.assertRaises(launch.LaunchError):
            launch.extra_read_dirs(c.root, c.policy_env().pieces, data)

    def test_the_launch_argv_carries_the_crm_as_an_add_dir(self):
        dirs, c = self.plan_dirs("drafting")
        w = policy.generate(policy.load_profile(c.root, "drafting"), c.policy_env())
        argv = claude_adapter.build_argv("/opt/x/claude", w, "/s/settings.json", "/s/mcp.json", "/s/context.md",
                                         "claude-sonnet-5-5", "Outreach drafting session.", add_dirs=dirs)
        self.assertIn("--add-dir=%s" % (c.root / "pieces" / "business"), argv)


if __name__ == "__main__":
    unittest.main()
