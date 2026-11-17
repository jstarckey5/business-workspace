#!/usr/bin/env python3
"""Prototype of the launcher's pre-launch directory check (spec 01a item 5b; consumed by 02a/04b).

A planted `.claude/settings.json` runs at launch (spike s05a). So before ANY `claude` process starts, the launcher
refuses a target directory whose top level contains an entry named `.claude` or `.codex`: a directory, a file, a
symlink (even a dangling one) or a case variant. The entry is never opened or followed; only the NAME is read.

Fail closed: a directory that cannot be read, a missing directory, a relative or non-executable `claude` path
all refuse. The check never consults PATH. Standard library only (the launcher runs under `python -I`).

Not a boundary: a time-of-check to time-of-use gap exists (a writer could plant the entry between the check and the
spawn). The control against a model session planting one is the OS write-deny of `.claude`/`.codex` (DESIGN 2.3,
2.5); this check protects the human launch path from a directory that arrived from elsewhere (a download, a clone).

usage: prelaunch_proto.py [--claude ABS_PATH] DIR [-- claude args ...]
exit:  the child's exit code, or 3 when refused (nothing was started)
"""
import argparse
import os
import subprocess
import sys

EXIT_REFUSED = 3
FORBIDDEN = (".claude", ".codex")
DEFAULT_CLAUDE = "/opt/homebrew/bin/claude"


class Refused(Exception):
    pass


def find_planted(directory, forbidden=FORBIDDEN):
    """Names (as they appear on disk) of top-level entries that match a forbidden name, ignoring case.

    Reads names only: nothing inside a planted entry is opened, stat-ed or followed."""
    if not directory:
        raise Refused("no directory was given")
    try:
        names = os.listdir(os.path.realpath(directory))
    except OSError as e:
        raise Refused("cannot read the directory (%s)" % e.strerror)
    banned = {f.casefold() for f in forbidden}
    return sorted(n for n in names if n.casefold() in banned)


def _check_claude(claude):
    if not claude or not os.path.isabs(claude):
        raise Refused("the agent binary must be given as an absolute path (PATH is never consulted)")
    if not (os.path.isfile(claude) and os.access(claude, os.X_OK)):
        raise Refused("the agent binary is missing or not executable")


def launch(directory, claude, args=()):
    """Check, then spawn. Returns the child's exit code, or EXIT_REFUSED with nothing started."""
    try:
        _check_claude(claude)
        planted = find_planted(directory)
        if planted:
            raise Refused("the directory contains %s, which the agent would load as settings at launch"
                          % ", ".join(planted))
    except Refused as e:
        sys.stderr.write("refused: %s\nNext: use an empty directory, or inspect and remove the entry yourself "
                         "(a model session never does).\n" % e)
        return EXIT_REFUSED
    real = os.path.realpath(directory)  # spawn in the very directory that was checked, not a symlink to it
    try:
        rc = subprocess.run([claude, *args], cwd=real).returncode
    except OSError as e:
        sys.stderr.write("refused: could not start the agent (%s)\n" % e.strerror)
        return EXIT_REFUSED
    return rc if rc >= 0 else 128 - rc


def main(argv):
    argv = list(argv)
    rest = []
    if "--" in argv:
        i = argv.index("--")
        argv, rest = argv[:i], argv[i + 1:]
    p = argparse.ArgumentParser(prog="prelaunch_proto.py")
    p.add_argument("--claude", default=DEFAULT_CLAUDE)
    p.add_argument("directory")
    ns = p.parse_args(argv)
    return launch(ns.directory, ns.claude, rest)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
