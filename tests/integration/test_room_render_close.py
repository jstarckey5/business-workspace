"""Spec 07a PR4 (T27 end to end): `eng close` renders the room's what-we-heard document offline, commits it with the room, and
a document that fails the plain-language scan never reaches the repository (and never stops the person saving their work)."""
import io
import json
import re
import unittest

from tests import support, recfix, roomfix, approvefix as fx
from bwlib import close, clock

G = support.git
NOTES = "We need the monthly invoice export.\nNever email the old address.\nWho approves it? We have not decided.\n"


class RenderOnCloseTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = roomfix.ClientWorld(self.tmp, remote=True)
        self.room = self.w.new_room()
        self.addCleanup(clock.set_clock, None)
        self.notes = roomfix.put_input(self.room, 1, NOTES, source="typed")

    def frame(self, statement="A monthly invoice export", **over):
        for n, (kind, text, quote) in enumerate((("need", statement, "monthly invoice export"),
                                                  ("constraint", "Nothing goes to the old address", "Never email the old address"),
                                                  ("open-question", "Who approves the export", "Who approves it?")), 1):
            recfix.put(self.room, "requirement", n, rec={"id": recfix.rid("requirement", n), "created": "2026-11-01",
                                                         "kind": kind, "statement": text, "quote": quote, "source": "typed",
                                                         "source_ref": "%s:%d" % (self.notes, n)})
        frame = {"heading": "What we heard",
                 "assumptions": [{"question": recfix.rid("requirement", 3), "default": "the owner"}]}
        frame.update(over)
        recfix.put(self.room, "frame", 1, **frame)
        roomfix.stamp_frame(self.room)

    def deps(self):
        self.out, self.err = io.StringIO(), io.StringIO()
        self.tty = fx.FakeTty(["a session", "render is next", "nobody touches the registry"])

        def push(repo, branch):
            r = support.run([support.GIT, "push", "-q", str(self.w.origin), "HEAD:refs/heads/%s" % branch], cwd=repo,
                            env=self.w.env)
            return r.returncode == 0, (r.stderr or r.stdout).strip()
        return close.Deps(root=self.w.root, open_tty=lambda: self.tty, push=push, leak=roomfix.NOLEAK, out=self.out,
                          err=self.err, state_dir=self.tmp / "bw state", env=self.w.env, fetch=None, table=lambda: {})

    def doc_dir(self):
        return self.room / "deliverables" / "what-we-heard"

    def test_close_renders_commits_and_pushes_the_document(self):
        self.frame()
        rc = close.run(["--to", str(self.room)], self.deps())
        self.assertEqual(rc, 0, self.err.getvalue())
        self.assertEqual(sorted(p.name for p in self.doc_dir().iterdir()), ["what-we-heard.html", "what-we-heard.md"])
        self.assertIn("rendered deliverables/what-we-heard", self.err.getvalue())
        tracked = G(self.w.sealed, "ls-files", env=self.w.env).stdout.split()
        self.assertIn("%s/deliverables/what-we-heard/what-we-heard.md" % self.room.name, tracked)
        self.assertEqual(G(self.w.sealed, "status", "--porcelain", env=self.w.env).stdout.strip(), "")
        shown = G(self.w.origin, "show", "main:%s/deliverables/what-we-heard/what-we-heard.md" % self.room.name,
                  env=self.w.env).stdout
        self.assertIn("Who approves the export", shown)

    def test_a_new_input_after_the_frame_holds_the_playback_back_but_the_close_still_saves_the_work(self):
        """CR-10 and CR-7: what a client will see blocks; saving never does. The earlier copy is removed, with a Next line."""
        self.frame()
        self.assertEqual(close.run(["--to", str(self.room)], self.deps()), 0)
        self.assertTrue((self.doc_dir() / "what-we-heard.md").is_file())
        roomfix.put_input(self.room, 2, "A late note: also credit notes.\n", source="typed")
        rc = close.run(["--to", str(self.room)], self.deps())
        self.assertEqual(rc, 0, self.err.getvalue())
        self.assertEqual([p.name for p in self.doc_dir().iterdir()] if self.doc_dir().exists() else [], [])
        err = self.err.getvalue()
        self.assertIn("NOT rendered", err)
        self.assertIn("new input", err)
        self.assertIn("Next:", err)
        self.assertEqual(G(self.w.sealed, "status", "--porcelain", env=self.w.env).stdout.strip(), "")

    def test_the_committed_document_has_no_id_no_name_and_no_jargon(self):
        self.frame()
        close.run(["--to", str(self.room)], self.deps())
        for f in self.doc_dir().iterdir():
            text = f.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"\b[a-z]{2}_[0-9a-f]{8}\b")
            self.assertNotIn(self.room.name, text)
            for v in self.w.names.values():
                self.assertNotIn(v, text)

    def test_a_checkpoint_renders_too(self):
        self.frame()
        rc = close.run(["--to", str(self.room), "--checkpoint"], self.deps())
        self.assertEqual(rc, 0, self.err.getvalue())
        self.assertTrue((self.doc_dir() / "what-we-heard.md").is_file())

    def test_a_document_that_fails_the_scan_is_not_written_and_the_close_still_succeeds_with_a_next_line(self):
        self.frame(statement="The requirement is a monthly export")
        rc = close.run(["--to", str(self.room)], self.deps())
        self.assertEqual(rc, 0, self.err.getvalue())
        self.assertFalse(self.doc_dir().exists() and any(self.doc_dir().iterdir()))
        err = self.err.getvalue()
        self.assertIn("NOT rendered", err)
        self.assertIn("Next:", err)
        self.assertNotIn("monthly export", err)                       # the note names the rule, not the text
        tracked = G(self.w.sealed, "ls-files", env=self.w.env).stdout
        self.assertNotIn("what-we-heard", tracked)

    def test_a_stale_document_is_removed_when_the_next_close_finds_jargon(self):
        self.frame()
        close.run(["--to", str(self.room)], self.deps())
        self.assertTrue((self.doc_dir() / "what-we-heard.md").is_file())
        self.frame(statement="The attestation of a monthly export")
        close.run(["--to", str(self.room)], self.deps())
        self.assertFalse((self.doc_dir() / "what-we-heard.md").exists())
        self.assertNotIn("what-we-heard.md", G(self.w.sealed, "ls-files", env=self.w.env).stdout)

    def test_a_room_with_no_requirements_renders_nothing_and_says_nothing_alarming(self):
        rc = close.run(["--to", str(self.room)], self.deps())
        self.assertEqual(rc, 0, self.err.getvalue())
        self.assertFalse((self.room / "deliverables" / "what-we-heard").exists())
        self.assertNotIn("NOT rendered", self.err.getvalue())

    def test_a_symlinked_output_folder_does_not_stop_the_close_or_write_outside_the_room(self):
        import os
        self.frame()
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        os.symlink(elsewhere, self.room / "deliverables" / "what-we-heard")
        rc = close.run(["--to", str(self.room)], self.deps())
        self.assertIn(rc, (0, 3), self.err.getvalue())
        self.assertEqual(list(elsewhere.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
