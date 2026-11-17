"""The cold-reviewer protocol script (spec 03; DESIGN 3.4).

A control-plane change goes to a COLD reviewer: a fresh agent (either family, preferably the other) in a bundle
directory that holds the diff and the cost note and nothing else: not the author's reasoning, not the commit messages,
not the progress or handoff notes, not the candidates. This script builds the bundle. It starts no agent (it spends no
usage and makes no model call): it says how to start the reviewer, and the reviewer agent is a configurable label.

Bundle: diff.patch (committed changes between two commits, author-note paths left out), cost-note.md (the author's
three labelled lines: Cost, Prevents, Prune; at most 2,000 characters so it cannot carry an essay), REVIEW.md
(instructions for the reviewer) and MANIFEST.json (the commits, the files in the diff, how MANY note paths were left
out, never what they said). The directory is created private (0700) and is empty before.
"""
import fnmatch
import hashlib
import json
import os
import re
import stat
import subprocess
from dataclasses import dataclass
from pathlib import Path

GIT = "/usr/bin/git"
COST_MAX = 2000
REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/@^~-]{0,99}")
LABEL = re.compile(r"[a-z][a-z0-9-]{0,20}")
FAMILIES = ("claude", "codex")
# paths that hold an author's own reasoning: never part of what a cold reviewer sees (matched on the repo-relative path)
AUTHOR_NOTE_PATTERNS = ("docs/progress.md", "specs/NEXT.md", "docs/reviews/*", "*/lesson-candidates/*", "lesson-candidates/*",
                        "*/handoffs/*", "handoffs/*", "NOTES.md", "*/NOTES.md", "*.notes.md")


class ColdReviewError(ValueError):
    pass


@dataclass
class Bundle:
    path: Path
    manifest: dict


def _git(repo, *args, env=None, git=GIT):
    try:
        r = subprocess.run([git, *args], cwd=str(repo), env=env, capture_output=True)
    except OSError:
        raise ColdReviewError("git could not be run") from None
    return r


def _resolve(repo, ref, env, git):
    if not isinstance(ref, str) or not REF.fullmatch(ref) or ref.startswith("-"):
        raise ColdReviewError("a commit reference must be a plain ref or commit id")
    r = _git(repo, "rev-parse", "--verify", "--quiet", ref + "^{commit}", env=env, git=git)
    sha = r.stdout.decode().strip()
    if r.returncode != 0 or not re.fullmatch(r"[0-9a-f]{40,64}", sha):
        raise ColdReviewError("a commit reference does not name a commit in this repo")
    return sha


def _is_note(path):
    return any(fnmatch.fnmatchcase(path, pat) for pat in AUTHOR_NOTE_PATTERNS)


def _read_cost_note(path):
    p = Path(path)
    try:
        lst = os.lstat(p)
    except OSError:
        raise ColdReviewError("the cost note cannot be read") from None
    if stat.S_ISLNK(lst.st_mode) or not stat.S_ISREG(lst.st_mode):
        raise ColdReviewError("the cost note must be a plain file, not a symlink")
    if lst.st_size > COST_MAX:
        raise ColdReviewError("the cost note is longer than %d characters; it is a cost note, not the author's notes" % COST_MAX)
    try:
        text = p.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        raise ColdReviewError("the cost note cannot be read as text") from None
    for label in ("Cost", "Prevents", "Prune"):
        if not re.search(r"(?m)^%s:[ \t]*\S" % label, text):
            raise ColdReviewError("the cost note needs a non-empty '%s:' line (Cost, Prevents and Prune)" % label)
    return text


REVIEW = """# Cold review

You are a cold reviewer. You see two things: `diff.patch` (the change) and `cost-note.md` (what it costs, what it
prevents, when it is deleted), not the author's reasoning, the commit messages or any progress notes. That is on
purpose: judge the change on what it does, not on what the author says it does.

Reviewer: %(reviewer)s. %(diff_note)s

Do:
1. Read `cost-note.md`, then `diff.patch`.
2. Try to break the change: find a case where it fails, a rule it weakens, a check it makes pass for the wrong reason.
3. For every finding give: severity (blocker, major, minor, nit), the file and line, the case that breaks, and the fix.
4. Say plainly what you could not check. Do not invent findings; do not approve what you did not read.

Return the findings and a verdict (approve, approve with changes, reject).
"""


def build_bundle(repo, base, head, cost_note, out_dir, *, reviewer, author=None, env=None, git=GIT):
    """Build the bundle directory `out_dir` for the committed change base..head of `repo`."""
    if not isinstance(reviewer, str) or not LABEL.fullmatch(reviewer):
        raise ColdReviewError("the reviewer is a short lower-case label such as claude or codex")
    if author is not None and not (isinstance(author, str) and LABEL.fullmatch(author)):
        raise ColdReviewError("the author is a short lower-case label such as claude or codex")
    cost = _read_cost_note(cost_note)
    base_sha, head_sha = _resolve(repo, base, env, git), _resolve(repo, head, env, git)
    r = _git(repo, "diff", "--name-only", "-z", "--no-renames", base_sha, head_sha, env=env, git=git)
    if r.returncode != 0:
        raise ColdReviewError("the changed files could not be listed")
    changed = [p.decode("utf-8", "surrogateescape") for p in r.stdout.split(b"\0") if p]
    keep = [p for p in changed if not _is_note(p)]
    excluded = len(changed) - len(keep)
    diff = b""
    if keep:
        r = _git(repo, "diff", "--no-ext-diff", "--no-color", "--no-renames", base_sha, head_sha, "--", *keep, env=env, git=git)
        if r.returncode != 0:
            raise ColdReviewError("the diff could not be produced")
        diff = r.stdout
    out = Path(out_dir)
    if out.exists():
        if not out.is_dir() or out.is_symlink() or any(out.iterdir()):
            raise ColdReviewError("the bundle directory must be empty or new")
    else:
        out.mkdir(parents=True, mode=0o700)
    os.chmod(out, 0o700)
    same = author is not None and author == reviewer
    manifest = {
        "base": base_sha, "head": head_sha, "files_in_diff": sorted(keep), "author_note_paths_excluded": excluded,
        "reviewer": reviewer, "author": author or "", "diff_sha256": hashlib.sha256(diff).hexdigest(),
        "note": ("same family as the author; a reviewer from the other family is preferred (DESIGN 3.4)" if same else ""),
    }
    diff_note = "" if keep else "There is no reviewable change here: the diff is empty. Say so and stop."
    files = {"diff.patch": diff, "cost-note.md": cost.encode("utf-8"),
             "REVIEW.md": (REVIEW % {"reviewer": reviewer, "diff_note": diff_note}).encode("utf-8"),
             "MANIFEST.json": (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")}
    for name, data in files.items():
        fd = os.open(str(out / name), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
    return Bundle(path=out, manifest=manifest)


def how_to_start(bundle, reviewer):
    return ("Cold-review bundle: %s\nStart a fresh %s session whose working folder is that directory (it has no repo, no rooms "
            "and no notes) and tell it: read REVIEW.md. This script started nothing." % (bundle.path, reviewer))
