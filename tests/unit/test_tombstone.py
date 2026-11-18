"""Spec 08a: the tombstone and its per-machine salt (DESIGN 8.2). A tombstone holds a SALTED HASH only; the salt is a
per-machine secret OUTSIDE every repository (a salt kept in a repo makes a dictionary attack trivial). Nothing here
is a name, an address or a message pointer in the clear."""
import json
import os
import re
import stat
import unittest
from pathlib import Path

from tests import support
from bwlib import tombstone

DIGEST = re.compile(r"hmac-sha256:[0-9a-f]{64}")


class SaltTests(support.TempCase):
    def cfg(self):
        return self.tmp / "bw config"

    def test_the_salt_is_created_once_mode_600_in_the_config_directory_and_never_overwritten(self):
        s = tombstone.ensure_salt(self.cfg())
        f = self.cfg() / tombstone.SALT_NAME
        self.assertEqual(len(s), 32)
        self.assertEqual(stat.S_IMODE(os.lstat(f).st_mode), 0o600)
        self.assertEqual(tombstone.ensure_salt(self.cfg()), s)
        self.assertEqual(tombstone.read_salt(self.cfg()), s)

    def test_the_salt_is_random_per_machine(self):
        a = tombstone.ensure_salt(self.tmp / "machine a")
        b = tombstone.ensure_salt(self.tmp / "machine b")
        self.assertNotEqual(a, b)

    def test_read_salt_is_none_when_there_is_none_and_it_never_creates_one(self):
        self.assertIsNone(tombstone.read_salt(self.cfg()))
        self.assertFalse(self.cfg().exists())

    def test_a_symlink_in_its_place_is_refused(self):
        self.cfg().mkdir()
        os.symlink(self.tmp / "elsewhere", self.cfg() / tombstone.SALT_NAME)
        with self.assertRaises(tombstone.TombstoneError):
            tombstone.ensure_salt(self.cfg())
        with self.assertRaises(tombstone.TombstoneError):
            tombstone.read_salt(self.cfg())

    def test_a_salt_that_others_can_read_is_not_a_secret_and_is_refused(self):
        tombstone.ensure_salt(self.cfg())
        f = self.cfg() / tombstone.SALT_NAME
        os.chmod(f, 0o644)
        with self.assertRaises(tombstone.TombstoneError) as cm:
            tombstone.read_salt(self.cfg())
        self.assertIn("Next: chmod 600", str(cm.exception))

    def test_a_short_or_malformed_salt_is_refused(self):
        self.cfg().mkdir()
        f = self.cfg() / tombstone.SALT_NAME
        f.write_text("tiny\n")
        os.chmod(f, 0o600)
        with self.assertRaises(tombstone.TombstoneError):
            tombstone.read_salt(self.cfg())

    def test_the_salt_lives_in_the_config_directory_which_is_never_inside_a_repository(self):
        support.init_repo(self.tmp / "work space" / "repo", self.env)
        tombstone.ensure_salt(self.cfg())
        p = Path(os.path.realpath(self.cfg() / tombstone.SALT_NAME))
        self.assertFalse([a for a in p.parents if (a / ".git").exists()])


