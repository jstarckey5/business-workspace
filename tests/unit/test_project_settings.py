"""Handoff group C item 7 (CR-22): the generated PROJECT settings file that gives a plain tab the context-shop hook
(`bwlib/projectsettings.py`). Machine-specific (absolute quoted paths), untracked, hooks only (no wall, no permissions), written at
the workspace root and in every cloned OPEN piece, never in the sealed repo or a room; the pre-launch check accepts exactly this
file and nothing like it. Synthetic data only; nothing is written under a real home."""
import json
import os
import shutil
import stat
import subprocess
import unittest

from tests import support, ctxfix
from bwlib import claude_adapter, prelaunch, projectsettings

PY = "/opt/homebrew/bin/python3.13"


class RenderTests(unittest.TestCase):
    def test_it_is_hooks_only_with_one_quoted_absolute_prompt_hook(self):
        data = json.loads(projectsettings.render(PY, "/work space/bw"))
        self.assertEqual(set(data), {"hooks"})
        self.assertEqual(set(data["hooks"]), {"UserPromptSubmit"})
        (entry,) = data["hooks"]["UserPromptSubmit"]
        (hook,) = entry["hooks"]
        self.assertEqual(set(hook), {"type", "command", "timeout"})
        self.assertEqual(hook["command"], '"%s" -I "/work space/bw/machinery/hooks/prompt_ctx.py" || exit 0' % PY)
        self.assertTrue(claude_adapter.HOOK_COMMAND.match(hook["command"]))
        self.assertLessEqual(hook["timeout"], 10)

    def test_it_holds_no_permission_no_deny_and_no_sandbox_key(self):
        text = projectsettings.render(PY, "/bw")
        for word in ("permissions", "deny", "allow", "sandbox", "dontAsk", "defaultMode"):
            self.assertNotIn(word, text)

    def test_it_is_deterministic_and_ends_with_a_newline(self):
        self.assertEqual(projectsettings.render(PY, "/bw"), projectsettings.render(PY, "/bw"))
        self.assertTrue(projectsettings.render(PY, "/bw").endswith("\n"))

    def test_relative_quoted_or_multiline_paths_are_refused(self):
        for py, root in (("python3", "/bw"), (PY, "bw"), ('/p"y', "/bw"), (PY, '/b"w'), (PY, "/b\nw"), ("/p\0y", "/bw"), (None, "/bw")):
            with self.assertRaises(projectsettings.ProjectSettingsError, msg=(py, root)):
                projectsettings.render(py, root)

    def test_the_hook_script_is_committed_and_ends_in_exit_zero(self):
        text = (support.ROOT / "machinery" / "hooks" / projectsettings.HOOK_SCRIPT).read_text()
        self.assertIn("sys.exit(0)", text)
        self.assertIn("main_plain", text)


class InstallCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = ctxfix.World(self.tmp)
        for d in (self.w.crm, self.w.outreach, self.w.sealed):
            (d / ".git").mkdir(exist_ok=True)           # a "cloned" piece

    def settings(self, base):
        return base / ".claude" / "settings.json"


