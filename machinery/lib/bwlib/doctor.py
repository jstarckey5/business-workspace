"""`eng doctor`: onboarding and health check. One fix per line. Read-only for the tree and the config."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import (roomsettings, agentsmd, claude_adapter, clock, controlfiles, gitconfigcheck, maintenance, ops, paths, pieces, policy, prepush, procs,
               runner, sessions, tools, vendorsums)

GIT_FALLBACK = "/usr/bin/git"
GIT_HOOKS = ("pre-commit", "pre-merge-commit", "pre-push")
AGENT_HOOKS = tuple(claude_adapter.HOOK_EVENTS)      # UserPromptSubmit, Stop (the PostToolUse fence is spec 07a)
HOOK_MARKERS = GIT_HOOKS + AGENT_HOOKS               # one marker per hook, each proved below; docs/hooks.md lists them
PLANTED = "gh" + "p_" + "aB3dE5gH7jK9mN1pQ3sT5vW7yZ9bC1dE3fG5"   # built from fragments: the scanner is strict


class Report:
    def __init__(self):
        self.lines = []
        self.failed = False

    def ok(self, msg):
        self.lines.append("OK   " + msg)

    def info(self, msg):
        self.lines.append("INFO " + msg)

    def warn(self, msg, nxt=None):
        self.lines.append("WARN " + msg)
        if nxt:
            self.lines.append("Next: " + nxt)

    def fail(self, msg, nxt=None):
        self.failed = True
        self.lines.append("FAIL " + msg)
        if nxt:
            self.lines.append("Next: " + nxt)

    def text(self):
        return "\n".join(self.lines)


def _git(cfg, *args, cwd=None, env=None):
    git = (cfg.get("git") or {}).get("path") or GIT_FALLBACK
    return subprocess.run([git, *args], cwd=None if cwd is None else str(cwd), env=env,
                          capture_output=True, text=True)


def _isolated_env(extra=None):
    env = dict(os.environ)
    env.update({"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"})
    env.pop("BW_HOOK_MARKER", None)
    env.update(extra or {})
    return env


def check_tools(rep, cfg_dir):
    f = cfg_dir / "tools.json"
    if not f.is_file():
        rep.fail("per-machine tools file is missing (%s)" % f, "./setup.sh")
        return {}
    try:
        cfg = tools.read_config(f)
    except (ValueError, OSError):
        rep.fail("per-machine tools file is unreadable or has duplicate keys", "./setup.sh")
        return {}
    problems = []
    for key in ("python", "git", "gh", "jq"):
        entry = cfg.get(key)
        if not isinstance(entry, dict) or not entry.get("path") or not os.access(entry["path"], os.X_OK):
            problems.append(key)
    if problems or not cfg.get("commit_email"):
        rep.fail("tools file is incomplete or points at missing tools (%s)"
                 % ", ".join(problems or ["commit_email"]), "./setup.sh")
        return cfg
    rep.ok("tools file present (python, git, gh, jq recorded)")
    py = cfg["python"]
    try:
        current = tools.sha256_file(os.path.realpath(py["path"]))
    except OSError:
        current = None
    if current != py.get("sha256"):
        rep.warn("the Python interpreter changed since setup (path or sha256 differs)", "./setup.sh")
    else:
        rep.ok("Python interpreter matches the recorded sha256")
    for key in ("claude", "codex"):
        if not cfg.get(key):
            rep.info("%s is not recorded (specs that need it are blocked until it is)" % key)
    return cfg


def check_permissions(rep, cfg_dir, state_dir):
    for d in (cfg_dir, state_dir):
        if not d.is_dir():
            rep.warn("%s does not exist" % d, "./setup.sh --yes")
        elif d.stat().st_mode & 0o077:
            rep.warn("%s is readable by others (mode %o)" % (d, d.stat().st_mode & 0o777), "chmod 700 '%s'" % d)
    f = cfg_dir / "tools.json"
    if f.is_file() and f.stat().st_mode & 0o077:
        rep.warn("tools.json is readable by others", "chmod 600 '%s'" % f)


def check_identity(rep, root, cfg, repos):
    want = cfg.get("commit_email")
    if not want:
        return
    for label, d in repos:
        name = _git(cfg, "config", "--local", "--get", "user.name", cwd=d).stdout.strip()
        email = _git(cfg, "config", "--local", "--get", "user.email", cwd=d).stdout.strip()
        if name != tools.OWNER or email != want:
            rep.fail("commit identity in %s is wrong (name or email differs from the recorded one)" % label,
                     "./setup.sh")
        else:
            rep.ok("commit identity in %s is the repo-local jstarckey5 identity" % label)
        hp = _git(cfg, "config", "--local", "--get", "core.hooksPath", cwd=d).stdout.strip()
        if not hp or os.path.realpath(os.path.join(str(d), hp)) != os.path.realpath(str(root / ".githooks")):
            rep.fail("git hooks path in %s is not the main repo's hooks (a commit there would skip the scan)" % label,
                     "./setup.sh")


def check_git_config(rep, cfg, repos):
    """Round 3 of the cold review (M5): the repo-local git config of every repo must hold nothing that runs code or sends
    credentials but what this project set (`gitconfigcheck`); the isolated `gh` credential helper is accepted."""
    for label, d in repos:
        found = gitconfigcheck.problems(d, (cfg or {}).get("gh_config_dir"))
        for f in found:
            rep.fail("git config of %s: %s" % (label, f), "inspect .git/config in %s yourself and remove the setting" % label)
        if not found:
            rep.ok("git config of %s holds no setting that runs code or sends credentials" % label)


def check_hooks(rep, root, cfg):
    hp = _git(cfg, "config", "--local", "--get", "core.hooksPath", cwd=root).stdout.strip()
    if not hp or os.path.realpath(os.path.join(str(root), hp)) != os.path.realpath(str(root / ".githooks")):
        rep.fail("git hooks path is not set to .githooks in the main repo", "./setup.sh")
    for name in GIT_HOOKS:
        hook = root / ".githooks" / name
        if not (hook.is_file() and os.access(hook, os.X_OK)):
            rep.fail("hook .githooks/%s is missing or not executable" % name, "chmod +x .githooks/%s" % name)
    if not (root / "machinery" / "bin" / "eng").is_file():
        rep.fail("the eng wrapper is missing", "./setup.sh")
    # the context shop (handoff group C, CR-22): a missing `ctx` wrapper or project settings file is a warning, never a failure
    if not (root / "machinery" / "bin" / "ctx").is_file():
        rep.warn("the ctx wrapper is missing, so context shopping has no command to run", "./setup.sh --no-clone")
    elif not (root / ".claude" / "settings.json").is_file():
        rep.warn("the project settings file with the context-shop hook is missing, so a plain tab gets no basket",
                 "./setup.sh --no-clone")


def _marker_lines(marker):
    try:
        return Path(marker).read_text().splitlines()
    except OSError:
        return []


def _proof_git_hooks(rep, root, cfg, scratch, env):
    """The scan runs in the clients repo only (client-only security, D-B), so the proof makes the scratch repo the clients repo
    for its own hooks: a throwaway config folder, outside the scratch repo, whose `sealed_repo_path` is the scratch repo."""
    import tempfile
    with tempfile.TemporaryDirectory(prefix="bw-doctor-hookcfg-") as probe_cfg:
        (Path(probe_cfg) / "tools.json").write_text(json.dumps({"sealed_repo_path": str(scratch)}))
        return _proof_git_hooks_in(rep, root, cfg, scratch, dict(env, BW_CONFIG_DIR=probe_cfg))


def _proof_git_hooks_in(rep, root, cfg, scratch, env):
    """pre-commit, pre-merge-commit and pre-push, each by its own marker: it fires, and it blocks a planted secret
    without printing it. Returns False when pre-commit never fired (the later proofs would prove nothing)."""
    def g(*a, e=None):
        return _git(cfg, *a, cwd=scratch, env=e or env)
    g("init", "-q", "-b", "main")
    for k, v in (("user.name", tools.OWNER), ("user.email", cfg.get("commit_email") or "x@example.invalid"),
                 ("core.hooksPath", str(root / ".githooks"))):
        g("config", "--local", k, v)
    marker = scratch / "marker file"
    (scratch / "ok.txt").write_text("hello\n")
    g("add", "--", "ok.txt")
    r = g("commit", "-q", "-m", "proof", e=dict(env, BW_HOOK_MARKER=str(marker)))
    if r.returncode == 0 and "pre-commit fired" in _marker_lines(marker):
        rep.ok("pre-commit hook fired on a scratch commit")
    else:
        rep.fail("pre-commit hook did not fire (or the commit failed) in a scratch repo; "
                 "a hook that never runs gives false safety", "./setup.sh, then check .githooks/pre-commit")
        return False
    (scratch / "leak.txt").write_text("k = %s\n" % PLANTED)
    g("add", "--", "leak.txt")
    r = g("commit", "-q", "-m", "must be blocked")
    if r.returncode != 0 and PLANTED not in (r.stdout + r.stderr):
        rep.ok("pre-commit hook blocked a planted secret without printing it")
    else:
        rep.fail("pre-commit hook did NOT block a planted secret (or printed it)",
                 "./setup.sh, then check machinery/lib/bwlib/scan.py")
    g("reset", "-q", "--hard", "HEAD")
    g("clean", "-fdq")

    # pre-merge-commit: a real (non-fast-forward) merge, then a merge that brings in a secret committed past the commit hook
    g("checkout", "-q", "-b", "side")
    (scratch / "side.txt").write_text("side\n")
    g("add", "--", "side.txt")
    g("commit", "-q", "-m", "side")
    g("checkout", "-q", "main")
    (scratch / "main2.txt").write_text("main\n")
    g("add", "--", "main2.txt")
    g("commit", "-q", "-m", "main moves")
    mm = scratch / "merge marker"
    r = g("merge", "--no-ff", "--no-edit", "side", e=dict(env, BW_HOOK_MARKER=str(mm)))
    if r.returncode == 0 and "pre-merge-commit fired" in _marker_lines(mm):
        rep.ok("pre-merge-commit hook fired on a scratch merge")
        g("checkout", "-q", "-b", "leaky")
        (scratch / "leak2.txt").write_text("k = %s\n" % PLANTED)
        g("add", "--", "leak2.txt")
        g("commit", "-q", "--no-verify", "-m", "past the commit hook")
        g("checkout", "-q", "main")
        (scratch / "main3.txt").write_text("main again\n")
        g("add", "--", "main3.txt")
        g("commit", "-q", "-m", "main moves again")
        r = g("merge", "--no-ff", "--no-edit", "leaky")
        if r.returncode != 0 and PLANTED not in (r.stdout + r.stderr):
            rep.ok("pre-merge-commit hook blocked a planted secret without printing it")
        else:
            rep.fail("pre-merge-commit hook did NOT block a planted secret (or printed it)",
                     "check .githooks/pre-merge-commit and machinery/lib/bwlib/scan.py")
        g("merge", "--abort")
        g("reset", "-q", "--hard", "HEAD")
    else:
        rep.fail("pre-merge-commit hook did not fire on a scratch merge; git runs no pre-commit hook for a merge commit",
                 "./setup.sh, then check .githooks/pre-merge-commit")
        g("merge", "--abort")

    # pre-push: a clean push to a wip branch of a local bare remote fires it; a secret committed past the commit hook is
    # refused even on wip (leak failures block every push). A file remote: the hook makes no GitHub call.
    origin = scratch / "origin.git"
    g("init", "-q", "--bare", "-b", "main", str(origin))
    g("remote", "add", "origin", str(origin))
    pm = scratch / "push marker"
    r = g("push", "-q", "origin", "main:refs/heads/wip/doctor/proof", e=dict(env, BW_HOOK_MARKER=str(pm)))
    if r.returncode == 0 and "pre-push fired" in _marker_lines(pm):
        rep.ok("pre-push hook fired on a scratch push")
        g("checkout", "-q", "-b", "pushleak")
        (scratch / "leak3.txt").write_text("k = %s\n" % PLANTED)
        g("add", "--", "leak3.txt")
        g("commit", "-q", "--no-verify", "-m", "past the commit hook")
        r = g("push", "-q", "origin", "pushleak:refs/heads/wip/doctor/leak")
        if r.returncode != 0 and PLANTED not in (r.stdout + r.stderr):
            rep.ok("pre-push hook blocked a planted secret (even on wip) without printing it")
        else:
            rep.fail("pre-push hook did NOT block a planted secret (or printed it)",
                     "check .githooks/pre-push and machinery/lib/bwlib/prepush.py")
    else:
        rep.fail("pre-push hook did not fire on a scratch push (or the push failed); without it a leak could be pushed",
                 "./setup.sh, then check .githooks/pre-push")
    return True


def _proof_agent_hooks(rep, root, cfg, scratch, env):
    """UserPromptSubmit and Stop: run the EXACT command the launcher writes into the per-launch settings, through a shell
    as Claude does, with a throwaway state directory, and look for the marker and the per-event behaviour."""
    py = (cfg.get("python") or {}).get("path")
    if not py:
        rep.fail("no interpreter is recorded, so the agent hooks cannot be generated or proved", "./setup.sh")
        return
    try:
        hooks = claude_adapter.hook_settings(py, root, "room")        # the room's set is the full one (CR-23: both hooks)
    except claude_adapter.AdapterError as e:
        rep.fail("the agent hook commands cannot be generated (%s)" % e, "./setup.sh")
        return
    state = scratch / "hook state"
    room = scratch / "room probe"                                    # the mode warning is a client room's (CR-23): probe from one
    room.mkdir()
    (room / ".bw-container.json").write_text('{"kind": "room"}\n')
    probes = {"UserPromptSubmit": json.dumps({"prompt": "hello", "permission_mode": "default", "cwd": str(room)}),
              "Stop": "this is not json"}
    for event in AGENT_HOOKS:
        marker = scratch / ("marker %s" % event)
        cmd = hooks[event][0]["hooks"][0]["command"]
        r = subprocess.run(["/bin/sh", "-c", cmd], input=probes[event], capture_output=True, text=True,
                           env=dict(env, BW_HOOK_MARKER=str(marker), BW_STATE_DIR=str(state)), timeout=60)
        if r.returncode != 0 or ("%s fired" % event) not in _marker_lines(marker):
            rep.fail("%s hook did not fire (or exited non-zero) when run exactly as the launcher configures it; a hook "
                     "that never runs gives false safety" % event,
                     "./setup.sh, then check machinery/hooks and eng admin repin")
            continue
        rep.ok("%s hook fired as the launcher configures it" % event)
        if event == "UserPromptSubmit":
            try:
                said = json.loads(r.stdout).get("systemMessage", "")
            except ValueError:
                said = ""
            # a start by hand in a room has no launcher record and so no permission-mode warning (2026-11-18): the proof is that the
            # hook says nothing that blocks and adds no basket without a registered session
            if r.stdout.strip() == "" or ("decision" not in r.stdout and "additionalContext" not in r.stdout and said != ""):
                rep.ok("UserPromptSubmit hook warns and blocks nothing (warn-only; no basket without a registered session)")
            else:
                rep.fail("UserPromptSubmit hook printed something other than a warning for a plain prompt",
                         "check machinery/lib/bwlib/hooks.py")
        else:
            blocked = state / "hooks" / "blocked.jsonl"
            if blocked.is_file() and "internal-error" in blocked.read_text():
                rep.ok("Stop crash policy: exit 0 and a BLOCKED record (a crash neither loops the session nor goes unseen)")
            else:
                rep.fail("Stop hook crashed without leaving a BLOCKED record", "check machinery/lib/bwlib/hooks.py")
    # the room's OWN hooks (bwlib/roomsettings.py: the committed `.claude/settings.json` of every room, which a `cd <room> && claude`
    # start loads): run the exact command through a shell with CLAUDE_PROJECT_DIR set to a folder under the workspace root
    for event in AGENT_HOOKS:
        marker = scratch / ("room marker %s" % event)
        cmd = roomsettings.hooks()[event][0]["hooks"][0]["command"]
        r = subprocess.run(["/bin/sh", "-c", cmd], input=probes[event], capture_output=True, text=True,
                           env=dict(env, BW_HOOK_MARKER=str(marker), BW_STATE_DIR=str(state),
                                    CLAUDE_PROJECT_DIR=str(Path(root) / "pieces" / "clients" / "rm_00000000")), timeout=60)
        if r.returncode == 0 and ("%s fired" % event) in _marker_lines(marker):
            rep.ok("%s hook fired as a client room's own settings file configures it" % event)
        else:
            rep.warn("%s hook did not fire from a client room's own settings file (it looks for a Python 3.13 at a fixed path or on "
                     "PATH and for machinery/hooks above the room, and fails open); a room started by `cd` would run without it" % event,
                     "install Python 3.13 where `which python3.13` finds it, then ./machinery/bin/eng doctor")


def hook_proof(rep, root, cfg):
    """Marker-per-hook proof for EVERY hook (docs/hooks.md): a scratch repository and a throwaway state directory, so the
    real tree, remote and state are untouched. A hook that never runs gives false safety, so each one must show its marker."""
    scratch = Path(tempfile.mkdtemp(prefix="bw doctor "))
    try:
        env = _isolated_env()
        if _proof_git_hooks(rep, root, cfg, scratch, env):
            _proof_agent_hooks(rep, root, cfg, scratch, env)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


GITHUB = re.compile(r"(?:https://github\.com/([^/\s@:]+)/([^/\s@:]+?)|git@github\.com:([^/\s@:]+)/([^/\s@:]+?)"
                    r"|ssh://git@github\.com/([^/\s@:]+)/([^/\s@:]+?))(?:\.git)?")


def parse_github_url(url):
    """(owner, repo) for a plain GitHub URL (https or ssh), else None. The same rule as `bw-push`'s owner check."""
    m = GITHUB.fullmatch(url or "")
    if not m:
        return None
    g = [x for x in m.groups() if x]
    return g[0], g[1]


