"""`eng close [--checkpoint] [--for-review] [--trap "<line>"] [--away <date> [--delegate "<what>"]]` (spec 04b;
blueprint 2 and 8; DESIGN 4.1 and 4.2).

A person runs it when a session ends. It validates the records, writes the FACTUAL handoff by script plus three lines
the person types, commits, and pushes: to `main` only if the INTEGRITY checks pass, else to `wip/<person>/<slug>`;
`--for-review` pushes `review/<person>/<id>` for the partner (`eng approve <branch>`); `--checkpoint` is the quick push of
unfinished work to `wip/`. LEAK checks (a secret, an instruction file in imported material, an identifier, a file over
the budget) block everything, wip included, and a scanner that crashes blocks too (fail closed). Nothing is lost when a
check fails: the work is committed and goes to wip.

Everything outside arrives through `Deps` (terminal, push, process table, leak scan, streams): tests inject a LOCAL
bare remote and fakes; there is no environment flag. The real push goes through `machinery/bin/bw-push`, which never
pushes `main` during the build, so a `main` push there falls back to wip and says so.
"""
import datetime as dt
import json
import os
import re
import secrets
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional, TextIO

from . import (checks, clock, container, crm, handoff, index, jsonio, outreachboard, paths, people, records, render, sessions,
               status, terminal, tools)

EXIT_OK, EXIT_FAIL, EXIT_USAGE, EXIT_LEAK, EXIT_NO_TTY = 0, 1, 2, 3, 4
GIT_FALLBACK = "/usr/bin/git"
TRAP_MAX = 240
DELEGATE_MAX = 200
AWAY_MAX_DAYS = 60
USAGE = ('usage: eng close [--to <folder>] [--checkpoint | --for-review] [--did "<line>"] [--next "<line>"] '
         '[--dont-touch "<line>"] [--trap "<line>"] [--away <YYYY-MM-DD> [--delegate "<what may be delegated>"]]')
QUESTIONS = ("1 of 3. What happened this session (one line)? ",
             "2 of 3. What is next (one line)? ",
             "3 of 3. What should the other person not touch (one line)? ")
LINE_NAMES = ("first", "second", "third")


class UsageError(Exception):
    pass


class Refusal(Exception):
    def __init__(self, msg, code=EXIT_FAIL):
        super().__init__(msg)
        self.code = code


def real_push(root, env=None):
    """The push seam's real implementation: through `machinery/bin/bw-push` (account, owner and identity checks). It
    only ever pushes the CURRENT branch, so a wip or review branch is created at HEAD and checked out for the push
    (the tree is clean: the work was just committed), then main is checked out again. bw-push refuses `main` during
    the build (the owner's merge is the way into main): that comes back as (False, message) and `run` falls back."""
    script = Path(root) / "machinery" / "bin" / "bw-push"

    def git(repo, *args):
        return subprocess.run([GIT_FALLBACK, *args], cwd=str(repo), env=status._git_env(env), capture_output=True, text=True)

    def push(repo, branch):
        if not script.is_file():
            return False, "bw-push is missing. Next: ./setup.sh"
        cur = git(repo, "symbolic-ref", "--short", "-q", "HEAD").stdout.strip()
        moved = branch != cur
        if moved:
            r = git(repo, "branch", "-f", branch, "HEAD")
            if r.returncode == 0:
                r = git(repo, "checkout", "-q", branch)
            if r.returncode != 0:
                return False, "could not prepare the branch %s" % branch
        try:
            r = subprocess.run([str(script)], cwd=str(repo), env=status._git_env(env), capture_output=True, text=True,
                               timeout=120)
            return r.returncode == 0, (r.stderr or r.stdout).strip().splitlines()[-1] if (r.stderr or r.stdout).strip() else ""
        except (OSError, subprocess.SubprocessError) as e:
            return False, "bw-push could not run (%s)" % type(e).__name__
        finally:
            if moved:
                git(repo, "checkout", "-q", cur)
    return push


@dataclass
class Deps:
    root: Path
    open_tty: Callable = terminal.open_tty
    push: Optional[Callable] = None            # (repo, branch) -> (ok, message); None: the real one (bw-push)
    leak: Callable = checks.leak_findings      # (repo, root, git=) -> (findings, notices); raising blocks
    table: Callable = sessions.ps_table
    fetch: Optional[Callable] = None
    out: TextIO = field(default_factory=lambda: sys.stdout)
    err: TextIO = field(default_factory=lambda: sys.stderr)
    state_dir: Optional[Path] = None
    git: Optional[str] = None
    env: Optional[dict] = None

    def state(self):
        return Path(self.state_dir) if self.state_dir else paths.state_dir()

    def git_path(self):
        if self.git is None:
            try:
                cfg = tools.read_config(paths.config_dir() / "tools.json")
                self.git = (cfg.get("git") or {}).get("path") or GIT_FALLBACK
            except (ValueError, OSError):
                self.git = GIT_FALLBACK
        return self.git

    def pusher(self):
        return self.push if self.push is not None else real_push(self.root, self.env)


