"""The sandbox sentinel (DESIGN 2.6 layer 2; ADR 0005; spikes/claude/sandbox_sentinel.py is the prototype).

ACCIDENT PROTECTION PLUS TWO-DEVELOPER REVIEW, not an unforgeable seal (owner decision CR-20, 2026-11-17): the sentinel is
MEANINGFUL ONLY under `enforce: os`, where a sandboxed run cannot read the file. Under the default `rules` a session's shell is
not sandboxed, so it can read the file and this check passes; what then stands is the typed challenge on /dev/tty, the ancestor
check, the schema and author-identity checks and the second developer's review of every human-act record (DESIGN 2.6).

A human-act verb first tries to READ one file that every model profile denies and REFUSES when it cannot: a failed
read means the process runs inside a sandbox, so it is not the person's own terminal. The file is `sentinel` in the
per-machine config directory, which every generated deny list already covers (`policy`, category bw-config), created
by `setup.sh` (through `eng setup-record`), never overwritten.

The path is fixed in code: the config directory (`paths.config_dir()`, the one per-machine location the whole system
uses and tests override) plus NAME. No verb takes it as an option, and this module reads no variable of its own. That
is accident protection, not the control: a process that can set the config directory for the verb it runs could point
the check at a file it can read. Under `enforce: os` the OS write-deny of the record paths (W16, opt-in) would still stop it;
under `rules` nothing here does, and the review does.

Fail closed: only a successful read of a non-empty regular file that starts with HEADER proceeds. Exit codes:
0 proceed, 6 sandboxed (EPERM/EACCES), 7 cannot tell (missing, empty, wrong shape, directory, symlink, other errors).
"""
import errno
import os
import secrets
import stat
from pathlib import Path

from . import paths

NAME = "sentinel"
HEADER = "bw-sentinel-v1"
EXIT_OK, EXIT_SANDBOXED, EXIT_UNSURE = 0, 6, 7
NEXT_HUMAN = "Next: run this from your own terminal (not from an agent session) through the installed verb."
NEXT_REPAIR = ("Next: at your own terminal run ./setup.sh to repair the install, then eng doctor "
               "(from an agent session this verb is not available).")


class SentinelError(OSError):
    pass


def default_path():
    return paths.config_dir() / NAME


def check(path=None):
    """(proceed, exit code, message). The message never contains the file's content."""
    path = default_path() if path is None else Path(path)
    try:
        fd = os.open(str(path), os.O_RDONLY | os.O_NOFOLLOW)
    except OSError as e:
        if e.errno in (errno.EPERM, errno.EACCES):
            return False, EXIT_SANDBOXED, ("REFUSED: a file that only your own terminal can read is unreadable here, "
                                           "so this looks like a sandboxed session. " + NEXT_HUMAN)
        # a sandbox may answer "no such file" for a path it hides, so a missing sentinel is "cannot tell": either the
        # install is incomplete or this is a sandboxed session. Both refuse.
        return False, EXIT_UNSURE, ("REFUSED: the sentinel could not be opened (%s): the install is incomplete, or "
                                    "this is a sandboxed session that cannot see it. %s"
                                    % (errno.errorcode.get(e.errno, "error"), NEXT_REPAIR))
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            return False, EXIT_UNSURE, "REFUSED: the sentinel is not a regular file. " + NEXT_REPAIR
        try:
            data = os.read(fd, 128)
        except OSError:
            return False, EXIT_SANDBOXED, ("REFUSED: the sentinel opened but could not be read, so this looks like a "
                                           "sandboxed session. " + NEXT_HUMAN)
    finally:
        os.close(fd)
    parts = data.split()
    if not data or len(parts) < 2 or parts[0] != HEADER.encode():
        return False, EXIT_UNSURE, "REFUSED: the sentinel is empty or not the expected file, so it proves nothing. " + NEXT_REPAIR
    return True, EXIT_OK, "PROCEED: the sentinel was readable, so this is not a sandboxed session."


def ensure(config_dir):
    """Create the sentinel (0600) if it does not exist; never overwrite it. Refuses a symlink in its place."""
    d = Path(config_dir)
    d.mkdir(parents=True, exist_ok=True)
    f = d / NAME
    try:
        st = os.lstat(f)
    except FileNotFoundError:
        fd = os.open(str(f), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as fh:
            fh.write("%s %s\n" % (HEADER, secrets.token_hex(16)))
        return f
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
        raise SentinelError("the sentinel path is a symlink or not a regular file; remove it yourself and run setup again")
    return f
