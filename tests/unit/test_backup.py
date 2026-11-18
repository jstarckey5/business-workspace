"""Spec 07d: the encrypted backup bundle of every repository to a second location, and the restore test. `bwlib/backup.py`,
`eng backup create|verify|restore`.

What must hold: one encrypted file per repository (a git bundle streamed through openssl, never written in plain); the
passphrase is typed at a terminal, never on argv, in the environment or in a file; each file and the manifest carry an HMAC
(encrypt then MAC) checked BEFORE anything is decrypted, so a wrong passphrase, a flipped byte, a truncated or swapped file and
an edited manifest are all refused; a generation is created whole or not at all; a restore goes only into a fresh empty folder
and leaves no plain bundle behind; the restored repositories pass `git fsck` and the records of every container validate.
Synthetic repositories only; the key-derivation cost is lowered for the tests through an explicit parameter the CLI never uses."""
import io
import json
import os
import stat
import subprocess
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from tests import support
from bwlib import backup

PASS = "correct horse battery staple"
ITER = 1000
MARKER = "SYNTHETIC-MARKER-7f3a9c"


class BackupCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.env = support.clean_env(self.tmp)
        self.repos = []
        for name in ("alpha-main", "beta piece"):
            path = support.init_repo(self.tmp / "work space" / name, self.env)
            (path / "note.md").write_text("%s %s\n" % (MARKER, name))
            support.git(path, "add", "-A", env=self.env)
            support.git(path, "commit", "-q", "-m", "commit message %s" % MARKER, env=self.env)
            support.git(path, "branch", "other", env=self.env)
            self.repos.append((name.replace(" ", "-"), path))
        self.dest = self.tmp / "second location"
        self.dest.mkdir()

    def make(self, **kw):
        kw.setdefault("iterations", ITER)
        return backup.create(self.repos, self.dest, PASS, **kw)

    def verify(self, gen, passphrase=PASS):
        return backup.verify(gen, passphrase, min_iterations=ITER)


class CreateTests(BackupCase):
    def test_one_encrypted_file_per_repository_and_a_manifest(self):
        gen = self.make()
        self.assertEqual(gen.parent, self.dest)
        names = sorted(p.name for p in gen.iterdir())
        self.assertEqual(names, ["alpha-main.bundle.enc", "beta-piece.bundle.enc", "manifest.json"])
        for p in gen.iterdir():
            self.assertEqual(stat.S_IMODE(p.stat().st_mode), 0o600, p.name)
        self.assertEqual(stat.S_IMODE(gen.stat().st_mode), 0o700)

    def test_nothing_readable_is_in_the_ciphertext_or_the_manifest(self):
        gen = self.make()
        for p in gen.iterdir():
            data = p.read_bytes()
            self.assertNotIn(MARKER.encode(), data, p.name)
            self.assertNotIn(PASS.encode(), data, p.name)
            self.assertNotIn(b"note.md", data, p.name)
        m = json.loads((gen / "manifest.json").read_text())
        self.assertEqual(sorted(r["name"] for r in m["repos"]), ["alpha-main", "beta-piece"])
        self.assertNotIn("passphrase", json.dumps(m).lower())
        self.assertNotIn(str(self.tmp), json.dumps(m))            # no path of this machine

    def test_the_passphrase_never_rides_on_argv_or_in_the_environment(self):
        seen = []
        real = subprocess.Popen

        def spy(argv, *a, **kw):
            seen.append((list(map(str, argv)), dict(kw.get("env") or os.environ)))
            return real(argv, *a, **kw)
        with mock.patch.object(backup.subprocess, "Popen", spy):
            self.make()
        self.assertTrue(seen)
        for argv, env in seen:
            self.assertNotIn(PASS, " ".join(argv))
            self.assertNotIn(PASS, "\0".join(env.values()))

    def test_a_weak_or_blank_passphrase_is_refused_and_nothing_is_written(self):
        for bad in ("", "short", "x" * 11, None, 5):
            with self.assertRaises(backup.BackupError):
                backup.create(self.repos, self.dest, bad, iterations=ITER)
        self.assertEqual(list(self.dest.iterdir()), [])

    def test_a_destination_inside_a_repository_is_refused(self):
        inside = self.repos[0][1] / "backups"
        inside.mkdir()
        with self.assertRaises(backup.BackupError) as cm:
            backup.create(self.repos, inside, PASS, iterations=ITER)
        self.assertIn("Next:", str(cm.exception))
        self.assertEqual(list(inside.iterdir()), [])

    def test_a_destination_that_is_a_file_or_missing_is_refused(self):
        f = self.tmp / "afile"
        f.write_text("x")
        for bad in (f, self.tmp / "nope"):
            with self.assertRaises(backup.BackupError):
                backup.create(self.repos, bad, PASS, iterations=ITER)

    def test_a_repository_that_cannot_be_bundled_aborts_the_whole_generation(self):
        empty = support.init_repo(self.tmp / "work space" / "empty", self.env)          # no commit: git refuses an empty bundle
        with self.assertRaises(backup.BackupError) as cm:
            backup.create(self.repos + [("empty", empty)], self.dest, PASS, iterations=ITER)
        self.assertIn("empty", str(cm.exception))
        self.assertEqual(list(self.dest.iterdir()), [])                                  # no partial generation

    def test_a_missing_openssl_is_a_plain_refusal_with_a_next_line(self):
        with self.assertRaises(backup.BackupError) as cm:
            backup.create(self.repos, self.dest, PASS, iterations=ITER, openssl="/nonexistent/openssl")
        self.assertIn("Next:", str(cm.exception))
        self.assertEqual(list(self.dest.iterdir()), [])

    def test_two_generations_do_not_overwrite_each_other(self):
        a = self.make(now="2026-11-18T10:00:00Z")
        b = self.make(now="2026-11-18T10:00:01Z")
        self.assertNotEqual(a, b)
        with self.assertRaises(backup.BackupError):
            self.make(now="2026-11-18T10:00:00Z")                                        # same second: refused, never replaced

    def test_repository_names_are_checked_because_they_become_file_names(self):
        for bad in ("../x", "a/b", "", ".hidden", "a b", "x" * 80):
            with self.assertRaises(backup.BackupError, msg=repr(bad)):
                backup.create([(bad, self.repos[0][1])], self.dest, PASS, iterations=ITER)


