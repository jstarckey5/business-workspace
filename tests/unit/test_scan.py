import hashlib
import unittest

from tests import support  # noqa: F401  (puts the repo on the path for discovery)
from bwlib import scan


def fake_ghp():
    return "gh" + "p_" + "aB3dE5gH7jK9mN1pQ3sT5vW7yZ9bC1dE3fG5"


def fake_gho():
    return "gh" + "o_" + "Zy9xW7vU5tS3rQ1pO9nM7lK5jI3hG1fE9dC7"


def fake_aws():
    return "AK" + "IA" + "QWERTYUIOP123456"


def fake_pem_header():
    return "-----BEGIN " + "RSA PRIVATE KEY-----"


def fake_generic():
    return "q8Zk2Lm9Xp4Rv7Tn3Bc6Yd1Wf5Hg0Js"


class SecretScanTests(unittest.TestCase):
    def check(self, text, expect_rule, expect_line, secret):
        findings = scan.scan_secrets("some dir/file.txt", text.encode())
        self.assertEqual([(f.rule, f.line) for f in findings], [(expect_rule, expect_line)])
        out = scan.format_findings(findings)
        self.assertIn("some dir/file.txt:%d" % expect_line, out)
        self.assertNotIn(secret, out)
        for part in (secret[:8], secret[-8:]):
            self.assertNotIn(part, out)

    def test_github_classic_token(self):
        s = fake_ghp()
        self.check("line one\nx = '%s'\n" % s, "secret-github-token", 2, s)

    def test_github_oauth_token(self):
        s = fake_gho()
        self.check("%s\n" % s, "secret-github-token", 1, s)

    def test_github_fine_grained_token(self):
        s = "github" + "_pat_" + "11ABCDEFG0abcdefghijkl_mnopqrstuvwxyz0123456789"
        self.check("a\nb\nc: %s\n" % s, "secret-github-token", 3, s)

    def test_aws_key_id(self):
        s = fake_aws()
        self.check("id = %s\n" % s, "secret-aws-key", 1, s)

    def test_pem_header(self):
        s = fake_pem_header()
        self.check("ok\n%s\nMIIB\n" % s, "secret-private-key", 2, s)

    def test_generic_assignment(self):
        s = fake_generic()
        self.check("api_key = \"%s\"\n" % s, "secret-assignment", 1, s)

    def test_generic_assignment_json_style(self):
        s = fake_generic()
        self.check('{"access_token": "%s"}\n' % s, "secret-assignment", 1, s)

    def test_multiple_findings_each_reported_with_line(self):
        text = "a\n%s\nb\nsecret: %s\n" % (fake_aws(), fake_generic())
        findings = scan.scan_secrets("f", text.encode())
        self.assertEqual([f.line for f in findings], [2, 4])

    def test_no_false_positive_on_prose_and_digests(self):
        text = "\n".join([
            "The author wrote a long and friendly paragraph about tokens.",
            "author: Someone With A Quite Long Name Indeed",
            "token_budget = 5000",
            "sha256 = " + hashlib.sha256(b"x").hexdigest(),
            "password = changeme_changeme_changeme",  # no digits: not high entropy
            "secret_name: a_long_snake_case_identifier_here",
        ]) + "\n"
        self.assertEqual(scan.scan_secrets("f", text.encode()), [])

    def test_binary_content_does_not_crash(self):
        data = bytes(range(256)) * 10
        self.assertEqual(scan.scan_secrets("f.bin", data), [])


class ReviewFixScanTests(unittest.TestCase):
    """Cold review m1 and m2."""

    def test_m2_more_secret_shapes(self):
        frags = {
            "secret-api-key": ["sk-" + "ant-" + "api03-abcdefghijklmnopqrstuvwxyz", "sk-" + "proj-" + "abcdefghijklmnopqrstuvwx1234",
                               "xox" + "b-" + "1234567890-abcdefghij", "sk_" + "live_" + "abcdefghijklmnop1234",
                               "AIza" + "SyA1234567890abcdefghijklmnopqrstuv",
                               "eyJ" + "hbGciOiJIUzI1NiJ9." + "eyJ" + "zdWIiOiIxMjM0NTY3ODkwIn0." + "abcdefghijklmnop"],
            "secret-bearer": ["Authorization: Bearer " + "abcdefghijklmnopqrstuvwx12345"],
            "secret-url-password": ["postgres" + "://admin:" + "s3cretpw99@db.invalid/app"],
        }
        for rule, samples in frags.items():
            for sample in samples:
                f = scan.scan_secrets("x.txt", ("line\n%s\n" % sample).encode())
                self.assertEqual([(x.rule, x.line) for x in f], [(rule, 2)], sample[:12])
                self.assertNotIn(sample[-8:], scan.format_findings(f))

    def test_m2_a_long_line_is_scanned_in_linear_time_and_still_finds_a_secret(self):
        import time
        big = "token" * 20000                      # 100 KB, the shape that made the old regex quadratic
        t0 = time.time()
        self.assertEqual(scan.scan_secrets("x", (big + "\n").encode()), [])
        self.assertLess(time.time() - t0, 3.0)
        hidden = ("a" * 90000) + fake_ghp() + ("b" * 90000)
        f = scan.scan_secrets("x", hidden.encode())
        self.assertEqual([(x.rule, x.line) for x in f], [("secret-github-token", 1)])

    def test_m1_case_and_unicode_folded_names_and_extra_instruction_files(self):
        for p in ("inputs/AGENT\u017f.md", "inputs/Agents.MD", "inputs/CLAUDE.local.md", "inputs/AGENTS.override.md",
                  "inputs/claude.md.", "INPUTS/.CLAUDE/x", "fixtures/\uff21GENTS.md"):
            self.assertEqual([f.rule for f in scan.check_forbidden_name(p, b"x", [])], ["forbidden-filename"], p)


