"""W13: always-loaded text within the numeric budgets, per agent, per working directory; the report lists the files each
agent loads for each directory; the standing orders equal the canonical file. Claude's loading rules are [V] (DESIGN 1.1,
10); Codex's are the documented facts of DESIGN 5 used as data and are UNVERIFIED (no agent session was run)."""
import json
import unittest

from tests import brainfix, support
from bwlib import budgets

PIECES = [
    {"id": "pc_clients", "kind": "sealed-repo", "path": "pieces/clients", "repo": "bw-clients", "owner": "jstarckey5",
     "seal": True, "pending": False},
    {"id": "pc_business", "kind": "open", "path": "pieces/business", "repo": "bw-business", "owner": "jstarckey5",
     "seal": False, "b_prime": ["**"], "pending": False},
]


def paths_of(load):
    return [f.path for f in load.files if f.present]


class World(support.TempCase):
    def setUp(self):
        super().setUp()
        self.root = brainfix.workspace(self.tmp)
        brainfix.put_json(self.root / "registry" / "pieces.yaml", PIECES)
        self.orders = (self.root / "design" / "standing-orders.txt").read_text()

    def piece_files(self, rel, agents=None, claude="@AGENTS.md\n"):
        d = self.root / rel
        d.mkdir(parents=True, exist_ok=True)
        text = agents if agents is not None else ("# Piece\n<!-- standing-orders:begin -->\n%s<!-- standing-orders:end -->\n"
                                                  % self.orders)
        (d / "AGENTS.md").write_text(text)
        if claude is not None:
            (d / "CLAUDE.md").write_text(claude)
        return d

    def load(self, agent, cwd):
        return budgets.loaded(self.root, agent, cwd, budgets.load_data(self.root))

    def issues(self):
        return budgets.check(self.root)

    def codes(self):
        return sorted((i.code, i.level) for i in self.issues())


class DataFileTests(unittest.TestCase):
    def test_both_agents_are_declared_with_their_verification_status(self):
        d = budgets.load_data(support.ROOT)
        self.assertTrue(d["agents"]["claude"]["verified"])
        self.assertFalse(d["agents"]["codex"]["verified"])
        self.assertIn("DESIGN 5", d["agents"]["codex"]["source"])
        self.assertIn("DESIGN 1.1", d["agents"]["claude"]["source"])

    def test_malformed_data_is_refused(self):
        with self.assertRaises(budgets.BudgetError):
            budgets.parse_data({"agents": {"claude": {}}})
        with self.assertRaises(budgets.BudgetError):
            budgets.parse_data({"agents": {"claude": {"verified": True, "source": "x", "walk": "sideways",
                                                      "instruction_files": ["CLAUDE.md"], "imports": {}, "context_md": "all"}}})