class DigestTests(unittest.TestCase):
    SALT = bytes(range(32))

    def test_format_and_the_value_is_not_in_it(self):
        d = tombstone.digest(self.SALT, "name", "Sam Prospect")
        self.assertRegex(d, r"^hmac-sha256:[0-9a-f]{64}$")
        self.assertNotIn("sam", d.lower().replace("hmac-sha256", ""))

    def test_deterministic_for_one_salt_and_different_for_another(self):
        a = tombstone.digest(self.SALT, "name", "Sam Prospect")
        self.assertEqual(a, tombstone.digest(self.SALT, "name", "Sam Prospect"))
        self.assertNotEqual(a, tombstone.digest(bytes(32), "name", "Sam Prospect"))

    def test_the_kind_separates_digests_of_the_same_text(self):
        self.assertNotEqual(tombstone.digest(self.SALT, "name", "x@y.invalid"),
                            tombstone.digest(self.SALT, "address", "x@y.invalid"))

    def test_names_are_normalised_case_width_and_spacing(self):
        base = tombstone.digest(self.SALT, "name", "Sam Prospect")
        for variant in ("sam prospect", "  SAM   Prospect ", "Ｓam Prospect"):
            self.assertEqual(tombstone.digest(self.SALT, "name", variant), base, variant)

    def test_addresses_are_lowercased_and_trimmed(self):
        self.assertEqual(tombstone.digest(self.SALT, "address", " Sam.P@Prospect.INVALID "),
                         tombstone.digest(self.SALT, "address", "sam.p@prospect.invalid"))

    def test_an_unknown_kind_and_an_empty_value_are_refused(self):
        with self.assertRaises(tombstone.TombstoneError):
            tombstone.digest(self.SALT, "color", "x")
        with self.assertRaises(tombstone.TombstoneError):
            tombstone.digest(self.SALT, "name", "   ")

    def test_a_weak_salt_is_refused(self):
        with self.assertRaises(tombstone.TombstoneError):
            tombstone.digest(b"short", "name", "x")

    def test_salt_id_identifies_the_salt_without_revealing_it(self):
        sid = tombstone.salt_id(self.SALT)
        self.assertRegex(sid, r"^[0-9a-f]{8}$")
        self.assertNotEqual(sid, tombstone.salt_id(bytes(32)))
        self.assertNotIn(self.SALT.hex(), sid)


