"""`eng new` (spec 07a; blueprint 2; DESIGN 8.1): create a client room with the G0 setup gate.

A person at a terminal runs it. The client's name is typed at a PROMPT, never on a command line (argv is readable by
other processes of the same user, DESIGN 2.3), and it is never printed on stdout or stderr: the verb prints the opaque
room id only. In order: the sandbox sentinel and the agent-ancestry check (shared with `eng approve`), the answers on
/dev/tty, a typed "yes", then `create`, which

 1. validates every answer BEFORE writing anything (G0's rules: closed vocabularies, L2 and L3 reuse disabled, owner and
    partner registered and different, no alias, domain or canary that another room already uses),
 2. writes the registry entry (the only place names live), the room skeleton (the record directories from the record
    types, the human-act and machine-written directories, the container marker, the README and `.gitignore`, the
    committed `.claude/` baseline, and the room's own AGENTS.md and CLAUDE.md with the client rules, CR-25) and stages exactly those paths,
 3. runs the leak scan on what is staged (a scanner that crashes blocks) and commits as the registered person.
Any failure removes everything this run created and leaves the working tree as it found it. Nothing is pushed: `eng
close` does that.
"""
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional, TextIO

from . import approve, checks, container, people, records, roomkit, rooms, scan, sentinel, status, terminal

EXIT_OK, EXIT_FAIL, EXIT_USAGE, EXIT_AGENT, EXIT_NO_TTY, EXIT_NOT_CONFIRMED = 0, 1, 2, 3, 4, 5
GIT_FALLBACK = "/usr/bin/git"
USAGE = "usage: eng new [--synthetic]   (the client's name is typed at the prompt, never on the command line)"
PERSON = re.compile(r"[a-z][a-z0-9-]{1,31}")


class RoomNewError(ValueError):
    pass


def _refuse(msg, nxt):
    return RoomNewError("%s. Next: %s" % (msg, nxt))


@dataclass
class Deps:
    root: Path
    sealed: Path
    open_tty: Callable = terminal.open_tty
    sentinel: Callable = sentinel.check
    table: Callable = None
    pid: int = field(default_factory=os.getpid)
    out: TextIO = field(default_factory=lambda: sys.stdout)
    err: TextIO = field(default_factory=lambda: sys.stderr)
    git: Optional[str] = None
    env: Optional[dict] = None
    leak: Optional[Callable] = None
    hexgen: Optional[Callable] = None

    def __post_init__(self):
        if self.table is None:
            from . import procs
            self.table = procs.table


def default_deps():
    from . import paths, pieces, tools
    root = paths.tool_root()
    try:
        cfg = tools.read_config(paths.config_dir() / "tools.json")
    except (ValueError, OSError):
        cfg = {}
    try:
        rows = {pid: dest for pid, _repo, dest in pieces.destinations(root, cfg)}
    except (ValueError, OSError):
        rows = {}
    sealed = Path(rows.get("pc_clients") or (root / "pieces" / "clients"))
    git = (cfg.get("git") or {}).get("path") or GIT_FALLBACK
    return Deps(root=root, sealed=sealed, git=git)


# ---------------------------------------------------------------------------------------------------- the creation

def _git(git, repo, env, *args):
    return subprocess.run([git, *args], cwd=str(repo), env=status._git_env(env), capture_output=True, text=True)


def _entry(answers, rid):
    e = {"room": rid, "aliases": [a.strip() for a in answers.get("aliases", [])],
         "domains": [d.strip() for d in answers.get("domains", [])],
         "canaries": [c.strip() for c in answers.get("canaries", []) if c and c.strip()],
         "owner": answers.get("owner"), "partner": answers.get("partner"),
         "sensitivity": answers.get("sensitivity", "normal"), "reuse_ceiling": answers.get("reuse_ceiling", "none"),
         "raw_policy": answers.get("raw_policy", "summaries-only"), "storage": answers.get("storage", "in-repo"),
         "tags": [t.strip() for t in answers.get("tags", []) if t and t.strip()],
         "referenceable": bool(answers.get("referenceable", False)), "synthetic": bool(answers.get("synthetic", False))}
    for f in ("contract_ref", "letter_ref"):
        if str(answers.get(f) or "").strip():
            e[f] = str(answers[f]).strip()
    return e


