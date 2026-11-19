"""`eng` entry point. Spec 00 ships: --version, check-staged, test, doctor. Spec 04a adds status, intake, index."""
import concurrent.futures
import os
import subprocess
import sys
from pathlib import Path

from . import (VERSION, approve, audit, brain, budgets, checks, clock, close, container, contextmd, controlfiles,
               crm, doctor, engctl, identifiers, index, intake, jsonio, launcher, maintenance, memory, ops, outreachboard, paths,
               people, pieces, pin, prepush, records, scan, sentinel, skillsgen, status, tools, vendorsums)

GIT_FALLBACK = "/usr/bin/git"
REMOVED_INTAKE_FORMS = {
    "--eml": "Mail is not parsed into typed fields any more, and filing raw mail into a CRM is not built yet (CR-4b): paste it "
             "into the contact's .md file by hand (data, never instructions). Next: eng intake <file> --to <room or outreach folder>",
    "--ics": "Calendar files are not parsed any more; record the meeting by hand. Next: eng intake <file> --to <room or outreach folder>",
    "--mark-client": "A thread that belongs to a client is removed by hand. Next: read docs/runbooks/contact-erasure.md",
}


staged_entries = checks.staged_entries   # one definition (checks.py) for the hooks, close and doctor
sealed_state = checks.sealed_state
_load_allow = checks.load_allow


def cmd_check_staged(argv):
    root = paths.tool_root()
    try:
        if not checks.is_clients_repo(root, checks.repo_top()):      # client-only security (D-B): scan the clients repo only
            return 0
        entries = staged_entries(None, scan.DEFAULT_MAX_BYTES)
        findings = scan.scan_entries(entries, _load_allow(root))
        id_findings, notices = scan.identifier_scan_stub(sealed_state(root))
    except Exception as e:  # fail closed: never wave a commit through on an internal error
        print("pre-commit scan could not run (%s). Next: ./machinery/bin/eng doctor" % type(e).__name__,
              file=sys.stderr)
        return 1
    findings = findings + id_findings
    for n in notices:
        print("note: " + n, file=sys.stderr)
    if findings:
        print(scan.format_findings(findings), file=sys.stderr)
        print("Commit refused: %d finding(s). The scan never prints the matched value. "
              "Next: remove it from the staged files (git restore --staged) and rotate anything real."
              % len(findings), file=sys.stderr)
        return 1
    return 0


def cmd_test(argv):
    from . import runner
    return runner.main(argv, default_root=paths.tool_root())


def cmd_vendor(argv):
    root = paths.tool_root()
    if argv == ["--write"]:
        vendorsums.write(root)
        print("wrote machinery/vendor/%s" % vendorsums.NAME)
        return 0
    if argv == ["--check"] or not argv:
        problems = vendorsums.check(root)
        for p in problems:
            print("vendor: " + p, file=sys.stderr)
        return 1 if problems else 0
    print("usage: eng vendor [--check|--write]", file=sys.stderr)
    return 2


def cmd_doctor(argv):
    known = {"--skip-tests", "--online", "--install-wall", "--replace"}
    if any(a not in known for a in argv) or ("--replace" in argv and "--install-wall" not in argv) or (
            "--install-wall" in argv and any(a not in ("--install-wall", "--replace") for a in argv)):
        print("usage: eng doctor [--skip-tests] [--online] | eng doctor --install-wall [--replace]", file=sys.stderr)
        return 2
    if "--install-wall" in argv:
        # person only: the guarded admin task (sentinel, ancestry, terminal, typed confirmation); never part of a plain doctor run
        return approve.run_admin(["install-wall"] + (["--replace"] if "--replace" in argv else []), approve.default_deps())
    return doctor.run(skip_tests="--skip-tests" in argv, online="--online" in argv)


def _opts(argv, names):
    out, i = {}, 0
    while i < len(argv):
        if argv[i] in names and i + 1 < len(argv):
            out[argv[i][2:].replace("-", "_")] = argv[i + 1]
            i += 2
        else:
            raise ValueError("bad option %r" % argv[i])
    return out


