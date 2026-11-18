"""Claude's per-user temp tree (/tmp/claude-<uid>) is shared by every session of the user, persistent, writable and
readable by every profile, and the shell's TMPDIR cannot be moved (spike s07, ADR 0004). A room, CRM or outreach session could
leave data there for a later session, another room's included (cold review B3). Mitigation: after any such session the launcher
marks the tree dirty and PURGES it before the next launch of ANY profile (every profile has web since CR-1, so the old
"web-capable" distinction is gone). Sessions may now run together (CR-1), so the purge happens only when no other launcher session
is live: it would delete a live session's scratch files. While one is live the flag stays set and the next quiet launch purges.
Residual risk (documented): two sessions that overlap in time share the tree for that time.
"""
import os
import shutil
import stat
from pathlib import Path

FLAG = "tmp-dirty"
SEALED_OR_BPRIME = ("room", "crm", "drafting")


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


def before_launch(state_dir, profile, dirs, live_sessions, agents_running=None):
    """Purge a dirty tree when nobody else is running, then mark it dirty again for a room, CRM or outreach session.
    `live_sessions` is a callable returning the live LAUNCHER sessions, or None when it cannot tell (the process table cannot be
    read): then the purge is skipped, because a concurrent session cannot be ruled out. `agents_running` (round 3, m1) is a
    callable returning the pids of agent processes of this user that the launcher did NOT start (a plain `claude` the person
    runs shares `/tmp/claude-<uid>` too), or None when it cannot tell: any of those, or None, also skips the purge. Returns
    "purged", "marked" or None."""
    purged = False
    if is_dirty(state_dir):
        others = live_sessions()
        agents = agents_running() if agents_running is not None else []
        if others is not None and not others and agents is not None and not agents:
            purged = purge_if_dirty(state_dir, dirs)
    if profile in SEALED_OR_BPRIME:
        mark_dirty(state_dir)
        return "marked"
    return "purged" if purged else None


def running_agents():
    """Pids of agent processes (`claude`, `codex`) running for this user right now, by name and by executable identity
    (`procs`), or None when the process table cannot be read. This process is not one (the launcher has not exec'd yet)."""
    from . import procs
    try:
        tbl = procs.table()
        try:
            idents = procs.identities([pid for pid, (_pp, name) in tbl.items() if not procs.agent_name(name)])
        except OSError:
            idents = {}
        return sorted(pid for pid in procs.agent_pids(tbl, idents) if pid != os.getpid())
    except OSError:
        return None