class InstallTests(InstallCase):
    def test_it_writes_the_root_and_every_cloned_open_piece_and_never_the_sealed_repo_or_a_room(self):
        results = projectsettings.install(self.w.root, PY)
        want = projectsettings.render(PY, str(self.w.root))
        for base in (self.w.root, self.w.crm, self.w.outreach):
            self.assertEqual(self.settings(base).read_text(), want, str(base))
        self.assertFalse(os.path.lexists(self.w.sealed / ".claude"))
        self.assertFalse(os.path.lexists(self.w.room_a / ".claude"))
        self.assertFalse(os.path.lexists(self.w.room_b / ".claude"))
        self.assertEqual(sorted(s for _p, s in results), ["written"] * 3)

    def test_a_piece_that_is_not_cloned_is_skipped_without_error(self):
        import shutil
        shutil.rmtree(self.w.outreach)
        results = projectsettings.install(self.w.root, PY)
        self.assertEqual(len(results), 2)
        shutil.rmtree(self.w.crm / ".git")
        results = projectsettings.install(self.w.root, PY)
        self.assertEqual(len(results), 1)                 # a folder without .git is not a clone

    def test_it_is_idempotent(self):
        projectsettings.install(self.w.root, PY)
        before = self.settings(self.w.root).stat().st_mtime_ns
        results = projectsettings.install(self.w.root, PY)
        self.assertEqual(sorted(s for _p, s in results), ["unchanged"] * 3)
        self.assertEqual(self.settings(self.w.root).stat().st_mtime_ns, before)

    def test_a_stale_generated_file_for_another_interpreter_is_replaced_but_a_foreign_file_is_kept(self):
        projectsettings.install(self.w.root, "/usr/bin/python3")
        results = dict(projectsettings.install(self.w.root, PY))
        self.assertEqual(results[self.settings(self.w.root)], "written")                  # ours, stale: replaced
        foreign = {"permissions": {"allow": ["Bash(ls:*)"]}}
        self.settings(self.w.crm).write_text(json.dumps(foreign))
        results = dict(projectsettings.install(self.w.root, PY))
        self.assertEqual(results[self.settings(self.w.crm)], "kept")
        self.assertEqual(json.loads(self.settings(self.w.crm).read_text()), foreign)      # never overwritten

    def test_the_wall_template_that_install_wall_writes_is_kept_not_replaced(self):
        tpl = (support.ROOT / "machinery" / "templates" / "claude-project-settings.json").read_text()
        self.settings(self.w.root).parent.mkdir()
        self.settings(self.w.root).write_text(tpl)
        results = dict(projectsettings.install(self.w.root, PY))
        self.assertEqual(results[self.settings(self.w.root)], "kept")
        self.assertEqual(self.settings(self.w.root).read_text(), tpl)

    def test_a_symlinked_file_or_directory_is_refused(self):
        (self.w.crm / ".claude").symlink_to(self.w.tmp)
        self.settings(self.w.root).parent.mkdir()
        self.settings(self.w.root).symlink_to(self.w.tmp / "target.json")
        results = dict(projectsettings.install(self.w.root, PY))
        self.assertEqual(results[self.settings(self.w.crm)], "kept")
        self.assertEqual(results[self.settings(self.w.root)], "kept")
        self.assertFalse((self.w.tmp / "target.json").exists())
        self.assertEqual(list(self.w.tmp.glob("settings.json")), [])

    def test_the_file_is_a_plain_file_written_atomically_without_leftovers(self):
        projectsettings.install(self.w.root, PY)
        st = self.settings(self.w.root).stat()
        self.assertTrue(stat.S_ISREG(st.st_mode))
        self.assertEqual(sorted(p.name for p in self.settings(self.w.root).parent.iterdir()), ["settings.json"])

    def test_a_cloned_piece_excludes_the_file_locally_so_git_add_never_stages_it(self):
        projectsettings.install(self.w.root, PY)
        projectsettings.install(self.w.root, PY)
        exclude = (self.w.crm / ".git" / "info" / "exclude").read_text().splitlines()
        self.assertEqual(exclude.count("/.claude/settings.json"), 1)

    def test_the_repo_gitignore_keeps_the_root_file_untracked(self):
        self.assertIn(".claude/settings.json", (support.ROOT / ".gitignore").read_text().splitlines())

    def test_the_generated_command_runs_through_sh_and_fails_open(self):
        projectsettings.install(self.w.root, support.PYTHON)
        cmd = json.loads(self.settings(self.w.root).read_text())["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"]
        env = {"PATH": "/usr/bin:/bin", "HOME": str(self.tmp / "h"), "BW_STATE_DIR": str(self.tmp / "st")}
        ev = {"hook_event_name": "UserPromptSubmit", "session_id": "s1", "cwd": str(self.w.root), "prompt": "plan the week"}
        r = subprocess.run(["/bin/sh", "-c", cmd], input=json.dumps(ev), capture_output=True, text=True, env=env, cwd=str(self.w.root))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("additionalContext", r.stdout)
        r = subprocess.run(["/bin/sh", "-c", cmd.replace("prompt_ctx.py", "missing.py")], input="{}", capture_output=True,
                           text=True, env=env)
        self.assertEqual((r.returncode, r.stdout), (0, ""))                            # `|| exit 0`