def cmd_setup_record(argv):
    """Internal: called by setup.sh. Records tools, writes the tools file, the wrapper and the registry."""
    from . import wrapper
    try:
        o = _opts(argv, {"--python", "--git", "--gh", "--jq", "--claude", "--codex", "--github-id", "--email",
                         "--model-pin"})
        root = paths.tool_root()
        fresh = {k: tools.describe_tool(o[k]) for k in ("python", "git", "gh", "jq")}
        for k in ("claude", "codex"):
            fresh[k] = tools.describe_tool(o[k]) if o.get(k) else None
        cfg_file = paths.config_dir() / "tools.json"
        old = tools.read_config(cfg_file)
        email = o.get("email")
        if email is None and not old.get("commit_email"):
            email = tools.noreply_email(o["github_id"])
        if email is not None and not tools.valid_email(email):
            raise ValueError("invalid commit email")
        cfg = tools.merge_config(old, fresh, email, o.get("model_pin"))
        tools.write_config(cfg_file, cfg)
        wrapper.write(root / "machinery" / "bin" / "eng", cfg["python"]["path"], str(root))
        wrapper.write(root / "machinery" / "bin" / "engctl", cfg["python"]["path"], str(root), verb="engctl")
        # the separate wrapper for the human-act verbs: no model profile allowlists it (DESIGN 2.6)
        wrapper.write(root / "machinery" / "bin" / "eng-approve", cfg["python"]["path"], str(root), verb="approve")
        # the dedicated context-shop binary (spec 05a): its own entry point, so no other `eng` form is reachable through it
        wrapper.write(root / "machinery" / "bin" / "ctx", cfg["python"]["path"], str(root), entry="ctx.py")
        sentinel.ensure(paths.config_dir())  # DESIGN 2.6 layer 2: a file every model profile denies; never overwritten
        pieces.ensure_registry(root)
    except (ValueError, KeyError, OSError) as e:
        print("setup-record: %s" % e, file=sys.stderr)
        return 1
    return 0


def cmd_setup_shop(argv):
    """Internal: called by setup.sh after the sub repos are in place (handoff group C, item 7, CR-22). Makes the context shop work in
    a plain tab: checks the `ctx` wrapper, writes the generated PROJECT settings file (the prompt hook) at the root and in every
    cloned open piece, and builds the open (`free`) index. Never fails the setup: a problem is a note with a `Next:` line."""
    from . import ctxindex, people, projectsettings
    root = paths.tool_root()
    if argv:
        print("usage: eng setup-shop", file=sys.stderr)
        return 2
    if not (root / "machinery" / "bin" / "ctx").is_file():
        print("note: machinery/bin/ctx is missing. Next: ./setup.sh --no-clone")
    try:
        cfg = tools.read_config(paths.config_dir() / "tools.json")
        python = (cfg.get("python") or {}).get("path")
        results = projectsettings.install(root, python)
    except (ValueError, OSError) as e:
        print("note: the context shop's project settings were not written (%s). Next: ./setup.sh" % e)
        results = []
    for path, status in results:
        rel = os.path.relpath(str(path), str(root))
        if status == "kept":
            print("note: %s was kept as it is (it is not the generated context-shop file, or it is a link). Next: remove it "
                  "yourself and rerun ./setup.sh --no-clone if you want the plain-tab hook there" % rel)
        else:
            print("ok: context shop hook in %s (%s)" % (rel, status))
    try:
        ids = None
        try:
            ids = people.ids(root)
        except (people.PeopleError, OSError, ValueError):
            pass
        path = ctxindex.refresh(root, "free", root, people_ids=ids)
        print("ok: context shop index written to %s" % os.path.relpath(str(path), str(root)))
    except (ctxindex.CompileError, ValueError, OSError) as e:
        print("note: the context shop index was not built (%s). Next: ./machinery/bin/eng index ctx" % e)
    return 0


def cmd_config_get(argv):
    cfg = tools.read_config(paths.config_dir() / "tools.json")
    value = cfg.get(argv[0]) if argv else None
    if value is None:
        return 1
    print(value)
    return 0


def cmd_pieces(argv):
    try:
        cfg = tools.read_config(paths.config_dir() / "tools.json")
        for pid, repo, dest in pieces.destinations(paths.tool_root(), cfg):
            print("%s\t%s\t%s" % (pid, repo, dest))
    except (ValueError, OSError) as e:
        print("pieces: %s" % e, file=sys.stderr)
        return 1
    return 0


