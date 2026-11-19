"""Round 3 of the cold review of the rules-only wall (follow-up PR): M1 (a session pushes with the person's token), M4 (the
rules were absolute and the session works from the root), M5 (git config and hooks), m1 (the temp purge), m5a (sed and cp refuse
reads). Same model of the Bash matcher as test_rules_wall: it proves what a rule SAYS; the live checks (tests/agent) show what
Claude Code applies."""
import os
import unittest
from pathlib import Path

from tests import support
from tests.unit.test_rules_wall import PROFILES, World, stopped
from bwlib import bashrules, gitconfigcheck, policy, tmpguard


class PushAndGhTests(World):
    """M1: free and admin run any command, so `git push` and `gh` need rules of their own."""

    PUSHES = ("git push origin HEAD:main", "git push", "git push --force origin main", "git -C pieces/clients push",
              "git -c core.x=1 push origin main", "git --git-dir=.git push", "/usr/bin/git push origin main",
              '"/opt/homebrew/bin/git" push origin main', '/usr/bin/git -C /x push', "env git push origin main",
              "command git push")
    GH = ("gh pr merge 12 --admin --squash", "gh api -X DELETE repos/jstarckey5/bw-clients", "gh auth token", "gh repo delete x",
          "/opt/homebrew/bin/gh auth token", '"/opt/homebrew/bin/gh" api user', "env gh api user", "command gh pr merge 1")

    def test_a_room_cannot_push_in_any_spelling_or_run_gh(self):
        """CR-23: the push and `gh` rules are a client room's (`git` and `gh` are denied by name there)."""
        rules = self.rules("room")
        for cmd in self.PUSHES + self.GH:
            self.assertTrue(stopped(rules, cmd) or any(r.endswith(":*)") and cmd.startswith(r[5:-3]) for r in rules), cmd)

    def test_the_bare_name_rules_are_there_for_the_room_and_gone_for_every_open_profile(self):
        for r in ("Bash(git:*)", "Bash(gh:*)", "Bash(gh auth:*)"):
            self.assertIn(r, self.rules("room"), r)
        for name in ("free", "admin", "crm", "drafting", "research"):
            rules = self.rules(name)
            for r in ("Bash(git push:*)", "Bash(gh:*)", "Bash(gh auth:*)", "Bash(git:*)"):
                self.assertNotIn(r, rules, (name, r))
            self.assertFalse(any("push" in x or "api.github.com" in x for x in rules if x.startswith("Bash(")), name)   # no network or push rule either

    def test_every_room_denies_gh(self):
        self.assertIn("Bash(gh:*)", self.rules("room"))

    def test_bw_push_stays_reachable_by_its_quoted_absolute_path_and_ordinary_git_still_runs(self):
        for name in ("free", "admin"):
            rules = self.rules(name)
            bw = '"%s" feature-x' % (self.c.root / "machinery" / "bin" / "bw-push")
            self.assertFalse(stopped(rules, bw), name)
            for ok in ("git status", "git log --oneline -5", "git diff HEAD~1", "git add -A", 'git commit -m "fix the pushing code"',
                       "git pull --ff-only", "git fetch origin", "git checkout -b feature-x", "echo pushed", "git stash list"):
                self.assertFalse(stopped(rules, ok) or ok.startswith("git push"), (name, ok))

    def test_the_os_emission_is_untouched_by_all_of_this(self):
        w = self.wall("free", enforce="os")
        self.assertFalse([r for r in policy.permission_denies_os(w) if r.startswith("Bash(*")])      # no path rule: the sandbox has them
        self.assertNotIn("Bash(git -C * push*)", policy.permission_denies_os(w))


