"""W3: CONTEXT.md is deterministic, within 6,000 characters, and holds no client name, count or status.

Identifiers come through a provider seam (the scanner's source: the sealed registry as the human); no test here reads a
real registry. Synthetic names only."""
import json
import os
import random
import unittest

from tests import brainfix, support
from bwlib import contextmd

PIECES = [
    {"id": "pc_outreach", "kind": "open", "path": "pieces/outreach", "repo": "bw-outreach", "owner": "jstarckey5",
     "seal": False, "pending": True},
    {"id": "pc_clients", "kind": "sealed-repo", "path": "pieces/clients", "repo": "bw-clients", "owner": "jstarckey5",
     "seal": True, "pending": False},
    {"id": "pc_business", "kind": "open", "path": "pieces/business", "repo": "bw-business", "owner": "jstarckey5",
     "seal": False, "pending": False},
]
NAMES = ["Example Co", "example", "zx-canary-91", "example.invalid", "Prospect Ltd"]


class GenerateTests(unittest.TestCase):
    def test_deterministic_and_order_independent(self):
        a = contextmd.generate(PIECES)
        self.assertEqual(a, contextmd.generate(PIECES))
        for seed in range(5):
            shuffled = list(PIECES)
            random.Random(seed).shuffle(shuffled)
            self.assertEqual(contextmd.generate(shuffled), a)

    def test_within_budget_with_room_to_spare(self):
        text = contextmd.generate(PIECES)
        self.assertLessEqual(len(text), contextmd.MAX_CHARS)
        self.assertLessEqual(len(text), 4500, "keep CONTEXT.md short: it is read at every root start")

    def test_it_lists_no_pieces_the_piece_map_lives_in_agents_md(self):
        """CR-25: one piece map, not two. The registry no longer shapes this file (a new piece changes AGENTS.md only)."""
        text = contextmd.generate(PIECES)
        self.assertNotIn("`pc_", text)
        self.assertNotIn("## Pieces", text)
        self.assertIn("piece map", text)
        self.assertIn("`AGENTS.md`", text)
        lab = {"id": "pc_lab", "kind": "open", "path": "pieces/lab", "repo": "bw-lab", "owner": "jstarckey5", "seal": False,
               "pending": True}
        self.assertEqual(contextmd.generate(PIECES + [lab]), text)

    def test_pending_flag_and_other_state_do_not_change_the_text(self):
        flipped = [dict(p, pending=not p.get("pending", False)) for p in PIECES]
        self.assertEqual(contextmd.generate(flipped), contextmd.generate(PIECES))

    def test_nothing_about_rooms_clients_or_activity_can_enter_through_the_input(self):
        hostile = [dict(p, rooms=["rm_7f3a", "rm_9e21"], clients=NAMES, status="3 overdue", note="Example Co") for p in PIECES]
        text = contextmd.generate(hostile)
        self.assertEqual(text, contextmd.generate(PIECES))
        for n in NAMES:
            self.assertNotIn(n.lower(), text.lower())

    def test_static_text_has_no_status_headline_or_counts(self):
        text = contextmd.generate(PIECES)
        self.assertEqual(contextmd.check(text, identifiers=lambda: []), [])
        for phrase in ("as of", "overdue", "behind", "unpushed"):
            self.assertNotIn(phrase, text.lower())

    def test_it_frames_the_repo_as_the_whole_business_with_client_rooms_as_the_sealed_case(self):
        text = contextmd.generate(PIECES)
        self.assertIn("This repo is the whole business.", text)
        self.assertIn("open working context with no wall", text)
        self.assertIn("Client rooms (`pieces/clients/<room>`) are the one special, sealed case", text)
        self.assertIn("Context shopping (`ctx`) is for every tab", text)
        self.assertNotIn("the sealed repo, personal data and credentials are unreadable", text)

    def test_it_does_not_say_the_other_operator_approves_lessons_or_notes(self):
        """The owner removed that approval (handoff item 5): only `eng approve` needs a second person."""
        text = contextmd.generate(PIECES)
        self.assertNotIn("other operator", text)
        self.assertIn("`eng approve`", text)
        self.assertNotIn("read-only to every model session", text)

    def test_it_says_it_is_generated(self):
        self.assertIn("generated", contextmd.generate(PIECES).splitlines()[0].lower())


