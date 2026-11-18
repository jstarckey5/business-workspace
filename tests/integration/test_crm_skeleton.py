"""Spec 08a: the REAL `bw-business` skeleton, when `pieces/business` is cloned and has it (skipped otherwise, so a machine
without the sub repo, or before its skeleton PR is merged, still runs the suite). It checks the committed files, not a
fixture: marker, record folders, derived views ignored, union merge for append-only logs, and that NO record data is
committed (the repo holds no real person until the real-data gate, spec 07d)."""
import os
import shutil
import unittest
from pathlib import Path

from tests import support
from bwlib import container, crm, records

BIZ = support.ROOT / "pieces" / "business"
DIRS = ("contacts", "organisations", "interactions", "next-actions", "consent")
PRESENT = (BIZ / ".bw-container.json").is_file()


def tracked(repo):
    r = support.run([support.GIT, "ls-files", "-z"], cwd=repo, env=support.clean_env(repo))
    return [p for p in r.stdout.split("\0") if p]


@unittest.skipUnless(PRESENT, "pieces/business is not cloned or has no skeleton yet")
class SkeletonTests(unittest.TestCase):
    def test_the_marker_makes_it_a_crm_container_of_the_business_piece(self):
        info = container.read(BIZ)
        self.assertEqual((info.kind, info.piece, info.scope, info.sealed), ("crm", "pc_business", "pc_business", False))

    def test_every_record_folder_exists_and_holds_no_record(self):
        files = tracked(BIZ)
        for d in DIRS:
            self.assertTrue((BIZ / d / ".gitkeep").is_file(), d)
            self.assertEqual([f for f in files if f.startswith(d + "/") and not f.endswith(".gitkeep")], [], d)

    def test_nothing_but_the_skeleton_is_tracked(self):
        allowed_top = {".bw-container.json", ".gitattributes", ".gitignore", "README.md"} | set(DIRS)
        top = {f.split("/")[0] for f in tracked(BIZ)}
        self.assertEqual(top - allowed_top, set())

    def test_derived_views_are_ignored_and_logs_merge_by_union(self):
        self.assertIn(".derived/", (BIZ / ".gitignore").read_text().splitlines())
        self.assertRegex((BIZ / ".gitattributes").read_text(), r"(?m)^\*\*/\*\.jsonl\s+merge=union$")

    def test_it_validates_and_an_empty_board_builds_from_a_copy(self):
        tmp = Path(support.tempfile.mkdtemp(prefix="bw test ")).resolve()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        copy = tmp / "crm copy"
        for rel in tracked(BIZ):
            (copy / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(BIZ / rel, copy / rel)
        self.assertEqual(records.validate(copy, "crm"), [])
        board = crm.build(copy, people={"jacob", "jake"}).data
        self.assertEqual(sum(len(p["contacts"]) for p in board["pipeline"]), 0)
        self.assertEqual(board["overdue"], {})
        # a session starts in this folder: the generated settings may not be committed (the wall is not installed here)
        self.assertFalse((copy / ".claude").exists())


if __name__ == "__main__":
    unittest.main()
