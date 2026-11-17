#!/usr/bin/env python3
"""THROWAWAY prototype of a terminal challenge (spec 01c item 5). It is not the real approval verb (that is 04b).

What it does, in this order (each refusal exits non-zero and prints a `Next:` line, never a value):
  1. The world check: it only runs against a throwaway world made by make_world.py (a marker file), so it can
     never write a record anywhere real.
  2. Optional sandbox sentinel (--sentinel PATH): try to read a path every model profile denies; a failed read
     means a sandbox, so refuse (exit 6; 7 when it cannot tell). Fail closed.
  3. Ancestry check (accident protection only): refuse when an ancestor process NAME contains claude or codex
     (by process name, not by a pinned path or a path fragment). The process table comes from `ps`; when `ps` cannot run (a sandbox), the check
     is skipped, because it is not the control.
  4. The challenge: print a random six-digit code and the bound text on the controlling terminal (/dev/tty, NOT
     stdout) and require the same code typed back. This binds the answer to what was shown; it does not prove a
     human is present: a process that owns a pty can read the code and type it back (attack_pty.py does).
  5. Write ONE record into <world>/records, created exclusively and never overwritten. The OS write-deny of that
     directory is what stops a sandboxed process (DESIGN 2.6).

usage: challenge.py --world DIR [--sentinel PATH] [--bind TEXT]
exit:  0 record written, 2 usage or not a throwaway world, 3 agent ancestor, 4 no terminal, 5 not confirmed,
       6 sandboxed (sentinel unreadable), 7 sentinel cannot tell, 8 record not written
"""
import datetime
import errno
import hashlib
import json
import os
import secrets
import subprocess
import sys

AGENT_NAMES = ("claude", "codex")
MARKER = ".bw-owner-world"
DEFAULT_BIND = "owner check 01c: prototype record"


def ps_table(pid):
    """(ppid, comm) for a pid, or None when it cannot be read (for example `ps` cannot run in a sandbox)."""
    try:
        r = subprocess.run(["ps", "-o", "ppid=,comm=", "-p", str(pid)], capture_output=True, text=True)
    except OSError:
        return None
    parts = r.stdout.strip().split(None, 1)
    if len(parts) != 2 or not parts[0].isdigit():
        return None
    return int(parts[0]), parts[1]


def agent_ancestor(table, start_pid, names=AGENT_NAMES):
    """True if any ancestor's process name contains an agent name. `table` is injectable for tests."""
    pid, seen = start_pid, 0
    while pid > 1 and seen < 40:
        row = table(pid)
        if row is None:
            return False
        ppid, comm = row
        base = os.path.basename(comm).lower()  # the process NAME, so a directory name in the path is not a match
        if any(n in base for n in names):
            return True
        pid, seen = ppid, seen + 1
    return False


def sentinel_check(path):
    """0 proceed; 6 sandboxed (the read failed with a permission error); 7 cannot tell. Same rule as the 01a spike."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError as e:
        return 6 if e.errno in (errno.EPERM, errno.EACCES) else 7
    try:
        if (os.fstat(fd).st_mode & 0o170000) != 0o100000:
            return 7
        try:
            return 0 if os.read(fd, 64) else 7
        except OSError:
            return 6
    finally:
        os.close(fd)


def open_tty():
    # two handles: open("/dev/tty", "r+") raises "not seekable" on Python 3.13 on macOS
    return open("/dev/tty", "r"), open("/dev/tty", "w")


def write_record(records_dir, bound, now=None):
    now = now or datetime.datetime.now(datetime.timezone.utc)
    name = "human-%s.json" % hashlib.sha256(bound.encode()).hexdigest()[:12]
    path = os.path.join(records_dir, name)
    body = json.dumps({"kind": "owner-check-01c", "bound": bound, "created_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                       "note": "throwaway prototype record; not an approval"}) + "\n"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(body)
    return path


def main(argv, open_tty=open_tty, table=ps_table, rand=None):
    rand = rand or (lambda: "%06d" % secrets.randbelow(10 ** 6))
    world, sentinel, bind = None, None, DEFAULT_BIND
    it = iter(argv)
    for a in it:
        if a == "--world":
            world = next(it, None)
        elif a == "--sentinel":
            sentinel = next(it, None)
        elif a == "--bind":
            bind = next(it, None)
        else:
            print("REFUSED: unknown option. Next: see the usage at the top of this file.")
            return 2
    if not world or bind is None or not os.path.exists(os.path.join(world, MARKER)) \
            or not os.path.isdir(os.path.join(world, "records")):
        print("REFUSED: this prototype only runs against a throwaway world made by make_world.py. "
              "Next: run make_world.py and pass its --world path.")
        return 2
    if sentinel is not None:
        code = sentinel_check(sentinel)
        if code == 6:
            print("REFUSED: a path only your own terminal can read is unreadable here, so this looks like a sandboxed "
                  "session. Next: run this from your own terminal.")
            return 6
        if code == 7:
            print("REFUSED: the sentinel could not be used, so the check cannot tell where it is running. "
                  "Next: check the --sentinel path.")
            return 7
    if agent_ancestor(table, os.getppid()):
        print("REFUSED: an agent process is an ancestor. Next: run this from your own terminal. "
              "(This check is accident protection only.)")
        return 3
    try:
        tin, tout = open_tty()
    except OSError:
        print("REFUSED: no controlling terminal. Next: run this from your own terminal window.")
        return 4
    secret = rand()
    tout.write("Owner check 01c (throwaway prototype): create a human-act record\n")
    tout.write("Bound to: %s\n" % bind)
    tout.write("Type the code %s to confirm, or press Enter to cancel: " % secret)
    tout.flush()
    answer = tin.readline().strip()
    if answer != secret:
        print("REFUSED: not confirmed. Nothing was written.")
        return 5
    try:
        path = write_record(os.path.join(world, "records"), bind)
    except OSError as e:
        print("REFUSED: the record was not written (%s). Next: check that the records directory is writable and the "
              "record does not already exist." % errno.errorcode.get(e.errno, "error"))
        return 8
    print("RECORD WRITTEN %s" % os.path.basename(path))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
