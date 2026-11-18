"""The process table with parent and name, and the ancestry check (accident protection ONLY; DESIGN 2.6, ADR 0005).

Read through `sysctl` (never `ps`: it is setuid, unavailable in a sandbox, and a second format to maintain), the same
way `sessions.py` reads the table. Every decision function takes the table as an ARGUMENT, so tests inject one; there
is no environment flag and no module-level switch.

The check is cosmetic against an attacker: a process that double-forks and calls `setsid` is re-parented to launchd
and no agent is its ancestor (spike s10c). It catches the careless case, an agent that simply runs the verb. The
controls are the OS write-deny of the record paths and the sandbox sentinel.

`p_comm` (what `table()` returns) is the RESOLVED file's name, not the invoked one: a symlink `claude -> sleep` reads as
`sleep`, and an install whose real file is `.../versions/2.1.287`, or a node shim, reads as `2.1.287` or `node` (cold review,
minor 12). So `identities()` also reads each named process's executable path and argv through `KERN_PROCARGS2` and
`agent_ancestor` / `agent_pids` match on those too: the executable's name, argv[0], the resolved path, and the script an
interpreter runs (`node /opt/homebrew/bin/claude`). Residual limit, by design: a COPY of an agent binary under another name,
or a renamed wrapper, is still invisible. Only the argument vector is read; the environment block is never kept.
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
KERN_PROCARGS2 = 49
INTERPRETER = re.compile(r"(?:node|nodejs|bun|deno|ruby|perl|php|sh|bash|zsh|dash|python[0-9.]*)")
SCRIPT = re.compile(r"(?:claude|codex)(?:-code)?(?:\.(?:js|mjs|cjs))?", re.I)   # the script an interpreter runs, whole name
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


def parse_procargs2(raw):
    """(exec path, argv list) from a KERN_PROCARGS2 buffer: int argc, the exec path, NUL padding, argc argument strings, then
    the environment (never decoded or kept). ValueError on anything that does not look like one."""
    if len(raw) < 6:
        raise ValueError("buffer too short")
    (argc,) = struct.unpack_from("=i", raw, 0)
    if argc < 0 or argc > 4096:
        raise ValueError("bad argc")
    rest = raw[4:]
    end = rest.find(b"\0")
    if end < 0:
        raise ValueError("no exec path")
    exec_path = rest[:end].decode("utf-8", "replace")
    i = end
    while i < len(rest) and rest[i:i + 1] == b"\0":
        i += 1
    argv = [a.decode("utf-8", "replace") for a in rest[i:].split(b"\0")[:argc]]
    return exec_path, argv


def identities(pids, reader=None):
    """{pid: [names]}: the executable's name, argv[0]'s, the RESOLVED executable's, and (for an interpreter) the script it
    runs, for each pid whose arguments can be read (another user's process or one that has gone is simply absent). Names only."""
    reader = reader or sessions._sysctl
    out = {}
    for pid in pids:
        try:
            exec_path, argv = parse_procargs2(reader([sessions._CTL_KERN, KERN_PROCARGS2, int(pid)]))
        except (OSError, ValueError):
            continue
        names = []

        def add(path):
            base = os.path.basename(path or "")
            if base and base not in names:
                names.append(base)
        add(exec_path)
        if argv:
            add(argv[0])
        try:
            add(os.path.realpath(exec_path))
        except (OSError, ValueError):
            pass
        if len(argv) > 1 and INTERPRETER.fullmatch(os.path.basename(argv[0])) and SCRIPT.fullmatch(os.path.basename(argv[1])):
            add(argv[1])
        out[pid] = names
    return out


def _agent_by_identity(names):
    for n in names or ():
        if agent_name(n):
            return n
    return None


def agent_ancestor(tbl, pid, idents=None):
    """The name of the first ancestor that is an agent binary, else None: by its process NAME (`claude`, `claude-code` and
    `Codex Helper` match, `claudette` does not) or, when `idents` (from `identities`) is given, by any of its identities."""
    for apid, name in ancestors(tbl, pid):
        if agent_name(name):
            return name
        hit = _agent_by_identity((idents or {}).get(apid))
        if hit:
            return hit
    return None


def agent_pids(tbl, idents=None):
    """Sorted pids of every process in the table that is an agent by name or by identity."""
    return sorted(pid for pid, (_pp, name) in tbl.items() if agent_name(name) or _agent_by_identity((idents or {}).get(pid)))
