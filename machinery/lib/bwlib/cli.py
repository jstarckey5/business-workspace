"""`eng` entry point. Spec 00 ships: --version, check-staged, test, doctor. Spec 04a adds status, intake, index."""
import concurrent.futures
import os
import subprocess
import sys
from pathlib import Path

from . import (VERSION, audit, brain, budgets, clock, coldreview, container, contextmd, controlfiles, doctor, engctl,
               identifiers, index, intake, jsonio, maintenance, memory, paths, people, pieces, pin, records, scan, skillsgen,
               status, tools, vendorsums)

GIT_FALLBACK = "/usr/bin/git"


def _git_path():
    return GIT_FALLBACK


def _git(args, cwd=None, text=False):
    return subprocess.run([_git_path(), *args], cwd=cwd, capture_output=True, text=text)


def staged_entries(cwd, limit):
    """Staged additions, copies, modifications and type changes, read from the index (not the tree)."""
    r = _git(["diff", "--cached", "--raw", "-z", "--no-abbrev", "--no-renames", "--diff-filter=ACMT"], cwd=cwd)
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
        size_r = _git(["cat-file", "-s", sha], cwd=cwd, text=True)
        if size_r.returncode != 0:
            raise RuntimeError("cannot read staged object size")
        size = int(size_r.stdout.strip())
        data = None
        if size <= limit:
            blob = _git(["cat-file", "blob", sha], cwd=cwd)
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
        cfg = jsonio.load_json(paths.config_dir() / "tools.json")
        if cfg.get("sealed_repo_path"):
            where = Path(cfg["sealed_repo_path"])
    except (OSError, ValueError):
        pass
    return "present" if (where / ".git").exists() else "missing"


def _load_allow(root):
    f = Path(root) / "machinery" / "templates" / "forbidden-allow.json"
    if not f.exists():
        return []
    return jsonio.load_json(f).get("allow", [])


def cmd_check_staged(argv):
    root = paths.tool_root()
    try:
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
    known = {"--skip-tests", "--online"}
    if any(a not in known for a in argv):
        print("usage: eng doctor [--skip-tests] [--online]", file=sys.stderr)
        return 2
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
        pieces.ensure_registry(root)
    except (ValueError, KeyError, OSError) as e:
        print("setup-record: %s" % e, file=sys.stderr)
        return 1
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


def cmd_repin(argv):
    """Terminal-only: show the control-plane diff since the last pin and store a new pin on a typed confirmation.
    (Spec 04b wraps this as `eng admin repin` with the sandbox sentinel; the control is the write-deny of the
    config directory for every model profile.)"""
    if argv:
        print("usage: eng repin (no arguments; it asks on the terminal)", file=sys.stderr)
        return 2
    root = paths.tool_root()
    try:
        cfg = tools.read_config(paths.config_dir() / "tools.json")
        pcs = pieces.load(root)
        ok = pin.repin(root, pcs, paths.config_dir(), pin.interpreter_sha(cfg), pin.tty_confirm)
    except (pin.PinError, ValueError, OSError) as e:
        print("repin: %s" % e, file=sys.stderr)
        return 1
    print("pinned." if ok else "not confirmed; nothing was changed.")
    return 0 if ok else 1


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
           status.maintenance_line(paths.state_dir(), today)]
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
                    facts = status.collect(room, people=reg_people, today=today)
                except (container.ContainerError, ValueError, OSError):
                    skipped += 1
                    continue
                out.append(status.board_line(room.name, "room", status.counts(facts)))
            if skipped:
                out.append("  (%d entr%s skipped: not a plain room folder with a valid marker)"
                           % (skipped, "y" if skipped == 1 else "ies"))
            continue
        try:
            facts = status.collect(d, people=reg_people, today=today)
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
    """`eng index build [<container>]`: compile the card index into `<container>/.derived/index.json`."""
    if not argv or argv[0] != "build" or len(argv) > 2:
        print("usage: eng index build [<container folder>]", file=sys.stderr)
        return 2
    target = Path(argv[1]) if len(argv) == 2 else Path(os.getcwd())
    try:
        idx, problems = index.build_checked(target, people=people.ids(paths.tool_root()))
        path = index.write_atomic(target, index.INDEX_NAME, index.serialize(idx))
    except (container.ContainerError, index.IndexWriteError, people.PeopleError, ValueError, OSError) as e:
        return _refusal("eng index", e, "run it in a container folder (one with .bw-container.json)")
    print("index: %d card(s) written to %s" % (len(idx["cards"]), os.path.join(index.DERIVED_DIR, path.name)))
    left_out = len({p.path for p in problems if p.level == "error" and p.blocks})
    if left_out:
        print("index: %d record(s) left out because they failed validation. Next: engctl validate" % left_out)
    return 0


