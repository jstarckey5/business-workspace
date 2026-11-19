"""setup.sh in a fixture tree whose path contains a space, with a fake `gh` on PATH."""
import hashlib
import json
import os
import unittest
from pathlib import Path

from tests import support

NOREPLY = "4242+jstarckey5@users.noreply.github.com"


class SetupCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.root = self.tmp / "work space" / "business-workspace"
        support.copy_repo_files(self.root)
        support.init_repo(self.root, self.env)
        support.git(self.root, "add", "-A", env=self.env)
        support.git(self.root, "commit", "-q", "-m", "fixture", env=self.env)
        self.fakebin = self.tmp / "fake bin"
        support.make_fake_gh(self.fakebin)
        self.env["PATH"] = "%s:/usr/bin:/bin" % self.fakebin
        self.cfg = Path(self.env["BW_CONFIG_DIR"])
        self.state = Path(self.env["BW_STATE_DIR"])
        self.remote_base = self.tmp / "remote base"
        self.remote_base.mkdir()

    def setup(self, *args, env=None, stdin=""):
        e = dict(self.env)
        e.update(env or {})
        return support.run(["/bin/bash", self.root / "setup.sh", "--python", support.PYTHON, *args],
                           cwd=self.root, env=e, input=stdin)

    def make_remote(self, name):
        bare = self.remote_base / (name + ".git")
        work = self.tmp / ("seed " + name)
        support.git(self.tmp, "init", "-q", "--bare", "-b", "main", str(bare), env=self.env)
        support.init_repo(work, self.env, name="seed", email="seed@example.invalid")
        (work / "README.md").write_text("seed\n")
        support.git(work, "add", "-A", env=self.env)
        support.git(work, "commit", "-q", "-m", "seed", env=self.env)
        support.git(work, "push", "-q", str(bare), "HEAD:refs/heads/main", env=self.env)
        return bare

    def cfg_hash(self):
        return support.tree_hash(self.cfg) if self.cfg.exists() else None

    def tools(self):
        return json.loads((self.cfg / "tools.json").read_text())


class RefusalTests(SetupCase):
    def test_wrong_github_account_refuses_before_any_write(self):
        r = self.setup("--yes", "--no-clone", env={"FAKE_GH_LOGIN": "jstarcke5"})
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("jstarckey5", r.stdout + r.stderr)
        self.assertFalse(self.cfg.exists())
        self.assertFalse(self.state.exists())
        self.assertFalse((self.root / "machinery" / "bin" / "eng").exists())
        r = support.git(self.root, "config", "--local", "--get", "core.hooksPath", env=self.env, check=False)
        self.assertNotEqual(r.returncode, 0)

    def test_empty_gh_answer_refuses(self):
        r = self.setup("--yes", "--no-clone", env={"FAKE_GH_LOGIN": ""})
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(self.cfg.exists())

    def test_gh_failure_refuses(self):
        r = self.setup("--yes", "--no-clone", env={"FAKE_GH_FAIL": "1"})
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(self.cfg.exists())

    def test_missing_gh_refuses(self):
        self.env["PATH"] = "/usr/bin:/bin"
        r = self.setup("--yes", "--no-clone")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Next:", r.stdout + r.stderr)
        self.assertFalse(self.cfg.exists())

    def test_wrong_python_refuses_before_any_write(self):
        fake = self.tmp / "fake python"
        fake.write_text("#!/bin/bash\nexit 1\n")
        fake.chmod(0o755)
        r = support.run(["/bin/bash", self.root / "setup.sh", "--yes", "--no-clone", "--python", fake],
                        cwd=self.root, env=self.env)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Next:", r.stdout + r.stderr)
        self.assertFalse(self.cfg.exists())

    def test_creating_config_dirs_needs_consent(self):
        r = self.setup("--no-clone", stdin="")  # not a terminal, no --yes
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--yes", r.stdout + r.stderr)
        self.assertFalse(self.cfg.exists())
        self.assertFalse(self.state.exists())

    def test_bad_email_refuses_before_any_write(self):
        r = self.setup("--yes", "--no-clone", "--email", "not an email\nx")
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(self.cfg.exists())

    def test_unknown_option_refuses(self):
        self.assertNotEqual(self.setup("--yes", "--frobnicate").returncode, 0)
        self.assertFalse(self.cfg.exists())