class ForbiddenNameTests(unittest.TestCase):
    def names(self, path, data=b"x", allow=()):
        return [f.rule for f in scan.check_forbidden_name(path, data, allow)]

    def test_blocked_in_the_formerly_guarded_directories(self):
        for p in ("inputs/AGENTS.md", "prospect-research/p1/CLAUDE.md",
                  "tests/fixtures/.claude/settings.json", "research/.codex/config.toml",
                  "a/imported/.agents/skills/x.md", "inputs/agents.md",
                  "a/inputs/b/CLAUDE.MD"):
            self.assertEqual(self.names(p), ["forbidden-filename"], p)

    def test_only_the_repo_root_control_files_pass_without_a_hash(self):
        """Since the cold review (M5) the rule holds in every directory: see tests/unit/test_scan_secmech.py."""
        for p in ("AGENTS.md", "CLAUDE.md", "docs/notes.md", "pieces/clients/rm_1/notes.md", "tests/unit/test_x.py"):
            self.assertEqual(self.names(p), [], p)
        self.assertEqual(self.names(".claude/settings.json"), ["forbidden-filename"])

    def test_ordinary_files_in_guarded_directories_pass(self):
        self.assertEqual(self.names("inputs/notes.txt"), [])

    def test_allowed_when_byte_identical_to_template_for_that_path(self):
        data = b"template bytes\n"
        allow = [{"path": "tests/fixtures/AGENTS.md", "sha256": hashlib.sha256(data).hexdigest()}]
        self.assertEqual(self.names("tests/fixtures/AGENTS.md", data, allow), [])

    def test_one_byte_edit_fails(self):
        data = b"template bytes\n"
        allow = [{"path": "tests/fixtures/AGENTS.md", "sha256": hashlib.sha256(data).hexdigest()}]
        self.assertEqual(self.names("tests/fixtures/AGENTS.md", data + b" ", allow), ["forbidden-filename"])

    def test_allow_is_path_specific(self):
        data = b"template bytes\n"
        allow = [{"path": "tests/fixtures/AGENTS.md", "sha256": hashlib.sha256(data).hexdigest()}]
        self.assertEqual(self.names("inputs/AGENTS.md", data, allow), ["forbidden-filename"])


class SizeTests(unittest.TestCase):
    def test_default_limit_is_one_million_bytes(self):
        self.assertEqual(scan.DEFAULT_MAX_BYTES, 1_000_000)
        self.assertEqual(scan.check_size("a", 1_000_000), [])
        f = scan.check_size("a/b.bin", 1_000_001)
        self.assertEqual([x.rule for x in f], ["file-too-large"])

    def test_custom_limit(self):
        self.assertEqual(len(scan.check_size("a", 11, limit=10)), 1)
        self.assertEqual(scan.check_size("a", 10, limit=10), [])


class IdentifierStubTests(unittest.TestCase):
    def test_pending_sealed_repo_passes_with_notice(self):
        findings, notices = scan.identifier_scan_stub("pending")
        self.assertEqual(findings, [])
        self.assertTrue(notices)

    def test_missing_sealed_repo_fails_closed_with_next_line(self):
        findings, _ = scan.identifier_scan_stub("missing")
        self.assertEqual([f.rule for f in findings], ["identifier-scan-unavailable"])
        self.assertIn("Next:", scan.format_findings(findings))

    def test_present_sealed_repo_is_not_yet_implemented_but_does_not_block(self):
        findings, notices = scan.identifier_scan_stub("present")
        self.assertEqual(findings, [])
        self.assertTrue(any("07a" in n for n in notices))

    def test_unknown_state_fails_closed(self):
        findings, _ = scan.identifier_scan_stub("nonsense")
        self.assertEqual(len(findings), 1)


class ScanStagedTests(unittest.TestCase):
    def test_combines_all_rules_and_sorts(self):
        entries = [
            scan.Entry("inputs/AGENTS.md", b"hello\n"),
            scan.Entry("b.txt", ("k = %s\n" % fake_aws()).encode()),
            scan.Entry("big.bin", None, size=2_000_000),
        ]
        findings = scan.scan_entries(entries)
        self.assertEqual(sorted(f.rule for f in findings),
                         ["file-too-large", "forbidden-filename", "secret-aws-key"])

    def test_oversized_file_content_is_not_read(self):
        # content None means "not read because oversize"; must not raise
        self.assertEqual([f.rule for f in scan.scan_entries([scan.Entry("x", None, size=5, )], max_bytes=1)],
                         ["file-too-large"])

    def test_control_characters_in_path_are_neutralised_in_output(self):
        out = scan.format_findings([scan.Finding("a\nb\x1b[31m", 3, "r", "m")])
        self.assertTrue(out.split("\n")[0].startswith("a?b?[31m:3"))
        self.assertNotIn("\x1b", out)


if __name__ == "__main__":
    unittest.main()
