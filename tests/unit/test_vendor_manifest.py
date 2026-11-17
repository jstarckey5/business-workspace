import hashlib
import unittest

from tests import support
from bwlib import vendorsums


class ManifestTests(support.TempCase):
    def test_repo_manifest_matches_vendored_files(self):
        self.assertEqual(vendorsums.check(support.ROOT), [])

    def test_compute_lists_every_vendored_python_file_sorted(self):
        (self.tmp / "machinery" / "vendor").mkdir(parents=True)
        (self.tmp / "machinery" / "vendor" / "b.py").write_text("b\n")
        (self.tmp / "machinery" / "vendor" / "a.py").write_text("a\n")
        (self.tmp / "machinery" / "vendor" / "README.md").write_text("ignored\n")
        text = vendorsums.compute(self.tmp)
        self.assertEqual([l.split("  ")[1] for l in text.splitlines()], ["a.py", "b.py"])
        self.assertIn(hashlib.sha256(b"a\n").hexdigest(), text)

    def test_tamper_missing_and_extra_detected(self):
        v = self.tmp / "machinery" / "vendor"
        v.mkdir(parents=True)
        (v / "a.py").write_text("a\n")
        vendorsums.write(self.tmp)
        self.assertEqual(vendorsums.check(self.tmp), [])
        (v / "a.py").write_text("a tampered\n")
        self.assertEqual(len(vendorsums.check(self.tmp)), 1)
        (v / "a.py").write_text("a\n")
        (v / "extra.py").write_text("x\n")
        self.assertEqual(len(vendorsums.check(self.tmp)), 1)
        (v / "extra.py").unlink()
        (v / "a.py").unlink()
        self.assertEqual(len(vendorsums.check(self.tmp)), 1)

    def test_missing_manifest_is_a_problem(self):
        (self.tmp / "machinery" / "vendor").mkdir(parents=True)
        self.assertEqual(len(vendorsums.check(self.tmp)), 1)


if __name__ == "__main__":
    unittest.main()
