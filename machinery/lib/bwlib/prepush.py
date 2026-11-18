"""The git pre-push hook (spec 04b; blueprint 7; DESIGN 4.2): `.githooks/pre-push` runs `eng pre-push <remote> <url>` with the
pushed refs on stdin (`<local ref> <local sha> <remote ref> <remote sha>` per line).

 - LEAK checks (a secret, an instruction file in imported material, a file over the budget, an identifier) run over EVERY
   commit that would be sent, and block every ref, `wip/` and `review/` included.
 - INTEGRITY checks (the records in the pushed tree validate; every change to the control plane carries a non-author
   `Approved-by:` once the repo is expected to have two collaborators) block only `refs/heads/main`.
 - The collaborator count is REPORT-ONLY (specs/NEXT.md N-1: the setting is per repo, and the main repo already has a second
   collaborator): a mismatch is a note, never a block. It is looked up only for GitHub remotes; a file remote (a local bare
   repository, which is what the two-clone tests use) skips every GitHub-only call.
 - Crash policy: any internal error BLOCKS (exit 1, with `Next:`); a hook that cannot run must not wave a push through.
The tombstone check (a push descending from a tombstoned commit is refused) arrives with 07d and 11.
Findings name the path and rule, never a matched value.
"""
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional, TextIO

from . import checks, container, people, policy, scan, status, tools

ZERO = "0" * 40
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
GIT_FALLBACK = "/usr/bin/git"
MAX_COMMITS = 2000
SHA = re.compile(r"[0-9a-f]{40}")
GITHUB_URL = re.compile(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)([A-Za-z0-9._-]+)/([A-Za-z0-9._-]+?)(?:\.git)?/?$")
MAX_MARKER_DEPTH = 3


@dataclass
class Deps:
    root: Path
    repo: Path
    git: str = GIT_FALLBACK
    env: Optional[dict] = None
    cfg: Optional[dict] = None
    collaborators: Optional[Callable] = None     # (owner, repo) -> [logins] or None; None: the real `gh` (GitHub remotes only)
    out: TextIO = field(default_factory=lambda: sys.stdout)
    err: TextIO = field(default_factory=lambda: sys.stderr)


class Block(Exception):
    pass


def _git(deps, *args, input=None):
    return subprocess.run([deps.git, *args], cwd=str(deps.repo), env=status._git_env(deps.env), capture_output=True,
                          input=input)


def _text(deps, *args):
    r = _git(deps, *args)
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None


def parse_refs(text):
    out = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) != 4:
            raise Block("pre-push: the ref list from git is not in the expected form")
        out.append(tuple(parts))
    return out


def new_commits(deps, remote, tip, base):
    """Commits that would be sent, oldest first. A new ref: everything not on any ref of that remote."""
    if base and base != ZERO and _git(deps, "cat-file", "-e", base + "^{commit}").returncode == 0:
        # an update sends `old..new`, minus whatever the remote already holds under any other ref (a merge of main brings in
        # main's commits, which are on the remote and are not sent again)
        args = ["rev-list", "--reverse", tip, "--not", base, "--remotes=%s" % remote]
    else:
        args = ["rev-list", "--reverse", tip, "--not", "--remotes=%s" % remote]
    r = _git(deps, *args)
    if r.returncode != 0:
        raise Block("pre-push: could not list the commits to send. Next: eng doctor")
    shas = r.stdout.decode().split()
    if len(shas) > MAX_COMMITS:
        raise Block("pre-push: %d new commits are too many to scan in one push. Next: push in smaller steps (git push origin "
                    "<older commit>:refs/heads/<branch> first)" % len(shas))
    return shas


