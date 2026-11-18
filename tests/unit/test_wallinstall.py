"""Spec 07d / 02a: `eng doctor --install-wall` (= `eng admin install-wall`) writes the project `.claude/settings.json` of the OWNER's
real folder from `machinery/templates/claude-project-settings.json`, so a plain `claude` started in the tree gets the deny rules
(plain starts stay outside every guarantee: DESIGN 2.3). What must hold:

- person only: the sentinel, the agent-ancestry check, a controlling terminal and a typed confirmation of the content digest;
- NEVER by default (`eng doctor` alone writes nothing) and never in the builder's checkout: it refuses in a linked worktree, and
  while the real-data gate is not recorded in `docs/decisions.md` (the 07d record), each with a `Next:` line;
- idempotent: a file equal to the template is a no-op; a different one is described by key names only (never a value) and refused
  unless the owner passes `--replace`;
- the file is the template byte for byte, with no sandbox block (the default `enforce: rules`), written atomically, never through
  a symlink or hard link, and the pre-launch baseline check (T17a) accepts it and refuses anything else.
Synthetic folders only; nothing here touches the real checkout."""
import io
import json
import os
import re
import stat
import unittest
from pathlib import Path
from unittest import mock

from tests import support, approvefix
from bwlib import approve, cli, prelaunch, wallinstall

REPO = Path(__file__).resolve().parents[2]
TEMPLATE = REPO / "machinery" / "templates" / "claude-project-settings.json"
GATE_LINE = "Real-data gate: open 2026-12-01"


class WallCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.root = self.tmp / "owner folder"
        (self.root / ".git").mkdir(parents=True)
        (self.root / "machinery" / "templates").mkdir(parents=True)
        (self.root / "machinery" / "templates" / "claude-project-settings.json").write_bytes(TEMPLATE.read_bytes())
        (self.root / "docs").mkdir()
        self.record_gate()
        self.cfg = self.tmp / "cfg"
        self.cfg.mkdir()

    def record_gate(self, text=GATE_LINE):
        (self.root / "docs" / "decisions.md").write_text("# Decisions\n\n- earlier line\n%s\n" % text)

    def deps(self, answers=None, sentinel=None, tty_error=None):
        self.tty = approvefix.FakeTty(answers if answers is not None else [approvefix.digest_prefix(12)])
        self.out, self.err = io.StringIO(), io.StringIO()

        def open_tty():
            if tty_error:
                raise approve.terminal.TerminalError(tty_error)
            return self.tty
        return approve.Deps(root=self.root, sentinel=sentinel or (lambda: (True, 0, "")), table=lambda: {}, open_tty=open_tty,
                            out=self.out, err=self.err, config_dir=self.cfg)

    def wall(self, argv=(), **kw):
        d = self.deps(**kw)
        rc = approve.run_admin(["install-wall"] + list(argv), d)
        return rc, self.out.getvalue(), self.err.getvalue()

    @property
    def target(self):
        return self.root / ".claude" / "settings.json"