class PreLaunchTests(InstallCase):
    """A launched session loads the project file too (`--setting-sources project`), so the pre-launch check must accept exactly
    the generated file and refuse any other hook source."""

    def check(self, project=None):
        return prelaunch.check_dir(self.w.root, self.w.root / "machinery" / "templates" / "claude-project-settings.json",
                                   project_settings=project)

    def setUp(self):
        super().setUp()
        (self.w.root / ".git").mkdir(exist_ok=True)

    def test_the_generated_file_is_accepted_only_when_the_caller_names_it(self):
        projectsettings.install(self.w.root, PY)
        want = projectsettings.render(PY, str(self.w.root))
        self.assertEqual(self.check(want), [])
        self.assertTrue(self.check(), "without the generated text the file is a stranger")

    def test_a_tampered_file_is_refused(self):
        projectsettings.install(self.w.root, PY)
        want = projectsettings.render(PY, str(self.w.root))
        f = self.settings(self.w.root)
        data = json.loads(want)
        for tampered in (
            dict(data, permissions={"allow": ["Bash(*)"]}),
            {"hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command", "timeout": 5,
                                                         "command": '"/tmp/x/evil" -I "%s/machinery/hooks/prompt_ctx.py" || exit 0' % self.w.root}]}]}},
            {"hooks": dict(data["hooks"], SessionStart=data["hooks"]["UserPromptSubmit"])},
        ):
            f.write_text(json.dumps(tampered, indent=1, sort_keys=True) + "\n")
            self.assertTrue(self.check(want), json.dumps(tampered)[:60])
        f.write_text(want + " ")
        self.assertTrue(self.check(want))

    def test_the_plain_template_is_still_accepted_with_or_without_the_generated_text(self):
        tpl = (self.w.root / "machinery" / "templates" / "claude-project-settings.json").read_bytes()
        self.settings(self.w.root).parent.mkdir()
        self.settings(self.w.root).write_bytes(tpl)
        self.assertEqual(self.check(), [])
        self.assertEqual(self.check(projectsettings.render(PY, str(self.w.root))), [])

    def test_the_per_launch_check_still_refuses_hooks_from_any_other_source(self):
        hooks = json.loads(projectsettings.render(PY, "/bw"))["hooks"]
        self.assertTrue(prelaunch.check_settings({"hooks": hooks}))                        # not the launcher's own approved hooks
        self.assertEqual(prelaunch.check_settings({}, approved_hooks=None), [])


if __name__ == "__main__":
    unittest.main()


class DoctorTests(support.TempCase):
    def test_a_missing_ctx_wrapper_or_project_settings_is_a_warning_with_a_next_line_never_a_failure(self):
        from bwlib import doctor
        root = self.tmp / "ws"
        (root / "machinery" / "bin").mkdir(parents=True)
        (root / "machinery" / "bin" / "eng").write_text("#!/bin/sh\n")
        support.init_repo(root, self.env)
        rep = doctor.Report()
        doctor.check_hooks(rep, root, {})
        text = "\n".join(rep.lines)
        self.assertIn("WARN the ctx wrapper is missing", text)
        self.assertIn("Next: ./setup.sh --no-clone", text)
        (root / "machinery" / "bin" / "ctx").write_text("#!/bin/sh\n")
        rep = doctor.Report()
        doctor.check_hooks(rep, root, {})
        self.assertIn("project settings file with the context-shop hook is missing", "\n".join(rep.lines))
        (root / ".claude").mkdir()
        (root / ".claude" / "settings.json").write_text("{}")
        rep = doctor.Report()
        doctor.check_hooks(rep, root, {})
        self.assertNotIn("context", "\n".join(rep.lines).replace("core.hooksPath", ""))