def commit_entries(deps, commits):
    """Scan entries for every blob a commit adds or changes (a secret added and removed again is still in history)."""
    seen, entries = set(), []
    for c in commits:
        # a MERGE carries content from its other parents: that content is either a commit of this push (scanned there) or
        # already on the remote, so only a blob that no parent holds (a conflict resolution, an evil merge) is the merge's own
        pr = _git(deps, "rev-list", "--parents", "-n", "1", c)
        parents = pr.stdout.decode().split()[1:] if pr.returncode == 0 else []
        r = _git(deps, "diff-tree", "-r", "--raw", "-z", "--no-abbrev", "--no-renames", "--no-commit-id", "--root", "-m",
                 "--first-parent", "--diff-filter=ACMT", c)
        if r.returncode != 0:
            raise Block("pre-push: could not read commit %s. Next: eng doctor" % c[:7])
        toks = r.stdout.split(b"\0")
        i = 0
        while i + 1 < len(toks):
            meta, raw_path = toks[i], toks[i + 1]
            i += 2
            if not meta.startswith(b":"):
                continue
            fields = meta[1:].split()
            if len(fields) < 5 or fields[1] == b"160000":
                continue
            sha = fields[3].decode()
            path = raw_path.decode("utf-8", "surrogateescape")
            if (path, sha) in seen:
                continue
            if len(parents) > 1 and any(_text(deps, "rev-parse", "-q", "--verify", "%s:%s" % (q, path)) == sha + "\n"
                                        for q in parents[1:]):
                continue
            seen.add((path, sha))
            size = _text(deps, "cat-file", "-s", sha)
            if size is None:
                raise Block("pre-push: could not read an object. Next: eng doctor")
            size = int(size.strip())
            data = None
            if size <= scan.DEFAULT_MAX_BYTES:
                blob = _git(deps, "cat-file", "blob", sha)
                if blob.returncode != 0:
                    raise Block("pre-push: could not read an object. Next: eng doctor")
                data = blob.stdout
            entries.append(scan.Entry(path, data, size))
    return entries


def leak_findings(deps, entries):
    findings = scan.scan_entries(entries, checks.load_allow(deps.root))
    id_findings, notices = scan.identifier_scan_stub(checks.sealed_state(deps.root))
    return findings + id_findings, notices


def _containers(top):
    """[(dir, kind)] of the containers in the working tree (a marker at depth <= MAX_MARKER_DEPTH)."""
    out = []
    top = Path(top)
    for dirpath, dirnames, filenames in os.walk(top):
        depth = len(Path(dirpath).relative_to(top).parts)
        # a folder with its own .git is another repository (a piece inside the main tree): its records are validated by
        # its own hooks, and this push must neither read nor be blocked by them
        dirnames[:] = [d for d in sorted(dirnames) if d not in (".git", ".derived", "node_modules") and depth < MAX_MARKER_DEPTH
                       and not os.path.lexists(os.path.join(dirpath, d, ".git"))]
        if container.MARKER in filenames:
            try:
                out.append((Path(dirpath), container.read(dirpath).kind))
            except container.ContainerError:
                out.append((Path(dirpath), None))
    return out


def integrity(deps, tip):
    """Problems that block `main` only (a push that also carries a wip branch still sends the wip branch). The records are
    validated in the working tree, so the tree must BE the commit pushed: HEAD is the pushed commit and nothing is
    uncommitted or untracked (gitignored files do not count). Otherwise a committed bad record 'fixed' by an uncommitted
    edit would pass while the broken commit is the one that goes out."""
    head = (_text(deps, "rev-parse", "HEAD") or "").strip()
    if head != tip:
        return ["main can be pushed only from the checked-out main, so its records can be validated (HEAD is not the "
                "commit being pushed). Next: git checkout main, then push again"]
    dirty = _text(deps, "status", "--porcelain", "--untracked-files=all")
    if dirty is None:
        return ["the working tree could not be inspected, so main cannot be checked. Next: eng doctor"]
    if dirty.strip():
        return ["the working tree has uncommitted or untracked changes, so the records checked would not be the records "
                "sent. Next: eng close (it commits your folder), or git stash, then push again"]
    try:
        ids = people.ids(deps.root)
    except people.PeopleError as e:
        return [str(e)]
    out = []
    for d, kind in _containers(deps.repo):
        if kind is None:
            out.append("%s: the container marker is not valid" % os.path.relpath(d, deps.repo))
            continue
        for p in checks.integrity_problems(d, kind, ids, git=deps.git):
            out.append("%s: %s" % (p.path if d == deps.repo else os.path.join(os.path.relpath(d, deps.repo), p.path), p.message))
    return out


def expected_collaborators(cfg, repo_name):
    """The per-machine setting: a number (every repo) or a map {repo name: number}; default 1 (N-1 in specs/NEXT.md)."""
    v = (cfg or {}).get("expected_collaborators", 1)
    if isinstance(v, dict):
        v = v.get(repo_name, v.get("*", 1))
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 1 else 1


def approval_problems(deps, commits, expected):
    """Once two collaborators are expected, a commit on main that changes the control plane needs `Approved-by: <person>`
    with a registered person who is not its author. Returns problems (strings)."""
    if expected < 2:
        return []
    registry = people.load(deps.root)
    ids = {p["id"] for p in registry}
    bad = []
    for c in commits:
        r = _git(deps, "diff-tree", "-r", "--name-only", "-z", "--no-commit-id", "--root", "-m", "--first-parent", c)
        names = r.stdout.decode("utf-8", "replace").split("\0") if r.returncode == 0 else []
        if not any(_is_control_plane(n) for n in names if n):
            continue
        meta = _text(deps, "log", "-1", "--format=%ae%x1f%(trailers:key=Approved-by,valueonly,separator=%x2c)", c) or ""
        author, _, trailer = meta.strip().partition("\x1f")
        approvers = [t.strip() for t in trailer.split(",") if t.strip()]
        me = people.person_for_email(registry, author)
        if not any(a in ids and a != me for a in approvers):
            bad.append("%s changes the control plane without an Approved-by from another registered person" % c[:7])
    return bad