class RefusalTests(WallCase):
    def test_it_refuses_while_the_real_data_gate_is_not_recorded(self):
        (self.root / "docs" / "decisions.md").write_text("# Decisions\n\n- nothing about a gate\n")
        rc, out, err = self.wall()
        self.assertEqual(rc, approve.EXIT_FAIL)
        self.assertRegex(err, r"Next: .*docs/decisions\.md")
        self.assertIn("Real-data gate: open", err)
        self.assertFalse(self.target.exists())
        self.assertEqual(self.tty.shown, [])                       # it did not even ask

    def test_it_refuses_without_a_decisions_file_or_with_a_symlinked_one(self):
        (self.root / "docs" / "decisions.md").unlink()
        self.assertEqual(self.wall()[0], approve.EXIT_FAIL)
        real = self.tmp / "elsewhere.md"
        real.write_text(GATE_LINE + "\n")
        (self.root / "docs" / "decisions.md").symlink_to(real)
        rc, _o, err = self.wall()
        self.assertEqual(rc, approve.EXIT_FAIL)
        self.assertFalse(self.target.exists())

    def test_the_gate_record_has_one_exact_form(self):
        good = ("Real-data gate: open 2026-12-01", "- Real-data gate: open 2026-12-01", "- **Real-data gate:** open 2026-12-01",
                "**Real-data gate: open 2026-12-01**", "real-data gate: open 2027-01-31 (both operators)")
        for line in good:
            self.record_gate(line)
            self.assertEqual(wallinstall.gate_state(self.root)[0], "open", line)
        bad = ("Real-data gate: open", "Real-data gate: open 2026-13-40", "Real-data gate: open 12/01/2026",
               "the real-data gate is open for the first client", "Real-data gate: maybe 2026-12-01", "Real-data gate:open2026-12-01",
               "Real data gate: open 2026-12-01", "xReal-data gate: open 2026-12-01")
        for line in bad:
            self.record_gate(line)
            self.assertIsNone(wallinstall.gate_state(self.root), line)

    def test_a_line_inside_a_code_block_is_an_example_not_a_record(self):
        self.record_gate("```\n%s\n```" % GATE_LINE)
        self.assertIsNone(wallinstall.gate_state(self.root))
        self.assertEqual(self.wall()[0], approve.EXIT_FAIL)

    def test_the_last_status_line_wins_so_a_later_closed_line_shuts_it_again(self):
        self.record_gate("%s\nReal-data gate: closed 2026-12-15" % GATE_LINE)
        self.assertEqual(wallinstall.gate_state(self.root)[0], "closed")
        rc, _o, err = self.wall()
        self.assertEqual(rc, approve.EXIT_FAIL)
        self.assertIn("closed", err)
        self.record_gate("Real-data gate: closed 2026-12-15\nReal-data gate: open 2027-01-02")
        self.assertEqual(wallinstall.gate_state(self.root)[0], "open")

    def test_it_refuses_in_a_linked_worktree_even_with_the_gate_recorded(self):
        (self.root / ".git").rmdir()
        (self.root / ".git").write_text("gitdir: /somewhere/.git/worktrees/x\n")
        rc, out, err = self.wall()
        self.assertEqual(rc, approve.EXIT_FAIL)
        self.assertRegex(err, r"worktree")
        self.assertIn("Next:", err)
        self.assertFalse(self.target.exists())

    def test_it_refuses_inside_a_claude_worktrees_folder_and_outside_a_git_checkout(self):
        wt = self.tmp / "ws" / ".claude" / "worktrees" / "feature"
        wt.mkdir(parents=True)
        for sub in ("machinery/templates", "docs"):
            (wt / sub).mkdir(parents=True)
        (wt / ".git").mkdir()
        (wt / "machinery" / "templates" / "claude-project-settings.json").write_bytes(TEMPLATE.read_bytes())
        (wt / "docs" / "decisions.md").write_text(GATE_LINE + "\n")
        self.root = wt
        self.assertEqual(self.wall()[0], approve.EXIT_FAIL)
        self.assertFalse((wt / ".claude" / "settings.json").exists())
        import shutil
        shutil.rmtree(self.root / ".git")
        self.assertEqual(self.wall()[0], approve.EXIT_FAIL)

    def test_it_refuses_for_an_agent_without_asking_or_writing(self):
        rc, out, err = self.wall(sentinel=lambda: (False, approve.EXIT_AGENT, "REFUSED: run in a terminal"))
        self.assertEqual(rc, approve.EXIT_AGENT)
        self.assertFalse(self.target.exists())
        self.assertEqual(self.tty.shown, [])

    def test_it_refuses_without_a_terminal(self):
        rc, out, err = self.wall(tty_error="no controlling terminal")
        self.assertEqual(rc, approve.EXIT_NO_TTY)
        self.assertFalse(self.target.exists())

    def test_a_wrong_or_empty_confirmation_writes_nothing(self):
        for typed in ("", "nope", "0" * 12, "x" * 40):
            rc, out, err = self.wall(answers=[typed])
            self.assertEqual(rc, approve.EXIT_NOT_CONFIRMED, typed)
            self.assertFalse(self.target.exists(), typed)
            self.assertFalse((self.root / ".claude").exists() and any((self.root / ".claude").iterdir()), typed)

    def test_unknown_arguments_are_usage_errors_and_write_nothing(self):
        for argv in (["--force"], ["x"], ["--replace", "--replace"], ["--replace=1"]):
            rc, out, err = self.wall(argv)
            self.assertEqual(rc, approve.EXIT_USAGE, argv)
            self.assertFalse(self.target.exists(), argv)


