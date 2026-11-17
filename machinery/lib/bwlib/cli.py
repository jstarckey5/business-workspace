"""`eng` entry point. Spec 00 ships: --version, check-staged, test. (doctor arrives in PR 3.)"""
import subprocess
import sys
from pathlib import Path

from . import VERSION, doctor, engctl, jsonio, paths, pieces, pin, scan, tools, vendorsums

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
        ok = pin.repin(root, pcs, paths.config_dir(), (cfg.get("python") or {}).get("sha256") or "", pin.tty_confirm)
    except (pin.PinError, ValueError, OSError) as e:
        print("repin: %s" % e, file=sys.stderr)
        return 1
    print("pinned." if ok else "not confirmed; nothing was changed.")
    return 0 if ok else 1


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print("usage: eng <--version | doctor [--skip-tests] [--online] | test [--unit|--integration|--agent|--all] | vendor [--check|--write] | check-staged>")
        return 0 if argv else 2
    if argv[0] == "--version":
        print("business-workspace eng %s" % VERSION)
        return 0
    verbs = {"check-staged": cmd_check_staged, "test": cmd_test, "vendor": cmd_vendor, "doctor": cmd_doctor,
             "setup-record": cmd_setup_record, "repin": cmd_repin, "engctl": engctl.main, "config-get": cmd_config_get, "pieces": cmd_pieces}
    if argv[0] not in verbs:
        print("eng: unknown verb %r. Next: eng --help" % argv[0], file=sys.stderr)
        return 2
    return verbs[argv[0]](argv[1:])
