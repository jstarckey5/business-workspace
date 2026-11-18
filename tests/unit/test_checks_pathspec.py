"""Spec 04b + 07a merge: `checks.staged_entries` / `leak_findings` limit the scan to one path or a LIST of paths, so
`eng close` scans exactly what it commits: the room folder AND the room's registry entry (and not whatever else a person
staged elsewhere)."""
import unittest

from tests import support
from bwlib import checks

G = support.git


class PathspecTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.env = support.clean_env(self.tmp)
        self.repo = support.init_repo(self.tmp / "repo", self.env)
        (self.repo / "room").mkdir()
        (self.repo / "registry").mkdir()
        (self.repo / "other").mkdir()
        (self.repo / "room" / "a.txt").write_text("a")
        (self.repo / "registry" / "r.txt").write_text("r")
        (self.repo / "other" / "o.txt").write_text("o")
        G(self.repo, "add", "-A", env=self.env)

    def paths(self, pathspec):
        return sorted(e.path for e in checks.staged_entries(self.repo, 1000, git=support.GIT, pathspec=pathspec))

    def test_no_pathspec_is_every_staged_path(self):
        self.assertEqual(self.paths(None), ["other/o.txt", "registry/r.txt", "room/a.txt"])

    def test_a_single_path(self):
        self.assertEqual(self.paths("room"), ["room/a.txt"])

    def test_a_list_of_paths_covers_the_folder_and_the_registry_entry_but_not_the_rest(self):
        self.assertEqual(self.paths(["room", "registry/r.txt"]), ["registry/r.txt", "room/a.txt"])

    def test_an_empty_list_means_no_limit_not_a_scan_of_nothing_that_passes(self):
        # an empty list is falsy like None: the scan is of everything staged (fail toward scanning more)
        self.assertEqual(self.paths([]), ["other/o.txt", "registry/r.txt", "room/a.txt"])


if __name__ == "__main__":
    unittest.main()