def check_transport(rep, cfg, repos):
    """The git TRANSPORT identity (DESIGN 4.1): which GitHub account a push goes out as is decided by the remote URL and by
    `gh`'s active account (the credential helper), and a rewrite (`insteadOf`, `pushurl`) can send it somewhere else.
    So: origin is a plain GitHub URL of the owner and the effective push URL is the same URL. File remotes are skipped."""
    for label, d in repos:
        raw = _git(cfg, "config", "--local", "--get", "remote.origin.url", cwd=d).stdout.strip()
        if not raw:
            rep.info("%s has no origin remote (nothing is pushed from here)" % label)
            continue
        parsed = parse_github_url(raw)
        if parsed is None:
            if raw.startswith(("/", "./", "../", "file://")):
                rep.info("origin of %s is not a GitHub URL (a local or file remote): the transport identity is not checked"
                         % label)
            else:
                rep.fail("transport identity in %s: origin is not a plain https or ssh GitHub URL" % label,
                         "git remote set-url origin https://github.com/%s/<repo>.git" % tools.OWNER)
            continue
        if parsed[0] != tools.OWNER:
            rep.fail("transport identity in %s: origin belongs to another GitHub owner than %s" % (label, tools.OWNER),
                     "git remote set-url origin https://github.com/%s/%s.git" % (tools.OWNER, parsed[1]))
            continue
        # git pushes to EVERY push URL (a `pushurl` may be set more than once); `get-url --push` alone shows only the first
        # (cold review, minor 2). So: every push URL must be a plain GitHub URL of the owner, and any push or fetch URL that is
        # not exactly the one origin URL is a rewrite unless this machine says it is intended.
        pushes = _git(cfg, "remote", "get-url", "--push", "--all", "origin", cwd=d).stdout.split()
        fetches = _git(cfg, "remote", "get-url", "--all", "origin", cwd=d).stdout.split()
        stray = [u for u in pushes if (parse_github_url(u) or (None,))[0] != tools.OWNER]
        if stray:
            rep.fail("transport identity in %s: a push URL belongs to another GitHub account than %s, or is not a plain "
                     "GitHub URL (git pushes to every push URL)" % (label, tools.OWNER),
                     "git config --show-origin --get-all remote.origin.pushurl; remove every push URL that is not %s's"
                     % tools.OWNER)
            continue
        if (pushes != [raw] or fetches != [raw]) and not cfg.get("push_url_rewrite_ok"):
            rep.fail("transport identity in %s: the push URL is rewritten (insteadOf or pushurl), so the owner check cannot "
                     "be trusted" % label,
                     "remove the rewrite (git config --show-origin --get-regexp '^(url|remote)[.]'), or set "
                     "push_url_rewrite_ok in the tools file if it is intended")
            continue
        rep.ok("transport identity in %s: origin is a plain GitHub URL of %s and nothing rewrites the push URL"
               % (label, tools.OWNER))