def create(root, sealed, answers, *, person, git=GIT_FALLBACK, env=None, hexgen=None, leak=None):
    """Create one room and commit it. Returns the opaque room id. See the module docstring for the order and the
    guarantees. `answers` keys: aliases, domains, canaries, partner, sensitivity, reuse_ceiling, raw_policy, storage,
    tags, referenceable, synthetic, contract_ref, letter_ref."""
    root, sealed = Path(root), Path(sealed)
    leak = leak or checks.leak_findings
    try:
        registered = people.ids(root)
    except people.PeopleError as e:
        raise RoomNewError(str(e)) from None
    if not (isinstance(person, str) and PERSON.fullmatch(person) and person in registered):
        raise _refuse("you are not a registered person", "set a registered address with `git config --local user.email`")
    if not os.path.lexists(sealed / ".git") or sealed.is_symlink() or not sealed.is_dir():
        raise _refuse("the sealed clients folder is not a git repository here", "./setup.sh clones it")
    if answers.get("storage", "in-repo") == "sibling-repo":
        raise _refuse("a room as its own repository is not built yet (spec 06, the new-piece script)",
                      "use storage in-repo for now")
    for key in ("aliases", "domains", "canaries", "tags"):
        vals = answers.get(key, [])
        if not isinstance(vals, (list, tuple)) or not all(isinstance(v, str) for v in vals):
            raise _refuse("%s must be a list of text values" % key, "run eng new again and type plain text")
    try:     # a domain the client check could never match would silently turn that check off for this room
        doms = []
        for d in answers.get("domains", []):
            nd = rooms.normalise_domain(d)
            if nd not in doms:
                doms.append(nd)
    except rooms.RoomError as e:
        raise _refuse(str(e), "run eng new again and type each domain as example.org (a leading @, *. or https:// is fine)") from None
    ans = dict(answers, owner=person, domains=doms)
    if not ans.get("partner"):
        others = sorted(registered - {person})
        ans["partner"] = others[0] if len(others) == 1 else None
    probe = _entry(ans, "rm_00000000")
    if not probe["canaries"]:
        probe["canaries"] = ["zx-canary-pending"]
    fail, _warn = rooms.g0(probe, registered, creating=True)
    if fail:
        raise _refuse("the answers do not pass the setup gate (G0): %s" % "; ".join(fail),
                      "run eng new again with the corrected answers")
    try:
        clash = rooms.collisions(sealed, probe["aliases"], probe["domains"], [c for c in probe["canaries"] if c != "zx-canary-pending"])
    except rooms.RoomError as e:
        raise _refuse(str(e), "eng doctor") from None
    if clash:
        raise _refuse("one of those names, domains or canaries is already used by another room (an alias two rooms "
                      "share would make `eng open` guess)", "choose a more specific alias")
    try:
        rid = rooms.new_room_id(sealed, hexgen)
        entry = _entry(ans, rid)
        if not entry["canaries"]:
            entry["canaries"] = ["zx-canary-%s" % secrets.token_hex(4)]
        kit_files, base = roomkit.room_files(root), roomkit.baseline_files(root)
        roomkit.room_instruction_files(root)       # refuse before anything is written when the client rules template is broken
    except (rooms.RoomError, roomkit.KitError) as e:
        raise _refuse(str(e), "eng doctor") from None
    room_dir = sealed / rid
    reg_file = rooms.entry_path(sealed, rid)
    reg_dir = sealed / "registry" / "rooms"
    pre_existing = {p: os.path.lexists(p) for p in (sealed / "registry", reg_dir)}
    rel, made = (), []
    try:
        rooms.write_entry(sealed, entry)
        made.append("entry")
        os.mkdir(room_dir)
        made.append("room")
        (room_dir / ".bw-container.json").write_text(
            json.dumps({"kind": "room", "piece": "pc_clients", "scope": rid}) + "\n")
        for d in roomkit.room_dirs():
            os.makedirs(room_dir / d, exist_ok=True)
            (room_dir / d / ".gitkeep").write_text("")
        for name, data in kit_files.items():
            (room_dir / name).write_bytes(data)
        roomkit.place_baseline(root, room_dir)
        roomkit.place_instruction_files(root, room_dir)      # CR-25: the client invariants and rules, on top of the generic files
        rel = (rid, "registry/rooms/%s.yaml" % rid)
        add = _git(git, sealed, env, "add", "-A", "--", *rel)
        if add.returncode != 0:
            raise _refuse("git add failed", "eng doctor")
        try:
            findings, _notices = leak(sealed, root, git=git, pathspec=list(rel))
        except Exception as e:   # fail closed: a scanner that cannot run is a block
            raise _refuse("the leak check could not run (%s), so nothing was committed" % type(e).__name__,
                          "./machinery/bin/eng doctor") from None
        if findings:
            raise _refuse("%d leak finding(s) in the new room (%s)" % (len(findings), scan.format_findings(findings)),
                          "fix the cause, then run eng new again")
        # only this room's own paths: anything else staged in the sealed repo stays staged and is not swept into the commit
        c = _git(git, sealed, env, "commit", "-q", "-m", "new room %s" % rid, "--", *rel)
        if c.returncode != 0:
            raise _refuse("the commit was refused (a commit hook, usually)", "read the message above and run eng new again")
    except BaseException as e:
        if rel:
            _git(git, sealed, env, "reset", "-q", "--", *rel)
        if "room" in made:
            shutil.rmtree(room_dir, ignore_errors=True)
        if "entry" in made:
            try:
                os.unlink(reg_file)
            except OSError:
                pass
        for p in (reg_dir, sealed / "registry"):
            if not pre_existing.get(p):
                try:
                    os.rmdir(p)
                except OSError:
                    pass
        if isinstance(e, (rooms.RoomError, roomkit.KitError, OSError)):
            raise _refuse("the room could not be created (%s)" % (str(e) if not isinstance(e, OSError)
                                                                  else (e.strerror or "an operating-system error")),
                          "eng doctor") from None
        raise
    return rid