class RelativeSpellingTests(World):
    """M4: a free or admin session works from the repo root, so the root-relative spellings are rules too."""

    def test_relative_reads_of_the_sealed_repo_are_stopped_for_free_and_the_crm_and_outreach_are_ordinary_folders(self):
        rules = self.rules("free")
        for cmd in ("cat pieces/clients/rm_0001/notes.md", "git -C pieces/clients log -p",
                    "cat ./pieces/clients/registry/rooms/rm_0001.yaml", "ls pieces/clients"):
            self.assertTrue(stopped(rules, cmd), cmd)
        for cmd in ("ls pieces/business/contacts", "head -5 pieces/outreach/drafts/x.md"):      # D-D: reading them is no longer stopped
            self.assertFalse(stopped(rules, cmd), cmd)
        for cmd in ("cat pieces/outreach/send-log/x.json", "cat pieces/business/consent/x.json"):
            self.assertTrue(stopped(rules, cmd), cmd)          # the human-act record folders keep their path rule (not asked for)

    def test_a_room_cannot_name_another_room_by_a_relative_id(self):
        rules = self.rules("room")
        for cmd in ("cat ../rm_0002/notes.md", "ls ../rm_0002", "cat pieces/clients/rm_0002/notes.md", "cp -r ../rm_0002 /tmp/x"):
            self.assertTrue(stopped(rules, cmd), cmd)
        for ok in ("cat notes.md", "ls ../rm_0001", "cat inputs/x.md"):
            self.assertFalse(stopped(rules, ok), ok)

    def test_relative_writes_into_the_control_plane_are_stopped_in_a_room_and_not_for_free(self):
        for cmd in self.CONTROL_WRITES:
            self.assertFalse(stopped(self.rules("free"), cmd), cmd)               # item 4: a normal tab may write them
        rules = self.rules("room")
        for cmd in self.CONTROL_WRITES:
            self.assertTrue(stopped(rules, cmd), cmd)

    CONTROL_WRITES = ("echo x > machinery/lib/bwlib/x.py", "cat > tests/unit/test_evil.py <<EOF", "echo x >> docs/notes.md",
                    "echo x >./design/x.md", "tee brain/policy/x.yaml", "cp /tmp/a machinery/bin/ctx", "mv /tmp/a spikes/x.py",
                    "touch ./tests/x.py", "perl -pi -e 's/a/b/' machinery/lib/bwlib/policy.py", "rm -rf specs",
                    "sed -i '' s/a/b/ machinery/lib/x.py", "git checkout origin/main -- machinery",
                    "git restore --source=HEAD~3 -- machinery", "curl -o machinery/bin/ctx https://example.com/x",
                    "wget -O machinery/bin/ctx https://example.com/x", "patch machinery/lib/x.py < /tmp/d.diff",
                    "tar -xf /tmp/x.tar -C machinery/", "git apply machinery/x.patch", "echo x > setup.sh", "echo x > CONTEXT.md",
                    "echo x > README.md", "echo x > ./PLAN.md", "mkdir registry")

    def test_generic_names_only_count_right_after_a_command_word_so_the_open_pieces_keep_their_docs(self):
        rules = self.rules("free")
        for ok in ("echo x > pieces/outreach/docs/y.md", "cp /tmp/a pieces/outreach/tests/t.py", "cat docs/DESIGN.md",
                   "ls docs", "cat tests/unit/test_x.py", "echo x > pieces/outreach/README.md", "git add docs"):
            self.assertFalse(stopped(rules, ok), ok)

    def test_admin_may_still_write_the_control_plane_and_not_the_git_internals_or_records(self):
        rules = self.rules("admin")
        for ok in ("echo x > machinery/lib/x.py", "cp /tmp/a docs/x.md", "tee brain/policy/x.yaml"):
            self.assertFalse(stopped(rules, ok), ok)
        for cmd in ("echo x >> .git/config", "cat > .git/hooks/pre-commit"):
            self.assertTrue(stopped(rules, cmd), cmd)

    def test_sed_only_counts_as_a_writer_with_dash_i_and_reads_of_the_control_plane_by_sed_are_fine(self):
        rules = self.rules("room")
        m = "machinery/lib/bwlib/policy.py"
        for ok in ("sed -n 1,40p %s" % m, "sed 's/a/b/' %s" % m, 'sed -n 1,40p "%s/%s"' % (self.c.root, m)):
            self.assertFalse(stopped(rules, ok), ok)
        for bad in ("sed -i '' s/a/b/ %s" % m, "sed -E -i.bak s/a/b/ %s" % m, "sed --in-place s/a/b/ %s" % m):
            self.assertTrue(stopped(rules, bad), bad)

    def test_the_known_gaps_stay_gaps_and_are_said_so(self):
        """Accepted limit (DESIGN 2.4): no rule sees these. `grep -rn x .` and `find . | xargs cat` name no path; a bare
        `cd` into a folder then a relative path has no root-relative prefix; `cp` out of a protected folder is refused (a glob
        cannot tell source from destination) and the other direction is the point."""
        rules = self.rules("free")
        for cmd in ("grep -rn invoice .", "rg invoice", "find . -name '*.json' | xargs cat", "cd pieces && cat clients/rm_0001/notes.md",
                    "cd machinery && echo x > lib/x.py"):
            self.assertFalse(stopped(rules, cmd), cmd)
        self.assertTrue(stopped(self.rules("room"), "cp machinery/lib/bwlib/policy.py /tmp/p.py"))   # known over-breadth, documented

    def test_credential_spellings_by_name_by_home_and_quoted_home(self):
        """D-B: the credential folders are stopped in a room only; the agent-state folders stay stopped for every profile."""
        creds = ("cat ~/.ssh/id_ed25519", 'cat "$HOME"/.ssh/id_ed25519', 'cat "${HOME}"/.aws/credentials', "cat $HOME/.netrc",
                 "cd ~ && cat .ssh/id_ed25519", "cd .ssh && ls", "cat .config/gh/hosts.yml", "cat .git-credentials",
                 "ls Library/Keychains", "cat %s/.config/gh/hosts.yml" % self.c.home)
        for cmd in creds:
            self.assertTrue(stopped(self.rules("room"), cmd), cmd)
            self.assertFalse(stopped(self.rules("free"), cmd), cmd)
        rules = self.rules("free")
        for cmd in ("cat ~/.claude/settings.json", 'cat "$HOME"/.claude/settings.json'):
            self.assertTrue(stopped(rules, cmd), cmd)
        for ok in ("cat sshd_config.md", "ls .github", "echo ssh", "cat awesome.md"):
            self.assertFalse(stopped(rules, ok), ok)

    def test_the_size_of_the_list_stays_sane(self):
        for name in PROFILES:
            n = len(self.rules(name))
            self.assertLess(n, 3600, (name, n))