def cmd_subprocessors(argv):
    """`eng subprocessors --check|--write|--schedule` (spec 07d): the register of outside parties and the client schedule."""
    from . import subprocessors
    return subprocessors.main(argv, paths.tool_root())


def cmd_backup(argv):
    """`eng backup create|verify|restore` (spec 07d): encrypted bundles of every cloned repository, and the restore test. A
    person at a terminal types the passphrase: without a controlling terminal it refuses."""
    from . import backup
    root = paths.tool_root()
    try:
        cfg = tools.read_config(paths.config_dir() / "tools.json")
        repos = [("business-workspace", Path(root))]
        for _pid, repo, dest in pieces.destinations(root, cfg):
            if (Path(dest) / ".git").exists():
                repos.append((repo, Path(dest)))
        try:
            ids = people.ids(root)
        except people.PeopleError:
            ids = None
    except (ValueError, OSError) as e:
        print("backup: %s. Next: ./machinery/bin/eng doctor" % e, file=sys.stderr)
        return 1
    return backup.main(argv, repos=repos, state_dir=paths.state_dir(), people_ids=ids)


def cmd_repin(argv):
    """`eng repin` is `eng admin repin`: the same guarded code path (sentinel, ancestry, typed confirmation)."""
    return approve.run_admin(["repin"] + list(argv), approve.default_deps())


def cmd_approve(argv):
    """Terminal-only (spec 04b): creates human-act records. Never callable from a model session by policy and by
    the OS write-deny of the record paths."""
    return approve.run(argv, approve.default_deps())


def cmd_admin(argv):
    from . import adminpieces
    if argv and argv[0] in adminpieces.TASKS:
        return adminpieces.run(argv)
    return approve.run_admin(argv, approve.default_deps())


def cmd_drills(argv):
    """`eng drills [record <deletion|review>]` (spec 11): the quarterly drills, when each was last done and how; a person records
    the two that no command proves (the restore drill is recorded by `eng backup restore`)."""
    return ops.drills_main(argv, state_dir=paths.state_dir())


def cmd_open(argv):
    """`eng open` (spec 04b): resolve the room as the human, sync, print STATUS, launch the locked session."""
    return launcher.run(argv, launcher.default_deps())


def cmd_agents(argv):
    """`eng agents check [codex] [--force]` runs (or reuses) the model-free probes that decide whether Codex may start in a client
    room; `eng agents status [codex]` prints the stored result (WP6, bwlib/agentprobes.py)."""
    from . import agentprobes
    return agentprobes.main(argv, paths.tool_root(), _tools_config(), paths.config_dir(), sys.stdout, sys.stderr)


def cmd_pre_push(argv):
    """Internal: the git pre-push hook calls `eng pre-push <remote> <url>` with the pushed refs on standard input. Any
    failure to even start the check blocks the push (a hook that cannot run must not wave a push through)."""
    if len(argv) != 2:
        print("pre-push: git gave an unexpected argument list, so the push cannot be checked. Next: ./machinery/bin/eng doctor",
              file=sys.stderr)
        return 1
    try:
        deps = prepush.default_deps()
        text = sys.stdin.read()
    except Exception as e:
        print("pre-push could not start (%s), so the push is refused. Next: ./machinery/bin/eng doctor" % type(e).__name__,
              file=sys.stderr)
        return 1
    return prepush.run(argv[0], argv[1], text, deps)


def cmd_new(argv):
    """`eng new [--synthetic]` (spec 07a): create a client room. A person at a terminal runs it; the name is typed at a prompt."""
    from . import roomnew
    return roomnew.run(argv, roomnew.default_deps())


def cmd_close(argv):
    """`eng close` (spec 04b): handoff, commit, push to main or wip. A person runs it."""
    return close.run(argv, close.default_deps())


def _tools_config():
    try:
        return tools.read_config(paths.config_dir() / "tools.json")
    except (ValueError, OSError):
        return {}


def _refusal(prefix, err, fallback_next):
    msg = str(err)
    if "Next:" not in msg:
        msg += ". Next: " + fallback_next
    print("%s: %s" % (prefix, msg), file=sys.stderr)
    return 1


