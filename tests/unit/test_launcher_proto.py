"""Spec 01a item 10 (W20): the launcher PROTOTYPE resolves an alias to an opaque id and execs an agent with the
opaque id only; the first prompt goes through a 0600 file or an unlinked file on stdin. No model call is made:
the 'agent' is a stand-in that sleeps, and a second process reads its argv and environment with sysctl.

Fixture values are generated at run time (never literals) so the scanner has nothing to flag."""
import json
import os
import signal
import stat
import subprocess
import sys
import time
import unittest
from pathlib import Path

from tests import support

SPIKES = support.ROOT / "spikes" / "claude"
for _p in (SPIKES, SPIKES / "hooks", SPIKES / "lib"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import launcher_proto as lp  # noqa: E402
import procargs  # noqa: E402
import ttyattack  # noqa: E402

LAUNCHER = SPIKES / "launcher_proto.py"
STANDIN = SPIKES / "hooks" / "standin_agent.py"
PROCARGS = SPIKES / "hooks" / "procargs.py"


def rnd(prefix):
    return prefix + os.urandom(4).hex()


class Fixture(support.TempCase):
    def setUp(self):
        super().setUp()
        self.alias = rnd("alias-")
        self.client_text = "first prompt mentions " + rnd("client-text-") + " and a second sentence"
        self.token = rnd("zx-token-")
        self.registry = self.tmp / "registry.json"
        self.registry.write_text(json.dumps({self.alias: "rm_0a1b2c3d", "other-alias": "rm_00ff00ff"}))
        self.handoff = self.tmp / "handoff dir"
        self.handoff.mkdir(mode=0o700)
        os.chmod(self.handoff, 0o700)
        self.rooms = self.tmp / "rooms"
        (self.rooms / "rm_0a1b2c3d").mkdir(parents=True)
        self.agent = [sys.executable, str(STANDIN)]

    def parent_env(self, **extra):
        env = dict(os.environ)
        env["ZX_FAKE_TOKEN"] = self.token
        env.update(extra)
        return env

    def cmd(self, *more, alias_arg=True, deliver="file", pause=None):
        c = [sys.executable, "-I", str(LAUNCHER), "--registry", str(self.registry),
             "--handoff-dir", str(self.handoff), "--rooms-dir", str(self.rooms), "--deliver", deliver]
        for a in self.agent:
            c += ["--agent", a]
        if alias_arg:
            c += ["--alias", self.alias]
        if pause:
            c += ["--pause-before-exec", str(pause)]
        return c + list(more)

    def launch(self, deliver="file", alias_arg=False, pause=None):
        """Start the launcher; the human's alias (and the first prompt) go in through stdin."""
        c = self.cmd(alias_arg=alias_arg, deliver=deliver, pause=pause)
        p = subprocess.Popen(c, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             env=self.parent_env(), text=True, bufsize=1)
        self.addCleanup(self._reap, p)
        payload = (self.client_text if alias_arg else self.alias + "\n" + self.client_text)
        p.stdin.write(payload)
        p.stdin.close()
        return p

    @staticmethod
    def _reap(p):
        if p.poll() is None:
            p.kill()
        p.wait()
        for s in (p.stdout, p.stderr):
            if s:
                s.close()

    def next_json(self, p, timeout=20):
        """Read stdout lines until the stand-in agent prints its READY json."""
        end = time.time() + timeout
        while time.time() < end:
            line = p.stdout.readline()
            if not line:
                break
            if line.startswith("{"):
                return json.loads(line)
        self.fail("stand-in agent never reported ready; stderr=%r" % p.stderr.read())

    def line_with(self, p, prefix, timeout=20):
        end = time.time() + timeout
        while time.time() < end:
            line = p.stdout.readline()
            if not line:
                break
            if line.startswith(prefix):
                return line
        self.fail("never saw %r" % prefix)


class ResolveTests(Fixture):
    def test_resolves_a_known_alias_to_an_opaque_id(self):
        reg = lp.load_registry(self.registry)
        self.assertEqual(lp.resolve(reg, self.alias), "rm_0a1b2c3d")

    def test_unknown_alias_is_refused_with_a_next_step_and_does_not_echo_the_registry(self):
        reg = lp.load_registry(self.registry)
        with self.assertRaises(lp.LauncherError) as cm:
            lp.resolve(reg, "nope")
        msg = str(cm.exception)
        self.assertIn("Next:", msg)
        self.assertNotIn("rm_0a1b2c3d", msg)
        self.assertNotIn(self.alias, msg)

    def test_an_id_that_is_not_opaque_is_refused(self):
        for bad in ("acme-corp", "rm_", "RM_0001", "rm_0001/../x", "rm_zz", "rm_" + "0" * 40, "", None, 7):
            with self.assertRaises(lp.LauncherError, msg=repr(bad)):
                lp.resolve({"a": bad}, "a")

    def test_an_id_that_contains_the_alias_is_refused(self):
        with self.assertRaises(lp.LauncherError):
            lp.resolve({"rm_dead": "rm_deadbeef"}, "rm_dead")

    def test_registry_must_be_a_json_object_of_strings(self):
        for text in ("[]", "not json", '{"a": 1}', '{"a": ["x"]}'):
            f = self.tmp / "bad.json"
            f.write_text(text)
            with self.assertRaises(lp.LauncherError, msg=text):
                lp.load_registry(f)
        with self.assertRaises(lp.LauncherError):
            lp.load_registry(self.tmp / "missing.json")

    def test_registry_with_duplicate_aliases_is_refused(self):
        f = self.tmp / "dup.json"
        f.write_text('{"a": "rm_0001", "a": "rm_0002"}')
        with self.assertRaises(lp.LauncherError):
            lp.load_registry(f)


class EnvAndTripwireTests(Fixture):
    def test_child_env_is_an_allowlist_not_a_scrub(self):
        parent = {"PATH": "/usr/bin", "HOME": "/h", "ZX_FAKE_TOKEN": self.token, "GH_TOKEN": "x" * 10,
                  "ANTHROPIC_API_KEY": "y" * 10, "RANDOM_VAR": "z", "TERM": "xterm"}
        env = lp.child_env(parent)
        self.assertEqual(set(env), {"PATH", "HOME", "TERM"})

    def test_child_env_never_takes_extra_keys_that_are_not_on_the_extras_list(self):
        with self.assertRaises(lp.LauncherError):
            lp.child_env({"PATH": "/usr/bin"}, extra={"GH_TOKEN": "v"})
        self.assertEqual(lp.child_env({"PATH": "/usr/bin"}, extra={"CLAUDE_CONFIG_DIR": "/c"})["CLAUDE_CONFIG_DIR"], "/c")

    def test_tripwire_fires_when_a_forbidden_string_is_on_argv_or_env(self):
        with self.assertRaises(lp.LauncherError):
            lp.assert_clean(["agent", "--x", "acme-corp-thing"], {"PATH": "/p"}, ["acme-corp"])
        with self.assertRaises(lp.LauncherError):
            lp.assert_clean(["agent"], {"PATH": "/p", "K": "has acme-corp inside"}, ["acme-corp"])
        lp.assert_clean(["agent", "--room", "rm_0001"], {"PATH": "/p"}, ["acme-corp", "ab"])  # too short to judge: skipped

    def test_tripwire_error_never_prints_the_forbidden_value(self):
        try:
            lp.assert_clean(["agent", self.alias], {}, [self.alias])
        except lp.LauncherError as e:
            self.assertNotIn(self.alias, str(e))
        else:
            self.fail("tripwire did not fire")

    def test_forbidden_list_covers_alias_prompt_and_secret_looking_parent_values(self):
        parent = {"GH_TOKEN": "t" * 12, "MY_API_KEY": "k" * 12, "PATH": "/usr/bin", "SHORT_SECRET": "ab"}
        forbidden = lp.forbidden_strings(self.alias, self.client_text, parent)
        self.assertIn(self.alias, forbidden)
        self.assertIn(self.client_text, forbidden)
        self.assertIn("t" * 12, forbidden)
        self.assertIn("k" * 12, forbidden)
        self.assertNotIn("/usr/bin", forbidden)


class HandoffTests(Fixture):
    def test_stage_file_is_0600_exclusive_and_named_by_the_opaque_id(self):
        path = lp.stage_prompt(self.handoff, "rm_0a1b2c3d", self.client_text)
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        self.assertTrue(Path(path).name.startswith("rm_0a1b2c3d-"))
        self.assertEqual(Path(path).read_text(), self.client_text)
        self.assertNotIn(self.alias, path)

    def test_two_stagings_never_collide_or_overwrite(self):
        a = lp.stage_prompt(self.handoff, "rm_0a1b2c3d", "one")
        b = lp.stage_prompt(self.handoff, "rm_0a1b2c3d", "two")
        self.assertNotEqual(a, b)
        self.assertEqual(Path(a).read_text(), "one")

    def test_handoff_dir_must_be_private_owned_and_not_a_symlink(self):
        os.chmod(self.handoff, 0o755)
        with self.assertRaises(lp.LauncherError):
            lp.check_handoff_dir(self.handoff)
        os.chmod(self.handoff, 0o700)
        lp.check_handoff_dir(self.handoff)
        link = self.tmp / "link"
        link.symlink_to(self.handoff)
        with self.assertRaises(lp.LauncherError):
            lp.check_handoff_dir(link)
        with self.assertRaises(lp.LauncherError):
            lp.check_handoff_dir(self.tmp / "missing")
        (self.tmp / "afile").write_text("x")
        with self.assertRaises(lp.LauncherError):
            lp.check_handoff_dir(self.tmp / "afile")

    def test_unlinked_stdin_file_has_no_path_left_behind(self):
        fd = lp.stdin_fd_for(self.handoff, "rm_0a1b2c3d", self.client_text)
        try:
            self.assertEqual(os.read(fd, 4096).decode(), self.client_text)
            self.assertEqual(os.listdir(self.handoff), [])
        finally:
            os.close(fd)

    def test_umask_cannot_loosen_the_staged_file(self):
        old = os.umask(0)
        try:
            path = lp.stage_prompt(self.handoff, "rm_0a1b2c3d", "x")
        finally:
            os.umask(old)
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)