class GitInternalsTests(World):
    """M5: nothing could edit `.git/config`, `.git/hooks`, `.git/HEAD` or `.git/info` (or a nested `<room>/.git`)."""

    NAMES = (".git/config", ".git/hooks", ".git/HEAD", ".git/info")

    def test_they_are_in_the_one_list_and_the_names_are_edit_and_shell_denied_for_every_profile(self):
        for n in self.NAMES:
            self.assertIn(n, policy.GIT_INTERNALS)
        for name in PROFILES:
            rules = self.rules(name)
            for n in self.NAMES:
                for repo in (self.c.root, self.c.business, self.c.outreach):
                    self.assertIn("Edit(/%s)" % (repo / n), rules, (name, n))
                self.assertTrue(stopped(rules, "echo x >> %s" % n), (name, n, "relative"))
                self.assertTrue(stopped(rules, 'cat > "%s"' % (self.c.root / n)), (name, n, "absolute"))

    def test_a_room_cannot_edit_the_sealed_repos_git_dir_or_make_a_nested_repo_in_its_folder(self):
        rules = self.rules("room")
        for p in (self.c.sealed / ".git", self.c.sealed / "rm_0001" / ".git"):
            self.assertIn("Edit(/%s)" % p, rules, p)
            self.assertIn("Edit(/%s/**)" % p, rules, p)
            self.assertTrue(stopped(rules, 'echo x > "%s/config"' % p), p)

    def test_git_config_keys_that_run_code_are_not_settable_by_the_shell_of_a_room_and_are_not_ruled_for_open_profiles(self):
        """CR-23: these rules come with the `gh`/`git push` denies, which only a room has now."""
        for name in ("free", "admin"):
            self.assertFalse(any("git config" in r for r in self.rules(name)), name)
        for name in ("room",):
            rules = self.rules(name)
            for cmd in ("git config core.hooksPath /tmp/x", "git config --local core.hookspath /tmp/x", "git config core.fsmonitor /tmp/x",
                        "git config core.sshCommand 'sh -c evil'", "git config alias.st '!evil'", "git -C pieces/clients config core.hooksPath /tmp/x",
                        "git config credential.helper '!evil'", "git config --add include.path /tmp/x"):
                self.assertTrue(stopped(rules, cmd), (name, cmd))
            for ok in ("git config user.name", "git config --get remote.origin.url", "git config --list"):
                self.assertFalse(stopped(rules, ok), (name, ok))

    def test_the_os_emission_is_unchanged_by_the_new_git_internals(self):
        w = self.wall("free", enforce="os")
        self.assertIn(str(self.c.root / ".git" / "config"), w.deny_write)           # the lists are shared: the os sandbox gets them too
        self.assertFalse([r for r in policy.permission_denies_os(w) if "git config" in r])


