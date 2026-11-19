"""The two kinds of check that decide where work may go (DESIGN 4.2; blueprint 2 and 7).

- LEAK checks (isolation failures: a secret, an instruction file in imported material, a file over the size budget, an
  identifier that must not be here) BLOCK EVERYTHING, even a push to `wip/`.
- INTEGRITY checks (the records do not validate, a human-act record that a model session wrote) block only `main`; the
  work still goes to `wip/<person>/<slug>` so nothing is lost.

Shared by `eng close`, the git pre-commit and pre-push hooks and `eng doctor`, so one definition decides. Messages
name the file and the rule, never a matched value or a record's content.
"""
import os
import subprocess
from pathlib import Path

from . import jsonio, paths, records, scan

GIT_FALLBACK = "/usr/bin/git"
SESSION_DOMAIN = "session.bw.invalid"


def _git(args, cwd=None, text=False, git=GIT_FALLBACK):
    return subprocess.run([git, *args], cwd=None if cwd is None else str(cwd), capture_output=True, text=text)


def staged_entries(cwd, limit, git=GIT_FALLBACK, pathspec=None):
    """Staged additions, copies, modifications and type changes, read from the index (not the tree). `pathspec` limits
    it to a path or a list of paths (what `eng close` commits: the folder, plus a room's registry entry)."""
    args = ["diff", "--cached", "--raw", "-z", "--no-abbrev", "--no-renames", "--diff-filter=ACMT"]
    if pathspec:
        args += ["--", *([pathspec] if isinstance(pathspec, str) else pathspec)]
    r = _git(args, cwd=cwd, git=git)
    if r.returncode != 0:
        raise RuntimeError("git diff --cached failed")
    tokens = r.stdout.split(b"\0")
    entries = []
    i = 0
    while i + 1 < len(tokens):
        meta, raw_path = tokens[i], tokens[i + 1]
        i += 2
        if not meta.startswith(b":"):
            continue
        fields = meta[1:].split()
        mode, sha = fields[1].decode(), fields[3].decode()
        path = raw_path.decode("utf-8", "surrogateescape")
        if mode == "160000":  # submodule pointer
            continue
        size_r = _git(["cat-file", "-s", sha], cwd=cwd, text=True, git=git)
        if size_r.returncode != 0:
            raise RuntimeError("cannot read staged object size")
        size = int(size_r.stdout.strip())
        data = None
        if size <= limit:
            blob = _git(["cat-file", "blob", sha], cwd=cwd, git=git)
            if blob.returncode != 0:
                raise RuntimeError("cannot read staged object")
            data = blob.stdout
        entries.append(scan.Entry(path, data, size))
    return entries


def sealed_state(root, config_dir=None):
    """pending | present | missing | unreadable (DESIGN 2.2)."""
    f = Path(root) / "registry" / "pieces.yaml"
    if not f.exists():
        return "pending"
    try:
        pieces = jsonio.load_json(f)
        sealed = [p for p in pieces if p.get("id") == "pc_clients"]
    except (ValueError, AttributeError, TypeError, OSError):
        return "unreadable"
    if not sealed or sealed[0].get("pending", True):
        return "pending"
    where = Path(root) / sealed[0].get("path", "pieces/clients")
    try:
        cfg = jsonio.load_json((Path(config_dir) if config_dir else paths.config_dir()) / "tools.json")
        if cfg.get("sealed_repo_path"):
            where = Path(cfg["sealed_repo_path"])
    except (OSError, ValueError):
        pass
    return "present" if (where / ".git").exists() else "missing"


def clients_repo_path(root, config_dir=None):
    """The clients repo: the tools file's `sealed_repo_path`, else the registered sealed piece's path under `root`. None when
    there is no registered sealed piece (a registry that is missing or unreadable)."""
    try:
        cfg = jsonio.load_json((Path(config_dir) if config_dir else paths.config_dir()) / "tools.json")
        if isinstance(cfg, dict) and cfg.get("sealed_repo_path"):
            return Path(cfg["sealed_repo_path"])
    except (OSError, ValueError):
        pass
    try:
        sealed = [p for p in jsonio.load_json(Path(root) / "registry" / "pieces.yaml") if p.get("id") == "pc_clients"]
    except (OSError, ValueError, AttributeError, TypeError):
        return None
    return Path(root) / sealed[0].get("path", "pieces/clients") if sealed else None


def is_clients_repo(root, repo, config_dir=None):
    """True when `repo` (the top of a working tree) is the clients repo. Client-only security (handoff D-B): the commit, merge and
    push scan runs there and nowhere else."""
    where = clients_repo_path(root, config_dir)
    if where is None or repo is None:
        return False
    try:
        return os.path.realpath(str(repo)) == os.path.realpath(str(where))
    except (OSError, ValueError):
        return False


def repo_top(cwd=None, git=GIT_FALLBACK):
    """The top of the working tree that holds `cwd` (the process directory when None), or None."""
    r = _git(["rev-parse", "--show-toplevel"], cwd=cwd, text=True, git=git)
    return r.stdout.strip() or None if r.returncode == 0 else None


def load_allow(root):
    f = Path(root) / "machinery" / "templates" / "forbidden-allow.json"
    if not f.exists():
        return []
    return jsonio.load_json(f).get("allow", [])


def leak_findings(repo, root, git=GIT_FALLBACK, state=None, pathspec=None):
    """(findings, notices) for what is STAGED in `repo` (or only under `pathspec`): the same scan the pre-commit hook
    runs, and only in the clients repo (nothing is scanned anywhere else: D-B). Raises on an internal error: the caller must treat
    that as a block (fail closed), never as a pass."""
    if not is_clients_repo(root, repo_top(repo, git=git) or repo):
        return [], []
    entries = staged_entries(repo, scan.DEFAULT_MAX_BYTES, git=git, pathspec=pathspec)
    findings = scan.scan_entries(entries, load_allow(root))
    id_findings, notices = scan.identifier_scan_stub(state if state is not None else sealed_state(root))
    return findings + id_findings, notices


def session_email(person):
    """The git identity the launcher gives a model session for this person: a commit by it is a session's commit."""
    return "%s+session@%s" % (person, SESSION_DOMAIN)


def session_emails(people_ids):
    return {session_email(p) for p in people_ids}


def author_check(container_dir, people_ids):
    """`(author_of, session_emails)` for `records.validate`, or `(None, None)` when there are no registered people. The
    second layer for human-act records (DESIGN 2.6): a record whose ADDING commit was authored by a model session's
    identity is a blocking error. `author_of` never raises (a folder git cannot read means "no known author"). Only for
    the verbs a person runs: a sandboxed session cannot run git here, which is also why this is not wired into engctl."""
    if not people_ids:
        return None, None
    inner = records.git_author_of(container_dir)

    def author_of(path):
        try:
            return inner(path)
        except (OSError, ValueError):
            return None
    return author_of, session_emails(people_ids)


def integrity_problems(container_dir, kind, people_ids=None, git=GIT_FALLBACK):
    """Error-level problems of the container's records, including the git-author second layer (the OS write-deny of the
    record paths stays the control). Returns [records.Problem]."""
    author_of, emails = author_check(container_dir, people_ids)
    problems = records.validate(container_dir, kind, people=set(people_ids) if people_ids else None,
                                author_of=author_of, session_emails=emails)
    return [p for p in problems if p.level == "error"]