class PlanTests(Fixture):
    def plan(self, deliver="file", alias=None):
        return lp.build_plan(alias or self.alias, self.client_text, self.registry, self.handoff, self.agent,
                             self.parent_env(), deliver=deliver, rooms_dir=self.rooms)

    def test_plan_argv_carries_the_opaque_id_and_nothing_else_of_the_client(self):
        p = self.plan()
        joined = "\0".join(p.argv) + "\0".join("%s=%s" % kv for kv in p.env.items())
        self.assertIn("rm_0a1b2c3d", p.argv)
        for needle in (self.alias, self.client_text, self.token):
            self.assertNotIn(needle, joined)
        self.assertEqual(p.cwd, str(self.rooms / "rm_0a1b2c3d"))

    def test_file_mode_puts_only_the_path_on_argv_and_stdin_mode_puts_nothing(self):
        pf = self.plan("file")
        self.assertIn("--prompt-file", pf.argv)
        self.assertTrue(Path(pf.argv[pf.argv.index("--prompt-file") + 1]).exists())
        ps = self.plan("stdin")
        self.assertNotIn("--prompt-file", ps.argv)
        self.assertIsNotNone(ps.stdin_fd)
        os.close(ps.stdin_fd)

    def test_bad_inputs_leave_nothing_staged(self):
        with self.assertRaises(lp.LauncherError):
            lp.build_plan("nope", self.client_text, self.registry, self.handoff, self.agent, self.parent_env())
        self.assertEqual(os.listdir(self.handoff), [])

    def test_rooms_dir_must_contain_the_room(self):
        with self.assertRaises(lp.LauncherError):
            lp.build_plan("other-alias", "x", self.registry, self.handoff, self.agent, self.parent_env(),
                          rooms_dir=self.rooms)
        self.assertEqual(os.listdir(self.handoff), [])


