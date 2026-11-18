"""`eng doctor`: onboarding and health check. One fix per line. Read-only for the tree and the config."""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import agentsmd, controlfiles, paths, pieces, policy, runner, tools, vendorsums

GIT_FALLBACK = "/usr/bin/git"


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


def check_hooks(rep, root, cfg):
    hook = root / ".githooks" / "pre-commit"
    hp = _git(cfg, "config", "--local", "--get", "core.hooksPath", cwd=root).stdout.strip()
    if not hp or os.path.realpath(os.path.join(str(root), hp)) != os.path.realpath(str(root / ".githooks")):
        rep.fail("git hooks path is not set to .githooks in the main repo", "./setup.sh")
    if not (hook.is_file() and os.access(hook, os.X_OK)):
        rep.fail("hook .githooks/pre-commit is missing or not executable", "chmod +x .githooks/pre-commit")
    if not (root / "machinery" / "bin" / "eng").is_file():
        rep.fail("the eng wrapper is missing", "./setup.sh")


def hook_proof(rep, root, cfg):
    """Marker-per-hook proof: the real hook fires on a commit and blocks a planted secret."""
    scratch = Path(tempfile.mkdtemp(prefix="bw doctor "))
    try:
        env = _isolated_env()
        _git(cfg, "init", "-q", "-b", "main", cwd=scratch, env=env)
        for k, v in (("user.name", tools.OWNER), ("user.email", cfg.get("commit_email") or "x@example.invalid"),
                     ("core.hooksPath", str(root / ".githooks"))):
            _git(cfg, "config", "--local", k, v, cwd=scratch, env=env)
        marker = scratch / "marker file"
        (scratch / "ok.txt").write_text("hello\n")
        _git(cfg, "add", "--", "ok.txt", cwd=scratch, env=env)
        r = _git(cfg, "commit", "-q", "-m", "proof", cwd=scratch, env=dict(env, BW_HOOK_MARKER=str(marker)))
        if r.returncode == 0 and marker.exists() and "pre-commit fired" in marker.read_text():
            rep.ok("pre-commit hook fired on a scratch commit")
        else:
            rep.fail("pre-commit hook did not fire (or the commit failed) in a scratch repo; "
                     "a hook that never runs gives false safety", "./setup.sh, then check .githooks/pre-commit")
            return
        token = "gh" + "p_" + "aB3dE5gH7jK9mN1pQ3sT5vW7yZ9bC1dE3fG5"
        (scratch / "leak.txt").write_text("k = %s\n" % token)
        _git(cfg, "add", "--", "leak.txt", cwd=scratch, env=env)
        r = _git(cfg, "commit", "-q", "-m", "must be blocked", cwd=scratch, env=env)
        if r.returncode != 0 and token not in (r.stdout + r.stderr):
            rep.ok("pre-commit hook blocked a planted secret without printing it")
        else:
            rep.fail("pre-commit hook did NOT block a planted secret (or printed it)",
                     "./setup.sh, then check machinery/lib/bwlib/scan.py")
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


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


def run(root=None, skip_tests=False, online=False):
    root = Path(root or paths.tool_root())
    cfg_dir, state_dir = paths.config_dir(), paths.state_dir()
    rep = Report()
    cfg = check_tools(rep, cfg_dir)
    if cfg:
        check_permissions(rep, cfg_dir, state_dir)
        check_hooks(rep, root, cfg)
        cloned = check_pieces(rep, root, cfg)
        check_identity(rep, root, cfg, [("the main repo", root)] + cloned)
        if cfg.get("commit_email"):
            hook_proof(rep, root, cfg)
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
    wp = policy.check_docs(root)
    for p in wp:
        rep.fail(p, "make DESIGN 2.3, spec 02a and the generator agree (W18)")
    if not wp:
        rep.ok("the deny-list prose matches the generator's categories (W18)")
    check_generated(rep, root, cfg)
    if not skip_tests:
        run_unit_tests(rep, root)
    print(rep.text())
    return 1 if rep.failed else 0