def default_deps():
    return Deps(root=paths.tool_root())


# ---------------------------------------------------------------------------------------------------------- parsing

@dataclass
class Opts:
    to: Optional[str] = None
    checkpoint: bool = False
    for_review: bool = False
    trap: Optional[str] = None
    away: Optional[str] = None
    delegate: Optional[str] = None
    did: Optional[str] = None            # the three handoff lines (an agent passes them; a person at a terminal may be asked instead)
    next: Optional[str] = None
    dont_touch: Optional[str] = None


def parse(argv):
    o, i, argv = Opts(), 0, list(argv)
    while i < len(argv):
        a = argv[i]
        if a in ("--checkpoint", "--for-review"):
            setattr(o, a[2:].replace("-", "_"), True)
            i += 1
        elif a in ("--to", "--trap", "--away", "--delegate", "--did", "--next", "--dont-touch"):
            if i + 1 >= len(argv) or getattr(o, a[2:].replace("-", "_")) is not None:
                raise UsageError("%s needs exactly one value" % a)
            setattr(o, a[2:].replace("-", "_"), argv[i + 1])
            i += 2
        else:
            raise UsageError("unknown argument")
    if o.checkpoint and (o.did is not None or o.next is not None or o.dont_touch is not None):
        raise UsageError("--checkpoint writes no handoff, so it takes no --did, --next or --dont-touch")
    if o.checkpoint and (o.for_review or o.away is not None):
        raise UsageError("--checkpoint is the quick push of unfinished work: it takes no --for-review or --away")
    if o.delegate is not None and o.away is None:
        raise UsageError("--delegate needs --away <date>")
    return o


def _plain(text, limit, what):
    t = text.strip() if isinstance(text, str) else ""
    if not t:
        raise UsageError("the %s is empty" % what)
    if len(t) > limit:
        raise UsageError("the %s is longer than %d characters" % (what, limit))
    if any(ord(c) < 32 or ord(c) == 127 for c in t):
        raise UsageError("the %s must be one line of plain text" % what)
    return t


def _away_facts(o):
    if o.away is None:
        return None
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", o.away):
        raise UsageError("--away must look like 2026-12-31")
    try:
        until = dt.date.fromisoformat(o.away)
    except ValueError:
        raise UsageError("--away is not a real calendar date") from None
    today = clock.today()
    if until <= today or (until - today).days > AWAY_MAX_DAYS:
        raise UsageError("--away must be a future date within %d days" % AWAY_MAX_DAYS)
    out = {"until": o.away}
    if o.delegate is not None:
        out["delegate"] = _plain(o.delegate, DELEGATE_MAX, "delegation")
    return out


# ------------------------------------------------------------------------------------------------------- git helpers

def _git(deps, repo, *args):
    return subprocess.run([deps.git_path(), *args], cwd=str(repo), env=status._git_env(deps.env), capture_output=True,
                          text=True)


def _inside(inner, outer):
    try:
        Path(os.path.realpath(inner)).relative_to(os.path.realpath(outer))
        return True
    except ValueError:
        return False