def _is_control_plane(path):
    return any(path == p or path.startswith(p + "/") for p in policy.CONTROL_PLANE)


def collaborator_note(deps, url):
    """A note about the collaborator count, or None. REPORT-ONLY; GitHub remotes only (a file remote has no collaborators
    and no GitHub call is made for it)."""
    m = GITHUB_URL.match(url or "")
    if not m:
        return None
    owner, repo = m.group(1), m.group(2)
    expected = expected_collaborators(deps.cfg, repo)
    try:
        logins = deps.collaborators(owner, repo) if deps.collaborators else _gh_collaborators(deps, owner, repo)
    except Exception:
        return "collaborator list for %s not checked (could not ask GitHub); report only" % repo
    if logins is None:
        return "collaborator list for %s not checked (gh unavailable); report only" % repo
    if len(logins) != expected:
        return ("%s has %d collaborator(s) on GitHub but this machine expects %d (report only, nothing blocked). Next: eng "
                "doctor --online" % (repo, len(logins), expected))
    return None


def _gh_collaborators(deps, owner, repo):
    gh = ((deps.cfg or {}).get("gh") or {}).get("path")
    if not gh or not os.access(gh, os.X_OK):
        return None
    r = subprocess.run([gh, "api", "repos/%s/%s/collaborators" % (owner, repo), "--jq", "[.[].login] | join(\" \")"],
                       capture_output=True, text=True, timeout=10)
    return r.stdout.split() if r.returncode == 0 else None


def check(remote, url, stdin_text, deps):
    """Returns (exit code, [message lines])."""
    msgs, blocked = [], []
    refs = parse_refs(stdin_text)
    for local_ref, local_sha, remote_ref, remote_sha in refs:
        if local_sha == ZERO:
            if remote_ref == "refs/heads/main":
                blocked.append("deleting main on the remote is never done from here")
            continue
        if not SHA.fullmatch(local_sha):
            raise Block("pre-push: a pushed ref is not a commit. Next: eng doctor")
        commits = new_commits(deps, remote, local_sha, remote_sha)
        findings, notices = leak_findings(deps, commit_entries(deps, commits))
        msgs += ["note: %s" % n for n in notices]
        if findings:
            msgs.append(scan.format_findings(findings))
            blocked.append("%d leak finding(s) in what %s would send: leak failures block every push, wip and review included"
                           % (len(findings), remote_ref))
            continue
        if remote_ref == "refs/heads/main":
            problems = integrity(deps, local_sha)
            repo_name = (GITHUB_URL.match(url or "") or [None, None, None])[2] or deps.repo.name
            problems += approval_problems(deps, commits, expected_collaborators(deps.cfg, repo_name))
            if problems:
                msgs += ["integrity: %s" % p for p in problems[:20]]
                blocked.append("%d integrity problem(s): they block main only. Next: eng close puts the work on "
                               "wip/<you>/<slug> instead; fix them, then push main" % len(problems))
    note = collaborator_note(deps, url)
    if note:
        msgs.append("note: %s" % note)
    if blocked:
        return 1, msgs + ["pre-push: push refused. " + "; ".join(blocked)]
    return 0, msgs


def run(remote, url, stdin_text, deps):
    """Never raises: an internal error blocks the push."""
    try:
        code, msgs = check(remote, url, stdin_text, deps)
    except Block as e:
        code, msgs = 1, [str(e)]
    except BaseException as e:   # crash policy: a hook that cannot run blocks
        code, msgs = 1, ["pre-push could not run (%s), so the push is refused. Next: ./machinery/bin/eng doctor" % type(e).__name__]
    for m in msgs:
        print(m, file=deps.err)
    return code


def default_deps():
    from . import paths
    root = paths.tool_root()
    try:
        cfg = tools.read_config(paths.config_dir() / "tools.json")
    except (ValueError, OSError):
        cfg = {}
    git = (cfg.get("git") or {}).get("path") or GIT_FALLBACK
    top = subprocess.run([git, "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return Deps(root=root, repo=Path(top.stdout.strip() or os.getcwd()), git=git, cfg=cfg)