class HappyPathTests(SetupCase):
    def test_creates_dirs_tools_file_wrapper_identity_and_hooks(self):
        r = self.setup("--yes", "--no-clone", "--model-pin", "claude-sonnet-5-5")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.cfg.stat().st_mode & 0o777, 0o700)
        self.assertEqual(self.state.stat().st_mode & 0o777, 0o700)
        tf = self.cfg / "tools.json"
        self.assertEqual(tf.stat().st_mode & 0o777, 0o600)
        t = self.tools()
        self.assertEqual(t["commit_email"], NOREPLY)
        self.assertEqual(t["github_owner"], "jstarckey5")
        self.assertEqual(t["expected_collaborators"], 1)
        self.assertEqual(t["model_pin"], "claude-sonnet-5-5")
        self.assertEqual(t["python"]["path"], support.PYTHON)
        real = os.path.realpath(support.PYTHON)
        self.assertEqual(t["python"]["real_path"], real)
        self.assertEqual(t["python"]["sha256"], hashlib.sha256(Path(real).read_bytes()).hexdigest())
        for tool in ("git", "gh", "jq"):
            self.assertTrue(os.path.isabs(t[tool]["path"]), tool)
        self.assertEqual(t["gh"]["path"], str(self.fakebin / "gh"))
        # identity and hooks are repo-local
        g = lambda k: support.git(self.root, "config", "--local", "--get", k, env=self.env).stdout.strip()
        self.assertEqual(g("user.name"), "jstarckey5")
        self.assertEqual(g("user.email"), NOREPLY)
        self.assertEqual(g("core.hooksPath"), ".githooks")
        # the wrapper works with an empty PATH
        eng = self.root / "machinery" / "bin" / "eng"
        out = support.run([eng, "--version"], env=dict(self.env, PATH=""))
        self.assertEqual(out.returncode, 0, out.stderr)
        # the engctl wrapper too
        engctl = self.root / "machinery" / "bin" / "engctl"
        self.assertTrue(engctl.is_file() and engctl.stat().st_mode & 0o111)
        self.assertIn(" engctl ", engctl.read_text())
        # the dedicated context-shop binary (spec 05a): its own entry point, runs with an empty PATH, no other eng form
        ctx = self.root / "machinery" / "bin" / "ctx"
        self.assertTrue(ctx.is_file() and ctx.stat().st_mode & 0o111)
        self.assertIn("machinery/lib/ctx.py", ctx.read_text())
        self.assertNotIn("eng.py", ctx.read_text())
        out = support.run([ctx, "status"], env=dict(self.env, PATH=""))
        self.assertEqual((out.returncode, out.stdout), (2, ""))
        self.assertIn("usage: ctx", out.stderr)
        # registry generated as pending
        pieces = json.loads((self.root / "registry" / "pieces.yaml").read_text())
        self.assertEqual([p["id"] for p in pieces], ["pc_clients", "pc_business", "pc_outreach"])
        self.assertTrue(all(p["pending"] for p in pieces))

    def test_installs_ctx_and_the_context_shop_for_a_plain_tab(self):
        """Handoff group C item 7 (CR-22): one `./setup.sh` leaves `ctx` runnable, the open index built, and a generated project
        settings file whose hook gives a PLAIN tab (no launcher) a context-shop basket. Nothing is written to a real home."""
        r = self.setup("--yes", "--no-clone")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        ctx = self.root / "machinery" / "bin" / "ctx"
        self.assertTrue(ctx.is_file() and ctx.stat().st_mode & 0o111)
        idx = self.root / ".derived" / "ctx-free.json"
        self.assertTrue(idx.is_file(), r.stdout)
        out = support.run([ctx, "plan", "--need", "type=lens"], cwd=self.root, env=dict(self.env, PATH=""))
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("BEGIN-FENCE-", out.stdout)
        settings = self.root / ".claude" / "settings.json"
        data = json.loads(settings.read_text())
        self.assertEqual(set(data), {"hooks"})
        cmd = data["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"]
        self.assertIn(support.PYTHON, cmd)
        self.assertIn(str(self.root / "machinery" / "hooks" / "prompt_ctx.py"), cmd)
        ev = {"hook_event_name": "UserPromptSubmit", "session_id": "plain-1", "cwd": str(self.root), "permission_mode": "default",
              "prompt": "who are our competitors?"}
        run = lambda prompt: support.run(["/bin/sh", "-c", cmd], cwd=self.root, env=dict(self.env, PATH="/usr/bin:/bin"),   # noqa: E731
                                         input=json.dumps(dict(ev, prompt=prompt)))
        hit = run("who are our competitors?")
        self.assertEqual(hit.returncode, 0, hit.stderr)
        self.assertIn("BEGIN-FENCE-", json.loads(hit.stdout)["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(run("what is the capital of France?").stdout, "")
        # no launcher record exists, and the hook wrote nothing into the state directory
        self.assertFalse((self.state / "sessions").exists())
        self.assertFalse((self.state / "hooks").exists())
        self.assertIn("context shop", r.stdout)

    def test_the_shop_install_is_idempotent_and_never_replaces_a_file_it_did_not_write(self):
        self.assertEqual(self.setup("--yes", "--no-clone").returncode, 0)
        settings = self.root / ".claude" / "settings.json"
        before = (settings.read_bytes(), settings.stat().st_mtime_ns)
        r = self.setup("--yes", "--no-clone")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((settings.read_bytes(), settings.stat().st_mtime_ns), before)
        settings.write_text('{"permissions": {"allow": ["Bash(ls:*)"]}}\n')
        r = self.setup("--yes", "--no-clone")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)                     # a foreign file is a note, never a failure
        self.assertEqual(json.loads(settings.read_text()), {"permissions": {"allow": ["Bash(ls:*)"]}})
        self.assertIn("kept", r.stdout)

    def test_a_cloned_open_piece_gets_the_shop_too_and_the_sealed_repo_never_does(self):
        for name in ("bw-clients", "bw-business", "bw-outreach"):
            self.make_remote(name)
        r = self.setup("--yes", "--remote-base", str(self.remote_base))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        want = (self.root / ".claude" / "settings.json").read_text()
        self.assertEqual((self.root / "pieces" / "business" / ".claude" / "settings.json").read_text(), want)
        self.assertEqual((self.root / "pieces" / "outreach" / ".claude" / "settings.json").read_text(), want)
        self.assertFalse((self.root / "pieces" / "clients" / ".claude").exists())
        # the piece's own git never sees the generated file
        st = support.git(self.root / "pieces" / "business", "status", "--porcelain", env=self.env).stdout
        self.assertNotIn(".claude", st)

    def test_existing_broad_directories_are_tightened_to_700(self):
        self.cfg.mkdir(parents=True)
        self.state.mkdir(parents=True)
        os.chmod(self.cfg, 0o755)
        os.chmod(self.state, 0o755)
        self.assertEqual(self.setup("--no-clone").returncode, 0)  # dirs exist: no consent needed
        self.assertEqual(self.cfg.stat().st_mode & 0o777, 0o700)
        self.assertEqual(self.state.stat().st_mode & 0o777, 0o700)

    def test_global_git_config_is_never_touched(self):
        home_cfg = Path(self.env["HOME"]) / ".gitconfig"
        self.setup("--yes", "--no-clone")
        self.assertFalse(home_cfg.exists())
        r = support.git(self.root, "config", "--global", "--list", env=self.env, check=False)
        self.assertEqual(r.stdout.strip(), "")

    def test_email_override_is_used_and_kept(self):
        self.assertEqual(self.setup("--yes", "--no-clone", "--email", "me@example.invalid").returncode, 0)
        self.assertEqual(self.tools()["commit_email"], "me@example.invalid")
        self.assertEqual(self.setup("--yes", "--no-clone").returncode, 0)  # rerun without the flag
        self.assertEqual(self.tools()["commit_email"], "me@example.invalid")

    def test_idempotent_tree_and_config_unchanged(self):
        self.assertEqual(self.setup("--yes", "--no-clone", "--model-pin", "m1").returncode, 0)
        tree1, cfg1 = support.tree_hash(self.root), self.cfg_hash()
        gc1 = support.git(self.root, "config", "--local", "--list", env=self.env).stdout
        self.assertEqual(self.setup("--yes", "--no-clone").returncode, 0)
        self.assertEqual(support.tree_hash(self.root), tree1)
        self.assertEqual(self.cfg_hash(), cfg1)
        self.assertEqual(support.git(self.root, "config", "--local", "--list", env=self.env).stdout, gc1)

    def test_rerun_preserves_user_set_keys(self):
        self.setup("--yes", "--no-clone", "--model-pin", "m1")
        t = self.tools()
        t["sealed_repo_path"] = "/somewhere else/clients"
        t["expected_collaborators"] = 2
        t["effort"] = "high"
        (self.cfg / "tools.json").write_text(json.dumps(t))
        self.setup("--yes", "--no-clone")
        t2 = self.tools()
        self.assertEqual((t2["sealed_repo_path"], t2["expected_collaborators"], t2["effort"], t2["model_pin"]),
                         ("/somewhere else/clients", 2, "high", "m1"))

    def test_rerun_after_tool_change_updates_the_recorded_hash(self):
        self.setup("--yes", "--no-clone")
        t = self.tools()
        t["python"]["sha256"] = "0" * 64
        (self.cfg / "tools.json").write_text(json.dumps(t))
        self.setup("--yes", "--no-clone")
        self.assertNotEqual(self.tools()["python"]["sha256"], "0" * 64)

    def test_repairs_wrong_local_identity_on_rerun(self):
        self.setup("--yes", "--no-clone")
        support.git(self.root, "config", "--local", "user.email", "jstarcke5@gmail.com", env=self.env)
        self.setup("--yes", "--no-clone")
        self.assertEqual(support.git(self.root, "config", "--local", "--get", "user.email",
                                     env=self.env).stdout.strip(), NOREPLY)


class SubRepoTests(SetupCase):
    def test_existing_remote_cloned_missing_skipped_with_notice(self):
        self.make_remote("bw-business")
        r = self.setup("--yes", "--remote-base", self.remote_base)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        biz = self.root / "pieces" / "business"
        self.assertTrue((biz / ".git").exists())
        self.assertTrue((biz / "README.md").exists())
        out = r.stdout + r.stderr
        self.assertIn("bw-outreach", out)
        self.assertIn("skipped", out)
        self.assertFalse((self.root / "pieces" / "outreach").exists())
        self.assertFalse((self.root / "pieces" / "clients").exists())

    def test_clone_gets_identity_and_absolute_hooks_path(self):
        self.make_remote("bw-business")
        self.setup("--yes", "--remote-base", self.remote_base)
        biz = self.root / "pieces" / "business"
        g = lambda k: support.git(biz, "config", "--local", "--get", k, env=self.env).stdout.strip()
        self.assertEqual(g("user.name"), "jstarckey5")
        self.assertEqual(g("user.email"), NOREPLY)
        self.assertEqual(g("core.hooksPath"), str(self.root / ".githooks"))

    def test_hooks_do_not_run_during_clone(self):
        self.make_remote("bw-business")
        tpl = self.tmp / "git template" / "hooks"
        tpl.mkdir(parents=True)
        marker = self.tmp / "clone marker"
        hook = tpl / "post-checkout"
        hook.write_text("#!/bin/sh\necho ran >> '%s'\n" % marker)
        hook.chmod(0o755)
        self.setup("--yes", "--remote-base", self.remote_base, env={"GIT_TEMPLATE_DIR": str(tpl.parent)})
        self.assertTrue((self.root / "pieces" / "business" / ".git").exists())
        self.assertFalse(marker.exists())

    def test_rerun_with_existing_clone_is_idempotent_and_repairs_identity(self):
        self.make_remote("bw-business")
        self.setup("--yes", "--remote-base", self.remote_base)
        biz = self.root / "pieces" / "business"
        support.git(biz, "config", "--local", "user.email", "wrong@example.invalid", env=self.env)
        tree1 = support.tree_hash(self.root)
        self.setup("--yes", "--remote-base", self.remote_base)
        self.assertEqual(support.git(biz, "config", "--local", "--get", "user.email", env=self.env).stdout.strip(),
                         NOREPLY)
        self.assertEqual(support.tree_hash(self.root), tree1)

    def test_sealed_repo_path_from_tools_file_is_honoured(self):
        self.make_remote("bw-clients")
        self.setup("--yes", "--no-clone")
        t = self.tools()
        outside = self.tmp / "sealed outside" / "clients"
        t["sealed_repo_path"] = str(outside)
        (self.cfg / "tools.json").write_text(json.dumps(t))
        self.setup("--yes", "--remote-base", self.remote_base)
        self.assertTrue((outside / ".git").exists())
        self.assertFalse((self.root / "pieces" / "clients").exists())

    def test_no_clone_flag_skips_cloning(self):
        self.make_remote("bw-business")
        self.setup("--yes", "--no-clone", "--remote-base", self.remote_base)
        self.assertFalse((self.root / "pieces" / "business").exists())


if __name__ == "__main__":
    unittest.main()