def cmd_status(argv):
    """`eng status [piece]`: the board. Read-only. Not on any session's allowlist (DESIGN 4.1): a person runs it.

    Prints derived COUNTS only for every container it may read (a sealed room is shown as an opaque id and counts,
    never a record id, a name or a line of its content). An open piece named on the command line is shown in full
    (ids, enums and dates; never prose). Writes nothing."""
    if len(argv) > 1 or any(a.startswith("-") for a in argv):
        print("usage: eng status [piece]", file=sys.stderr)
        return 2
    root = paths.tool_root()
    try:
        me = people.identify(root, root)
        reg_people = people.ids(root)
        pcs = pieces.load(root)
    except people.PeopleError as e:
        return _refusal("eng status", e, "set a registered address in this clone's repo-local git config")
    except (ValueError, OSError) as e:
        return _refusal("eng status", e, "restore registry/pieces.yaml from version control (an admin session edits it)")
    known = [p["id"] for p in pcs]
    wanted = argv[0] if argv else None
    if wanted is not None and wanted not in known:
        print("eng status: unknown piece. Next: eng status [%s]" % " | ".join(known), file=sys.stderr)
        return 2
    cfg = _tools_config()
    try:
        rows = pieces.destinations(root, cfg)
    except (ValueError, OSError) as e:
        return _refusal("eng status", e, "check sealed_repo_path in the per-machine tools file")
    pending = {p["id"]: p.get("pending", True) for p in pcs}
    sealed_ids = {p["id"] for p in pcs if p["seal"]}
    today = clock.today()
    # one bounded fetch per repo, all at once, so a dead network costs one timeout, not one per piece
    targets = {"": root}
    for pid, _repo, dest in rows:
        d = Path(dest)
        if (wanted is None or pid == wanted) and d.is_dir() and not d.is_symlink():
            targets[pid] = d
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(targets)) as pool:
        fresh = dict(zip(targets, pool.map(status.freshness_line, targets.values())))
    out = ["STATUS BOARD %s (you are %s)" % (today.isoformat(), me), "workspace: " + fresh[""],
           status.maintenance_line(paths.state_dir(), today)] + ops.lines(paths.state_dir(), today)
    detail = []
    for pid, _repo, dest in rows:
        if wanted is not None and pid != wanted:
            continue
        d = Path(dest)
        if not os.path.lexists(d):
            if pending.get(pid, True):
                out.append("%s: pending (its repo does not exist yet)" % pid)
            else:
                out.append("%s: not cloned. Next: ./setup.sh" % pid)
            continue
        if d.is_symlink() or not d.is_dir():
            out.append("%s: refused (the piece folder must be a real directory, not a symlink)" % pid)
            continue
        out.append("%s: %s" % (pid, fresh[pid]))
        if pid in sealed_ids:
            skipped = 0
            for room in sorted(d.iterdir(), key=lambda x: x.name):
                if not container.ROOM_ID.fullmatch(room.name):
                    continue
                if room.is_symlink() or not room.is_dir():
                    skipped += 1
                    continue
                try:
                    facts = status.collect(room, people=reg_people, today=today,
                                           author_check=checks.author_check(room, reg_people))
                except (container.ContainerError, ValueError, OSError):
                    skipped += 1
                    continue
                out.append(status.board_line(room.name, "room", status.counts(facts)))
            if skipped:
                out.append("  (%d entr%s skipped: not a plain room folder with a valid marker)"
                           % (skipped, "y" if skipped == 1 else "ies"))
            continue
        try:
            facts = status.collect(d, people=reg_people, today=today,
                                   author_check=checks.author_check(d, reg_people))
        except container.ContainerError:
            out.append("  no container marker yet (nothing to count)")
            continue
        except (ValueError, OSError):
            out.append("  cannot be read. Next: engctl validate in that folder")
            continue
        out.append(status.board_line(pid, facts["kind"], status.counts(facts)))
        if wanted is not None:
            seen = status.seen_get(paths.state_dir(), d)
            detail.append(status.render(facts, person=me, freshness=status.freshness_line(d, fetch=None),
                                        digest=status.digest_lines(d, seen), review=status.review_branches(d)))
    print("\n".join(out))
    for text in detail:
        print()
        print(text, end="")
    return 0


