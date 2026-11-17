"""Claude's per-user temp tree (/tmp/claude-<uid>) is shared by every session of the user, persistent, writable and
readable by every profile, and the shell's TMPDIR cannot be moved (spike s07, ADR 0004). A sealed or B' session could
leave data there for a later web-capable session (cold review B3). Mitigation: after any sealed or B' session the
launcher marks the tree dirty and PURGES it before the next web-capable launch. Residual risk (documented): a
web-capable session cannot start while a sealed one is live (sessions.check_conflict), so there is no overlap window.
"""
import os
import shutil
import stat
from pathlib import Path

FLAG = "tmp-dirty"
SEALED_OR_BPRIME = ("room", "crm", "drafting")
WEB_CAPABLE = ("free", "research")


class TmpGuardError(Exception):
    pass


def claude_tmp_dirs(uid=None):
    uid = os.getuid() if uid is None else uid
    return [Path("/private/tmp/claude-%d" % uid), Path("/tmp/claude-%d" % uid)]


def _rm_tree(p):
    st = os.lstat(p)
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
        os.unlink(p)
        return
    for name in os.listdir(p):
        _rm_tree(os.path.join(p, name))
    os.chmod(p, 0o700)
    os.rmdir(p)


def purge(dirs):
    seen = set()
    for d in dirs:
        d = Path(d)
        if not d.name.startswith("claude-") or not d.name[7:].isdigit():
            raise TmpGuardError("refusing to purge a directory that is not named claude-<uid>")
        if os.path.islink(d):
            raise TmpGuardError("refusing to purge a symlink: %s" % d)
        real = os.path.realpath(d)
        if real in seen or not os.path.lexists(d):
            continue
        seen.add(real)
        _rm_tree(real)


def _flag(state_dir):
    return Path(state_dir) / FLAG


def mark_dirty(state_dir):
    d = Path(state_dir)
    old = os.umask(0o077)
    try:
        d.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(_flag(d)), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        os.close(fd)
    finally:
        os.umask(old)
    os.chmod(_flag(d), 0o600)


def is_dirty(state_dir):
    return _flag(state_dir).exists()


def purge_if_dirty(state_dir, dirs):
    if not is_dirty(state_dir):
        return False
    purge(dirs)
    _flag(state_dir).unlink()
    return True
