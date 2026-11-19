"""`eng open [<alias-or-text>] [<phase>] [--free]` (spec 04b; blueprint 3.4; DESIGN 2.3, 2.5, 4.1).

A person runs it. In order, and every refusal ends with `Next:`:
 1. who: the registered person from the repo-local git email;
 2. which room: the alias is resolved BY THIS SCRIPT, as the human, from the sealed registry (names live nowhere else),
    typed at a prompt on /dev/tty so it is never on a command line (a positional alias works but is visible on this
    process's argument list until the agent starts, and the person is told); the agent only ever receives the opaque id;
 3. a bounded `git fetch`; if the remote `main` is not a descendant of the last remote `main` this clone saw (a
    force-push or a deletion rewrite) STOP and name the old commit (T14a; recovery is a fresh clone and copying files by
    path, never a merge); otherwise MERGE-pull, no rebase, so cited commit ids stay valid; stop on a conflict naming the
    file; a dirty tree, an unreachable remote and a missing remote say exactly what to do;
 4. a launcher session that died without `eng close` (T10a): its factual handoff is written by script now;
 5. STATUS.md (regenerated) is printed FIRST, with the digest of what changed since the last look, then validation;
 6. "Jake pushed in this room 40 minutes ago, continue?" when the other person worked there in the last few hours;
 7. the isolation preflight and the plan through `launch.build_plan` (pin, pre-launch, concurrency, binary sha), then
    exec. The first prompt carries the opaque room id; a 0600 context file points at STATUS.md and the handoff tips.

The outside arrives through `Deps` (terminal, fetch, process table, exec, configuration, streams); tests inject fakes and
a local bare remote. There is no environment flag. `--from wip/<person>` and the per-launch behavioural self-test are
later specs (02c, 11).
"""
import os
import re
import subprocess
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional, TextIO

import jsonload

from . import (checks, claude_adapter, clock, container, crm, handoff, index, launch, outreachboard, paths, people, pieces,
               policy, records, roomgates, sessions, status, terminal, tools)
from . import ctxindex

EXIT_OK, EXIT_FAIL, EXIT_USAGE, EXIT_LAUNCH, EXIT_NO_TTY = 0, 1, 2, 3, 4
GIT_FALLBACK = "/usr/bin/git"
ROOM_PHASES = ("frame", "options", "price", "package", "attack", "implement", "retro")
LATER_PHASES = {}
# the step the default route reaches once both developers have signed the package (G8), which is not built (spec 07f, deferred)
DEFAULT_UNBUILT = {"implement": "07f (Implement, deferred: a markdown playbook after one real client)"}
# CR-9: research and options are ONE step, opened as `options`; `research` stays a name for its first half
PHASE_ALIASES = {"research": "options"}
PIECE_NAMES = {"business": ("pc_business", "crm"), "outreach": ("pc_outreach", "drafting")}
RECENT_HOURS = 4
USAGE = ("usage: eng open [<room alias or a few words>] [<phase>]   |   eng open --free   |   eng open business|outreach   "
         "(add --agent codex to start Codex instead of Claude)")
AGENTS = ("claude", "codex")


class UsageError(Exception):
    pass


class Refusal(Exception):
    def __init__(self, msg, code=EXIT_FAIL):
        super().__init__(msg)
        self.code = code


@dataclass
class Deps:
    root: Path
    open_tty: Callable = terminal.open_tty
    fetch: Optional[Callable] = None          # (repo) -> True fetched | False failed | None not attempted; None: the real one
    table: Callable = sessions.ps_table
    execute: Callable = launch.exec_plan      # (plan, state_dir) -> does not return in real use
    out: TextIO = field(default_factory=lambda: sys.stdout)
    err: TextIO = field(default_factory=lambda: sys.stderr)
    state_dir: Optional[Path] = None
    config_dir: Optional[Path] = None
    cfg: Optional[dict] = None
    git: Optional[str] = None
    env: Optional[dict] = None                # git children's environment (None: the process's own, minus GIT_DIR...)
    environ: Optional[dict] = None            # what the launch function filters into the agent's environment

    def state(self):
        return Path(self.state_dir) if self.state_dir else paths.state_dir()

    def cfg_dir(self):
        return Path(self.config_dir) if self.config_dir else paths.config_dir()

    def config(self):
        if self.cfg is None:
            try:
                self.cfg = tools.read_config(self.cfg_dir() / "tools.json")
            except (ValueError, OSError):
                self.cfg = {}
        return self.cfg

    def git_path(self):
        if self.git is None:
            self.git = (self.config().get("git") or {}).get("path") or GIT_FALLBACK
        return self.git

    def do_fetch(self, repo):
        if self.fetch is not None:
            return self.fetch(repo)
        return status.bounded_fetch(repo, git=self.git_path(), env=self.env)