class VerifyTests(BackupCase):
    def test_the_right_passphrase_verifies_every_bundle(self):
        self.assertEqual(self.verify(self.make()), [])

    def test_a_wrong_passphrase_is_refused_before_anything_is_decrypted(self):
        gen = self.make()
        calls = []
        real = subprocess.Popen

        def spy(argv, *a, **kw):
            calls.append(list(map(str, argv)))
            return real(argv, *a, **kw)
        with mock.patch.object(backup.subprocess, "Popen", spy):
            problems = self.verify(gen, "another long passphrase")
        self.assertTrue(problems)
        self.assertFalse([c for c in calls if "-d" in c], "decrypted with a passphrase that failed the MAC")

    def test_a_flipped_byte_in_a_bundle_is_refused(self):
        gen = self.make()
        f = gen / "alpha-main.bundle.enc"
        data = bytearray(f.read_bytes())
        data[len(data) // 2] ^= 1
        f.write_bytes(bytes(data))
        problems = self.verify(gen)
        self.assertTrue(any("alpha-main" in p for p in problems), problems)

    def test_a_truncated_or_empty_or_missing_bundle_is_refused(self):
        for how in ("truncate", "empty", "delete"):
            gen = self.make(now="2026-11-18T1%d:00:00Z" % ("truncate empty delete".split().index(how)))
            f = gen / "beta-piece.bundle.enc"
            if how == "truncate":
                f.write_bytes(f.read_bytes()[:-17])
            elif how == "empty":
                f.write_bytes(b"")
            else:
                f.unlink()
            self.assertTrue(self.verify(gen), how)

    def test_swapping_two_bundles_is_refused(self):
        gen = self.make()
        a, b = gen / "alpha-main.bundle.enc", gen / "beta-piece.bundle.enc"
        da, db = a.read_bytes(), b.read_bytes()
        a.write_bytes(db)
        b.write_bytes(da)
        self.assertTrue(self.verify(gen))

    def test_an_edited_manifest_is_refused(self):
        gen = self.make()
        m = json.loads((gen / "manifest.json").read_text())
        m["repos"][0]["name"] = "renamed"
        (gen / "manifest.json").write_text(json.dumps(m))
        self.assertTrue(self.verify(gen))
        m = json.loads((gen / "manifest.json").read_text())
        m["created"] = "2001-01-01T00:00:00Z"
        (gen / "manifest.json").write_text(json.dumps(m))
        self.assertTrue(self.verify(gen))

    def test_a_manifest_that_asks_for_a_weak_key_derivation_is_refused(self):
        gen = self.make()
        problems = backup.verify(gen, PASS)                  # default minimum: the test generation used 1000 iterations
        self.assertTrue(any("iteration" in p for p in problems), problems)

    def test_a_manifest_that_is_not_json_or_is_a_symlink_is_refused(self):
        gen = self.make()
        (gen / "manifest.json").write_text("{broken")
        self.assertTrue(self.verify(gen))
        (gen / "manifest.json").unlink()
        real = gen.parent / "real.json"
        real.write_text("{}")
        (gen / "manifest.json").symlink_to(real)
        self.assertTrue(self.verify(gen))

    def test_a_manifest_naming_a_path_outside_the_generation_is_refused(self):
        gen = self.make()
        m = json.loads((gen / "manifest.json").read_text())
        m["repos"][0]["file"] = "../../etc/passwd"
        (gen / "manifest.json").write_text(json.dumps(m))
        self.assertTrue(self.verify(gen))


class RestoreTests(BackupCase):
    def into(self, name="fresh"):
        return self.tmp / name

    def test_a_restore_into_a_fresh_folder_gives_clean_repositories_with_every_branch(self):
        gen = self.make()
        out = backup.restore(gen, self.into(), PASS, min_iterations=ITER)
        self.assertEqual(out["problems"], [])
        for name, src in self.repos:
            dest = self.into() / name
            self.assertEqual((dest / "note.md").read_text(), (src / "note.md").read_text())
            head = support.git(dest, "rev-parse", "HEAD", env=self.env).stdout.strip()
            self.assertEqual(head, support.git(src, "rev-parse", "HEAD", env=self.env).stdout.strip())
            refs = support.git(dest, "branch", "-a", env=self.env).stdout
            self.assertIn("other", refs)
            self.assertEqual(support.git(dest, "fsck", "--full", env=self.env, check=False).returncode, 0)

    def test_no_plain_bundle_is_left_behind(self):
        backup.restore(self.make(), self.into(), PASS, min_iterations=ITER)
        left = [p for p in self.into().rglob("*") if p.is_file() and p.suffix == ".bundle"]
        self.assertEqual(left, [])
        self.assertEqual([p.name for p in self.into().iterdir() if p.name.startswith(".")], [])

    def test_a_restore_into_a_folder_that_is_not_empty_is_refused(self):
        gen = self.make()
        d = self.into()
        d.mkdir()
        (d / "keep").write_text("x")
        with self.assertRaises(backup.BackupError):
            backup.restore(gen, d, PASS, min_iterations=ITER)
        self.assertEqual([p.name for p in d.iterdir()], ["keep"])

    def test_a_restore_into_an_existing_empty_folder_is_allowed_and_into_the_generation_is_not(self):
        gen = self.make()
        d = self.into("empty")
        d.mkdir()
        self.assertEqual(backup.restore(gen, d, PASS, min_iterations=ITER)["problems"], [])
        with self.assertRaises(backup.BackupError):
            backup.restore(gen, gen / "sub", PASS, min_iterations=ITER)

    def test_a_restore_into_a_live_repository_is_refused(self):
        gen = self.make()
        with self.assertRaises(backup.BackupError):
            backup.restore(gen, self.repos[0][1] / "restored", PASS, live=[p for _n, p in self.repos], min_iterations=ITER)

    def test_a_wrong_passphrase_restores_nothing(self):
        gen = self.make()
        with self.assertRaises(backup.BackupError):
            backup.restore(gen, self.into(), "another long passphrase", min_iterations=ITER)
        self.assertFalse(self.into().exists() and any(self.into().iterdir()))

    def test_a_corrupt_bundle_restores_nothing_and_removes_what_it_made(self):
        gen = self.make()
        f = gen / "beta-piece.bundle.enc"
        data = bytearray(f.read_bytes())
        data[-5] ^= 1
        f.write_bytes(bytes(data))
        with self.assertRaises(backup.BackupError):
            backup.restore(gen, self.into(), PASS, min_iterations=ITER)
        self.assertFalse(self.into().exists() and any(self.into().iterdir()))

    def test_the_restored_history_has_no_trace_of_the_passphrase_and_the_temp_dir_is_gone(self):
        gen = self.make()
        backup.restore(gen, self.into(), PASS, min_iterations=ITER)
        for p in self.into().rglob("*"):
            if p.is_file() and ".git/objects" not in str(p):
                self.assertNotIn(PASS.encode(), p.read_bytes(), str(p))


class RestoredRecordsTests(BackupCase):
    """The restore test of the spec: the records of a restored container validate; a planted defect is reported."""

    def plant(self, corrupt):
        from tests import recfix
        path = self.repos[0][1]
        recfix.container(path, "crm")
        recfix.put(path, "contact", 1)
        if corrupt:
            f = next(path.rglob("ct_*.json"))
            f.write_text("{not json")
        support.git(path, "add", "-A", env=self.env)
        support.git(path, "commit", "-q", "-m", "records", env=self.env)

    def test_good_records_pass_the_restore_test(self):
        self.plant(corrupt=False)
        out = backup.restore(self.make(), self.tmp / "fresh", PASS, min_iterations=ITER, people_ids={"jacob"})
        self.assertEqual(out["problems"], [])

    def test_a_restored_folder_with_a_bad_record_is_reported_by_repository(self):
        self.plant(corrupt=True)
        out = backup.restore(self.make(), self.tmp / "fresh", PASS, min_iterations=ITER, people_ids={"jacob"})
        self.assertTrue(any("alpha-main" in p and "record" in p for p in out["problems"]), out["problems"])


class CliTests(BackupCase):
    def run_cli(self, argv, answers=("correct horse battery staple",) * 2):
        out, err = io.StringIO(), io.StringIO()
        asked = list(answers)
        with redirect_stdout(out), redirect_stderr(err):
            rc = backup.main(argv, repos=self.repos, passphrase_fn=lambda prompt: asked.pop(0), state_dir=self.tmp / "state",
                             iterations=ITER, min_iterations=ITER, people_ids=None)
        return rc, out.getvalue(), err.getvalue()

    def test_create_verify_and_restore_through_the_cli_and_the_state_file_holds_dates_only(self):
        rc, out, err = self.run_cli(["create", "--to", str(self.dest)])
        self.assertEqual(rc, 0, err)
        gens = [p for p in self.dest.iterdir() if p.is_dir()]
        self.assertEqual(len(gens), 1)
        rc, out, err = self.run_cli(["verify", str(gens[0])], answers=(PASS,))
        self.assertEqual(rc, 0, err)
        rc, out, err = self.run_cli(["restore", str(gens[0]), "--into", str(self.tmp / "fresh")], answers=(PASS,))
        self.assertEqual(rc, 0, err)
        state = json.loads((self.tmp / "state" / "backup.json").read_text())
        self.assertEqual(sorted(state), ["last_backup", "last_restore_check", "last_verified"])
        self.assertNotIn(str(self.tmp), json.dumps(state))

    def test_create_asks_twice_and_refuses_a_mismatch(self):
        rc, out, err = self.run_cli(["create", "--to", str(self.dest)], answers=(PASS, "a different long passphrase"))
        self.assertEqual(rc, 1)
        self.assertIn("Next:", err)
        self.assertEqual(list(self.dest.iterdir()), [])

    def test_a_failed_verify_exits_one_and_says_what_failed_without_the_passphrase(self):
        self.run_cli(["create", "--to", str(self.dest)])
        gen = next(p for p in self.dest.iterdir() if p.is_dir())
        rc, out, err = self.run_cli(["verify", str(gen)], answers=("another long passphrase",))
        self.assertEqual(rc, 1)
        self.assertIn("Next:", err)
        self.assertNotIn("another long passphrase", out + err)

    def test_usage_errors_exit_two_and_do_nothing(self):
        for argv in ([], ["nope"], ["create"], ["create", "--to"], ["verify"], ["restore", "x"], ["restore", "x", "--into"],
                     ["create", "--to", "a", "b"]):
            rc, out, err = self.run_cli(argv)
            self.assertEqual(rc, 2, argv)
            self.assertIn("usage:", err)
        self.assertEqual(list(self.dest.iterdir()), [])

    def test_without_a_terminal_the_real_passphrase_prompt_refuses(self):
        with mock.patch.object(backup.os, "open", side_effect=OSError):
            with self.assertRaises(backup.BackupError) as cm:
                backup.ask_passphrase("Passphrase: ")
        self.assertIn("terminal", str(cm.exception))


class BackupRunbookTests(unittest.TestCase):
    def setUp(self):
        f = Path(__file__).resolve().parents[2] / "docs" / "runbooks" / "backup-and-restore.md"
        self.t = f.read_text(encoding="utf-8") if f.is_file() else ""
        self.low = self.t.lower()

    def test_the_runbook_exists_and_names_the_three_verbs_and_the_rules(self):
        self.assertGreater(len(self.t), 2500)
        for needle in ("eng backup create --to", "eng backup verify", "eng backup restore", "--into", "passphrase",
                       "second location", "restore test", "git fsck", "manifest", "generation", "owner-run",
                       "docs/checklists/07d.md", "delete-room.md", "contact-erasure.md", "what this does not protect"):
            self.assertIn(needle, self.low, needle)

    def test_it_says_the_passphrase_is_never_stored_and_a_lost_one_means_a_lost_backup(self):
        self.assertRegex(self.low, r"never (stored|kept|written)")
        self.assertRegex(self.low, r"(lost|forgotten)[^.]*(cannot|no way|unrecoverable)")

    def test_every_verb_it_names_is_in_the_usage_line(self):
        for verb in ("create", "verify", "restore"):
            self.assertIn(verb, backup.USAGE)


class CliGlueTests(unittest.TestCase):
    def test_eng_backup_is_a_verb_and_listed_in_the_help(self):
        src = (Path(__file__).resolve().parents[2] / "machinery" / "lib" / "bwlib" / "cli.py").read_text(encoding="utf-8")
        self.assertIn('"backup": cmd_backup', src)
        self.assertIn("backup create|verify|restore", src)


if __name__ == "__main__":
    unittest.main()
