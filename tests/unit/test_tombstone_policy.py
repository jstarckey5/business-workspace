"""Spec 08a: `brain/tombstones` is written only by the erasure and mark-client verbs at a terminal. A model session that
could write there could plant a tombstone (suppressing a real contact) or delete one. It is write-denied to every profile
but `admin`, and deliberately NOT pinned (an erasure must not force a repin of the control plane)."""
import unittest

from tests import support
from tests.unit.test_policy_generate import PROFILES, env
from bwlib import policy

ROOT = support.ROOT


class TombstonePolicyTests(support.TempCase):
    def test_brain_tombstones_are_write_denied_to_every_session_but_admin(self):
        for name in PROFILES:
            e = env(self.tmp, room="rm_0001" if name == "room" else None)
            w = policy.generate(policy.load_profile(ROOT, name), e)
            denied = str(e.root / "brain" / "tombstones") in w.deny_write
            self.assertEqual(denied, name != "admin", name)
            if denied:
                self.assertIn("Edit(/%s/**)" % (e.root / "brain" / "tombstones"), policy.permission_denies(w), name)

    def test_tombstones_are_write_denied_but_not_pinned(self):
        self.assertNotIn("brain/tombstones", policy.CONTROL_PLANE)
        self.assertIn("brain/tombstones", policy.EXTRA_WRITE_DENY)

    def test_the_tombstone_readme_stays_in_the_open_brain_and_readable(self):
        e = env(self.tmp)
        w = policy.generate(policy.load_profile(ROOT, "free"), e)
        self.assertNotIn(str(e.root / "brain" / "tombstones"), w.deny_read)


if __name__ == "__main__":
    unittest.main()
