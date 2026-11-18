"""Spec 09a: the REAL `bw-outreach` skeleton, when `pieces/outreach` is cloned and has it (skipped otherwise, so a machine without the
sub repo, or before its skeleton PR is merged, still runs the suite). It checks the committed files, not a fixture: marker, record
folders, derived views ignored, union merge for append-only logs, a voice guide, and that NO record data is committed (the repo
holds no real prospect until the real-data gate, spec 07d)."""
import shutil
import unittest
from pathlib import Path

from tests import support
from bwlib import container, outreach, records

OUT = support.ROOT / "pieces" / "outreach"
DIRS = ("drafts", "prospect-research/claims", "send-log", "campaigns", "content", "voice")
PRESENT = (OUT / ".bw-container.json").is_file()


def tracked(repo):
    r = support.run([support.GIT, "ls-files", "-z"], cwd=repo, env=support.clean_env(repo))
    return [p for p in r.stdout.split("\0") if p]


@unittest.skipUnless(PRESENT, "pieces/outreach is not cloned or has no skeleton yet")
class SkeletonTests(unittest.TestCase):
    def test_the_marker_makes_it_an_outreach_container_of_the_outreach_piece(self):
        info = container.read(OUT)
        self.assertEqual((info.kind, info.piece, info.scope, info.sealed), ("outreach", "pc_outreach", "pc_outreach", False))

    def test_every_folder_exists_and_the_record_folders_hold_no_record(self):
        files = tracked(OUT)
        for d in DIRS:
            self.assertTrue(any(f.startswith(d + "/") for f in files), d)
        for d in ("drafts", "prospect-research/claims", "send-log", "campaigns", "content"):
            self.assertEqual([f for f in files if f.startswith(d + "/") and not f.endswith(".gitkeep")], [], d)

    def test_nothing_but_the_skeleton_is_tracked_and_no_filed_input_or_send_record_is_committed(self):
        generated = {"AGENTS.md", "CLAUDE.md", ".claude", ".agents"}                # written by eng brain skills --write (02b)
        allowed_top = {".bw-container.json", ".gitattributes", ".gitignore", "README.md"} | {d.split("/")[0] for d in DIRS} | generated
        files = tracked(OUT)
        self.assertEqual({f.split("/")[0] for f in files} - allowed_top, set())
        self.assertEqual([f for f in files if f.startswith(("inputs/", "send-log/sl_"))], [])

    def test_derived_views_are_ignored_and_logs_merge_by_union(self):
        self.assertIn(".derived/", (OUT / ".gitignore").read_text().splitlines())
        self.assertRegex((OUT / ".gitattributes").read_text(), r"(?m)^\*\*/\*\.jsonl\s+merge=union$")

    def test_the_voice_guide_says_where_the_unsubscribe_line_comes_from(self):
        text = (OUT / "voice" / "guide.md").read_text()
        self.assertIn("rules.json", text)
        self.assertIn("unsubscribe", text.lower())

    def test_it_validates_as_an_empty_container_and_its_board_builds_from_a_copy(self):
        tmp = Path(support.tempfile.mkdtemp(prefix="bw test ")).resolve()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        copy = tmp / "outreach copy"
        for rel in tracked(OUT):
            (copy / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(OUT / rel, copy / rel)
        self.assertEqual(records.validate(copy, "outreach", crm_root=False), [])
        from bwlib import outreachboard
        board = outreachboard.build(copy, people={"jacob", "jake"}, crm_root=False)
        self.assertEqual(board.data["counts"], {"ready": 0, "blocked": 0, "sent": 0})
        self.assertFalse((copy / ".claude" / "settings.json").exists())    # the wall is not installed in the folder a session starts in
        self.assertTrue((copy / ".claude" / "skills" / "draft" / "SKILL.md").is_file())      # the generated playbook is (02b)

    def test_the_readme_states_the_send_rule_and_the_forbidden_content(self):
        text = (OUT / "README.md").read_text()
        for phrase in ("eng approve --sent", "Must never contain", "send-log/", "B'"):
            self.assertIn(phrase, text)


if __name__ == "__main__":
    unittest.main()