def check_gh_accounts(rep, cfg, state_dir, online):
    """`gh auth status`, read-only: records the logged-in usernames (never a token) in the state directory and reports
    them. Never switches accounts. Only with --online (it talks to GitHub)."""
    if not online:
        rep.info("GitHub accounts were not read (run eng doctor --online)")
        return
    gh = (cfg.get("gh") or {}).get("path")
    try:
        r = subprocess.run([gh, "auth", "status"], capture_output=True, text=True, timeout=30) if gh else None
    except (OSError, subprocess.SubprocessError):
        r = None
    accounts, active, current = [], None, None
    if r is not None and r.returncode == 0:
        for line in (r.stdout + "\n" + r.stderr).splitlines():
            m = re.search(r"Logged in to \S+ account ([A-Za-z0-9][A-Za-z0-9-]{0,38})\b", line)
            if m:
                current = m.group(1)
                accounts.append(current)
            elif current and re.search(r"Active account:\s*true", line):
                active = current
    if not accounts:
        rep.warn("the GitHub account list could not be read from gh", "gh auth status")
        return
    shown = ", ".join("%s (active)" % a if a == active else a for a in accounts)
    rep.info("GitHub accounts logged in here: %s; never push, create repos or share as an account other than %s"
             % (shown, tools.OWNER))
    try:
        d = Path(state_dir)
        if d.is_dir() and not d.is_symlink():
            tmp = d / ".gh-accounts.tmp"
            fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "w") as fh:
                json.dump({"accounts": accounts, "active": active, "at": clock.now_iso()}, fh, sort_keys=True)
            os.replace(tmp, d / "gh-accounts.json")
    except OSError:
        pass


