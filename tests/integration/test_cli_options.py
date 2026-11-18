"""Spec 07b end to end through the real `eng` entry point in a scratch workspace: `eng intake --snapshot`, `eng intake --findings`
and the refusals around them. Synthetic data only; no network, no model."""
import json
import unittest

from tests import recfix
from tests.integration.test_cli_status_intake import World
from bwlib import sentinel

PAGE = "<html><body><p>Plans start at 20 a month per team.</p></body></html>"


# `eng intake --snapshot` is terminal-only (sentinel and agent ancestry, as `eng approve`). These tests run the real entry point
# in a child process with ONLY the guard replaced, because they are themselves run under an agent session, which the real ancestry
# check would refuse, and there is no /dev/tty here; the guard is tested below (a missing sentinel) and in test_approve_guard, the
# typed challenge in test_snapshot_confirm.
HUMAN = ("import sys; sys.path[:0] = [%r, %r]; sys.dont_write_bytecode = True\n"
         "from bwlib import approve, cli\napprove._guard = lambda deps: None\napprove.confirm_snapshot = lambda *a: (None, None)\n"
         "sys.exit(cli.main(sys.argv[1:]))")


class OptionsCliTests(World):
    def human(self, *args, cwd=None):
        from tests import support
        code = HUMAN % (str(self.root / "machinery" / "lib"), str(self.root / "machinery" / "vendor"))
        return support.run([support.PYTHON, "-I", "-c", code, *args], cwd=cwd or self.root, env=self.env)

    def room(self):
        return self.rooms["rm_aaaa"]

    def save(self, name, text):
        p = self.tmp / name
        p.write_text(text)
        return p

    def test_snapshot_files_a_saved_page_with_its_url_and_says_what_to_do_next(self):
        r = self.human("intake", "--snapshot", "https://vendor.invalid/pricing", str(self.save("page.html", PAGE)), cwd=self.room())
        self.assertEqual(r.returncode, 0, self.out(r))
        self.assertRegex(r.stdout, r"filed snapshot in_[0-9a-f]{8} ")
        self.assertIn("Next:", r.stdout)
        (rec,) = [json.loads(p.read_text()) for p in (self.room() / "inputs" / "provenance").glob("in_*.json")]
        self.assertEqual((rec["kind"], rec["captured"], rec["source_url"]), ("snapshot", "human", "https://vendor.invalid/pricing"))

    def test_snapshot_is_terminal_only_and_refuses_without_the_sentinel_and_files_nothing(self):
        """Found in review: a session could write a page that contains any quote and file it as human-captured."""
        r = self.eng("intake", "--snapshot", "https://vendor.invalid/pricing", str(self.save("page.html", PAGE)), cwd=self.room())
        self.assertEqual(r.returncode, sentinel.EXIT_UNSURE, self.out(r))      # no sentinel in this scratch config: refused
        self.assertIn("REFUSED", self.out(r))
        self.assertFalse((self.room() / "inputs").exists() and list((self.room() / "inputs").glob("in_*")))
        # the other intake forms stay open to a session (they are typed or plain files, never evidence of a page)
        r = self.eng("intake", str(self.save("notes.md", "We need the monthly export.\n")), cwd=self.room())
        self.assertEqual(r.returncode, 0, self.out(r))

    def test_snapshot_refuses_a_page_that_names_another_clients_alias(self):
        r = self.human("intake", "--snapshot", "https://vendor.invalid/p", str(self.save("p.html", "this belongs to Example Co")),
                     cwd=self.room())
        self.assertEqual(r.returncode, 1, self.out(r))
        self.assertIn("another room", self.out(r))
        self.assertNotIn("Example Co", self.out(r))
        self.assertFalse((self.room() / "inputs").exists() and list((self.room() / "inputs").glob("in_*")))

    def test_snapshot_refuses_a_bad_url_and_the_wrong_number_of_arguments(self):
        f = str(self.save("p.html", PAGE))
        for args in (("--snapshot", "http://vendor.invalid/p", f), ("--snapshot", "https://vendor.invalid/p?x=1", f)):
            r = self.human("intake", *args, cwd=self.room())
            self.assertEqual(r.returncode, 1, self.out(r))
            self.assertIn("Next:", self.out(r))
        for args in (("--snapshot", f), ("--snapshot",), ("--snapshot", "https://vendor.invalid/p", f, f), ("--findings",),
                     ("--snapshot", "--findings", f), ("--paste", "--snapshot", "https://vendor.invalid/p")):
            r = self.human("intake", *args, cwd=self.room())
            self.assertEqual(r.returncode, 2, (args, self.out(r)))
            self.assertIn("usage:", r.stderr)

    def test_findings_import_claims_and_never_make_them_class_a(self):
        doc = {"claims": [{"statement": "The vendor charges 20 a month", "source_type": "opened-page",
                           "source_url": "https://vendor.invalid/pricing", "quote": "Plans start at 20", "retrieved": "2026-11-10"}]}
        r = self.eng("intake", "--findings", str(self.save("f.json", json.dumps(doc))), cwd=self.room())
        self.assertEqual(r.returncode, 0, self.out(r))
        self.assertRegex(r.stdout, r"imported 1 claim\(s\): sc_[0-9a-f]{8}")
        (p,) = (self.room() / "records" / "claims").glob("sc_*.json")
        self.assertNotIn("class", json.loads(p.read_text()))
        self.assertNotIn("snapshot", json.loads(p.read_text()))

    def test_findings_refuse_a_yaml_tag_a_snapshot_field_and_write_nothing(self):
        for raw in ("!!python/object/apply:os.system ['true']",
                    json.dumps({"claims": [{"statement": "x", "source_type": "recall", "snapshot": "in_00000001"}]})):
            r = self.eng("intake", "--findings", str(self.save("f.json", raw)), cwd=self.room())
            self.assertEqual(r.returncode, 1, self.out(r))
            self.assertIn("Next:", self.out(r))
        self.assertEqual(list((self.room() / "records" / "claims").glob("sc_*.json")) if (self.room() / "records" / "claims").exists() else [], [])

    def test_the_plain_forms_are_unchanged(self):
        r = self.eng("intake", str(self.save("notes.md", "We need the monthly export.\n")), cwd=self.room())
        self.assertEqual(r.returncode, 0, self.out(r))
        self.assertRegex(r.stdout, r"^filed as in_[0-9a-f]{8} ")

    def test_a_crm_folder_takes_neither_form(self):
        f = str(self.save("p.html", PAGE))
        r = self.human("intake", "--snapshot", "https://vendor.invalid/p", f, cwd=self.biz)
        self.assertEqual(r.returncode, 1, self.out(r))
        r = self.eng("intake", "--findings", f, cwd=self.biz)
        self.assertEqual(r.returncode, 1, self.out(r))


if __name__ == "__main__":
    unittest.main()
