"""machinery/bin/bw-push against a local bare remote, with a fake gh. No network."""
import json
import os
import unittest
from pathlib import Path

from tests import support

EMAIL = "4242+jstarckey5@users.noreply.github.com"
BW_PUSH = support.ROOT / "machinery" / "bin" / "bw-push"
URL = "https://github.com/jstarckey5/bw-test.git"


class PushCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.fakebin = self.tmp / "fake bin"
        gh = support.make_fake_gh(self.fakebin)
        self.cfg = Path(self.env["BW_CONFIG_DIR"])
        self.cfg.mkdir(parents=True)
        self.write_tools(rewrite_ok=True)
        self.bare = self.tmp / "remote dir" / "bw-test.git"
        support.git(self.tmp, "init", "-q", "--bare", "-b", "main", str(self.bare), env=self.env)
        self.repo = support.init_repo(self.tmp / "work tree", self.env, email=EMAIL)
        (self.repo / "a.txt").write_text("a\n")
        support.git(self.repo, "add", "-A", env=self.env)
        support.git(self.repo, "commit", "-q", "-m", "first", env=self.env)
        support.git(self.repo, "remote", "add", "origin", URL, env=self.env)
        support.git(self.repo, "config", "--local", f"url.{self.bare}.insteadOf", URL, env=self.env)
        support.git(self.repo, "push", "-q", "origin", "HEAD:refs/heads/main", env=self.env)
        support.git(self.repo, "fetch", "-q", "origin", env=self.env)
        support.git(self.repo, "checkout", "-q", "-b", "spec/00-x", env=self.env)
        (self.repo / "b.txt").write_text("b\n")
        support.git(self.repo, "add", "-A", env=self.env)
        support.git(self.repo, "commit", "-q", "-m", "second", env=self.env)

    def write_tools(self, rewrite_ok=False, email=EMAIL):
        data = {"gh": {"path": str(self.fakebin / "gh")}, "git": {"path": support.GIT},
                "commit_email": email, "github_owner": "jstarckey5"}
        if rewrite_ok:
            data["push_url_rewrite_ok"] = True
        (self.cfg / "tools.json").write_text(json.dumps(data))

    def push(self, *args, env=None):
        e = dict(self.env)
        e.update(env or {})
        return support.run(["/bin/bash", BW_PUSH, *args], cwd=self.repo, env=e)

    def remote_has(self, branch):
        r = support.git(self.tmp, "--git-dir", str(self.bare), "rev-parse", "--verify", "-q",
                        "refs/heads/" + branch, env=self.env, check=False)
        return r.stdout.strip() or None

    def head(self):
        return support.git(self.repo, "rev-parse", "HEAD", env=self.env).stdout.strip()


class HappyPathTests(PushCase):
    def test_pushes_current_branch(self):
        r = self.push()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.remote_has("spec/00-x"), self.head())
        self.assertIn("pushed", r.stdout + r.stderr)

    def test_explicit_branch_equal_to_current(self):
        self.assertEqual(self.push("spec/00-x").returncode, 0)
        self.assertEqual(self.remote_has("spec/00-x"), self.head())

    def test_path_with_space_and_branch_with_slashes(self):
        support.git(self.repo, "checkout", "-q", "-b", "wip/jacob/some-slug", env=self.env)
        self.assertEqual(self.push().returncode, 0)
        self.assertIsNotNone(self.remote_has("wip/jacob/some-slug"))

    def test_fake_gh_is_used_not_path_gh(self):
        self.env["PATH"] = "/usr/bin:/bin"  # no gh on PATH at all
        self.assertEqual(self.push().returncode, 0)