# ---------------------------------------------------------------------------------------------------------- the verb

def _csv(text):
    return [x.strip() for x in str(text).split(",") if x.strip()]


def _parse(argv):
    synthetic = False
    for a in argv:
        if a == "--synthetic" and not synthetic:
            synthetic = True
        else:
            raise ValueError("unknown or repeated argument")
    return synthetic


def run(argv, deps):
    code = approve._guard(deps)
    if code is not None:
        return code
    for a in argv:
        if a != "--synthetic" and not a.startswith("-"):
            print("eng new: a name on the command line would be visible to other processes. %s" % USAGE, file=deps.err)
            return EXIT_USAGE
    try:
        synthetic = _parse(argv)
    except ValueError:
        print("eng new: %s" % USAGE, file=deps.err)
        return EXIT_USAGE
    try:
        person = people.identify(deps.root, deps.sealed, git=deps.git or GIT_FALLBACK)
        registered = people.ids(deps.root)
    except people.PeopleError as e:
        print("eng new: %s" % e, file=deps.err)
        return EXIT_FAIL
    try:
        tty = deps.open_tty()
    except terminal.TerminalError as e:
        print("eng new: %s" % e, file=deps.err)
        return EXIT_NO_TTY
    others = sorted(registered - {person})
    default_partner = others[0] if len(others) == 1 else ""
    try:
        try:
            aliases = _csv(tty.ask("Client name or short names, comma separated (typed here, never on a command line): "))
            domains = _csv(tty.ask("Email domains of the client, comma separated (may be empty): "))
            canaries = _csv(tty.ask("Canary strings, comma separated (empty makes one): "))
            partner = tty.ask("Partner [%s]: " % default_partner) or default_partner
            sens = tty.ask("Sensitivity normal|high [normal]: ") or "normal"
            reuse = tty.ask("Reuse ceiling none|L0|L1 [none]: ") or "none"
            raw = tty.ask("Raw material policy summaries-only|raw-allowed [summaries-only]: ") or "summaries-only"
            tags = _csv(tty.ask("Tags, comma separated: "))
            contract = tty.ask("Contract reference (empty until there is one): ")
            letter = tty.ask("Engagement letter reference (empty until there is one): ")
            tty.say("Room: %s; partner %s; sensitivity %s; reuse %s; raw %s; synthetic %s"
                    % (", ".join(aliases) or "(no name)", partner, sens, reuse, raw, synthetic))
            yes = tty.ask("Type yes to create this room (anything else cancels): ").strip().lower() == "yes"
        except terminal.TerminalError as e:
            print("eng new: %s" % e, file=deps.err)
            return EXIT_NO_TTY
    finally:
        try:
            tty.close()
        except Exception:
            pass
    if not yes:
        print("eng new: not confirmed; nothing was created.", file=deps.err)
        return EXIT_NOT_CONFIRMED
    answers = {"aliases": aliases, "domains": domains, "canaries": canaries, "partner": partner, "sensitivity": sens,
               "reuse_ceiling": reuse, "raw_policy": raw, "tags": tags, "storage": "in-repo", "referenceable": False,
               "synthetic": synthetic, "contract_ref": contract, "letter_ref": letter}
    try:
        rid = create(deps.root, deps.sealed, answers, person=person, git=deps.git or GIT_FALLBACK, env=deps.env,
                     hexgen=deps.hexgen, leak=deps.leak)
    except RoomNewError as e:
        print("eng new: %s" % e, file=deps.err)
        return EXIT_FAIL
    except (rooms.RoomError, roomkit.KitError, OSError) as e:
        print("eng new: the room could not be created (%s). Next: eng doctor" % type(e).__name__, file=deps.err)
        return EXIT_FAIL
    print("created room %s and committed it (nothing was pushed)." % rid, file=deps.out)
    print("Next: eng open (type the client's name at the prompt) to start the frame phase; eng close pushes the room "
          "and its registry entry.", file=deps.out)
    return EXIT_OK
