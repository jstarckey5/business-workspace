"""Count the lines of code built under machinery/ and tests/ (for docs/honest-limits.md).

Read-only, standard library only, no network. Run it from the repository root with the project interpreter:

    /opt/homebrew/bin/python3.13 -I docs/build/count-lines.py [<repo root>]

It prints, for each group, the number of files, total lines and non-blank lines. Vendored code (machinery/vendor)
is counted on its own line and left out of the "built by us" total. `__pycache__`, `.git` and compiled files are
skipped. It reads only tracked-looking text files by extension; it never follows a symlink out of the tree.
"""
import os
import sys

CODE = {".py": "python", ".sh": "shell", ".json": "json", ".md": "markdown", ".html": "html", ".toml": "toml",
        ".yaml": "json-in-yaml", ".schema": "json"}
SKIP_DIRS = {"__pycache__", ".git", ".claude", "node_modules"}


def group_of(rel):
    parts = rel.split(os.sep)
    if parts[0] == "machinery":
        if len(parts) > 1 and parts[1] == "vendor":
            return "machinery/vendor (not ours)"
        if len(parts) > 2 and parts[1] == "lib" and parts[2] == "bwlib":
            return "machinery/lib/bwlib"
        return "machinery/" + (parts[1] if len(parts) > 2 else "(top)")
    if parts[0] == "tests":
        if len(parts) > 2 and parts[1] in ("unit", "integration", "agent"):
            return "tests/" + parts[1]
        return "tests/(helpers, fixtures, golden)"
    return None


def kind_of(name):
    base, ext = os.path.splitext(name)
    if ext in CODE:
        return CODE[ext]
    if name.startswith("eng") or name in ("ctx", "bw-push", "engctl"):
        return "shell-or-script"
    return None


def count(root):
    rows = {}
    for top in ("machinery", "tests"):
        for dp, dns, fns in os.walk(os.path.join(root, top), followlinks=False):
            dns[:] = [d for d in dns if d not in SKIP_DIRS]
            for fn in fns:
                p = os.path.join(dp, fn)
                if os.path.islink(p) or fn.endswith((".pyc", ".pyo")):
                    continue
                if kind_of(fn) is None:
                    continue
                rel = os.path.relpath(p, root)
                if rel == os.path.join("machinery", "bin", "eng"):
                    continue  # the per-machine generated wrapper, not part of the tree
                g = group_of(rel)
                if g is None:
                    continue
                try:
                    with open(p, encoding="utf-8", errors="replace") as fh:
                        lines = fh.read().split("\n")
                except OSError:
                    continue
                if lines and lines[-1] == "":
                    lines.pop()
                r = rows.setdefault(g, [0, 0, 0])
                r[0] += 1
                r[1] += len(lines)
                r[2] += sum(1 for x in lines if x.strip())
    return rows


def main(argv):
    root = os.path.abspath(argv[1]) if len(argv) > 1 else os.getcwd()
    rows = count(root)
    print(f"{'group':44} {'files':>6} {'lines':>8} {'non-blank':>10}")
    ours = [0, 0, 0]
    tests = [0, 0, 0]
    mach = [0, 0, 0]
    for g in sorted(rows):
        f, n, nb = rows[g]
        print(f"{g:44} {f:>6} {n:>8} {nb:>10}")
        if "not ours" in g:
            continue
        for tgt, cond in ((ours, True), (tests, g.startswith("tests")), (mach, g.startswith("machinery"))):
            if cond:
                tgt[0] += f
                tgt[1] += n
                tgt[2] += nb
    print("-" * 71)
    print(f"{'machinery (ours, without vendor)':44} {mach[0]:>6} {mach[1]:>8} {mach[2]:>10}")
    print(f"{'tests':44} {tests[0]:>6} {tests[1]:>8} {tests[2]:>10}")
    print(f"{'machinery + tests (ours)':44} {ours[0]:>6} {ours[1]:>8} {ours[2]:>10}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
