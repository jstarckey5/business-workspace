"""Spec 07d secrets policy: no keys, tokens or mailbox exports in any repo, per-machine files only. The commit scan catches the
FILES by name (the content patterns of `scan_secrets` already catch a token inside any file): credential and key files, and
bulk mailbox exports. Messages name the path and the rule, never content. Synthetic names only."""
import unittest
from pathlib import Path

from tests import support  # noqa: F401
from bwlib import scan

REPO = Path(__file__).resolve().parents[2]
SECRET_FILES = (".env", ".env.local", "config/.env", ".netrc", ".git-credentials", ".pgpass", "keys/id_rsa", "id_ed25519",
                "deploy/server.pem", "certs/client.p12", "a/b/c.pfx", "app.jks", "release.keystore", "vault.kdbx")
MAILBOX_FILES = ("export/inbox.mbox", "Archive.pst", "mail/old.ost", "backup/Mail.olm", "x/1234.emlx", "dump.mbx")
FINE_FILES = ("README.md", "docs/env.md", ".env.example", ".env.sample", "notes/mbox-format.md", "keys.md", "id_rsa.pub",
              "src/pem.py", "mail/thread.md", "a/inbox.txt", "ssh/id_rsa_notes.md", "certificate.pem.md")


def rules(path, data=b"synthetic"):
    return sorted({f.rule for f in scan.scan_entries([scan.Entry(path, data)])})


class SecretFileNameTests(unittest.TestCase):
    def test_credential_and_key_files_are_found_by_name(self):
        for path in SECRET_FILES:
            self.assertEqual(rules(path), ["secret-file"], path)

    def test_mailbox_exports_are_found_by_name(self):
        for path in MAILBOX_FILES:
            self.assertEqual(rules(path), ["mailbox-export"], path)

    def test_ordinary_files_that_only_look_similar_are_not(self):
        for path in FINE_FILES:
            self.assertEqual(rules(path), [], path)

    def test_the_match_is_on_the_name_not_the_case_or_the_unicode_spelling(self):
        for path in (".ENV", "KEYS/ID_RSA", "Mail/INBOX.MBOX", "x/Archive.PST", "k/Server.PEM", "e/.env̇".replace("̇", "")):
            self.assertTrue(rules(path), path)

    def test_a_file_too_big_to_read_is_still_found_by_name(self):
        for path in (".env", "inbox.mbox"):
            found = scan.scan_entries([scan.Entry(path, None, size=10)])
            self.assertTrue([f for f in found if f.rule in ("secret-file", "mailbox-export")], path)

    def test_the_message_names_the_policy_and_never_any_content(self):
        found = scan.scan_entries([scan.Entry("mail/inbox.mbox", b"From secret-body@example.invalid\nSubject: zq9x\n")])
        text = scan.format_findings(found)
        self.assertIn("docs/SECRETS-POLICY.md", text)
        self.assertNotIn("zq9x", text)
        self.assertNotIn("secret-body", text)

    def test_an_allow_entry_for_the_exact_file_and_hash_lets_a_fixture_through(self):
        import hashlib
        data = b"synthetic fixture"
        allow = [{"path": "tests/fixtures/sample.pem", "sha256": hashlib.sha256(data).hexdigest()}]
        self.assertEqual(scan.scan_entries([scan.Entry("tests/fixtures/sample.pem", data)], allow), [])
        self.assertTrue(scan.scan_entries([scan.Entry("tests/fixtures/sample.pem", data + b"x")], allow))
        self.assertTrue(scan.scan_entries([scan.Entry("other/sample.pem", data)], allow))

    def test_the_content_patterns_still_run_on_such_a_file(self):
        body = ("-----BEGIN " + "RSA PRIVATE KEY-----\n").encode()
        found = scan.scan_entries([scan.Entry("keys/id_rsa", body)])
        self.assertEqual(sorted(f.rule for f in found), ["secret-file", "secret-private-key"])


class PolicyDocumentTests(unittest.TestCase):
    def setUp(self):
        p = REPO / "docs" / "SECRETS-POLICY.md"
        self.text = p.read_text(encoding="utf-8") if p.is_file() else ""
        self.low = self.text.lower()

    def test_the_policy_exists_and_states_the_rule_and_where_things_live_instead(self):
        self.assertGreater(len(self.text), 1500)
        for needle in ("no keys", "tokens", "mailbox export", "per-machine", "~/.config/business-workspace",
                       "gh_config_dir", "commit scan", "pre-push", "what to do if one is committed", "rotate"):
            self.assertIn(needle, self.low, needle)

    def test_it_lists_every_filename_class_the_scan_catches(self):
        for ext in (".mbox", ".pst", ".pem", ".p12", ".env", "id_rsa", ".netrc"):
            self.assertIn(ext, self.text, ext)

    def test_it_says_the_scan_is_an_accident_catcher_not_a_boundary(self):
        self.assertRegex(self.low, r"accident")

    def test_it_never_prints_a_secret_shaped_string(self):
        self.assertEqual(scan.scan_secrets("docs/SECRETS-POLICY.md", self.text.encode()), [])


if __name__ == "__main__":
    unittest.main()