def _registered_live(state_dir, starts):
    """Pids of launcher sessions that are alive (read-only: unlike sessions.live it moves nothing)."""
    d = Path(state_dir) / "sessions"
    out = set()
    if not d.is_dir():
        return out
    for f in sorted(d.glob("ss_*.json")):
        try:
            rec = json.loads(f.read_text())
            if starts.get(rec["pid"]) == rec["start"]:
                out.add(rec["pid"])
        except (ValueError, KeyError, OSError, TypeError):
            continue
    return out


def check_agent_sessions(rep, state_dir, tbl=None, table_fn=procs.table, starts=None, idents_fn=None):
    """List agent processes the launcher did not start, as information (DESIGN 2.3, CR-23: a session not started by `eng open` is a
    normal tab; only a client room needs the launcher). By process NAME and, for a process whose name does not say, by its executable identity (path, argv[0], resolved
    path, interpreter script: `p_comm` is the RESOLVED file's name, so a symlinked, version-numbered or node-shimmed agent
    reads as something else; cold review minor 12). An accident catcher, not a census: a copy of an agent binary under another
    name is still invisible. A launcher session is the process it registered (exec keeps the pid) and everything under it.
    `idents_fn` is the injection seam: with an injected table nothing real is read unless a function is given."""
    real = tbl is None
    try:
        tbl = tbl if tbl is not None else table_fn()
        starts = starts if starts is not None else sessions.ps_table()
    except OSError:
        rep.info("the process table could not be read here, so agent sessions not opened by the launcher were not listed")
        return
    if idents_fn is None:
        idents_fn = procs.identities if real else (lambda pids: {})
    try:
        idents = idents_fn([pid for pid, (_pp, name) in tbl.items() if not procs.agent_name(name)])
        names_only = False
    except OSError:
        idents, names_only = {}, True
    roots = _registered_live(state_dir, starts)
    opened = {pid for pid in tbl if pid in roots or any(a in roots for a, _n in procs.ancestors(tbl, pid))}
    agents = procs.agent_pids(tbl, idents)
    stray = sorted(pid for pid in agents if pid not in opened)
    if not agents:
        rep.ok("no agent process is running")
    elif not stray:
        rep.ok("every agent process found was opened by the launcher")
    else:
        shown = " ".join(str(p) for p in stray[:12]) + (" ..." if len(stray) > 12 else "")
        rep.info("%d agent process(es) were not opened by the launcher (pids %s): normal tabs, fine for everything outside a client "
                 "room (a client room is entered only with eng open, CR-23)%s" % (len(stray), shown,
                                                                                  " (the executable names could not be read: process names only)"
                                                                                  if names_only else ""))
    if names_only and not stray:
        rep.info("the executable names of other processes could not be read, so only process names were checked")