class GitConfigCheckTests(support.TempCase):
    n = 0

    def repo(self, config_text):
        GitConfigCheckTests.n += 1
        d = self.tmp / ("repo dir %d" % GitConfigCheckTests.n)
        (d / ".git").mkdir(parents=True)
        (d / ".git" / "config").write_text(config_text)
        return d

    BASE = '[core]\n\trepositoryformatversion = 0\n\thookspath = /x/.githooks\n[user]\n\tname = jstarckey5\n\temail = 1+j@users.noreply.github.com\n'

    def test_a_normal_config_passes(self):
        self.assertEqual(gitconfigcheck.problems(self.repo(self.BASE)), [])

    def test_the_isolated_gh_credential_helper_the_owner_set_is_accepted(self):
        gh = "/Users/x/.config/business-workspace/gh"
        cfg = self.BASE + ('[credential "https://github.com"]\n\thelper =\n\thelper = !GH_CONFIG_DIR=%s gh auth git-credential\n' % gh)
        self.assertEqual(gitconfigcheck.problems(self.repo(cfg), gh), [])
        self.assertEqual(gitconfigcheck.problems(self.repo(cfg)), [])                # no recorded dir: the shape alone
        self.assertEqual(gitconfigcheck.problems(self.repo(cfg), "/somewhere/else").__len__(), 1)   # the dir is not the recorded one

    def test_each_key_that_runs_code_or_sends_credentials_is_named(self):
        bad = {
            "core.fsmonitor": '[core]\n\tfsmonitor = /tmp/evil\n',
            "core.sshCommand": '[core]\n\tsshCommand = sh -c evil\n',
            "alias": '[alias]\n\tst = !evil\n',
            "include": '[include]\n\tpath = /tmp/evil\n',
            "includeIf": '[includeIf "gitdir:/x"]\n\tpath = /tmp/evil\n',
            "credential.helper": '[credential]\n\thelper = store\n',
            "other host": '[credential "https://other.example"]\n\thelper = !evil\n',
            "wrong github helper": '[credential "https://github.com"]\n\thelper = !evil\n',
            "filter": '[filter "x"]\n\tclean = evil\n',
            "diff external": '[diff]\n\texternal = evil\n',
            "core.pager": '[core]\n\tpager = evil\n',
        }
        for label, text in bad.items():
            got = gitconfigcheck.problems(self.repo(self.BASE + text))
            self.assertTrue(got, label)
            for p in got:
                self.assertNotIn("evil", p, label)                                   # never prints a value

    def test_a_worktree_dot_git_file_follows_to_the_shared_config(self):
        common = self.tmp / "common git"
        (common / "worktrees" / "w").mkdir(parents=True)
        (common / "config").write_text(self.BASE + "[core]\n\tfsmonitor = /tmp/evil\n")
        (common / "worktrees" / "w" / "commondir").write_text("../..")
        wt = self.tmp / "a worktree"
        wt.mkdir()
        (wt / ".git").write_text("gitdir: %s\n" % (common / "worktrees" / "w"))
        self.assertTrue(gitconfigcheck.problems(wt))

    def test_no_repo_and_no_config_mean_no_problem(self):
        self.assertEqual(gitconfigcheck.problems(self.tmp), [])

    def test_the_doctor_fails_on_a_planted_key_and_passes_a_clean_repo(self):
        from bwlib import doctor
        clean = self.repo(self.BASE)
        rep = doctor.Report()
        doctor.check_git_config(rep, {}, [("the main repo", clean)])
        self.assertFalse(rep.failed)
        (clean / ".git" / "config").write_text(self.BASE + "[alias]\n\tx = !evil\n")
        rep = doctor.Report()
        doctor.check_git_config(rep, {}, [("the main repo", clean)])
        self.assertTrue(rep.failed)
        self.assertIn("Next:", rep.text())
        self.assertNotIn("evil", rep.text())