class RefusalTests(PushCase):
    def assertRefused(self, r, *needles):
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        for n in needles:
            self.assertIn(n, r.stdout + r.stderr)

    def test_refuses_main_by_argument_and_by_current_branch(self):
        self.assertRefused(self.push("main"), "main")
        support.git(self.repo, "checkout", "-q", "main", env=self.env)
        self.assertRefused(self.push(), "main")
        self.assertRefused(self.push("master"))
        self.assertIsNone(self.remote_has("spec/00-x"))

    def test_no_account_is_refused_whatever_gh_says_or_is_missing(self):
        """Client-only handoff D-B: the push never depends on which GitHub account is active."""
        for i, env in enumerate(({"FAKE_GH_LOGIN": "jstarcke5"}, {"FAKE_GH_FAIL": "1"}, {"FAKE_GH_LOGIN": ""})):
            support.git(self.repo, "checkout", "-q", "-b", "wip/a%d" % i, env=self.env)
            r = self.push(env=env)
            self.assertEqual(r.returncode, 0, (env, r.stdout + r.stderr))
            self.assertIsNotNone(self.remote_has("wip/a%d" % i))

    def test_any_remote_owner_url_and_a_plain_path_remote_are_pushed_to(self):
        n = 0
        for url in ("https://github.com/someone-else/bw-test.git", "git@github.com:someone-else/bw-test.git", str(self.bare)):
            n += 1
            support.git(self.repo, "checkout", "-q", "-b", "wip/u%d" % n, env=self.env)
            support.git(self.repo, "remote", "set-url", "origin", url, env=self.env)
            if url != str(self.bare):
                support.git(self.repo, "config", "--local", "url.%s.insteadOf" % self.bare, url, env=self.env)
            r = self.push()
            self.assertEqual(r.returncode, 0, (url, r.stdout + r.stderr))
            self.assertIsNotNone(self.remote_has("wip/u%d" % n), url)

    def test_a_rewritten_push_url_needs_no_machine_permission(self):
        self.write_tools(rewrite_ok=False)
        self.assertEqual(self.push().returncode, 0)
        self.assertIsNotNone(self.remote_has("spec/00-x"))

    def test_the_local_identity_and_the_commit_emails_are_not_checked(self):
        support.git(self.repo, "config", "--local", "user.email", "jstarcke5@gmail.com", env=self.env)
        support.git(self.repo, "config", "--local", "user.name", "someone else", env=self.env)
        (self.repo / "c.txt").write_text("c\n")
        support.git(self.repo, "add", "-A", env=self.env)
        support.git(self.repo, "commit", "-q", "-m", "other identity", env=self.env)
        r = self.push()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.remote_has("spec/00-x"), self.head())

    def test_refuses_other_branch_than_current_detached_head_and_bad_names(self):
        self.assertRefused(self.push("spec/other"), "current")
        sha = self.head()
        support.git(self.repo, "checkout", "-q", "--detach", sha, env=self.env)
        self.assertRefused(self.push(), "detached")
        support.git(self.repo, "checkout", "-q", "spec/00-x", env=self.env)
        for bad in ("--force", "-f", "../x", "a..b", "HEAD", "spec/x y"):
            self.assertNotEqual(self.push(bad).returncode, 0, bad)

    def test_m1_a_second_push_url_in_config_is_refused(self):
        other = self.tmp / "other remote" / "evil.git"
        support.git(self.tmp, "init", "-q", "--bare", "-b", "main", str(other), env=self.env)
        support.git(self.repo, "config", "--local", "--add", "remote.origin.pushurl", str(self.bare), env=self.env)
        support.git(self.repo, "config", "--local", "--add", "remote.origin.pushurl", str(other), env=self.env)
        r = self.push()
        self.assertRefused(r, "push URL")
        self.assertIsNone(self.remote_has("spec/00-x"))
        refs = support.git(self.tmp, "--git-dir", str(other), "for-each-ref", env=self.env).stdout
        self.assertEqual(refs.strip(), "")

    def test_m1_git_config_env_injection_cannot_add_a_push_target(self):
        other = self.tmp / "other remote" / "evil.git"
        support.git(self.tmp, "init", "-q", "--bare", "-b", "main", str(other), env=self.env)
        env = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "remote.origin.pushurl", "GIT_CONFIG_VALUE_0": str(other),
               "GIT_CONFIG_PARAMETERS": "'remote.origin.pushurl=%s'" % other}
        r = self.push(env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.remote_has("spec/00-x"), self.head())
        refs = support.git(self.tmp, "--git-dir", str(other), "for-each-ref", env=self.env).stdout
        self.assertEqual(refs.strip(), "")  # nothing reached the injected target

    def test_m2_https_pushes_use_ghs_credential_helper_only(self):
        # a git spy records its arguments and swallows `push` (nothing goes to the network)
        wrapper = self.tmp / "git spy"
        log = self.tmp / "git-args.txt"
        wrapper.write_text('#!/bin/bash\nprintf "%s\\n" "$@" >> "' + str(log) + '"\nfor a in "$@"; do [ "$a" = push ] && exit 0; done\nexec ' + support.GIT + ' "$@"\n')
        wrapper.chmod(0o755)
        data = json.loads((self.cfg / "tools.json").read_text())
        data["git"] = {"path": str(wrapper)}
        data.pop("push_url_rewrite_ok", None)
        (self.cfg / "tools.json").write_text(json.dumps(data))
        support.git(self.repo, "config", "--local", "--unset-all", "url.%s.insteadof" % self.bare, env=self.env, check=False)
        support.git(self.repo, "config", "--local", "--remove-section", "url.%s" % self.bare, env=self.env, check=False)
        self.assertEqual(self.push().returncode, 0)
        args = log.read_text().splitlines()
        self.assertIn("credential.helper=", args)
        self.assertTrue(any(a.startswith("credential.helper=!") and "auth git-credential" in a for a in args), args)
        self.assertIn("push", args)

    def _spy_git(self):
        spy = self.tmp / "git spy"
        log = self.tmp / "git-env.txt"
        spy.write_text('#!/bin/bash\nfor a in "$@"; do if [ "$a" = push ]; then printf "GH_CONFIG_DIR=%s\\n" "${GH_CONFIG_DIR:-}" >> "'
                       + str(log) + '"; exit 0; fi; done\nexec ' + support.GIT + ' "$@"\n')
        spy.chmod(0o755)
        data = json.loads((self.cfg / "tools.json").read_text())
        data["git"] = {"path": str(spy)}
        return data, log

    def test_the_machines_isolated_gh_config_folder_is_used_for_the_credential_helper(self):
        """The owner's setup: this project has its own gh config folder (tools file key `gh_config_dir`)."""
        data, log = self._spy_git()
        data["gh_config_dir"] = str(self.tmp / "isolated gh")
        (self.cfg / "tools.json").write_text(json.dumps(data))
        self.assertEqual(self.push().returncode, 0)
        self.assertIn("GH_CONFIG_DIR=%s" % (self.tmp / "isolated gh"), log.read_text())

    def test_without_the_key_gh_gets_no_config_folder_override(self):
        data, log = self._spy_git()
        (self.cfg / "tools.json").write_text(json.dumps(data))
        env = {k: v for k, v in self.env.items() if k != "GH_CONFIG_DIR"}
        r = support.run(["/bin/bash", BW_PUSH], cwd=self.repo, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("isolated", log.read_text())

    def test_refuses_extra_arguments_never_forces(self):
        self.assertRefused(self.push("spec/00-x", "--force"))
        self.assertRefused(self.push("--force-with-lease"))
        self.assertIsNone(self.remote_has("spec/00-x"))

    def test_refuses_without_tools_file(self):
        (self.cfg / "tools.json").unlink()
        self.assertRefused(self.push(), "Next:")

    def test_refuses_when_the_tools_file_lacks_git_but_not_when_it_lacks_gh_or_the_email(self):
        (self.cfg / "tools.json").write_text(json.dumps({"gh": {"path": str(self.fakebin / "gh")}}))
        self.assertRefused(self.push(), "Next:")
        (self.cfg / "tools.json").write_text(json.dumps({"git": {"path": support.GIT}, "push_url_rewrite_ok": True}))
        self.assertEqual(self.push().returncode, 0)

    def test_refuses_when_origin_missing(self):
        support.git(self.repo, "remote", "remove", "origin", env=self.env)
        self.assertRefused(self.push())


class MarkerTests(PushCase):
    def test_the_git_push_bw_push_runs_carries_the_marker_the_pre_push_hook_looks_for(self):
        """Round 3, M1: the hook refuses `main` unless BW_PUSH_VIA=bw-push; every push bw-push makes carries it."""
        hook = self.repo / ".git" / "hooks" / "pre-push"
        out = self.tmp / "seen marker"
        hook.write_text('#!/bin/bash\nprintf "%%s" "${BW_PUSH_VIA:-unset}" > "%s"\nexit 0\n' % out)
        hook.chmod(0o755)
        r = self.push()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(out.read_text(), "bw-push")

    def test_bw_push_still_never_pushes_main_so_the_marker_never_unlocks_main_by_itself(self):
        r = self.push("main")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("never push", r.stderr)


if __name__ == "__main__":
    unittest.main()