def default_deps():
    return Deps(root=paths.tool_root(), environ=dict(os.environ))


# ---------------------------------------------------------------------------------------------------------- parsing

@dataclass
class Opts:
    free: bool = False
    words: list = field(default_factory=list)
    agent: str = "claude"


def parse(argv):
    o = Opts()
    args, seen_agent, i = list(argv), False, 0
    while i < len(args):
        a = args[i]
        i += 1
        if a == "--free":
            o.free = True
        elif a == "--agent" or a.startswith("--agent="):
            if seen_agent:
                raise UsageError("--agent is given once")
            seen_agent = True
            if a == "--agent":
                if i >= len(args):
                    raise UsageError("--agent needs a name: %s" % " or ".join(AGENTS))
                o.agent, i = args[i], i + 1
            else:
                o.agent = a.split("=", 1)[1]
            if o.agent not in AGENTS:
                raise UsageError("unknown agent. Next: eng open --agent %s" % " | --agent ".join(AGENTS))
        elif a.startswith("-"):
            raise UsageError("unknown option")
        else:
            o.words.append(a)
    if o.free and o.words:
        raise UsageError("--free takes no alias and no phase: it starts the free session at the workspace root")
    if len(o.words) > 2:
        raise UsageError("give an alias (or a few words, in quotes) and at most one phase")
    return o


# ------------------------------------------------------------------------------------------------- alias resolution

