"""The process table with parent and name, and the ancestry check (accident protection ONLY; DESIGN 2.6, ADR 0005).

Read through `sysctl` (never `ps`: it is setuid, unavailable in a sandbox, and a second format to maintain), the same
way `sessions.py` reads the table. Every decision function takes the table as an ARGUMENT, so tests inject one; there
is no environment flag and no module-level switch.

The check is cosmetic against an attacker: a process that double-forks and calls `setsid` is re-parented to launchd
and no agent is its ancestor (spike s10c). It catches the careless case, an agent that simply runs the verb. The
controls are the OS write-deny of the record paths and the sandbox sentinel.
"""
import os
import re
import struct

from . import sessions

KINFO_SIZE = sessions._KINFO_SIZE        # sizeof(struct kinfo_proc) on macOS (arm64 and x86_64)
PID_OFFSET = sessions._PID_OFFSET        # kp_proc.p_pid
COMM_OFFSET, COMM_LEN = 243, 17          # kp_proc.p_comm (MAXCOMLEN + 1)
PPID_OFFSET = 560                        # kp_eproc.e_ppid
MAX_DEPTH = 64
AGENT_NAMES = ("claude", "codex")
_AGENT = re.compile(r"(?:%s)(?![a-z])" % "|".join(AGENT_NAMES), re.I)


def table(reader=None):
    """{pid: (ppid, process name)} for every process this user may see. Raises OSError when it cannot be read or when
    this process's own entry does not match what the kernel says (the record layout is not the one assumed)."""
    reader = reader or sessions._sysctl
    raw = reader([sessions._CTL_KERN, sessions._KERN_PROC, sessions._KERN_PROC_ALL, 0])
    if len(raw) % KINFO_SIZE != 0:
        raise OSError("unexpected process-record size")
    out = {}
    for i in range(0, len(raw), KINFO_SIZE):
        rec = raw[i:i + KINFO_SIZE]
        (pid,) = struct.unpack_from("<i", rec, PID_OFFSET)
        (ppid,) = struct.unpack_from("<i", rec, PPID_OFFSET)
        name = rec[COMM_OFFSET:COMM_OFFSET + COMM_LEN].split(b"\0", 1)[0].decode("utf-8", "replace")
        out[pid] = (ppid, name)
    mine = out.get(os.getpid())
    if mine is None or mine[0] != os.getppid():
        raise OSError("the process table does not match this process (record layout not recognised)")
    return out


def ancestors(tbl, pid):
    """[(pid, name)] of the parents of `pid`, nearest first, up to (not including) pid 1. Stops at a missing entry,
    a cycle or MAX_DEPTH."""
    out, seen = [], {pid}
    cur = tbl.get(pid)
    while cur is not None and len(out) < MAX_DEPTH:
        ppid = cur[0]
        if ppid <= 1 or ppid in seen or ppid not in tbl:
            break
        seen.add(ppid)
        out.append((ppid, tbl[ppid][1]))
        cur = tbl[ppid]
    return out


def agent_name(name):
    """True when a process NAME is an agent binary's (claude, codex), by name and never by a pinned path."""
    return bool(_AGENT.match(name or ""))


def agent_ancestor(tbl, pid):
    """The name of the first ancestor whose process NAME is an agent binary's (claude, codex), else None. Matched by
    name, never by a pinned path: `claude`, `claude-code` and `Codex Helper` match, `claudette` does not."""
    for _pid, name in ancestors(tbl, pid):
        if agent_name(name):
            return name
    return None
