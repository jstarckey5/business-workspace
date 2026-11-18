"""The scanner's own source and the machinery it ships must scan clean under the real allowlist: a scanner that flags itself
(the joined-lines reading once matched the rule table in scan.py) blocks every push that carries a merge of that file."""
import subprocess
import unittest
from pathlib import Path

from tests import support
from bwlib import checks, scan


class ScannerSelfTests(support.TempCase):
    def test_every_tracked_file_of_the_machinery_scans_clean(self):
        root = support.ROOT
        names = subprocess.run([support.GIT, "ls-files", "-z", "machinery"], cwd=str(root), capture_output=True).stdout
        entries = []
        for rel in filter(None, names.decode().split("\0")):
            p = Path(root) / rel
            if p.is_file():
                data = p.read_bytes()
                entries.append(scan.Entry(rel, data, len(data)))
        findings = scan.scan_entries(entries, checks.load_allow(root))
        self.assertEqual([(f.path, f.line, f.rule) for f in findings], [])


if __name__ == "__main__":
    unittest.main()
