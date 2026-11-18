"""The git pre-push hook (spec 04b; blueprint 7; DESIGN 4.2): `.githooks/pre-push` runs `eng pre-push <remote> <url>` with the
pushed refs on stdin (`<local ref> <local sha> <remote ref> <remote sha>` per line).

 - LEAK checks run over EVERY commit that would be sent, and block every ref, `wip/` and `review/` included. They are the
   same scan as pre-commit (`bwlib/scan.py`): secret patterns (latin-1 and UTF-16, a token split over lines), instruction-named files in any directory, files
   over the size budget. The identifier check is a stub (`scan.identifier_scan_stub`, spec 07a): it compares no client name,
   alias, domain or canary with anything, and fails closed only when the sealed repo is expected but not readable. A client
   name in an open piece's file is therefore caught by no hook today (docs/hooks.md says so too).
 - INTEGRITY checks block only `refs/heads/main`: the records in the pushed tree validate (and the tree is the pushed
   commit, with nothing uncommitted or untracked); and, once the repo is expected to have two collaborators, every NEW change
   to the control plane arrived through a reviewed merge whose `Approved-by` person made the merge and wrote none of the
   reviewed commits (see `approval_problems`). Nested registered pieces are skipped (their own hooks judge them); a `.git`
   entry alone is not a reason to skip a folder.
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

from . import approvals, checks, container, people, pieces, policy, scan, status, tools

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
    # True when the push comes through `bw-push` (it sets BW_PUSH_VIA=bw-push for its `git push`). `main` is changed only by the
    # owner's merge on GitHub and `bw-push` never pushes it, so a push of main WITHOUT the marker is refused (round 3, M1: a
    # session's plain `git push origin HEAD:main` authenticates as the owner through the repo-local credential helper).
    via_bw_push: bool = True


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


def _piece_paths(deps):
    """The registered pieces' paths, relative to the repository (`pieces/clients` ...): the ONLY nested folders that are other
    repositories. A registry that cannot be read skips nothing (the safe direction: more is validated, not less)."""
    try:
        return {p["path"].strip("/") for p in pieces.load(deps.root)}
    except (ValueError, OSError):
        return set()


def _containers(top, skip=frozenset()):
    """[(dir, kind)] of the containers in the working tree (a marker at depth <= MAX_MARKER_DEPTH). `skip` holds relative paths
    of registered pieces: a piece is its own repository, validated by its own hooks, and this push must neither read nor be
    blocked by it. A `.git` entry is NOT a reason to skip a folder: a room session can create an empty `<room>/.git`
    (cold review, minor 1)."""
    out = []
    top = Path(top)
    for dirpath, dirnames, filenames in os.walk(top):
        parts = Path(dirpath).relative_to(top).parts
        depth = len(parts)
        dirnames[:] = [d for d in sorted(dirnames) if d not in (".git", ".derived", "node_modules") and depth < MAX_MARKER_DEPTH
                       and "/".join(parts + (d,)) not in skip]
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
    for d, kind in _containers(deps.repo, _piece_paths(deps)):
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


def _commit_meta(deps, commits):
    """{sha: (parent shas, author email)} for the commits, in one git call."""
    r = _git(deps, "log", "--no-walk=unsorted", "--stdin", "--format=%H%x1f%P%x1f%ae", input=("\n".join(commits) + "\n").encode())
    if r.returncode != 0:
        raise Block("pre-push: could not read the commits to send. Next: eng doctor")
    meta = {}
    for line in r.stdout.decode("utf-8", "replace").splitlines():
        sha, _, rest = line.partition("\x1f")
        parents, _, email = rest.partition("\x1f")
        meta[sha] = (parents.split(), email)
    return meta


def _control_paths(deps, commit):
    """Control-plane paths `commit` changes relative to its FIRST parent (for a merge: everything the merged branch brought)."""
    r = _git(deps, "diff-tree", "-r", "--name-only", "-z", "--no-commit-id", "--root", "-m", "--first-parent", commit)
    if r.returncode != 0:
        raise Block("pre-push: could not read commit %s. Next: eng doctor" % commit[:7])
    return [n for n in r.stdout.decode("utf-8", "replace").split("\0") if n and approvals.is_control_plane_path(n)]


def approval_problems(deps, commits, expected, tip=None):
    """Once two collaborators are expected, every NEW change to the control plane that reaches `main` must come in through a
    reviewed merge (`eng approve <review-branch>`, DESIGN 2.5). The rule judges the FIRST-PARENT line of the new commits:
      - a first-parent commit that is not a merge and changes the control plane is refused (a trailer on it proves nothing);
      - a first-parent MERGE that changes the control plane needs an `Approved-by: <person>` where that person is registered,
        is the person who MADE the merge (its author: `eng approve` commits as the approver), and wrote none of the new
        commits on the merged branch. The branch commits themselves are not judged one by one: the merge is the approval;
      - a merge whose branch commits are all already on the remote (a sync merge, `eng open`'s merge-pull) is not a new
        change: the changes it lists were pushed, and approved, before.
    A trailer is still typed text; the control is who can write to the remote and the two-person review, and this check
    catches the honest mistakes and the cheap forgeries (a self-typed trailer by the branch author, a trailer naming someone
    who did not make the merge, an unregistered name or author, a trailer on a plain commit). Returns problems (strings)."""
    if expected < 2 or not commits:
        return []
    registry = people.load(deps.root)
    ids = {p["id"] for p in registry}
    new = set(commits)
    meta = _commit_meta(deps, commits)
    tip = tip if tip in new else commits[-1]
    chain, cur = [], tip
    while cur in new and cur not in chain:
        chain.append(cur)
        parents = meta[cur][0]
        cur = parents[0] if parents else None
    bad = []
    for c in chain:
        touched = _control_paths(deps, c)
        if not touched:
            continue
        parents, email = meta[c]
        short = c[:7]
        if len(parents) < 2:
            bad.append("%s changes the control plane (%d path(s), first: %s) directly, not through a reviewed merge. Control-plane "
                       "changes go in with `eng approve <review-branch>`; an Approved-by trailer on a plain commit proves nothing"
                       % (short, len(touched), touched[0]))
            continue
        out = _git(deps, "rev-list", c, "--not", parents[0])
        branch = [x for x in out.stdout.decode().split() if x != c and x in new] if out.returncode == 0 else None
        if branch is None:
            raise Block("pre-push: could not list the commits of merge %s. Next: eng doctor" % short)
        if not branch:
            continue                                    # a sync merge: nothing new came in through it
        # an EVIL MERGE: control-plane paths the merge commit itself changes, that the reviewed branch never touched, would be
        # approved by someone who is not a second pair of eyes (the approver wrote them). A conflict resolution in a path the
        # branch touched is fine: it is part of what was reviewed.
        reviewed = set()
        for other in parents[1:]:
            mb = _text(deps, "merge-base", parents[0], other)
            d = _git(deps, "diff", "--name-only", "-z", "--no-renames", (mb or "").strip(), other)
            if not (mb or "").strip() or d.returncode != 0:
                raise Block("pre-push: could not compare merge %s with its branch. Next: eng doctor" % short)
            reviewed |= {n for n in d.stdout.decode("utf-8", "replace").split("\0") if n}
        extra = [t for t in touched if t not in reviewed]
        if extra:
            bad.append("merge %s changes %d control-plane path(s) the reviewed branch does not touch (first: %s), so nobody but "
                       "its author wrote or saw them. Put them in a review branch of their own"
                       % (short, len(extra), extra[0]))
            continue
        merger = people.person_for_email(registry, email)
        authors = set()
        unknown = False
        for b in branch:
            if b not in meta:
                meta.update(_commit_meta(deps, [b]))
            who = people.person_for_email(registry, meta[b][1])
            unknown = unknown or who is None
            authors.add(who)
        trailer = _text(deps, "log", "-1", "--format=%(trailers:key=Approved-by,valueonly,separator=%x2c)", c) or ""
        approvers = [t.strip() for t in trailer.split(",") if t.strip()]
        if unknown:
            bad.append("merge %s brings in control-plane changes from a commit whose author address is not in "
                       "registry/people.yaml, so its approver cannot be judged. Approved-by needs registered people" % short)
        elif not any(a in ids and a == merger and a not in authors for a in approvers):
            bad.append("merge %s changes the control plane without an Approved-by from a registered person who made this merge "
                       "and wrote none of the %d reviewed commit(s). Use `eng approve <review-branch>` (as the non-author)"
                       % (short, len(branch)))
    return bad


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
        if remote_ref in ("refs/heads/main", "refs/heads/master") and not deps.via_bw_push:
            blocked.append("%s is changed only by the owner's merge on GitHub, never by a push from this machine "
                           "(`bw-push` never pushes it). wip/ and review/ branches go through machinery/bin/bw-push" % remote_ref)
            continue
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
            problems += approval_problems(deps, commits, expected_collaborators(deps.cfg, repo_name), tip=local_sha)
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
    return Deps(root=root, repo=Path(top.stdout.strip() or os.getcwd()), git=git, cfg=cfg,
                via_bw_push=os.environ.get("BW_PUSH_VIA") == "bw-push")
