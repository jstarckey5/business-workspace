"""The real tests/slow-tests.json stays honest: valid, and every listed id still exists (spec: cheaper test runs)."""
import unittest

from tests import support
from bwlib import runner


class RealSlowListTests(unittest.TestCase):
    def test_the_slow_list_loads(self):
        self.assertIsInstance(runner.load_slow(support.ROOT), list)

    def test_every_listed_id_exists(self):
        problems = runner.slow_list_problems(support.ROOT, ("unit", "integration"))
        self.assertEqual(problems, [])

    def test_the_list_has_no_duplicates(self):
        ids = runner.load_slow(support.ROOT)
        self.assertEqual(len(ids), len(set(ids)))

    def test_the_list_is_sorted_so_diffs_stay_small(self):
        ids = runner.load_slow(support.ROOT)
        self.assertEqual(ids, sorted(ids))


if __name__ == "__main__":
    unittest.main()