class InstallTests(WallCase):
    def test_a_confirmed_install_writes_the_template_byte_for_byte_with_no_sandbox_block(self):
        rc, out, err = self.wall()
        self.assertEqual(rc, approve.EXIT_OK, err)
        self.assertEqual(self.target.read_bytes(), TEMPLATE.read_bytes())
        data = json.loads(self.target.read_text())
        self.assertNotIn("sandbox", data)
        self.assertEqual(stat.S_IMODE(self.target.stat().st_mode), 0o644)
        self.assertIn("installed", out)
        self.assertRegex(out, r"Next: .*eng doctor")

    def test_the_prompt_shows_what_will_be_written_and_its_digest(self):
        self.wall()
        shown = "\n".join(self.tty.shown)
        self.assertIn(".claude/settings.json", shown)
        self.assertRegex(shown, r"sha256:[0-9a-f]{64}")
        self.assertIn("Bash(osascript:*)", shown)

    def test_a_second_run_is_a_no_op_that_asks_nothing(self):
        self.wall()
        before = self.target.stat()
        rc, out, err = self.wall(answers=[])
        self.assertEqual(rc, approve.EXIT_OK, err)
        self.assertIn("already installed", out)
        after = self.target.stat()
        self.assertEqual((before.st_ino, before.st_mtime_ns), (after.st_ino, after.st_mtime_ns))
        self.assertEqual(self.tty.shown, [])

    def test_an_existing_equal_file_is_a_no_op_even_with_replace(self):
        self.target.parent.mkdir()
        self.target.write_bytes(TEMPLATE.read_bytes())
        rc, out, err = self.wall(["--replace"], answers=[])
        self.assertEqual(rc, approve.EXIT_OK)
        self.assertIn("already installed", out)

    def test_a_different_file_is_described_by_key_names_and_refused_without_replace(self):
        self.target.parent.mkdir()
        mine = {"disableClaudeAiConnectors": False, "env": {"NESTED_SETTING": "value-not-to-print-qq"},
                "permissions": {"defaultMode": "acceptEdits"}}
        self.target.write_text(json.dumps(mine))
        rc, out, err = self.wall(answers=[])
        self.assertEqual(rc, approve.EXIT_FAIL)
        self.assertIn("--replace", err)
        self.assertIn("Next:", err)
        self.assertIn("env", err)                                    # a key name only in the file
        self.assertNotIn("value-not-to-print-qq", err + out)        # never a value
        self.assertNotIn("NESTED_SETTING", err + out)                  # not even nested key names
        self.assertEqual(json.loads(self.target.read_text()), mine)
        self.assertEqual(self.tty.shown, [])

    def test_replace_overwrites_a_different_file_only_after_the_typed_confirmation(self):
        self.target.parent.mkdir()
        self.target.write_text('{"permissions": {"defaultMode": "acceptEdits"}}')
        rc, out, err = self.wall(["--replace"], answers=["wrong"])
        self.assertEqual(rc, approve.EXIT_NOT_CONFIRMED)
        self.assertIn("acceptEdits", self.target.read_text())
        rc, out, err = self.wall(["--replace"])
        self.assertEqual(rc, approve.EXIT_OK, err)
        self.assertEqual(self.target.read_bytes(), TEMPLATE.read_bytes())

    def test_an_unparseable_existing_file_is_refused_the_same_way(self):
        self.target.parent.mkdir()
        self.target.write_text("{broken")
        rc, out, err = self.wall(answers=[])
        self.assertEqual(rc, approve.EXIT_FAIL)
        self.assertIn("--replace", err)
        self.assertEqual(self.target.read_text(), "{broken")

    def test_other_files_in_the_claude_folder_are_left_alone(self):
        (self.root / ".claude").mkdir()
        (self.root / ".claude" / "skills").mkdir()
        (self.root / ".claude" / "skills" / "keep.md").write_text("x")
        self.assertEqual(self.wall()[0], approve.EXIT_OK)
        self.assertEqual((self.root / ".claude" / "skills" / "keep.md").read_text(), "x")

    def test_no_temporary_file_is_left_behind(self):
        self.wall()
        self.assertEqual(sorted(p.name for p in (self.root / ".claude").iterdir()), ["settings.json"])

    def test_a_symlinked_claude_folder_or_settings_file_is_refused(self):
        real = self.tmp / "real claude"
        real.mkdir()
        (self.root / ".claude").symlink_to(real)
        self.assertEqual(self.wall()[0], approve.EXIT_FAIL)
        self.assertEqual(list(real.iterdir()), [])
        (self.root / ".claude").unlink()
        (self.root / ".claude").mkdir()
        elsewhere = self.tmp / "elsewhere.json"
        elsewhere.write_text("{}")
        self.target.symlink_to(elsewhere)
        self.assertEqual(self.wall(["--replace"])[0], approve.EXIT_FAIL)
        self.assertEqual(elsewhere.read_text(), "{}")

    def test_a_hard_linked_or_non_regular_settings_file_is_refused(self):
        (self.root / ".claude").mkdir()
        other = self.tmp / "other.json"
        other.write_text("{}")
        os.link(other, self.target)
        self.assertEqual(self.wall(["--replace"])[0], approve.EXIT_FAIL)
        self.assertEqual(other.read_text(), "{}")
        self.target.unlink()
        self.target.mkdir()
        self.assertEqual(self.wall(["--replace"])[0], approve.EXIT_FAIL)

    def test_a_claude_entry_that_is_a_file_is_refused(self):
        (self.root / ".claude").write_text("x")
        self.assertEqual(self.wall()[0], approve.EXIT_FAIL)
        self.assertEqual((self.root / ".claude").read_text(), "x")