def _file_lesson_candidate(target, person, line):
    """`lesson-candidates/lc_<8 hex>.json`: one candidate line for the partner to review (spec 10 owns the loop)."""
    d = records.ensure_plain_dir(target, "lesson-candidates")
    for _ in range(100):
        rid = "lc_%s" % secrets.token_hex(4)
        try:
            fd = os.open(str(d / (rid + ".json")), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
        except FileExistsError:
            continue
        with os.fdopen(fd, "w") as fh:
            fh.write(json.dumps({"id": rid, "created": clock.today_iso(), "person": person, "line": line,
                                 "status": "candidate"}, indent=1, sort_keys=True) + "\n")
        return d / (rid + ".json")
    raise Refusal("could not allocate a lesson candidate id")


# ----------------------------------------------------------------------------------------------------------- the verb

def _run(o, deps):
    target = Path(o.to) if o.to else Path(os.getcwd())
    try:
        info = container.read(target)
    except container.ContainerError as e:
        raise UsageError("%s. Next: run it from a room, CRM or outreach folder (one with .bw-container.json)" % e) from None
    away = _away_facts(o)
    trap = _plain(o.trap, TRAP_MAX, "trap line") if o.trap is not None else None
    top = _git(deps, target, "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        raise Refusal("that folder is not inside a git repository. Next: eng doctor")
    repo = Path(top.stdout.strip())
    try:
        person = people.identify(deps.root, target, git=deps.git_path())
        ids = people.ids(deps.root)
    except people.PeopleError as e:
        raise Refusal(str(e)) from None
    branch = _git(deps, repo, "symbolic-ref", "--short", "-q", "HEAD").stdout.strip()
    if not branch:
        raise Refusal("the repository is on a detached HEAD. Next: git checkout main")
    gitdir = repo / ".git"
    if any((gitdir / n).exists() for n in ("MERGE_HEAD", "rebase-merge", "rebase-apply", "CHERRY_PICK_HEAD")):
        raise Refusal("a merge or rebase is in progress. Next: finish it (or git merge --abort), then run eng close again")

    # launcher sessions that ended without a close: retire the dead ones, then pick this folder's
    sessions.live(deps.state(), deps.table)
    mine = [s for s in sessions.unclosed(deps.state()) if _inside(s["cwd"], target)]

    scope = info.scope
    created = []                                   # files this run made, removed again if a leak check blocks
    try:
        problems = [] if o.checkpoint else checks.integrity_problems(target, info.kind, ids, git=deps.git_path())
        lines = []
        if not o.checkpoint:
            given = [o.did, o.next, o.dont_touch]
            try:
                lines = [handoff.clean_line(g, n) if g is not None else None for g, n in zip(given, LINE_NAMES)]
            except handoff.HandoffError as e:
                raise UsageError("%s. Next: run eng close again with one plain line for each of --did, --next and --dont-touch" % e) from None
            if None in lines:       # a person at a terminal may still be asked for the missing ones; an agent passes the flags
                try:
                    tty = deps.open_tty()
                except terminal.TerminalError:
                    raise Refusal("the three handoff lines are missing. Next: run eng close again with --did \"<what happened>\" "
                                  "--next \"<what is next>\" --dont-touch \"<what the other person should not touch>\" "
                                  "(or --checkpoint to push unfinished work to wip)", EXIT_USAGE) from None
                try:
                    for i, (q, name) in enumerate(zip(QUESTIONS, LINE_NAMES)):
                        if lines[i] is None:
                            lines[i] = handoff.clean_line(tty.ask(q), name)
                except terminal.TerminalError as e:
                    raise Refusal("%s Next: run eng close again" % e, EXIT_NO_TTY) from None
                except handoff.HandoffError as e:
                    raise UsageError("%s. Next: run eng close again and type one plain line for each question" % e) from None
                finally:
                    tty.close()
        head = _git(deps, repo, "rev-parse", "HEAD").stdout.strip()
        if not o.checkpoint:
            facts = handoff.facts_for(target, head=head, branch=branch, people_ids=ids, unclosed=len(mine), away=away,
                                      author_check=checks.author_check(target, ids))
            path, superseded = handoff.write(target, info.kind, person=person, head=head, lines=lines, facts=facts)
            created.append(path)
        if trap is not None:
            created.append(_file_lesson_candidate(target, person, trap))
        # derived views (gitignored): the compiled index and STATUS.md
        try:
            idx, _ = index.build_checked(target, people=ids)
            index.write_atomic(target, index.INDEX_NAME, index.serialize(idx))
            facts_now = status.collect(target, people=ids, author_check=checks.author_check(target, ids))
            status.write(target, status.render(facts_now, person=person))
            if info.kind == "crm":
                crm.write_board(target, people=ids)
            elif info.kind == "outreach":
                outreachboard.write_board(target, people=ids)
        except (OSError, ValueError, container.ContainerError, records.RecordError):
            deps.err.write("note: the derived index or STATUS.md could not be rebuilt (eng doctor shows why)\n")
        if info.kind == "room":      # the first client document, rendered offline from the records (spec 07a PR 4)
            for n in render.close_step(target):
                deps.err.write("note: %s\n" % n)
            from . import optionspack    # the options pack (spec 07b), held back while the options-pack gate blocks
            for n in optionspack.close_step(target):
                deps.err.write("note: %s\n" % n)
            from . import packagedoc     # the package, the short proposal both developers sign (spec 07c), held back while G7 blocks
            for n in packagedoc.close_step(target):
                deps.err.write("note: %s\n" % n)

        # stage, then the LEAK check: it blocks everything, wip included
        rel = os.path.relpath(os.path.realpath(target), os.path.realpath(repo))
        staged_paths = [rel]
        if info.kind == "room":      # the room's registry entry (spec 07a) travels with the room, so a clone can open it
            regf = Path(repo) / "registry" / "rooms" / ("%s.yaml" % info.scope)
            if regf.is_file() and not regf.is_symlink():
                staged_paths.append(os.path.relpath(os.path.realpath(regf), os.path.realpath(repo)))
        add = _git(deps, repo, "add", "-A", "--", *staged_paths)
        if add.returncode != 0:
            raise Refusal("git add failed. Next: eng doctor")
        try:
            findings, notices = deps.leak(repo, deps.root, git=deps.git_path(), pathspec=staged_paths)
        except Exception as e:  # fail closed: a scanner that cannot run is a block, never a pass
            _git(deps, repo, "reset", "-q", "--", *staged_paths)
            _forget(created)
            raise Refusal("the leak check could not run (%s), so nothing was committed or pushed. Next: ./machinery/bin/eng "
                          "doctor" % type(e).__name__, EXIT_LEAK) from None
        for n in notices:
            deps.err.write("note: %s\n" % n)
        if findings:
            from . import scan
            _git(deps, repo, "reset", "-q", "--", *staged_paths)
            _forget(created)
            deps.err.write(scan.format_findings(findings) + "\n")
            raise Refusal("%d leak finding(s): nothing was committed or pushed, not even to wip. The scan never prints "
                          "the matched value. Next: remove it from those files and run eng close again" % len(findings),
                          EXIT_LEAK)
        # only this folder (and a room's registry entry) is committed (`-- <paths>`): whatever the person staged elsewhere
        # stays staged, uncommitted and unscanned by this verb (the commit hooks still scan what any commit contains)
        staged = _git(deps, repo, "diff", "--cached", "--quiet", "--", *staged_paths)
        if staged.returncode != 0:
            c = _git(deps, repo, "commit", "-q", "-m", "close: %s %s" % (person, scope), "--", *staged_paths)
            if c.returncode != 0:
                _git(deps, repo, "reset", "-q", "--", *staged_paths)
                _forget(created)
                raise Refusal("the commit was refused (a commit hook, usually, which counts as a leak failure): nothing "
                              "was pushed. Next: read the message above, fix the files and run eng close again", EXIT_LEAK)
        else:
            _forget(created, keep=True)
    except (UsageError, Refusal):
        _forget(created)
        raise
    created.clear()

    # where it goes
    errors = [p for p in problems]
    head = _git(deps, repo, "rev-parse", "HEAD").stdout.strip()
    push = deps.pusher()
    slug = scope
    note = None
    if o.for_review:
        dest = "review/%s/%s-%s" % (person, slug, secrets.token_hex(3))
    elif o.checkpoint:
        dest = "wip/%s/%s" % (person, slug)
    elif errors or branch != "main":
        dest = "wip/%s/%s" % (person, slug)
        note = ("integrity check(s) failed (%d), so this went to %s and NOT to main" % (len(errors), dest)) if errors else (
            "you are on '%s', not main, so this went to %s" % (branch, dest))
        for p in errors[:10]:
            deps.out.write("  integrity: %s: %s\n" % (p.path, p.message))
    else:
        ok, msg = push(repo, "main")
        if ok:
            dest = "main"
        else:
            dest = "wip/%s/%s" % (person, slug)
            note = "main was not pushed (%s), so this went to %s" % (msg or "refused", dest)
    if dest != "main":
        ok, msg = push(repo, dest)
        if not ok:
            raise Refusal("the work is committed locally but could not be pushed (%s). Next: check the network and run "
                          "eng close --checkpoint again" % (msg or "refused"))
    try:
        status.seen_set(deps.state(), target, head)
        if dest == "main":
            status.remote_seen_set(deps.state(), target, head)   # the remote main tip this clone now knows
    except (ValueError, OSError):
        pass
    for s in mine:
        sessions.clear_unclosed(deps.state(), s["id"])
    if not o.checkpoint:
        deps.out.write("closed: handoff %s written for %s (head %s)\n" % (path.stem, scope, head[:7]))
    if note:
        deps.out.write("note: %s\n" % note)
    deps.out.write("pushed %s\n" % dest)
    if dest.startswith("wip/") and not o.checkpoint:
        deps.out.write("Next: fix what is listed, then eng open (merge-pull) and eng close again to reach main\n")
    if dest.startswith("review/"):
        deps.out.write("Next: ask the other operator to run: eng approve %s\n" % dest)


def _forget(created, keep=False):
    """Remove the files this run created (a blocked close leaves the tree as it found it, apart from the person's own work)."""
    if keep:
        return
    for p in created:
        try:
            os.unlink(p)
        except OSError:
            pass


def run(argv, deps):
    try:
        o = parse(argv)
        _run(o, deps)
        return EXIT_OK
    except UsageError as e:
        print("eng close: %s\n%s" % (e, USAGE), file=deps.err)
        return EXIT_USAGE
    except Refusal as e:
        print("eng close: %s" % e, file=deps.err)
        return e.code
    except (records.RecordError, container.ContainerError, handoff.HandoffError) as e:
        print("eng close: %s. Next: engctl validate" % e, file=deps.err)
        return EXIT_FAIL
    except OSError as e:
        print("eng close: %s. Next: eng doctor" % (e.strerror or "an operating-system error"), file=deps.err)
        return EXIT_FAIL