def check_unclosed(rep, state_dir):
    n = len(sessions.unclosed(state_dir))
    if n:
        rep.info("%d launcher session(s) ended without eng close (killed or crashed). Next: eng open in that folder writes "
                 "the factual handoff by script" % n)


def _backup_state(state_dir, today):
    """(date text, days ago) of the last verified backup, else None. The reader is `ops.backup_dates`, which reads the keys that
    `eng backup` really writes (`last_verified`; the older `verified` still counts) and ignores a hostile or future-dated file."""
    d = ops.backup_dates(state_dir, today)["last_verified"]
    return None if d is None else (d.isoformat(), (today - d).days)


def check_maintenance(rep, state_dir, today=None):
    """Maintenance due (the weekly audit, spec 03) and backup status (the weekly encrypted bundle and its restore test are
    `eng backup`; before the first one it reads "none verified yet")."""
    today = today or clock.today()
    line = maintenance.line(state_dir, today)
    if maintenance.audit_state(state_dir, today).status == "ok":
        rep.ok(line)
    else:
        text, _, nxt = line.partition(". Next: ")
        rep.warn(text, nxt or None)
    b = _backup_state(state_dir, today)
    if b is None:
        rep.info("backup: none verified yet (required before real data: eng backup create, verify, restore)")
    elif b[1] >= ops.BACKUP_DUE_DAYS:
        rep.warn("backup: last verified %s (%d days ago)" % b, "make a fresh encrypted bundle and run its restore test (eng backup)")
    else:
        rep.ok("backup: last verified %s (%d days ago)" % b)