class FileTests(support.TempCase):
    SALT = bytes(range(32))

    def setUp(self):
        super().setUp()
        self.root = self.tmp / "work space" / "main"
        (self.root / "brain" / "tombstones").mkdir(parents=True)
        (self.root / "brain" / "tombstones" / "README.md").write_text("# brain/tombstones\n")

    def write(self, **kw):
        args = dict(kind="contact", subject="ct_5a02e7c1", digests=[tombstone.digest(self.SALT, "name", "Sam Prospect")],
                    salt=self.SALT, person="jacob")
        args.update(kw)
        return tombstone.write(self.root, **args)

    def test_a_tombstone_file_holds_ids_digests_and_the_salt_id_only(self):
        p = self.write()
        self.assertRegex(p.name, r"^ts_[0-9a-f]{8}\.json$")
        rec = json.loads(p.read_text())
        self.assertEqual(sorted(rec), ["created", "digests", "id", "kind", "person", "salt_id", "subject"])
        self.assertEqual((rec["kind"], rec["subject"], rec["person"]), ("contact", "ct_5a02e7c1", "jacob"))
        self.assertEqual(rec["salt_id"], tombstone.salt_id(self.SALT))
        self.assertNotIn("Sam", p.read_text())
        self.assertNotIn(self.SALT.hex(), p.read_text())
        self.assertEqual(stat.S_IMODE(os.lstat(p).st_mode) & 0o022, 0)

    def test_ids_do_not_collide_and_each_write_is_its_own_file(self):
        a, b = self.write(), self.write()
        self.assertNotEqual(a, b)
        self.assertEqual(len(tombstone.load_all(self.root)), 2)

    def test_load_all_skips_the_readme_and_validates_the_rest(self):
        self.write()
        (self.root / "brain" / "tombstones" / "ts_00000001.json").write_text(json.dumps({"id": "ts_00000001"}))
        recs, problems = tombstone.load_all(self.root)
        self.assertEqual(len(recs), 1)
        self.assertEqual(len(problems), 1)
        self.assertIn("ts_00000001.json", problems[0])

    def test_a_bad_kind_subject_digest_or_person_is_refused_before_anything_is_written(self):
        for kw in (dict(kind="room"), dict(subject="not-an-id"), dict(digests=["plain text"]), dict(digests=[]),
                   dict(person="NOT A PERSON")):
            with self.assertRaises(tombstone.TombstoneError, msg=str(kw)):
                self.write(**kw)
        self.assertEqual(tombstone.load_all(self.root)[0], [])

    def test_a_contact_tombstone_records_what_the_erased_contact_was(self):
        for sup in ("none", "unsubscribe", "do-not-contact"):
            rec = json.loads(self.write(suppression=sup).read_text())
            self.assertEqual(rec["suppression"], sup)
        self.assertNotIn("suppression", json.loads(self.write().read_text()))        # nothing is written when none is given

    def test_a_bad_suppression_or_one_on_a_thread_tombstone_is_refused_before_anything_is_written(self):
        before = len(tombstone.load_all(self.root)[0])
        with self.assertRaises(tombstone.TombstoneError):
            self.write(suppression="maybe")
        with self.assertRaises(tombstone.TombstoneError):
            self.write(kind="thread", subject="ix_c3408ae5", suppression="none")
        self.assertEqual(len(tombstone.load_all(self.root)[0]), before)

    def test_existing_finds_the_tombstones_of_this_salt_for_one_subject_only(self):
        mine = self.write()
        self.write(subject="ct_0000beef")
        self.write(salt=bytes(32), subject="ct_5a02e7c1")                              # another machine's, same subject
        self.assertEqual(tombstone.existing(self.root, self.SALT, "ct_5a02e7c1"), [mine.stem])
        self.assertEqual(tombstone.existing(self.root, self.SALT, "ct_ffffffff"), [])

    def test_a_thread_tombstone_names_an_interaction(self):
        p = self.write(kind="thread", subject="ix_c3408ae5", digests=[tombstone.digest(self.SALT, "thread", "<id@x.invalid>")])
        self.assertEqual(json.loads(p.read_text())["kind"], "thread")

    def test_a_linked_tombstone_folder_is_refused_and_nothing_is_written_through_it(self):
        d = self.root / "brain" / "tombstones"
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        (d / "README.md").unlink()
        d.rmdir()
        os.symlink(elsewhere, d)
        with self.assertRaises(tombstone.TombstoneError):
            self.write()
        self.assertEqual(list(elsewhere.iterdir()), [])

    def test_a_symlinked_tombstone_file_is_a_problem_never_followed(self):
        d = self.root / "brain" / "tombstones"
        real = self.tmp / "real.json"
        real.write_text(json.dumps({"id": "ts_00000002"}))
        os.symlink(real, d / "ts_00000002.json")
        recs, problems = tombstone.load_all(self.root)
        self.assertEqual((recs, len(problems)), ([], 1))


class HitsTests(FileTests):
    def test_the_same_salt_finds_the_tombstone_by_value(self):
        self.write(digests=[tombstone.digest(self.SALT, "name", "Sam Prospect"),
                            tombstone.digest(self.SALT, "address", "sam@prospect.invalid")])
        self.assertEqual(len(tombstone.hits(self.root, self.SALT, "name", "  sam PROSPECT")), 1)
        self.assertEqual(len(tombstone.hits(self.root, self.SALT, "address", "SAM@prospect.invalid")), 1)
        self.assertEqual(tombstone.hits(self.root, self.SALT, "name", "Someone Else"), [])
        self.assertEqual(tombstone.hits(self.root, self.SALT, "thread", "sam@prospect.invalid"), [])

    def test_another_machines_salt_finds_nothing_a_documented_limit_of_a_per_machine_salt(self):
        """The salt is per machine, so a tombstone is only recognisable on the machine that made it (or one that was
        given the same salt by hand). The status block reports this as a design finding."""
        self.write()
        other = bytes(32)
        self.assertEqual(tombstone.hits(self.root, other, "name", "Sam Prospect"), [])
        self.assertEqual(tombstone.foreign(self.root, other), 1)
        self.assertEqual(tombstone.foreign(self.root, self.SALT), 0)


if __name__ == "__main__":
    unittest.main()