class CheckTests(unittest.TestCase):
    def good(self):
        return contextmd.generate(PIECES)

    def codes(self, text, ids=lambda: []):
        return [i.code for i in contextmd.check(text, identifiers=ids)]

    def test_clean(self):
        self.assertEqual(self.codes(self.good()), [])

    def test_over_budget(self):
        self.assertIn("budget", self.codes(self.good() + "x" * 6000))

    def test_client_name_from_the_provider_is_found_case_insensitively(self):
        for n in NAMES:
            with self.subTest(name=n):
                got = contextmd.check(self.good() + "\nWe work with %s.\n" % n.upper(), identifiers=lambda: NAMES)
                self.assertEqual([i.code for i in got], ["context-md"])
                self.assertNotIn(n, got[0].message)                 # never echo the match

    def test_short_aliases_match_whole_words_only(self):
        # a 2-letter alias must not flag every word that contains it
        self.assertEqual(self.codes(self.good(), ids=lambda: ["ab"]), [])
        self.assertEqual(self.codes(self.good() + "\nthe ab firm\n", ids=lambda: ["ab"]), ["context-md"])

    def test_counts_and_status_lines_are_found(self):
        for bad in ("12 clients", "3 rooms are open", "Status: all green", "5 overdue tasks", "2 behind, 1 unpushed",
                    "as of abc1234", "42 contacts", "7 drafts"):
            with self.subTest(bad=bad):
                self.assertEqual(self.codes(self.good() + "\n" + bad + "\n"), ["context-md"], bad)

    def test_a_room_id_is_not_allowed_in_the_static_text(self):
        self.assertEqual(self.codes(self.good() + "\nrm_7f3a\n"), ["context-md"])

    def test_provider_failure_fails_closed(self):
        def boom():
            raise OSError("registry unreadable")
        got = contextmd.check(self.good(), identifiers=boom)
        self.assertEqual([i.code for i in got], ["identifier-scan-unavailable"])
        self.assertEqual(got[0].level, "fail")

    def test_no_provider_fails_closed(self):
        self.assertEqual([i.code for i in contextmd.check(self.good(), identifiers=None)], ["identifier-scan-unavailable"])

    def test_non_string_identifiers_are_refused_not_ignored(self):
        got = contextmd.check(self.good(), identifiers=lambda: ["fine", None])
        self.assertEqual([i.code for i in got], ["identifier-scan-unavailable"])

    def test_empty_strings_in_the_provider_are_ignored(self):
        self.assertEqual(self.codes(self.good(), ids=lambda: ["", "  "]), [])


class FileTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.root = self.tmp / "work space"
        brainfix.put_json(self.root / "registry" / "pieces.yaml", PIECES)

    def test_write_then_check_file_is_clean(self):
        path = contextmd.write(self.root)
        self.assertEqual(path, self.root / "CONTEXT.md")
        self.assertEqual(contextmd.check_file(self.root, identifiers=lambda: []), [])

    def test_stale_file_is_found(self):
        contextmd.write(self.root)
        with (self.root / "CONTEXT.md").open("a") as f:
            f.write("\nA line a person added by hand.\n")
        got = contextmd.check_file(self.root, identifiers=lambda: [])
        self.assertEqual([i.code for i in got], ["context-md"])
        self.assertIn("stale", got[0].message)
        self.assertIn("eng brain context --write", got[0].next)

    def test_missing_file_is_found(self):
        self.assertEqual([i.code for i in contextmd.check_file(self.root, identifiers=lambda: [])], ["context-md"])

    def test_hand_edit_with_a_client_name_is_found_twice_over(self):
        contextmd.write(self.root)
        with (self.root / "CONTEXT.md").open("a") as f:
            f.write("\nExample Co is a client.\n")
        got = contextmd.check_file(self.root, identifiers=lambda: ["Example Co"])
        self.assertEqual(sorted(i.code for i in got), ["context-md", "context-md"])    # stale AND a name

    def test_write_refuses_a_symlink_target(self):
        real = self.tmp / "real.md"
        real.write_text("x")
        os.symlink(real, self.root / "CONTEXT.md")
        with self.assertRaises(contextmd.ContextError):
            contextmd.write(self.root)
        self.assertEqual(real.read_text(), "x")

    def test_write_is_idempotent_and_byte_stable(self):
        contextmd.write(self.root)
        a = (self.root / "CONTEXT.md").read_bytes()
        contextmd.write(self.root)
        self.assertEqual((self.root / "CONTEXT.md").read_bytes(), a)

    def test_malformed_registry_is_a_clean_error(self):
        (self.root / "registry" / "pieces.yaml").write_text("{")
        with self.assertRaises(contextmd.ContextError):
            contextmd.write(self.root)


class RealContextTests(unittest.TestCase):
    """The committed CONTEXT.md is exactly what the generator makes (fixed text; the registry does not shape it)."""

    def test_committed_file_equals_the_generator_output(self):
        pcs = json.loads((support.ROOT / "registry" / "pieces.yaml").read_text())
        self.assertEqual((support.ROOT / "CONTEXT.md").read_text(), contextmd.generate(pcs))

    def test_committed_file_passes_every_check(self):
        self.assertEqual(contextmd.check_file(support.ROOT, identifiers=lambda: ["zx-canary-91", "Example Co"]), [])

    def test_committed_file_is_within_budget(self):
        self.assertLessEqual(len((support.ROOT / "CONTEXT.md").read_text()), 6000)


if __name__ == "__main__":
    unittest.main()