def check_pieces(rep, root, cfg):
    try:
        rows = pieces.destinations(root, cfg)
        pending = {p["id"]: p.get("pending", True) for p in pieces.load(root)}
    except (OSError, ValueError):
        rep.fail("registry/pieces.yaml is missing or invalid", "./setup.sh")
        return []
    cloned = []
    for pid, repo, dest in rows:
        present = (Path(dest) / ".git").exists()
        rel = os.path.relpath(dest, root) if dest.startswith(str(root) + "/") else dest
        if present:
            rep.ok("piece %s (%s) is cloned at %s" % (pid, repo, rel))
            cloned.append((rel, Path(dest)))
        elif pending.get(pid, True):
            rep.info("piece %s (%s) is pending: its repo does not exist yet" % (pid, repo))
        else:
            rep.warn("piece %s (%s) should exist but is not cloned at %s" % (pid, repo, rel), "./setup.sh")
    return cloned


def check_generated(rep, root, cfg):
    """Spec 02b: regenerate the per-piece AGENTS.md and CLAUDE.md, the per-agent skills and the template-hash list in memory
    and compare with the disk (read-only). A difference is a failure; a cloned piece with none yet is a warning."""
    issues = controlfiles.check(root, cfg) + controlfiles.check_hashlist(root)
    for i in issues:
        text = "generated files: %s %s" % (i.where, i.message)
        (rep.fail if i.level == "fail" else rep.warn)(text, i.next or None)
    if not issues:
        rep.ok("generated files (per-agent skills, per-piece AGENTS.md and CLAUDE.md, the template-hash list) equal "
               "what the generator makes")