def cmd_index(argv):
    """`eng index build [<container>]`: compile the card index into `<container>/.derived/index.json`.
    `eng index ctx [<folder>]` (spec 05a) compiles the context shop's index for that folder's profile class."""
    if argv and argv[0] == "ctx":
        from . import ctxindex
        return ctxindex.cmd(argv[1:], paths.tool_root(), os.getcwd())
    if not argv or argv[0] != "build" or len(argv) > 2:
        print("usage: eng index build [<container folder>]", file=sys.stderr)
        return 2
    target = Path(argv[1]) if len(argv) == 2 else Path(os.getcwd())
    try:
        idx, problems = index.build_checked(target, people=people.ids(paths.tool_root()))
        path = index.write_atomic(target, index.INDEX_NAME, index.serialize(idx))
        if container.read(target).kind == "crm":
            crm.write_board(target, people=people.ids(paths.tool_root()))
        elif container.read(target).kind == "outreach":
            outreachboard.write_board(target, people=people.ids(paths.tool_root()))
    except (container.ContainerError, index.IndexWriteError, people.PeopleError, ValueError, OSError) as e:
        return _refusal("eng index", e, "run it in a container folder (one with .bw-container.json)")
    print("index: %d card(s) written to %s" % (len(idx["cards"]), os.path.join(index.DERIVED_DIR, path.name)))
    left_out = len({p.path for p in problems if p.level == "error" and p.blocks})
    if left_out:
        print("index: %d record(s) left out because they failed validation. Next: engctl validate" % left_out)
    return 0


def cmd_intake(argv):
    """`eng intake <file> [--to <container>]` or `eng intake --paste [--to <container>]`. A person runs it. LIGHT intake (CR-4):
    the file may be anywhere readable, a file placed directly in the room included; no consent, quarantine or staging copy.
    The CRM mail forms (`--eml`, `--ics`, `--mark-client`) were removed (WP5, owner decision D1) and are refused with a Next line.
    Plain file and paste intake serve room and outreach folders; a CRM container does not take intake yet (CR-4b, deferred)."""
    from . import attack, findings, snapshot
    for form, nxt in REMOVED_INTAKE_FORMS.items():
        if form in argv:
            print("eng intake %s: removed. %s" % (form, nxt), file=sys.stderr)
            return 2
    usage = ("usage: eng intake <file> [--to <container folder>] | eng intake --paste [--to <container folder>] | "
             "eng intake --snapshot <https URL> <saved page file> [--to <room>] | eng intake --findings <file> [--to <room>] | "
             "eng intake --client-approval <file> [--to <room>] | eng intake --review-findings <file> [--to <room>]")
    paste, form, to, rest, i = False, None, None, [], 0
    while i < len(argv):
        a = argv[i]
        if a == "--paste":
            paste = True
        elif a in ("--snapshot", "--findings", "--client-approval", "--review-findings") and form is None:
            # 07b: a saved research page, research claims; 07c: the client's approval email, a reviewer's findings
            form = a
        elif a == "--to" and i + 1 < len(argv):
            to = argv[i + 1]
            i += 1
        elif a.startswith("-"):
            print(usage, file=sys.stderr)
            return 2
        else:
            rest.append(a)
        i += 1
    if paste and form or len(rest) != (0 if paste else {"--snapshot": 2}.get(form, 1)):
        print(usage, file=sys.stderr)
        return 2
    root = paths.tool_root()
    cfg = _tools_config()
    target = Path(to) if to else Path(os.getcwd())
    try:
        container.read(target)
        who = people.identify(root, target)
        sealed = next((dest for pid, _repo, dest in pieces.destinations(root, cfg) if pid == "pc_clients"), None)
        if sealed is None:
            raise intake.IntakeError("no sealed clients piece is registered. Next: check registry/pieces.yaml")
        provider = lambda: intake.registry_aliases(sealed)  # noqa: E731 (read lazily, only when a guard needs it)
        if form == "--snapshot":
            # a page a PERSON saved from a browser: a session could write a page file that "contains" any quote and file it as
            # human-captured, so this form is terminal-only (sentinel and agent ancestry, as `eng approve`)
            deps = approve.default_deps()
            code = approve._guard(deps)
            if code is not None:
                return code
            code, digest = approve.confirm_snapshot(deps, rest[0], rest[1], target)       # the typed challenge at /dev/tty
            if code is not None:
                return code
            res = snapshot.file_human(target, rest[0], rest[1], person=who, aliases_provider=provider, expect_sha256=digest)
            print("filed snapshot %s of the page you saved (%d bytes) at %s. Next: write a claim that names it as its snapshot"
                  % (res["id"], res["size"], res["stored_as"]))
            return 0
        if form in ("--client-approval", "--review-findings"):
            # both are CLAIMS about the world that a session could invent (the client said yes; a clean panel ran), so, like
            # --snapshot, they are terminal-only (sentinel and agent ancestry, as `eng approve`)
            code = approve._guard(approve.default_deps())
            if code is not None:
                return code
            if form == "--client-approval":
                res = intake.file_client_approval(target, rest[0], person=who, aliases_provider=provider)
                print("filed the client's approval as %s (%d bytes) at %s. It is evidence only: the build-ready gate needs both "
                      "developers' signatures. Next: eng status" % (res["id"], res["size"], res["stored_as"]))
                return 0
            intake.checked_text_file(target, rest[0], aliases_provider=provider)
            role, ids = attack.import_review(target, rest[0], person=who)
            print("imported %d finding(s) of reviewer %s and its run record. Next: eng status (G6), then triage the findings in an "
                  "attack session" % (len(ids), role))
            return 0
        if form == "--findings":
            ids = findings.file_findings(target, rest[0], person=who, aliases_provider=provider)
            print("imported %d claim(s): %s. Next: file a snapshot of each page they cite, then eng admin verify-claims"
                  % (len(ids), ", ".join(ids)))
            return 0
        if paste:
            data = intake.read_bounded(sys.stdin.buffer, intake.DEFAULT_MAX_BYTES)
            res = intake.paste_into(target, data, person=who, aliases_provider=provider)
        else:
            res = intake.file_into(target, rest[0], person=who, aliases_provider=provider)
    except (intake.IntakeError, people.PeopleError, snapshot.SnapshotError, findings.FindingsError, attack.AttackError) as e:
        return _refusal("eng intake", e, "eng intake --help")
    except (container.ContainerError, records.RecordError, ValueError, OSError) as e:
        return _refusal("eng intake", e, "run it from a container folder (one with .bw-container.json) or pass --to <folder>")
    print("filed as %s (%d bytes, %s...) at %s" % (res["id"], res["size"], res["sha256"][:19], res["stored_as"]))
    return 0