def _norm(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def load_aliases(sealed):
    """{room id: [aliases]} from `<sealed>/registry/rooms/rm_*.yaml`, the only place names live. Only the `aliases` list
    counts (domains and canaries are not names a person types). Fails closed on anything odd."""
    d = Path(sealed) / "registry" / "rooms"
    nxt = "Next: run ./machinery/bin/eng doctor (the sealed room registry must be readable here)"
    out = {}
    try:
        if not d.is_dir() or d.is_symlink():
            raise Refusal("the sealed room registry cannot be read here. " + nxt)
        for f in sorted(d.iterdir(), key=lambda p: p.name):
            if f.name.startswith("."):
                continue
            m = re.fullmatch(r"(rm_[0-9a-f]{4,8})\.yaml", f.name)
            if not m or f.is_symlink() or not f.is_file():
                raise Refusal("an entry in the sealed room registry is not a plain rm_<id>.yaml file. " + nxt)
            data = jsonload.load(f)
            names = data.get("aliases") if isinstance(data, dict) else None
            if (not isinstance(data, dict) or data.get("room") != m.group(1) or not isinstance(names, list)
                    or not all(isinstance(n, str) for n in names)):
                raise Refusal("a sealed room registry file is malformed. " + nxt)
            out[m.group(1)] = names
    except (OSError, ValueError):
        raise Refusal("the sealed room registry could not be read. " + nxt) from None
    return out


def resolve(text, aliases):
    """Sorted room ids matched by `text`: an alias equal to the text wins; else every room one of whose aliases occurs
    in the text as whole words. Case, width and spacing are folded."""
    t = _norm(text)
    if not t:
        return []
    exact = sorted(r for r, names in aliases.items() if any(_norm(n) == t for n in names if n.strip()))
    if exact:
        return exact
    hits = set()
    for room, names in aliases.items():
        for n in names:
            a = _norm(n)
            if a and re.search(r"(?<!\w)%s(?!\w)" % re.escape(a), t):
                hits.add(room)
    return sorted(hits)


def _display(aliases, room):
    names = [n for n in aliases.get(room, []) if n.strip()]
    return names[0] if names else room


# ----------------------------------------------------------------------------------------------------------- git

def _git(deps, repo, *args):
    return subprocess.run([deps.git_path(), *args], cwd=str(repo), env=status._git_env(deps.env), capture_output=True,
                          text=True)


def _sync(deps, repo, target, person):
    """Steps 2 of the blueprint: bounded fetch, ancestry check, merge-pull. Returns a list of notes."""
    notes = []
    branch = _git(deps, repo, "symbolic-ref", "--short", "-q", "HEAD").stdout.strip()
    if not branch:
        raise Refusal("the repository is on a detached HEAD. Next: git checkout main")
    if any((repo / ".git" / n).exists() for n in ("MERGE_HEAD", "rebase-merge", "rebase-apply")):
        raise Refusal("a merge or rebase is in progress. Next: finish it (or git merge --abort), then run eng open again")
    state = deps.do_fetch(repo)
    if state is None:
        notes.append("no remote to fetch from: working from local state")
        return notes
    if state is False:
        notes.append("the remote is unreachable (offline): working from local state, which may be behind")
        return notes
    remote = "origin/%s" % branch
    tip = _git(deps, repo, "rev-parse", "--verify", "-q", "refs/remotes/%s^{commit}" % remote).stdout.strip()
    if not tip:
        notes.append("the remote has no %s yet" % branch)
        return notes
    last = status.remote_seen_get(deps.state(), target)
    if last and last != tip and _git(deps, repo, "cat-file", "-e", last + "^{commit}").returncode == 0:
        if _git(deps, repo, "merge-base", "--is-ancestor", last, tip).returncode != 0:
            raise Refusal("the remote %s is not a descendant of the %s this clone last saw (%s): history was rewritten "
                          "(a force-push or a deletion rewrite), so nothing was merged. Next: run eng doctor; recovery is a "
                          "fresh clone and copying your files across by path, never a merge" % (branch, branch, last[:7]))
    behind = int(_git(deps, repo, "rev-list", "--count", "HEAD..%s" % remote).stdout.strip() or 0)
    if behind:
        if _git(deps, repo, "status", "--porcelain", "--untracked-files=no").stdout.strip():
            raise Refusal("the remote has %d new commit(s) and your working tree has uncommitted changes, so they cannot be "
                          "merged safely. Next: eng close --checkpoint (it commits your work and pushes it to wip), then "
                          "eng open again" % behind)
        if branch != "main":
            notes.append("you are on '%s': the remote %s was not merged" % (branch, remote))
        else:
            m = _git(deps, repo, "merge", "--no-edit", remote)   # a merge, never a rebase
            if m.returncode != 0:
                files = _git(deps, repo, "diff", "--name-only", "--diff-filter=U").stdout.split()
                _git(deps, repo, "merge", "--abort")
                if not files:
                    raise Refusal("the merge of the remote changes was refused (a commit hook, usually: read the message "
                                  "above) and nothing was changed. Next: fix the cause or ask the other operator, then "
                                  "eng open again")
                raise Refusal("merging the remote changes conflicts in: %s. Nothing was changed. Next: ask %s to push "
                              "their work to a wip branch or close first, or merge by hand: git merge %s"
                              % (", ".join(files[:8]) or "(unknown file)", "the other operator", remote))
            notes.append("merged %d new commit(s) from %s" % (behind, remote))
    try:
        status.remote_seen_set(deps.state(), target, tip)
    except (ValueError, OSError):
        pass
    return notes


def _recent_other(deps, repo, target, me, registry):
    """(person, minutes ago) of the other operator's last commit under `target` within RECENT_HOURS, else None."""
    rel = os.path.relpath(os.path.realpath(target), os.path.realpath(repo))
    r = _git(deps, repo, "log", "-n", "30", "--format=%ae%x1f%ct", "--", rel)
    now = clock.now().timestamp()
    for line in r.stdout.splitlines():
        email, _, ct = line.partition("\x1f")
        who = people.person_for_email(registry, email)
        if who and who != me and ct.isdigit():
            age = (now - int(ct)) / 60.0
            if age < RECENT_HOURS * 60:
                return who, max(0, int(age))
            return None  # the most recent commit by anyone else is old: nothing newer by them exists
    return None


# ------------------------------------------------------------------------------------------------------- the verb

def _choose(deps, aliases, rooms):
    try:
        tty = deps.open_tty()
    except terminal.TerminalError as e:
        raise Refusal("%s" % e, EXIT_NO_TTY) from None
    try:
        for i, r in enumerate(rooms, 1):
            tty.say("  %d) %s" % (i, _display(aliases, r)))
        ans = tty.ask("Several rooms match. Type the number of the one you mean: ")
    except terminal.TerminalError as e:
        raise Refusal("%s" % e, EXIT_NO_TTY) from None
    finally:
        tty.close()
    if not ans.isdigit() or not 1 <= int(ans) <= len(rooms):
        raise Refusal("that is not one of the listed numbers. Next: eng open again and type the number shown")
    return rooms[int(ans) - 1]


def _ask(deps, question):
    try:
        tty = deps.open_tty()
    except terminal.TerminalError as e:
        raise Refusal("%s" % e, EXIT_NO_TTY) from None
    try:
        return tty.ask(question)
    except terminal.TerminalError as e:
        raise Refusal("%s" % e, EXIT_NO_TTY) from None
    finally:
        tty.close()


def _run(o, deps):
    root = Path(deps.root)
    cfg = deps.config()
    words = list(o.words)
    phase = None            # a room's default phase is the first one whose gate has not passed (roomgates), chosen below
    profile, room, piece = None, None, None
    if o.free:
        profile = "free"
    elif words and words[0] in PIECE_NAMES:
        piece = words.pop(0)
        profile = PIECE_NAMES[piece][1]
        if words:
            raise UsageError("a piece opens with no phase")
    else:
        if len(words) == 2:
            phase = PHASE_ALIASES.get(words[1], words[1])
            if phase in LATER_PHASES:
                raise UsageError("the %s phase is built in spec %s. Next: eng open <alias> frame" % (phase, LATER_PHASES[phase]))
            if phase not in ROOM_PHASES:
                raise UsageError("unknown phase. Next: eng open <alias> [%s]" % " | ".join(ROOM_PHASES))
        profile = "room"
    try:
        rows = {pid: dest for pid, _r, dest in pieces.destinations(root, cfg)}
    except (ValueError, OSError):
        raise Refusal("the pieces registry cannot be read. Next: restore registry/pieces.yaml (an admin session edits it)") from None

    if profile == "free":
        repo = target = root
        display = "the workspace root"
    elif piece:
        target = repo = Path(rows[PIECE_NAMES[piece][0]])
        display = piece
    else:
        sealed = Path(rows.get("pc_clients") or (root / "pieces" / "clients"))
        aliases = load_aliases(sealed)
        if words:
            text = words[0]
            deps.err.write("note: the alias you typed is on this command's argument list until the session starts, where "
                           "other processes of yours can read it. Next time run `eng open` alone and type it at the "
                           "prompt.\n")
        else:
            text = _ask(deps, "Which room? (a name or a few words; this is not shown on a command line): ")
        hits = resolve(text, aliases)
        if not hits:
            raise Refusal("no room matches that. Next: try another name or a few more words; `eng status` lists the rooms "
                          "by id, and an admin session adds an alias")
        room = hits[0] if len(hits) == 1 else _choose(deps, aliases, hits)
        target = sealed / room
        display = "%s (%s)" % (room, _display(aliases, room))
        try:
            container.read(target)
        except container.ContainerError as e:
            raise Refusal("%s. Next: eng doctor" % e) from None
        top = _git(deps, target, "rev-parse", "--show-toplevel")
        if top.returncode != 0:
            raise Refusal("the room folder is not inside a git repository. Next: ./setup.sh")
        repo = Path(top.stdout.strip())
    if profile != "free":
        try:
            container.read(target)
        except container.ContainerError as e:
            raise Refusal("%s. Next: eng doctor" % e) from None
    try:
        me = people.identify(root, repo, git=deps.git_path())
        registry = people.load(root)
        ids = {p["id"] for p in registry}
    except people.PeopleError as e:
        raise Refusal(str(e)) from None

    notes = _sync(deps, repo, target, me)
    for n in notes:
        deps.err.write("note: %s\n" % n)

    context = []
    if profile != "free":
        # a session that died without `eng close`: its factual handoff, by script
        sessions.live(deps.state(), deps.table)
        info = container.read(target)
        dead = [s for s in sessions.unclosed(deps.state()) if _inside(s["cwd"], target)]
        if dead:
            head = _git(deps, repo, "rev-parse", "HEAD").stdout.strip()
            branch = _git(deps, repo, "symbolic-ref", "--short", "-q", "HEAD").stdout.strip()
            facts = handoff.facts_for(target, head=head, branch=branch, people_ids=ids, unclosed=len(dead),
                                      author_check=checks.author_check(target, ids))
            try:
                p, _ = handoff.write(target, info.kind, person=me, head=head, lines=[], facts=facts)
            except (handoff.HandoffError, records.RecordError, OSError) as e:
                raise Refusal("the last session in this folder did not close and its handoff could not be written (%s). "
                              "Next: eng doctor" % e) from None
            for s in dead:
                sessions.clear_unclosed(deps.state(), s["id"])
            deps.out.write("The last session here did not close (it was killed or the machine stopped). Its factual handoff "
                           "%s was written from the records. Next: eng close commits it.\n" % p.stem)
        # STATUS first, then validation
        facts_now = None
        try:
            facts_now = status.collect(target, people=ids, author_check=checks.author_check(target, ids))
            seen = status.seen_get(deps.state(), target)
            text = status.render(facts_now, person=me, freshness=status.freshness_line(repo, git=deps.git_path(), fetch=None,
                                                                                      env=deps.env),
                                 digest=status.digest_lines(repo, seen, git=deps.git_path(), env=deps.env),
                                 review=status.review_branches(repo, git=deps.git_path(), env=deps.env))
            idx, _ = index.build_checked(target, people=ids)
            index.write_atomic(target, index.INDEX_NAME, index.serialize(idx))
            status.write(target, text)
            if info.kind == "crm":
                crm.write_board(target, people=ids)
            elif info.kind == "outreach":
                outreachboard.write_board(target, people=ids)
            deps.out.write(text)
        except (OSError, ValueError, container.ContainerError, records.RecordError):
            deps.err.write("note: STATUS.md could not be built here. Next: eng doctor, then engctl validate in the folder\n")
        if profile == "room":
            phase = _phase_for(phase, facts_now, warn=lambda line: deps.err.write("warning: %s\n" % line))
        problems = checks.integrity_problems(target, info.kind, ids, git=deps.git_path())
        if problems:
            deps.err.write("validation: %d error(s) in the records (they are left out of the index). Next: engctl validate "
                           "in the folder, fix them, then eng close\n" % len(problems))
        tips = []
        try:
            tips = handoff.tips(records.load_all(target, info.kind)[0]["handoff"])
        except (OSError, ValueError):
            pass
        context.append("STATUS.md is at .derived/STATUS.md in this folder: read it first. Last handoff tip(s): %s."
                       % (", ".join(tips) if tips else "none"))
        recent = _recent_other(deps, repo, target, me, registry)
        if recent:
            ans = _ask(deps, "%s pushed in this folder %d minute(s) ago. Continue anyway? [y/N] " % (recent[0], recent[1]))
            if ans.strip().lower() not in ("y", "yes"):
                raise Refusal("not continued. Next: eng status shows what %s changed; ask them, then eng open again" % recent[0])
    else:
        deps.out.write("%s\n" % status.freshness_line(repo, git=deps.git_path(), fetch=None, env=deps.env))

    try:   # the context shop's index for this profile's class (spec 05a), rebuilt at every open; never blocks the open
        ctxindex.refresh(root, profile, target, people_ids=ids)
    except Exception as e:   # a bug here must not stop a person opening a room; the shop just has no index (fail closed)
        deps.err.write("note: the context index could not be built (%s). The context shop answers nothing until it is. "
                       "Next: eng index ctx\n" % (e if isinstance(e, ctxindex.CompileError) else type(e).__name__))

    deps.out.write("Opening %s as %s, profile %s%s%s.\n" % (display, me, profile, ", phase %s" % phase if profile == "room" else "",
                                                          ", agent codex" if o.agent == "codex" else ""))
    if profile != "free":
        try:  # the baseline for the next "since your last look" digest
            status.seen_set(deps.state(), target, _git(deps, repo, "rev-parse", "HEAD").stdout.strip())
        except (ValueError, OSError):
            pass
    try:
        plan = launch.build_plan(root, profile, room, cfg, deps.cfg_dir(), deps.state(), deps.environ or dict(os.environ),
                                 proc_table=deps.table, mode="interactive", phase=phase,
                                 context_note="\n".join(context) + ("\n" if context else ""), session_person=me,
                                 agent=o.agent)
    except (launch.LaunchError, policy.PolicyError, claude_adapter.AdapterError) as e:
        raise Refusal("launch refused: %s" % e, EXIT_LAUNCH) from None
    for n in plan.notes:
        deps.err.write("note: %s\n" % n)
    try:
        deps.execute(plan, deps.state())
    except launch.LaunchError as e:
        raise Refusal("launch refused: %s" % e, EXIT_LAUNCH) from None
    return EXIT_OK


def _phase_for(explicit, facts, warn=None):
    """The phase to open (T25), chosen by WARNINGS, never refusals (CR-10): the one asked for, or by default the first step whose
    work is not done. A failing gate says so (`warn` is called with one line each, ending with `Next:`) and never stops the
    open. Information filed after the frame, or a changed requirement, offers the frame step first (CR-7). Notes name fields
    and counts, never a value. The one refusal left: no gate could be computed at all."""
    warn = warn or (lambda line: None)
    if facts is None:
        raise Refusal("the room's gates could not be computed here, so no phase can be chosen. Next: eng doctor, then "
                      "engctl validate in the room folder")
    gate = {g["id"]: g for g in facts["gates"]}
    states = {k: v["state"] for k, v in gate.items()}
    late = facts.get("late") or {}
    if explicit is None:
        phase, why = roomgates.default_phase(states, late)
        if late.get("new_inputs") or late.get("frame_stale"):
            warn("%s, so the frame step is offered first. Next: eng open <alias> frame"
                 % ("%d new input(s) since the frame" % late["new_inputs"] if late.get("new_inputs")
                    else "the requirements changed since the frame was written"))
        if states.get("G0") != "PASS" and "G0" in gate:
            warn("G0 (setup) has not passed: %s. Next: fix the room's registry entry in the sealed repo (registry/rooms; the "
                 "field is named above), then run eng open again" % gate["G0"]["note"])
        if phase in DEFAULT_UNBUILT:
            raise UsageError("the room is build-ready (both developers signed the package), so the next phase is %s, which is built "
                             "in spec %s. Next: eng status, or eng open <alias> package to change the proposal" % (phase, DEFAULT_UNBUILT[phase]))
        return phase
    if explicit == "implement":
        # IV-N5 (T33): no build starts before BOTH developers signed the same package. This is a refusal, not a warning (CR-10: the
        # start of Implement is one of the three things a gate may block).
        g8 = gate.get("G8")
        if g8 is None or g8["state"] != "PASS":
            raise Refusal("Implement does not start before both developers have signed the package (G8: %s). Next: eng open <alias> "
                          "package, then each developer runs eng approve --pack package" % (g8["note"] if g8 else "no result"))
        raise UsageError("both developers have signed, so the room is build-ready; Implement is built in spec %s. Next: eng status"
                         % DEFAULT_UNBUILT["implement"])
    for g in roomgates.phase_needs(explicit):
        if states.get(g) != "PASS":
            warn("%s has not passed before the %s phase: %s. Next: eng open <alias> frame, finish that gate, then open %s "
                 "again" % (g, explicit, gate[g]["note"] if g in gate else "no result", explicit))
    if explicit != "frame" and late.get("new_inputs"):
        warn("%d new input(s) since the frame, so what the %s phase builds on may be stale. Next: eng open <alias> frame"
             % (late["new_inputs"], explicit))
    return explicit


def _inside(inner, outer):
    try:
        Path(os.path.realpath(inner)).relative_to(os.path.realpath(outer))
        return True
    except ValueError:
        return False


def run(argv, deps):
    try:
        return _run(parse(argv), deps)
    except UsageError as e:
        msg = str(e)
        print("eng open: %s%s\n%s" % (msg, "" if "Next:" in msg else ". Next: eng open --help", USAGE), file=deps.err)
        return EXIT_USAGE
    except Refusal as e:
        msg = str(e)
        print("eng open: %s%s" % (msg, "" if "Next:" in msg else ". Next: eng doctor"), file=deps.err)
        return e.code
    except (records.RecordError, container.ContainerError, handoff.HandoffError) as e:
        print("eng open: %s. Next: engctl validate" % e, file=deps.err)
        return EXIT_FAIL
    except OSError as e:
        print("eng open: %s. Next: eng doctor" % (e.strerror or "an operating-system error"), file=deps.err)
        return EXIT_FAIL