def run_unit_tests(rep, root):
    r = subprocess.run([sys.executable, "-I", str(Path(runner.__file__).resolve()), "--unit", "--root", str(root)],
                       capture_output=True, text=True)
    summary = [l for l in r.stdout.splitlines() if l.startswith("unit:") or l.startswith("BUDGET")]
    if r.returncode == 0:
        rep.ok(summary[-1] if summary else "unit tests passed")
    else:
        rep.fail("unit tests failed: " + " | ".join(summary or ["see ./machinery/bin/eng test --unit"]),
                 "./machinery/bin/eng test --unit")
        sys.stderr.write(r.stderr[-4000:])


def check_wall(rep, root):
    """Spec 07d: the project wall (`.claude/settings.json` from the template) is installed only by `eng doctor --install-wall` after
    the real-data gate; the builder's checkout must not carry one. Reports which it is; never installs anything."""
    from . import wallinstall
    st = wallinstall.state(root)
    if st == "installed":
        rep.ok("the project wall (.claude/settings.json) is installed and equals the template")
    elif st == "differs":
        rep.warn(".claude/settings.json differs from the template", "eng doctor --install-wall --replace (owner, after the real-data gate), or remove the file")
    else:
        rep.info("the project wall (.claude/settings.json) is not installed here (eng doctor --install-wall, owner-run, after the real-data gate)")


