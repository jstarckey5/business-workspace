import shlex
import unittest

from tests import support
from bwlib import wrapper


class WrapperTests(support.TempCase):
    def test_every_generated_command_survives_shlex_with_spaces_and_quotes(self):
        py = "/opt/py thon/bin/python 3.13"
        root = "/Users/some one/it's a \"repo\""
        text = wrapper.render(py, root)
        exec_lines = [l for l in text.splitlines() if l.startswith("exec ")]
        self.assertEqual(len(exec_lines), 1)
        words = shlex.split(exec_lines[0])
        self.assertEqual(words[0], "exec")
        self.assertEqual(words[1], py)
        self.assertEqual(words[2], "-I")
        self.assertEqual(words[3], root + "/machinery/lib/eng.py")
        self.assertEqual(words[4], "$@")

    def test_wrapper_has_absolute_shebang_and_no_path_lookup(self):
        text = wrapper.render("/p/python", "/r")
        self.assertTrue(text.startswith("#!/bin/bash\n"))
        self.assertNotIn("env ", text)

    def test_rejects_relative_paths(self):
        with self.assertRaises(ValueError):
            wrapper.render("python3", "/r")
        with self.assertRaises(ValueError):
            wrapper.render("/p", "relative")

    def test_rejects_newlines_in_paths(self):
        with self.assertRaises(ValueError):
            wrapper.render("/p/py\nthon", "/r")

    def test_write_is_executable_and_idempotent(self):
        target = self.tmp / "bin dir" / "eng"
        wrapper.write(target, support.PYTHON, str(support.ROOT))
        first = target.read_bytes()
        mode = target.stat().st_mode & 0o777
        self.assertEqual(mode, 0o755)
        wrapper.write(target, support.PYTHON, str(support.ROOT))
        self.assertEqual(first, target.read_bytes())

    def test_wrapper_works_with_empty_path(self):
        target = self.tmp / "bin dir" / "eng"
        wrapper.write(target, support.PYTHON, str(support.ROOT))
        env = dict(self.env, PATH="")
        r = support.run([target, "--version"], env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("business-workspace", r.stdout)


if __name__ == "__main__":
    unittest.main()
