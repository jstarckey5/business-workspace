"""Spec 05a: the context index is regenerated at every `eng open` (the launcher's own flow, real git, an injected exec) and by
`eng index ctx`; a failure to compile never stops a person opening a room, and the shop then has no index (fail closed)."""
import json
import os
import subprocess
import sys
import unittest

from tests import support
from tests.openfix import OpenWorld
from bwlib import ctxcards, ctxindex, ctxshop


class OpenBase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = OpenWorld(self.tmp)

    def index_of(self, base, cls):
        return ctxshop.load_index_file(base.joinpath(*ctxcards.INDEX_DIRS[cls], ctxcards.index_name(cls)), expect_class=cls)


class OpenCompilesTests(OpenBase):
    def test_opening_a_room_builds_that_rooms_index_and_no_other(self):
        rc = self.w.open([], answers=["Canary Co 1"], fetch=lambda r: None)
        self.assertEqual(rc, 0, self.w.err.getvalue())
        idx = self.index_of(self.w.room(1), "room")
        self.assertEqual(idx.universe, "rm_0001")
        self.assertFalse((self.w.room(2) / ".derived" / "ctx-room.json").exists())

    def test_opening_free_builds_the_open_index_at_the_workspace_root(self):
        rc = self.w.open(["--free"], fetch=lambda r: None)
        self.assertEqual(rc, 0, self.w.err.getvalue())
        idx = self.index_of(self.w.c.root, "free")
        self.assertEqual(idx.universe, "workspace")
        self.assertTrue(all(not c["sealed"] for c in idx.cards.values()))

    def test_the_index_is_rebuilt_at_every_open(self):
        self.w.open(["Canary Co 1"], fetch=lambda r: None)
        p = self.w.room(1) / ".derived" / "ctx-room.json"
        before = p.read_text()
        p.write_text("{stale")
        self.w.executed.clear()
        self.w.open(["Canary Co 1"], fetch=lambda r: None)
        self.assertEqual(p.read_text(), before)

    def test_a_compile_failure_does_not_stop_the_open_and_is_reported_with_a_next_line(self):
        def boom(*a, **kw):
            raise ctxindex.CompileError("a container could not be read")
        real = ctxindex.refresh
        ctxindex.refresh = boom
        try:
            rc = self.w.open(["Canary Co 1"], fetch=lambda r: None)
        finally:
            ctxindex.refresh = real
        self.assertEqual(rc, 0, self.w.err.getvalue())
        self.assertEqual(len(self.w.executed), 1)
        self.assertIn("Next: eng index ctx", self.w.err.getvalue())

    def test_an_unexpected_error_in_the_compile_is_reported_by_type_only(self):
        def boom(*a, **kw):
            raise KeyError("zx-secret-in-a-message")
        real = ctxindex.refresh
        ctxindex.refresh = boom
        try:
            rc = self.w.open(["Canary Co 1"], fetch=lambda r: None)
        finally:
            ctxindex.refresh = real
        self.assertEqual(rc, 0)
        self.assertIn("KeyError", self.w.err.getvalue())
        self.assertNotIn("zx-secret", self.w.err.getvalue())


class EngIndexCtxTests(OpenBase):
    def eng(self, *args, cwd=None):
        return subprocess.run([sys.executable, "-I", str(self.w.c.root / "machinery" / "lib" / "eng.py"), *args],
                              cwd=str(cwd or self.w.c.root), env=self.w.env, capture_output=True, text=True, timeout=120)

    def test_it_compiles_the_class_of_the_folder_it_is_run_in_or_given(self):
        r = self.eng("index", "ctx", cwd=self.w.room(2))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("(room)", r.stdout)
        self.assertEqual(self.index_of(self.w.room(2), "room").universe, "rm_0002")
        r = self.eng("index", "ctx", str(self.w.c.business))
        self.assertEqual(r.returncode, 1)        # the canary CRM has no container marker: a refusal, not a guess
        self.assertIn("Next:", r.stderr)
        r = self.eng("index", "ctx")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("(free)", r.stdout)

    def test_it_refuses_odd_arguments_and_a_folder_that_is_not_a_container(self):
        for args in (["--index", "x"], ["a", "b"], ["-x"]):
            r = self.eng("index", "ctx", *args)
            self.assertEqual(r.returncode, 2, args)
            self.assertEqual(r.stdout, "")
        other = self.tmp / "not a container"
        other.mkdir()
        r = self.eng("index", "ctx", str(other))
        self.assertEqual(r.returncode, 1)
        self.assertIn("Next:", r.stderr)


if __name__ == "__main__":
    unittest.main()