def check_enforcement(rep, root, cfg):
    """CR-20: which layer holds each profile. `rules` (deny rules and hooks) is the default; a per-machine `enforce` setting may
    raise a profile to `os` and never lower one. Says so, and fails on a setting that names an unknown profile or value."""
    override = (cfg or {}).get("enforce")
    layers = {}
    try:
        for name in policy.PROFILES:
            layers[name] = policy.effective_enforce(policy.load_profile(root, name), override)
    except policy.PolicyError as e:
        rep.fail("enforcement setting: %s" % e, "fix the `enforce` object in the per-machine tools file, or remove it")
        return
    raised = sorted(n for n, v in layers.items() if v == "os")
    if raised:
        rep.info("enforcement: %s run under the OS sandbox (enforce: os); every other profile is held by deny rules and hooks"
                 % ", ".join(raised))
    else:
        rep.info("enforcement: every profile is held by deny rules and hooks (enforce: rules, the default); deny rules catch "
                 "accidents and the spellings we know, they do not stop a tricked session (DESIGN 2.4)")


def record_run(rep, state_dir, today=None):
    """Remember this run (a date and whether it failed) so `eng status` can say the weekly doctor is due. A state folder that
    cannot be written is a warning, never a failure of the doctor itself."""
    try:
        ops.record_doctor(state_dir, today or clock.today(), fails=1 if rep.failed else 0)
    except ops.OpsError as e:
        rep.warn("the doctor run could not be recorded for the weekly reminder (%s)" % e, "check the permissions of the state folder")


def run(root=None, skip_tests=False, online=False):
    root = Path(root or paths.tool_root())
    cfg_dir, state_dir = paths.config_dir(), paths.state_dir()
    rep = Report()
    cfg = check_tools(rep, cfg_dir)
    if cfg:
        ops.check_versions(rep, cfg, root)
        check_permissions(rep, cfg_dir, state_dir)
        check_hooks(rep, root, cfg)
        cloned = check_pieces(rep, root, cfg)
        check_identity(rep, root, cfg, [("the main repo", root)] + cloned)
        check_git_config(rep, cfg, [("the main repo", root)] + cloned)
        if cfg.get("commit_email"):
            hook_proof(rep, root, cfg)
        repos = [("the main repo", root)] + cloned
        check_transport(rep, cfg, repos)
        check_gh_accounts(rep, cfg, state_dir, online)
        if online:
            gh = (cfg.get("gh") or {}).get("path")
            r = subprocess.run([gh, "api", "user", "--jq", ".login"], capture_output=True, text=True) if gh else None
            if r and r.returncode == 0 and r.stdout.strip() == tools.OWNER:
                rep.ok("the active GitHub account is jstarckey5")
            else:
                rep.fail("the active GitHub account is not jstarckey5 (or gh could not answer)",
                         "gh auth status (switch the active account yourself; this tool never does)")
    for p in vendorsums.check(root):
        rep.fail(p, "git diff machinery/vendor; if the change is intended: eng vendor --write")
    if not vendorsums.check(root):
        rep.ok("vendored code matches its manifest")
    for p in runner.check_budgets(root) + agentsmd.check_agents_md(root):
        rep.fail(p, "edit AGENTS.md / CLAUDE.md within the budgets")
    if not (runner.check_budgets(root) + agentsmd.check_agents_md(root)):
        rep.ok("AGENTS.md and CLAUDE.md are within budget and match the standing orders")
    check_agent_sessions(rep, state_dir)
    check_unclosed(rep, state_dir)
    check_maintenance(rep, state_dir)
    check_enforcement(rep, root, cfg)
    check_wall(rep, root)
    wp = policy.check_docs(root)
    for p in wp:
        rep.fail(p, "make DESIGN 2.3, spec 02a and the generator agree (W18)")
    if not wp:
        rep.ok("the deny-list prose matches the generator's categories (W18)")
    check_generated(rep, root, cfg)
    if not skip_tests:
        run_unit_tests(rep, root)
    record_run(rep, state_dir)
    print(rep.text())
    return 1 if rep.failed else 0