class TemplateTests(WallCase):
    def template(self, text=None, delete=False):
        t = self.root / "machinery" / "templates" / "claude-project-settings.json"
        if delete:
            t.unlink()
        else:
            t.write_text(text)

    def test_a_missing_or_broken_template_is_refused(self):
        self.template(delete=True)
        self.assertEqual(self.wall()[0], approve.EXIT_FAIL)
        self.template("{broken")
        self.assertEqual(self.wall()[0], approve.EXIT_FAIL)
        self.template('{"a": 1, "a": 2}')
        self.assertEqual(self.wall()[0], approve.EXIT_FAIL)
        self.assertFalse(self.target.exists())

    def test_a_template_with_a_sandbox_block_is_refused_because_rules_is_the_default(self):
        self.template(json.dumps({"permissions": {"deny": []}, "sandbox": {"enabled": True}}))
        rc, out, err = self.wall()
        self.assertEqual(rc, approve.EXIT_FAIL)
        self.assertIn("sandbox", err)
        self.assertFalse(self.target.exists())

    def test_a_template_that_is_not_an_object_or_holds_a_machine_path_is_refused(self):
        self.template("[1, 2]")
        self.assertEqual(self.wall()[0], approve.EXIT_FAIL)
        self.template(json.dumps({"permissions": {"deny": ["Read(/Users/someone/secret)"]}}))
        rc, out, err = self.wall()
        self.assertEqual(rc, approve.EXIT_FAIL)
        self.assertIn("path", err)


