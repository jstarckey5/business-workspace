#!/usr/bin/env python3
"""Spike prototype of the launcher's exposure rules (DESIGN 2.3, test W20). NOT the real launcher.

Rules under test:
 1. The launcher resolves the human's alias to an OPAQUE room id and `exec`s the agent with that id only.
    No alias, client text, token or session secret is placed on argv or in the environment.
 2. The first prompt travels either (file) as a 0600 file in a private hand-off directory (meant to be a
    `denyRead` directory for every model profile), only its path on argv, or (stdin) as an unlinked 0600 file
    installed as the agent's standard input, so no path remains at all.
 3. The child environment is an ALLOWLIST (not a scrub), and a tripwire refuses to exec if any forbidden string
    (the alias, the prompt, a secret-looking value of the parent environment) is on argv or in the environment.
 4. exec replaces the process image, so the launcher's own argv disappears (same pid, no second process).

Documented limit (proved by the tests): until exec, THE LAUNCHER'S OWN argv and environment are what the human
and the parent shell gave it. So the alias is read from stdin or a prompt, never from the command line, and the
parent shell should not export tokens (an `eng doctor` check). The window is the launcher's lifetime before exec.

usage: launcher_proto.py --registry FILE --handoff-dir DIR --agent EXE [--agent ARG ...]
                         [--deliver file|stdin] [--rooms-dir DIR] [--alias NAME] [--pause-before-exec SECONDS]
  stdin: with no --alias, line 1 is the alias and the rest is the first prompt; with --alias, all of it is the prompt.
"""
import json
import os
import re
import stat
import sys
import time

OPAQUE_ID = re.compile(r"^rm_[0-9a-f]{4,32}$")
ENV_ALLOW = ("PATH", "HOME", "LANG", "LC_ALL", "TERM", "TMPDIR", "USER", "LOGNAME")
ENV_EXTRAS = ("CLAUDE_CONFIG_DIR", "CODEX_HOME")  # per-launch directories the launcher itself sets
SECRET_NAME = re.compile(r"(TOKEN|SECRET|PASSWORD|PASSWD|API_?KEY|PRIVATE_?KEY|CREDENTIAL)", re.I)
MIN_JUDGEABLE = 4  # a shorter forbidden string would match innocent text; the allowlist, not the tripwire, covers it


class LauncherError(Exception):
    """A refusal. The message names the rule and a next step, never a value."""


class Plan:
    def __init__(self, argv, env, cwd, stdin_fd, room):
        self.argv, self.env, self.cwd, self.stdin_fd, self.room = argv, env, cwd, stdin_fd, room