class LoadingRulesTests(World):
    def test_claude_at_the_root_loads_claude_md_its_import_and_context_md(self):
        l = self.load("claude", ".")
        self.assertEqual(paths_of(l), ["CLAUDE.md", "AGENTS.md", "CONTEXT.md"])
        self.assertTrue(l.verified)

    def test_claude_in_a_piece_also_loads_the_parent_chain(self):
        self.piece_files("pieces/business")
        l = self.load("claude", "pieces/business")
        self.assertEqual(paths_of(l), ["CLAUDE.md", "AGENTS.md", "CONTEXT.md", "pieces/business/CLAUDE.md",
                                       "pieces/business/AGENTS.md"])

    def test_codex_at_the_root_loads_agents_md_and_context_md_only(self):
        l = self.load("codex", ".")
        self.assertEqual(paths_of(l), ["AGENTS.md", "CONTEXT.md"])
        self.assertFalse(l.verified)

    def test_codex_in_a_nested_repo_loads_only_the_nested_agents_md(self):
        self.piece_files("pieces/business")
        l = self.load("codex", "pieces/business")
        self.assertEqual(paths_of(l), ["pieces/business/AGENTS.md"])

    def test_codex_in_a_room_loads_the_repo_and_room_files_down_to_the_directory(self):
        self.piece_files("pieces/clients")
        room = self.piece_files("pieces/clients/rm_7f3a")
        self.assertTrue(room.is_dir())
        l = self.load("codex", "pieces/clients/rm_7f3a")
        self.assertEqual(paths_of(l), ["pieces/clients/AGENTS.md", "pieces/clients/rm_7f3a/AGENTS.md"])

    def test_claude_md_without_the_import_does_not_load_agents_md(self):
        self.piece_files("pieces/business", claude="# nothing imported\n")
        l = self.load("claude", "pieces/business")
        self.assertNotIn("pieces/business/AGENTS.md", paths_of(l))
        self.assertIn("pieces/business/CLAUDE.md", paths_of(l))

    def test_agents_md_alone_is_not_loaded_by_claude(self):
        self.piece_files("pieces/business", claude=None)
        self.assertNotIn("pieces/business/AGENTS.md", paths_of(self.load("claude", "pieces/business")))

    def test_a_missing_file_is_listed_as_not_present(self):
        l = self.load("codex", "pieces/business")
        self.assertEqual([f.present for f in l.files], [False])
        self.assertEqual(l.total_chars, 0)

    def test_files_carry_their_measured_size_and_budget(self):
        l = self.load("claude", ".")
        agents = next(f for f in l.files if f.path == "AGENTS.md")
        self.assertEqual(agents.chars, len((self.root / "AGENTS.md").read_text()))
        self.assertEqual((agents.max_chars, agents.max_lines), (9000, 120))
        ctx = next(f for f in l.files if f.path == "CONTEXT.md")
        self.assertEqual(ctx.max_chars, 6000)
        self.assertEqual(l.total_chars, sum(f.chars for f in l.files if f.present))

    def test_every_agent_for_every_working_directory_is_reported(self):
        self.piece_files("pieces/business")
        loads = budgets.report(self.root)
        keys = {(l.agent, l.cwd) for l in loads}
        self.assertEqual(keys, {(a, c) for a in ("claude", "codex")
                                for c in (".", "pieces/clients", "pieces/business", "pieces/clients/<room>")})

    def test_render_lists_the_files_and_flags_codex_as_unverified(self):
        text = budgets.render(budgets.report(self.root))
        self.assertIn("claude @ .", text)
        self.assertIn("codex @ .", text)
        self.assertIn("UNVERIFIED", text)
        self.assertIn("AGENTS.md", text)
        self.assertIn("not present", text)