def cmd_intake(argv):
    """`eng intake <file> [--to <container>]` or `eng intake --paste [--to <container>]`. A person runs it."""
    usage = "usage: eng intake <file> [--to <container folder>] | eng intake --paste [--to <container folder>]"
    paste, to, rest, i = False, None, [], 0
    while i < len(argv):
        a = argv[i]
        if a == "--paste":
            paste = True
        elif a == "--to" and i + 1 < len(argv):
            to = argv[i + 1]
            i += 1
        elif a.startswith("-"):
            print(usage, file=sys.stderr)
            return 2
        else:
            rest.append(a)
        i += 1
    if len(rest) != (0 if paste else 1):
        print(usage, file=sys.stderr)
        return 2
    root = paths.tool_root()
    cfg = _tools_config()
    target = Path(to) if to else Path(os.getcwd())
    try:
        container.read(target)
        who = people.identify(root, target)
        staging = cfg.get("staging_dir") or str(paths.state_dir() / "staging")
        sealed = next((dest for pid, _repo, dest in pieces.destinations(root, cfg) if pid == "pc_clients"), None)
        if sealed is None:
            raise intake.IntakeError("no sealed clients piece is registered. Next: check registry/pieces.yaml")
        provider = lambda: intake.registry_aliases(sealed)  # noqa: E731 (read lazily, only when a guard needs it)
        if paste:
            data = intake.read_bounded(sys.stdin.buffer, intake.DEFAULT_MAX_BYTES)
            res = intake.paste_into(target, data, person=who, aliases_provider=provider)
        else:
            res = intake.file_into(target, rest[0], staging, person=who, aliases_provider=provider)
    except (intake.IntakeError, people.PeopleError) as e:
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


def cmd_cold_review(argv):
    """`eng cold-review <base> <head> --cost-note <file> [--reviewer R] [--author A] [--out <dir>]`: build the bundle for a
    cold reviewer (the diff and the cost note, never the author's notes). Starts no agent."""
    usage = ("usage: eng cold-review <base> <head> --cost-note <file> [--reviewer claude|codex] [--author claude|codex] "
             "[--out <dir>]")
    pos, opts, i = [], {}, 0
    while i < len(argv):
        a = argv[i]
        if a in ("--cost-note", "--reviewer", "--author", "--out") and i + 1 < len(argv):
            opts[a[2:].replace("-", "_")] = argv[i + 1]
            i += 2
        elif a.startswith("-"):
            print(usage, file=sys.stderr)
            return 2
        else:
            pos.append(a)
            i += 1
    if len(pos) != 2 or "cost_note" not in opts:
        print(usage, file=sys.stderr)
        return 2
    author = opts.get("author")
    reviewer = opts.get("reviewer") or ("claude" if author == "codex" else "codex")
    out = Path(opts["out"]) if opts.get("out") else paths.state_dir() / "cold-review" / ("%s" % pos[1][:12].replace("/", "-"))
    try:
        bundle = coldreview.build_bundle(paths.tool_root(), pos[0], pos[1], opts["cost_note"], out, reviewer=reviewer,
                                         author=author)
    except coldreview.ColdReviewError as e:
        return _refusal("eng cold-review", e, "eng cold-review <base> <head> --cost-note <file> (Cost:, Prevents: and Prune: lines)")
    print(coldreview.how_to_start(bundle, reviewer))
    return 0


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print("usage: eng <--version | doctor [--skip-tests] [--online] | test [--unit|--integration|--agent|--all] | vendor [--check|--write] | check-staged | status [piece] | intake <file>|--paste [--to <folder>] | index build [<folder>] | brain context|lookup|check|skills | audit [--budgets|--no-record] | cold-review <base> <head> --cost-note <file> | repin>")
        return 0 if argv else 2
    if argv[0] == "--version":
        print("business-workspace eng %s" % VERSION)
        return 0
    verbs = {"check-staged": cmd_check_staged, "test": cmd_test, "vendor": cmd_vendor, "doctor": cmd_doctor,
             "setup-record": cmd_setup_record, "repin": cmd_repin, "engctl": engctl.main, "config-get": cmd_config_get,
             "pieces": cmd_pieces, "status": cmd_status, "intake": cmd_intake, "index": cmd_index,
             "brain": cmd_brain, "audit": cmd_audit, "cold-review": cmd_cold_review}
    if argv[0] not in verbs:
        print("eng: unknown verb %r. Next: eng --help" % argv[0], file=sys.stderr)
        return 2
    return verbs[argv[0]](argv[1:])