def _no_dup(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise LauncherError("REFUSED: the registry repeats an alias. Next: fix the registry.")
        d[k] = v
    return d


def load_registry(path):
    try:
        with open(str(path), "r") as fh:
            reg = json.load(fh, object_pairs_hook=_no_dup)
    except LauncherError:
        raise
    except (OSError, ValueError):
        raise LauncherError("REFUSED: the registry could not be read as JSON. Next: run the doctor.")
    if not isinstance(reg, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in reg.items()):
        raise LauncherError("REFUSED: the registry is not an object of alias to id. Next: run the doctor.")
    return reg


def resolve(registry, alias):
    room = registry.get(alias) if isinstance(alias, str) else None
    if room is None:
        raise LauncherError("REFUSED: no such room alias. Next: list the rooms you may open and try again.")
    if not isinstance(room, str) or not OPAQUE_ID.match(room):
        raise LauncherError("REFUSED: the registry holds an id that is not opaque. Next: run the doctor.")
    if alias and alias in room:
        raise LauncherError("REFUSED: the room id contains the alias, so it is not opaque. Next: run the doctor.")
    return room


def child_env(parent_env, extra=None):
    env = {k: parent_env[k] for k in ENV_ALLOW if k in parent_env}
    for k, v in (extra or {}).items():
        if k not in ENV_EXTRAS:
            raise LauncherError("REFUSED: the launcher tried to pass an environment variable that is not on its list.")
        env[k] = v
    return env


def forbidden_strings(alias, prompt, parent_env):
    out = [s for s in (alias, prompt) if s]
    for k, v in parent_env.items():
        if SECRET_NAME.search(k) and isinstance(v, str) and len(v) >= MIN_JUDGEABLE:
            out.append(v)
    return out


def assert_clean(argv, env, forbidden):
    hay = [str(a) for a in argv] + ["%s=%s" % kv for kv in env.items()]
    for needle in forbidden:
        if needle and len(needle) >= MIN_JUDGEABLE and any(needle in h for h in hay):
            raise LauncherError("REFUSED: a value that must never reach the agent's argument list or environment "
                                "was about to. Nothing was started. Next: report this as a launcher bug.")


def check_handoff_dir(path):
    p = str(path)
    try:
        st = os.lstat(p)
    except OSError:
        raise LauncherError("REFUSED: the hand-off directory does not exist. Next: run the doctor.")
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
        raise LauncherError("REFUSED: the hand-off directory is not a plain directory. Next: run the doctor.")
    if st.st_uid != os.getuid() or (st.st_mode & 0o077):
        raise LauncherError("REFUSED: the hand-off directory is not private to you (mode 700). Next: run the doctor.")
    return p


def _create_private(handoff_dir, room, text):
    """Create handoff_dir/<room>-<random>.prompt exclusively with mode 0600 and write text. Returns (fd, path)."""
    for _ in range(8):
        path = os.path.join(handoff_dir, "%s-%s.prompt" % (room, os.urandom(6).hex()))
        try:
            fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        except FileExistsError:
            continue
        os.fchmod(fd, 0o600)  # a permissive umask cannot loosen it
        view = memoryview(text.encode("utf-8"))
        while view:
            view = view[os.write(fd, view):]
        return fd, path
    raise LauncherError("REFUSED: could not create a private hand-off file. Next: run the doctor.")


def stage_prompt(handoff_dir, room, text):
    check_handoff_dir(handoff_dir)
    fd, path = _create_private(str(handoff_dir), room, text)
    os.close(fd)
    return path


def stdin_fd_for(handoff_dir, room, text):
    """An unlinked 0600 file positioned at 0, for use as the agent's standard input. No path remains on disk."""
    check_handoff_dir(handoff_dir)
    fd, path = _create_private(str(handoff_dir), room, text)
    os.unlink(path)
    os.lseek(fd, 0, os.SEEK_SET)
    return fd


def build_plan(alias, prompt, registry_path, handoff_dir, agent_cmd, parent_env, deliver="file", rooms_dir=None,
               extra_env=None):
    if deliver not in ("file", "stdin"):
        raise LauncherError("REFUSED: unknown hand-off mode.")
    if not agent_cmd or not os.access(agent_cmd[0], os.X_OK):
        raise LauncherError("REFUSED: the agent executable is missing or not executable. Next: run the doctor.")
    room = resolve(load_registry(registry_path), alias)
    cwd = None
    if rooms_dir is not None:
        cwd = os.path.join(str(rooms_dir), room)
        if not os.path.isdir(cwd):
            raise LauncherError("REFUSED: the room directory is missing. Next: run the doctor.")
    check_handoff_dir(handoff_dir)
    env = child_env(parent_env, extra_env)
    argv = list(agent_cmd) + ["--room", room]
    forbidden = forbidden_strings(alias, prompt, parent_env)
    stdin_fd = None
    if deliver == "file":
        path = stage_prompt(handoff_dir, room, prompt)
        argv += ["--prompt-file", path]
        try:
            assert_clean(argv, env, forbidden)  # nothing is started and nothing is left behind on a refusal
        except LauncherError:
            os.unlink(path)
            raise
    else:
        assert_clean(argv, env, forbidden)
        stdin_fd = stdin_fd_for(handoff_dir, room, prompt)
    return Plan(argv, env, cwd, stdin_fd, room)


def execute(plan):
    """Replace this process with the agent. Never returns on success."""
    if plan.cwd:
        os.chdir(plan.cwd)
    if plan.stdin_fd is not None:
        os.dup2(plan.stdin_fd, 0)
        if plan.stdin_fd != 0:
            os.close(plan.stdin_fd)
    else:
        null = os.open("/dev/null", os.O_RDONLY)
        os.dup2(null, 0)
        os.close(null)
    os.execve(plan.argv[0], plan.argv, plan.env)


def parse_args(argv):
    opts = {"agent": [], "deliver": "file", "alias": None, "pause": 0.0, "rooms_dir": None,
            "registry": None, "handoff_dir": None}
    it = iter(argv)
    for a in it:
        try:
            if a == "--agent":
                opts["agent"].append(next(it))
            elif a in ("--registry", "--handoff-dir", "--rooms-dir", "--deliver", "--alias"):
                opts[a[2:].replace("-", "_")] = next(it)
            elif a == "--pause-before-exec":
                opts["pause"] = float(next(it))
            else:
                raise LauncherError("REFUSED: unknown option. Next: see the usage in the file header.")
        except StopIteration:
            raise LauncherError("REFUSED: an option is missing its value.")
        except ValueError:
            raise LauncherError("REFUSED: a number was expected.")
    if not opts["registry"] or not opts["handoff_dir"] or not opts["agent"]:
        raise LauncherError("REFUSED: --registry, --handoff-dir and --agent are required.")
    return opts


def main(argv, stdin=None, environ=None):
    stdin = stdin if stdin is not None else sys.stdin
    environ = environ if environ is not None else os.environ
    try:
        o = parse_args(argv)
        data = stdin.read()
        if o["alias"] is None:
            alias, _, prompt = data.partition("\n")
        else:
            alias, prompt = o["alias"], data
        plan = build_plan(alias, prompt, o["registry"], o["handoff_dir"], o["agent"], dict(environ),
                          deliver=o["deliver"], rooms_dir=o["rooms_dir"])
    except LauncherError as e:
        sys.stderr.write(str(e) + "\n")
        return 2
    if o["pause"] > 0:  # test hook: lets a second process read THIS process before exec
        sys.stdout.write("PAUSING pid=%d\n" % os.getpid())
        sys.stdout.flush()
        time.sleep(o["pause"])
    sys.stdout.flush()
    execute(plan)
    return 1  # unreachable


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