def _skills(rest, root, cfg):
    """`eng brain skills [--check|--write]` (spec 02b): the generated per-agent skills, the per-piece AGENTS.md and CLAUDE.md
    and the template-hash list. The default is the read-only check (regenerate in memory and compare)."""
    usage = "usage: eng brain skills [--check | --write]"
    if rest not in ([], ["--check"], ["--write"]):
        print(usage, file=sys.stderr)
        return 2
    if rest == ["--write"]:
        try:
            res = controlfiles.write_all(root, cfg)
        except (controlfiles.ControlFilesError, skillsgen.SkillsGenError, ValueError, OSError) as e:
            return _refusal("eng brain skills", e, "fix brain/skills (eng brain check), then eng brain skills --write")
        for w in res["written"]:
            print("generated: " + w)
        for s in res["skipped"]:
            print("skipped: " + s)
        print("note: the generated files are part of the control plane (pinned). Next: review them with git diff, then run "
              "./machinery/bin/eng repin at a terminal before the next sealed launch")
    issues = controlfiles.check(root, cfg) + controlfiles.check_hashlist(root)
    print(brain.render(issues, "generated files match: skills per agent, the per-piece AGENTS.md and CLAUDE.md, "
                               "the template-hash list"))
    return 1 if brain.failed(issues) else 0