class ExecTests(Fixture):
    """The real thing: a second process reads the exec'd stand-in agent's argv and environment."""

    def read(self, pid):
        return procargs.read_procargs(pid)

    def assert_no_client_data(self, info, also_text=()):
        blob = "\n".join([info["exec_path"]] + info["argv"] + info["env"])
        for needle in (self.alias, self.client_text, self.token, "client-text-", "zx-token-", *also_text):
            self.assertNotIn(needle, blob)

    def test_file_mode_nothing_but_the_opaque_id_and_a_prompt_path_is_on_argv_or_env(self):
        p = self.launch("file")
        ready = self.next_json(p)
        self.assertEqual(ready["room"], "rm_0a1b2c3d")
        info = self.read(p.pid)
        self.assertIn("rm_0a1b2c3d", info["argv"])
        self.assertIn("standin_agent.py", " ".join(info["argv"]))
        self.assert_no_client_data(info)
        self.assertNotIn("ZX_FAKE_TOKEN", "\n".join(info["env"]))
        path = info["argv"][info["argv"].index("--prompt-file") + 1]
        self.assertTrue(path.startswith(str(self.handoff)))

    def test_prompt_is_delivered_intact_with_mode_0600_and_consumed(self):
        import hashlib
        p = self.launch("file")
        ready = self.next_json(p)
        self.assertEqual(ready["prompt_sha256"], hashlib.sha256(self.client_text.encode()).hexdigest())
        self.assertEqual(ready["prompt_file_mode"], "0600")
        self.assertTrue(ready["prompt_file_consumed"])
        self.assertEqual(os.listdir(self.handoff), [])

    def test_stdin_mode_leaves_no_path_on_argv_and_no_file_on_disk(self):
        import hashlib
        p = self.launch("stdin")
        ready = self.next_json(p)
        self.assertEqual(ready["prompt_sha256"], hashlib.sha256(self.client_text.encode()).hexdigest())
        self.assertFalse(ready["stdin_isatty"])
        info = self.read(p.pid)
        self.assertNotIn("--prompt-file", info["argv"])
        self.assert_no_client_data(info)
        self.assertEqual(os.listdir(self.handoff), [])

    def test_the_same_reader_as_a_separate_process_agrees(self):
        p = self.launch("file")
        self.next_json(p)
        out = subprocess.run([sys.executable, "-I", str(PROCARGS), str(p.pid)], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        for needle in (self.alias, self.client_text, self.token):
            self.assertNotIn(needle, out.stdout)
        self.assertIn("rm_0a1b2c3d", out.stdout)
        self.assertIn("ENV\tPATH=", out.stdout)  # control: the reader really did read the environment

    @unittest.skipUnless(ttyattack.capabilities()["ps_exec"], "this shell cannot exec the setuid ps (sandboxed?)")
    def test_ps_as_a_second_reader_agrees(self):
        p = self.launch("file")
        self.next_json(p)
        ps = subprocess.run(["/bin/ps", "-ww", "-o", "command=", "-p", str(p.pid)], capture_output=True, text=True)
        for needle in (self.alias, self.client_text, self.token):
            self.assertNotIn(needle, ps.stdout)
        self.assertIn("rm_0a1b2c3d", ps.stdout)

    def test_working_directory_reveals_only_the_opaque_room_id(self):
        p = self.launch("file")
        self.next_json(p)
        out = subprocess.run(["/usr/sbin/lsof", "-a", "-p", str(p.pid), "-d", "cwd"], capture_output=True, text=True)
        self.assertIn("rm_0a1b2c3d", out.stdout)
        self.assertNotIn(self.alias, out.stdout)

    def test_a_planted_token_in_the_parents_environment_never_reaches_the_agent(self):
        p = self.launch("file")
        self.next_json(p)
        env = self.read(p.pid)["env"]
        self.assertFalse([e for e in env if e.startswith("ZX_FAKE_TOKEN=")])
        self.assertFalse([e for e in env if self.token in e])

    def test_pid_is_preserved_across_exec_so_the_launcher_leaves_no_second_process(self):
        p = self.launch("file")
        self.next_json(p)
        info = self.read(p.pid)  # the pid the human started is now the agent: argv names the agent, not the launcher
        self.assertIn("standin_agent.py", " ".join(info["argv"]))
        self.assertNotIn("launcher_proto.py", " ".join(info["argv"]))

    def test_refusals_exit_nonzero_with_a_next_step_and_start_no_agent(self):
        bad = Path(self.tmp / "open dir")
        bad.mkdir(mode=0o755)
        os.chmod(bad, 0o755)
        c = self.cmd(alias_arg=False)
        c[c.index("--handoff-dir") + 1] = str(bad)
        out = subprocess.run(c, input=self.alias + "\n" + self.client_text, capture_output=True, text=True,
                             env=self.parent_env())
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("REFUSED", out.stderr)
        self.assertIn("Next:", out.stderr)
        self.assertNotIn('"ready"', out.stdout)

    def test_unknown_alias_refusal_does_not_leak_registry_contents(self):
        c = self.cmd(alias_arg=False)
        out = subprocess.run(c, input="not-an-alias\nhello", capture_output=True, text=True, env=self.parent_env())
        self.assertNotEqual(out.returncode, 0)
        self.assertNotIn("rm_0a1b2c3d", out.stdout + out.stderr)
        self.assertNotIn(self.alias, out.stdout + out.stderr)


class PreExecWindowTests(Fixture):
    """The honest limit: until exec, the LAUNCHER's own argv and environment are whatever the human gave it."""

    def test_an_alias_given_on_the_command_line_IS_visible_to_other_processes_until_exec(self):
        p = self.launch("file", alias_arg=True, pause=4)
        self.line_with(p, "PAUSING")
        info = procargs.read_procargs(p.pid)
        self.assertIn(self.alias, " ".join(info["argv"]))

    def test_an_alias_read_from_stdin_is_not_on_the_launchers_argv_in_the_window(self):
        p = self.launch("file", alias_arg=False, pause=4)
        self.line_with(p, "PAUSING")
        info = procargs.read_procargs(p.pid)
        self.assertNotIn(self.alias, " ".join(info["argv"]))
        self.assertNotIn(self.client_text, " ".join(info["argv"]))

    def test_the_launchers_own_environment_in_the_window_is_the_parents_documented_residual(self):
        p = self.launch("file", alias_arg=False, pause=4)
        self.line_with(p, "PAUSING")
        env = procargs.read_procargs(p.pid)["env"]
        self.assertTrue([e for e in env if e.startswith("ZX_FAKE_TOKEN=")],
                        "the launcher cannot scrub what its parent shell exported before it runs")

    def test_after_the_window_the_same_pid_shows_the_agent_with_no_alias_even_in_alias_arg_mode(self):
        p = self.launch("file", alias_arg=True, pause=1)
        self.line_with(p, "PAUSING")
        self.next_json(p)
        info = procargs.read_procargs(p.pid)
        self.assertNotIn(self.alias, "\n".join(info["argv"] + info["env"]))


if __name__ == "__main__":
    unittest.main()
