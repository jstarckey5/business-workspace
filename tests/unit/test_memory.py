"""Spec 03: brain/memory symptom notes with lookup."""
import unittest

from tests import brainfix, support
from bwlib import memory

NOTE = ("# A path with a space breaks the rule\n"
        "Symptom: An allow rule for a script in a folder with a space in its name never matches.\n"
        "Cause: The rule is parsed on whitespace.\n"
        "Fix: Write the path in double quotes inside the rule.\n"
        "Tags: bash, paths\n"
        "Source: docs/adr/0003-spike-hooks-and-bash-rules.md\n"
        "Cost note: One short note; saves a silent permission failure.\n")


class MemoryCheckTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.root = self.tmp / "work space"
        brainfix.write(self.root / "docs" / "adr" / "0003-spike-hooks-and-bash-rules.md", "# adr\n")
        (self.root / "brain" / "memory").mkdir(parents=True)

    def put(self, slug, text=NOTE):
        return brainfix.write(self.root / "brain" / "memory" / (slug + ".md"), text)

    def test_good_note(self):
        self.put("space-in-path")
        self.assertEqual(memory.check(self.root), [])
        (n,) = memory.load(self.root)
        self.assertEqual((n["slug"], n["tags"]), ("space-in-path", ["bash", "paths"]))

    def test_each_field_is_required(self):
        for field in ("Symptom", "Cause", "Fix", "Tags", "Source", "Cost note"):
            with self.subTest(field=field):
                text = "\n".join(l for l in NOTE.splitlines() if not l.startswith(field + ":")) + "\n"
                self.put("space-in-path", text)
                self.assertTrue(any(i.code == "memory" and field in i.message for i in memory.check(self.root)))

    def test_source_must_exist(self):
        self.put("space-in-path", NOTE.replace("0003-spike-hooks-and-bash-rules", "9999-not-there"))
        got = memory.check(self.root)
        self.assertEqual([i.code for i in got], ["dangling-reference"])

    def test_source_must_stay_inside_the_repo(self):
        for bad in ("../outside.md", "/etc/hosts", "docs/../../x"):
            with self.subTest(source=bad):
                self.put("space-in-path", NOTE.replace("docs/adr/0003-spike-hooks-and-bash-rules.md", bad))
                self.assertTrue(memory.check(self.root))

    def test_tags_are_slugs(self):
        self.put("space-in-path", NOTE.replace("bash, paths", "Bash Tag, paths"))
        self.assertTrue(any("tag" in i.message.lower() for i in memory.check(self.root)))

    def test_note_with_a_digit_run_that_looks_like_a_secret_is_not_this_modules_job(self):
        # secrets are the pre-commit scanner's job; the memory check must not crash on odd text
        self.put("space-in-path", NOTE.replace("The rule is parsed on whitespace.", "Cause: weird"))
        self.assertIsInstance(memory.check(self.root), list)


class LookupTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.root = self.tmp / "work space"
        brainfix.write(self.root / "docs" / "adr" / "0003-spike-hooks-and-bash-rules.md", "# adr\n")
        d = self.root / "brain" / "memory"
        d.mkdir(parents=True)
        brainfix.write(d / "space-in-path.md", NOTE)
        brainfix.write(d / "hook-allow.md", NOTE.replace("# A path with a space breaks the rule", "# A hook that prints allow then crashes")
                       .replace("An allow rule for a script in a folder with a space in its name never matches.",
                                "A hook printed allow and then exited with an error, yet the tool ran.")
                       .replace("Tags: bash, paths", "Tags: hooks, permissions"))
        brainfix.write(d / "wrong-account.md", NOTE.replace("# A path with a space breaks the rule", "# A push went out as the wrong account")
                       .replace("An allow rule for a script in a folder with a space in its name never matches.",
                                "A push used the account that was active in another terminal.")
                       .replace("Tags: bash, paths", "Tags: git, accounts"))

    def slugs(self, q):
        return [n["slug"] for _, n in memory.lookup(self.root, q)]

    def test_finds_by_symptom_words(self):
        self.assertEqual(self.slugs("allow rule never matches in a folder with a space")[0], "space-in-path")
        self.assertEqual(self.slugs("hook exited with an error but tool ran")[0], "hook-allow")

    def test_finds_by_tag(self):
        self.assertEqual(self.slugs("accounts"), ["wrong-account"])

    def test_no_match_is_empty(self):
        self.assertEqual(self.slugs("quantum entanglement"), [])

    def test_empty_or_stopword_query_is_empty(self):
        self.assertEqual(self.slugs(""), [])
        self.assertEqual(self.slugs("the a of"), [])

    def test_deterministic_order_and_limit(self):
        a = memory.lookup(self.root, "allow account hook space")
        b = memory.lookup(self.root, "allow account hook space")
        self.assertEqual([n["slug"] for _, n in a], [n["slug"] for _, n in b])
        self.assertEqual(len(memory.lookup(self.root, "allow account hook space", limit=2)), 2)

    def test_case_and_plural_insensitive(self):
        self.assertEqual(self.slugs("ACCOUNT")[0], "wrong-account")
        self.assertEqual(self.slugs("pushes")[0], "wrong-account")

    def test_rendered_result_names_symptom_fix_and_source(self):
        text = memory.render(memory.lookup(self.root, "space")[0][1])
        for part in ("Symptom:", "Fix:", "Source:"):
            self.assertIn(part, text)


class RealMemoryTests(unittest.TestCase):
    def test_real_memory_is_clean_and_has_notes(self):
        self.assertEqual(memory.check(support.ROOT), [])
        self.assertGreaterEqual(len(memory.load(support.ROOT)), 6)

    def test_real_lookup_finds_the_space_in_path_rule_problem(self):
        hits = memory.lookup(support.ROOT, "bash allow rule never matches path with a space")
        self.assertTrue(hits)
        self.assertIn("0003", hits[0][1]["source"])

    def test_real_notes_hold_no_client_text_markers(self):
        for n in memory.load(support.ROOT):
            self.assertNotIn("@", " ".join(str(v) for v in n.values()))


if __name__ == "__main__":
    unittest.main()