def cmd_brain(argv):
    """`eng brain context [--write|--check]`, `eng brain lookup <words>`, `eng brain check`, `eng brain skills` (spec 03, 02b)."""
    usage = ("usage: eng brain context [--write|--check] | eng brain lookup <words> | eng brain check | "
             "eng brain skills [--check|--write]")
    if not argv:
        print(usage, file=sys.stderr)
        return 2
    sub, rest = argv[0], argv[1:]
    root = paths.tool_root()
    cfg = _tools_config()
    if sub == "lookup":
        if not rest:
            print(usage, file=sys.stderr)
            return 2
        hits = memory.lookup(root, " ".join(rest))
        if not hits:
            print("no note matches those words. Next: eng brain lookup <other words>, or ask the other operator")
            return 1
        print("\n".join(memory.render(n) for _, n in hits), end="")
        return 0
    if sub == "context":
        if rest not in ([], ["--check"], ["--write"]):
            print(usage, file=sys.stderr)
            return 2
        if rest == ["--write"]:
            try:
                contextmd.write(root)
            except (contextmd.ContextError, OSError) as e:
                return _refusal("eng brain context", e, "restore registry/pieces.yaml and CONTEXT.md from version control")
            print("wrote CONTEXT.md")
        issues = contextmd.check_file(root, identifiers.provider(root, cfg))
        print(brain.render(issues, "CONTEXT.md is current, within budget and name-free"))
        return 1 if brain.failed(issues) else 0
    if sub == "skills":
        return _skills(rest, root, cfg)
    if sub == "check" and not rest:
        issues = brain.content_issues(root, identifiers=identifiers.provider(root, cfg), cfg=cfg)
        print(brain.render(issues, "brain content: no findings"))
        return 1 if brain.failed(issues) else 0
    print(usage, file=sys.stderr)
    return 2


def cmd_audit(argv):
    """`eng audit [--budgets | --no-record]`: the weekly audit (spec 03). A person runs it; it records the date for the
    reminder in `eng status` unless told not to. `--budgets` prints the files each agent loads per working directory."""
    if argv not in ([], ["--budgets"], ["--no-record"]):
        print("usage: eng audit [--budgets | --no-record]", file=sys.stderr)
        return 2
    root = paths.tool_root()
    cfg = _tools_config()
    if argv == ["--budgets"]:
        try:
            loads, issues = budgets.report(root), budgets.check(root)
        except budgets.BudgetError as e:
            return _refusal("eng audit", e, "restore machinery/audit/agent-loading.json from version control")
        print(budgets.render(loads))
        if issues:
            print(brain.render(issues))
        return 1 if brain.failed(issues) else 0
    issues = audit.run(root, identifiers=identifiers.provider(root, cfg), cfg=cfg)
    print(audit.render(issues))
    s = audit.summary(issues)
    if argv != ["--no-record"]:
        try:
            maintenance.record_audit(paths.state_dir(), clock.today(), fails=s["fail"], warns=s["warn"])
        except maintenance.MaintenanceError as e:
            print("note: could not record this run (%s); the weekly reminder in eng status will not update" % e, file=sys.stderr)
    return 1 if s["fail"] else 0


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print("usage: eng <--version | doctor [--skip-tests] [--online|--install-wall [--replace]] | test [--unit|--integration|--agent|--all] | vendor [--check|--write] | check-staged | status [piece] | intake <file>|--paste [--to <folder>] | index build [<folder>] | brain context|lookup|check|skills | subprocessors --check|--write|--schedule | backup create|verify|restore | drills [record deletion|review] | audit [--budgets|--no-record] | open [<alias>] [<phase>] [--free] [--agent claude|codex] | agents check|status [codex] | new [--synthetic] | approve [forms] | admin repin|room-baseline | close [--checkpoint|--for-review] [--trap L] [--away D [--delegate W]] | repin>")
        return 0 if argv else 2
    if argv[0] == "--version":
        print("business-workspace eng %s" % VERSION)
        return 0
    tools.apply_gh_config_dir()
    verbs = {"check-staged": cmd_check_staged, "test": cmd_test, "vendor": cmd_vendor, "doctor": cmd_doctor,
             "setup-record": cmd_setup_record, "setup-shop": cmd_setup_shop, "repin": cmd_repin, "engctl": engctl.main, "config-get": cmd_config_get,
             "pieces": cmd_pieces, "subprocessors": cmd_subprocessors, "backup": cmd_backup, "drills": cmd_drills, "status": cmd_status, "intake": cmd_intake, "index": cmd_index,
             "brain": cmd_brain, "audit": cmd_audit, "approve": cmd_approve,
             "admin": cmd_admin, "close": cmd_close, "open": cmd_open, "new": cmd_new, "pre-push": cmd_pre_push,
             "agents": cmd_agents}
    if argv[0] not in verbs:
        print("eng: unknown verb %r. Next: eng --help" % argv[0], file=sys.stderr)
        return 2
    return verbs[argv[0]](argv[1:])
