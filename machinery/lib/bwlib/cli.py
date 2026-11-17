"""`eng` entry point. Spec 00 ships: --version, check-staged, test. (doctor arrives in PR 3.)"""
import subprocess
import sys
from pathlib import Path

from . import VERSION, jsonio, paths, scan, vendorsums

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


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print("usage: eng <--version | check-staged | test [--unit|--integration|--agent|--all] | vendor [--check|--write]>")
        return 0 if argv else 2
    if argv[0] == "--version":
        print("business-workspace eng %s" % VERSION)
        return 0
    verbs = {"check-staged": cmd_check_staged, "test": cmd_test, "vendor": cmd_vendor}
    if argv[0] not in verbs:
        print("eng: unknown verb %r. Next: eng --help" % argv[0], file=sys.stderr)
        return 2
    return verbs[argv[0]](argv[1:])
