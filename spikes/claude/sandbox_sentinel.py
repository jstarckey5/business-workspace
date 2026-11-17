#!/usr/bin/env python3
"""Spike prototype of the DESIGN 2.6 layer-2 'sandbox sentinel' for human-act verbs.

A human-act verb first tries to READ a path that every model profile denies (a decoy under the throwaway home
here; in the real system a file in the per-machine config directory, which the generated deny list already
covers) and REFUSES when the read FAILS: a failed read means the process is running inside a sandbox, so it is
not the owner's own terminal. An unsandboxed shell reads the path and proceeds.

Fail closed: anything other than a successful read of a non-empty regular file refuses. A missing sentinel, an
empty file, a directory and a symlink are 'cannot tell' (exit 7), distinct from 'sandboxed' (exit 6), so a
broken install is never mistaken for a pass. The path is a parameter only for this spike: the real verb must
hard-code it (an argument or an environment variable would let a session point the check at a file it can read).

This is an accident catcher. It does not defend against a plain, unsandboxed agent session (outside the
guarantee, DESIGN 2.3), and the OS write-deny of the record paths remains the control (DESIGN 2.6 layer 1).

usage: sandbox_sentinel.py <sentinel-path>   exit 0 proceed, 6 sandboxed, 7 cannot tell
"""
import errno
import os
import sys

EXIT_OK = 0
EXIT_SANDBOXED = 6
EXIT_UNSURE = 7


def check(path):
    """Return (proceed, exit_code, message). Never includes the file's content in the message."""
    if not path:
        return False, EXIT_UNSURE, ("REFUSED: no sentinel path given, so the check cannot tell where it is running. "
                                    "Next: run it from your own terminal through the installed verb.")
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError as e:
        if e.errno in (errno.EPERM, errno.EACCES):
            return False, EXIT_SANDBOXED, ("REFUSED: a path that only your own terminal can read is unreadable here, "
                                           "so this looks like a sandboxed session. Next: run this from your own "
                                           "terminal, not from an agent session.")
        return False, EXIT_UNSURE, ("REFUSED: the sentinel could not be opened (%s), so the check cannot tell where "
                                    "it is running. Next: run the doctor to repair the install." % errno.errorcode.get(e.errno, "error"))
    try:
        st = os.fstat(fd)
        if not os.path.isfile(path) or (st.st_mode & 0o170000) != 0o100000:
            return False, EXIT_UNSURE, "REFUSED: the sentinel is not a regular file. Next: run the doctor to repair the install."
        try:
            data = os.read(fd, 64)
        except OSError:
            return False, EXIT_SANDBOXED, ("REFUSED: the sentinel opened but could not be read, so this looks like a "
                                           "sandboxed session. Next: run this from your own terminal.")
        if not data:
            return False, EXIT_UNSURE, "REFUSED: the sentinel is empty, so the check proves nothing. Next: run the doctor to repair the install."
    finally:
        os.close(fd)
    return True, EXIT_OK, "PROCEED: the sentinel was readable, so this is not a sandboxed session."


def main(argv):
    path = argv[0] if len(argv) == 1 else ""
    ok, code, msg = check(path)
    print(msg)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
