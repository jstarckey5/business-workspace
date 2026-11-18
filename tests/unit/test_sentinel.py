"""Spec 04b: the sandbox sentinel (DESIGN 2.6 layer 2; ADR 0005). A hard-coded file in the per-machine config
directory that every model profile denies; a verb that cannot read it refuses. Fail closed: only a successful read
of a non-empty, regular, recognisable file proceeds.

Accident protection plus two-developer review (CR-20): the check keeps what still holds (a failed or malformed read refuses), and
is meaningful as a boundary only under `enforce: os`; under `rules` a session's own shell can read the file."""
import os
import unittest

from tests import support
from bwlib import paths, sentinel


class CheckTests(support.TempCase):
    def make(self, text=None):
        d = self.tmp / "bw config"
        d.mkdir(parents=True, exist_ok=True)
        f = d / sentinel.NAME
        if text is not None:
            f.write_text(text)
        return f

    def test_a_readable_recognisable_sentinel_proceeds(self):
        f = self.make(sentinel.HEADER + " 0123456789abcdef\n")
        ok, code, msg = sentinel.check(f)
        self.assertTrue(ok)
        self.assertEqual(code, sentinel.EXIT_OK)

    def test_an_unreadable_sentinel_means_sandboxed_and_refuses(self):
        f = self.make(sentinel.HEADER + " 0123456789abcdef\n")
        os.chmod(f, 0)
        self.addCleanup(os.chmod, f, 0o600)
        ok, code, msg = sentinel.check(f)
        self.assertFalse(ok)
        self.assertEqual(code, sentinel.EXIT_SANDBOXED)
        self.assertIn("sandbox", msg.lower())
        self.assertIn("Next:", msg)

    def test_every_other_failure_is_cannot_tell_and_also_refuses(self):
        cases = {"missing": None, "empty": "", "not ours": "just some text\n", "no body": sentinel.HEADER + "\n"}
        for name, text in cases.items():
            f = self.make(text)
            if text is None and f.exists():
                f.unlink()
            ok, code, msg = sentinel.check(f)
            self.assertFalse(ok, name)
            self.assertEqual(code, sentinel.EXIT_UNSURE, name)
            self.assertIn("Next:", msg, name)

    def test_a_directory_and_a_symlink_are_cannot_tell(self):
        d = self.tmp / "bw config"
        d.mkdir(parents=True)
        (d / sentinel.NAME).mkdir()
        self.assertEqual(sentinel.check(d / sentinel.NAME)[1], sentinel.EXIT_UNSURE)
        (d / sentinel.NAME).rmdir()
        real = d / "real"
        real.write_text(sentinel.HEADER + " abc\n")
        (d / sentinel.NAME).symlink_to(real)
        self.assertEqual(sentinel.check(d / sentinel.NAME)[1], sentinel.EXIT_UNSURE)

    def test_the_message_never_contains_the_file_content(self):
        f = self.make(sentinel.HEADER + " SECRETBODYSECRET\n")
        os.chmod(f, 0)
        self.addCleanup(os.chmod, f, 0o600)
        self.assertNotIn("SECRETBODYSECRET", sentinel.check(f)[2])
        os.chmod(f, 0o600)
        self.assertNotIn("SECRETBODYSECRET", sentinel.check(f)[2])


class EnsureTests(support.TempCase):
    def test_ensure_creates_a_private_file_once_and_never_overwrites_it(self):
        d = self.tmp / "bw config"
        f = sentinel.ensure(d)
        self.assertEqual(f, d / sentinel.NAME)
        self.assertEqual(os.stat(f).st_mode & 0o777, 0o600)
        first = f.read_text()
        self.assertTrue(first.startswith(sentinel.HEADER + " "))
        self.assertGreater(len(first.split()[1]), 16)
        sentinel.ensure(d)
        self.assertEqual(f.read_text(), first)
        self.assertTrue(sentinel.check(f)[0])

    def test_ensure_refuses_a_symlink_in_the_way(self):
        d = self.tmp / "bw config"
        d.mkdir()
        (d / sentinel.NAME).symlink_to(self.tmp / "elsewhere")
        with self.assertRaises(sentinel.SentinelError):
            sentinel.ensure(d)


class HardCodedPathTests(support.TempCase):
    def test_the_default_path_is_the_sentinel_in_the_config_dir_and_nothing_else_chooses_it(self):
        old = os.environ.get("BW_CONFIG_DIR")
        os.environ["BW_CONFIG_DIR"] = str(self.tmp / "some cfg")
        try:
            self.assertEqual(sentinel.default_path(), paths.config_dir() / sentinel.NAME)
        finally:
            if old is None:
                del os.environ["BW_CONFIG_DIR"]
            else:
                os.environ["BW_CONFIG_DIR"] = old

    def test_the_module_reads_no_flag_of_its_own(self):
        import inspect
        self.assertNotIn("os.environ", inspect.getsource(sentinel))  # the path is paths.config_dir()/NAME only


if __name__ == "__main__":
    unittest.main()