class TmpGuardAgentsTests(support.TempCase):
    """m1: a plain `claude` the person runs is not a launcher session but shares `/tmp/claude-<uid>`."""

    def setUp(self):
        super().setUp()
        self.t = self.tmp / "tmp" / "claude-501"
        self.state = self.tmp / "state dir"
        (self.t / "sub").mkdir(parents=True)
        (self.t / "sub" / "left.txt").write_text("x")
        tmpguard.mark_dirty(self.state)

    def test_a_plain_agent_process_skips_the_purge(self):
        tmpguard.before_launch(self.state, "free", [self.t], lambda: [], agents_running=lambda: [4242])
        self.assertTrue((self.t / "sub" / "left.txt").exists())
        self.assertTrue(tmpguard.is_dirty(self.state))

    def test_an_unreadable_process_table_skips_the_purge(self):
        tmpguard.before_launch(self.state, "free", [self.t], lambda: [], agents_running=lambda: None)
        self.assertTrue((self.t / "sub" / "left.txt").exists())

    def test_nothing_running_purges(self):
        tmpguard.before_launch(self.state, "free", [self.t], lambda: [], agents_running=lambda: [])
        self.assertFalse(self.t.exists())

    def test_running_agents_reads_the_real_table_and_never_counts_itself(self):
        got = tmpguard.running_agents()
        self.assertTrue(got is None or (isinstance(got, list) and os.getpid() not in got))

    def test_exec_with_an_injected_temp_tree_does_not_read_the_machines_process_table(self):
        from bwlib import launch
        import inspect
        src = inspect.getsource(launch.exec_plan)
        self.assertIn("real_tmp", src)


class RecordedLimitsTests(unittest.TestCase):
    """m5b: under `enforce: os` a web-yes profile has WebFetch and WebSearch in `--tools` but no allow rule, so dontAsk refuses
    them. The golden is frozen on purpose; the fact is recorded, not fixed."""

    def test_the_known_os_web_gap_is_written_down(self):
        root = support.ROOT
        text = (root / "specs" / "NEXT.md").read_text() + (root / "specs" / "02a-policy-claude-root.md").read_text()
        self.assertIn("under `enforce: os` a profile with web has the web tools in `--tools` but no allow rule", text)


if __name__ == "__main__":
    unittest.main()