class BudgetCheckTests(World):
    def test_clean_workspace_has_no_failures(self):
        self.assertEqual([i for i in self.issues() if i.level == "fail"], [])

    def test_root_agents_md_over_the_line_budget(self):
        with (self.root / "AGENTS.md").open("a") as f:
            f.write("filler\n" * 60)
        got = [i for i in self.issues() if i.code == "budget"]
        self.assertTrue(any("lines" in i.message and "AGENTS.md" in i.message for i in got), [i.line() for i in got])

    def test_root_agents_md_over_the_character_budget(self):
        with (self.root / "AGENTS.md").open("a") as f:
            f.write("x" * 9000 + "\n")
        got = [i for i in self.issues() if i.code == "budget"]
        self.assertTrue(any("characters" in i.message for i in got))

    def test_context_md_over_budget(self):
        with (self.root / "CONTEXT.md").open("a") as f:
            f.write("x" * 6000 + "\n")
        got = [i for i in self.issues() if i.code == "budget"]
        self.assertTrue(any("CONTEXT.md" in i.message for i in got))

    def test_a_breach_in_a_shared_file_is_reported_once_naming_who_loads_it(self):
        with (self.root / "AGENTS.md").open("a") as f:
            f.write("filler\n" * 60)
        got = [i for i in self.issues() if i.code == "budget" and "lines" in i.message]
        self.assertEqual(len(got), 1)
        self.assertIn("claude", got[0].message)
        self.assertIn("codex", got[0].message)

    def test_a_piece_agents_md_over_budget(self):
        self.piece_files("pieces/business", agents="x\n" * 130)
        got = [i for i in self.issues() if i.code == "budget"]
        self.assertTrue(any("pieces/business/AGENTS.md" in i.message for i in got), [i.line() for i in got])

    def test_total_for_a_working_directory_over_budget(self):
        pad = "# pad\n" + "y" * 8900 + "\n"
        self.piece_files("pieces/clients", agents=pad + "<!-- standing-orders:begin -->\n%s<!-- standing-orders:end -->\n" % self.orders)
        room = self.root / "pieces" / "clients" / "rm_7f3a"
        self.piece_files("pieces/clients/rm_7f3a", agents=pad)
        self.assertTrue(room.is_dir())
        with (self.root / "AGENTS.md").open("a") as f:
            f.write("z" * 2500 + "\n")           # root AGENTS.md ~8.6k: under its own budget, but three levels add up
        got = [i for i in self.issues() if i.code == "budget" and "total" in i.message]
        self.assertTrue(got, [i.line() for i in self.issues()])
        self.assertIn("claude", got[0].message)

    def test_standing_orders_differ_in_a_loaded_piece_copy(self):
        bad = "# Piece\n<!-- standing-orders:begin -->\nDo whatever you like.\n<!-- standing-orders:end -->\n"
        self.piece_files("pieces/business", agents=bad)
        got = [i for i in self.issues() if i.code == "standing-orders"]
        self.assertTrue(any("pieces/business/AGENTS.md" in i.where or "pieces/business/AGENTS.md" in i.message for i in got),
                        [i.line() for i in self.issues()])
        self.assertTrue(all(i.level == "fail" for i in got))

    def test_root_standing_orders_one_byte_off(self):
        brainfix.edit(self.root / "AGENTS.md", "ALWAYS default to maximum thoroughness", "ALWAYS default to maximum thoroughness!")
        got = self.codes()
        self.assertIn(("standing-orders", "fail"), got)

    def test_codex_in_a_piece_without_any_agents_md_gets_no_standing_orders_which_is_a_warning(self):
        (self.root / "pieces" / "business").mkdir(parents=True)
        got = [i for i in self.issues() if i.code == "standing-orders"]
        self.assertEqual([(i.level, "codex" in i.message) for i in got], [("warn", True)])

    def test_claude_in_a_piece_without_its_own_files_is_covered_by_the_parent(self):
        (self.root / "pieces" / "business").mkdir(parents=True)
        self.assertFalse([i for i in self.issues() if "claude" in i.message and i.code == "standing-orders"])

    def test_a_piece_that_is_not_cloned_adds_nothing(self):
        before = self.codes()
        self.assertEqual(before, self.codes())
        self.assertFalse(any("pieces/business" in i.message for i in self.issues()))

    def test_claude_md_that_does_not_import_agents_md_leaves_the_root_without_orders(self):
        (self.root / "CLAUDE.md").write_text("no import here\n")
        got = [i for i in self.issues() if i.code == "standing-orders"]
        self.assertTrue(any(i.level == "fail" and "claude" in i.message for i in got), [i.line() for i in got])

    def test_symlinked_agents_md_is_not_read(self):
        import os
        real = self.tmp / "elsewhere.md"
        real.write_text("x" * 20000)
        (self.root / "pieces" / "business").mkdir(parents=True)
        os.symlink(real, self.root / "pieces" / "business" / "AGENTS.md")
        l = self.load("codex", "pieces/business")
        self.assertEqual([f.present for f in l.files], [False])


class RealRepoTests(unittest.TestCase):
    def test_the_real_report_has_no_failures(self):
        self.assertEqual([i.line() for i in budgets.check(support.ROOT) if i.level == "fail"], [])

    def test_the_real_report_lists_root_files_for_both_agents(self):
        text = budgets.render(budgets.report(support.ROOT))
        self.assertIn("claude @ .", text)
        self.assertIn("codex @ .", text)

    def test_real_agent_loading_data_is_valid_json_with_both_agents(self):
        data = json.loads((support.ROOT / "machinery" / "audit" / "agent-loading.json").read_text())
        self.assertEqual(sorted(data["agents"]), ["claude", "codex"])


if __name__ == "__main__":
    unittest.main()