class BaselineTests(WallCase):
    """T17a: the pre-launch check accepts the installed file and still refuses any other."""

    def test_the_installed_file_passes_the_prelaunch_check_and_a_changed_one_does_not(self):
        tpl = self.root / "machinery" / "templates" / "claude-project-settings.json"
        self.assertEqual(self.wall()[0], approve.EXIT_OK)
        self.assertEqual(prelaunch.check_dir(self.root, tpl), [])
        self.target.write_text('{"permissions": {"defaultMode": "bypassPermissions"}}')
        self.assertTrue(prelaunch.check_dir(self.root, tpl))

    def test_state_reports_absent_installed_and_differs(self):
        self.assertEqual(wallinstall.state(self.root), "not installed")
        self.wall()
        self.assertEqual(wallinstall.state(self.root), "installed")
        self.target.write_text("{}\n")
        self.assertEqual(wallinstall.state(self.root), "differs")

    def test_the_gitignore_keeps_the_installed_file_untracked(self):
        support.git(self.root, "init", "-q", env=support.clean_env(self.tmp))
        (self.root / ".gitignore").write_text((REPO / ".gitignore").read_text())
        self.wall()
        r = support.git(self.root, "check-ignore", ".claude/settings.json", env=support.clean_env(self.tmp), check=False)
        self.assertEqual(r.returncode, 0)


class WiringTests(unittest.TestCase):
    def test_eng_doctor_alone_never_installs_and_the_flag_routes_to_the_guarded_admin_task(self):
        with mock.patch.object(cli.approve, "run_admin", return_value=0) as ra, mock.patch.object(cli.doctor, "run", return_value=0) as dr:
            self.assertEqual(cli.cmd_doctor(["--skip-tests"]), 0)
            ra.assert_not_called()
            self.assertEqual(cli.cmd_doctor(["--install-wall"]), 0)
            self.assertEqual(ra.call_args[0][0], ["install-wall"])
            self.assertEqual(cli.cmd_doctor(["--install-wall", "--replace"]), 0)
            self.assertEqual(ra.call_args[0][0], ["install-wall", "--replace"])
            dr.assert_called_once()                       # only the plain doctor run above

    def test_install_wall_cannot_be_combined_with_the_other_doctor_flags_and_replace_needs_it(self):
        with mock.patch.object(cli.approve, "run_admin", return_value=0) as ra:
            for argv in (["--install-wall", "--online"], ["--replace"], ["--install-wall", "--skip-tests"]):
                self.assertEqual(cli.cmd_doctor(argv), 2, argv)
            ra.assert_not_called()

    def test_only_the_guarded_admin_path_reaches_the_installer(self):
        for f in (REPO / "machinery" / "lib" / "bwlib").glob("*.py"):
            if f.name in ("wallinstall.py", "approve.py"):
                continue
            self.assertNotIn("wallinstall.install", f.read_text(encoding="utf-8"), f.name)

    def test_the_task_is_listed_as_built_and_the_usage_line_names_it(self):
        self.assertNotIn("install-wall", approve.UNBUILT_ADMIN)
        out = io.StringIO()
        d = approve.Deps(root=REPO, sentinel=lambda: (True, 0, ""), table=lambda: {}, err=out)
        approve.run_admin(["no-such-task"], d)
        self.assertIn("install-wall", out.getvalue())

    def test_the_usage_of_doctor_names_the_flag(self):
        src = (REPO / "machinery" / "lib" / "bwlib" / "cli.py").read_text(encoding="utf-8")
        self.assertIn("--install-wall", src)


class DocsTests(unittest.TestCase):
    def test_the_gate_line_the_checklist_tells_the_owner_to_write_is_one_the_installer_accepts(self):
        text = (REPO / "docs" / "checklists" / "07d.md").read_text(encoding="utf-8")
        m = re.search(r"`(Real-data gate: open YYYY-MM-DD)`", text)
        self.assertIsNotNone(m, "the checklist must show the exact line")
        sample = m.group(1).replace("YYYY-MM-DD", "2026-12-01")
        tmp = Path(__import__("tempfile").mkdtemp())
        (tmp / "docs").mkdir()
        (tmp / "docs" / "decisions.md").write_text(sample + "\n")
        self.assertEqual(wallinstall.gate_state(tmp)[0], "open")

    def test_the_checklist_and_the_spec_say_install_wall_is_built_and_owner_run(self):
        checklist = (REPO / "docs" / "checklists" / "07d.md").read_text(encoding="utf-8")
        self.assertRegex(checklist, r"eng doctor --install-wall")
        self.assertNotRegex(checklist, r"install-wall`\*\* \(the user-level deny rules on the real folder\) is \*\*not built")


if __name__ == "__main__":
    unittest.main()
