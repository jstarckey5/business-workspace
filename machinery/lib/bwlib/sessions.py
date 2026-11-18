"""Launcher session registry in the (model-denied) state directory, and the concurrency refusal (W20, DESIGN 2.3).

A sealed session and a web-capable session of the same user never run together: another process can read the
sealed session's argv and environment, and a web-capable one is a way out.
"""
import contextlib
import fcntl
import json
import os
import secrets
from pathlib import Path

WEB_PROFILES = ("free", "research")
SEALED_PROFILES = ("room",)


class ConflictError(Exception):
    pass


_KINFO_SIZE = 648          # sizeof(struct kinfo_proc) on macOS (arm64 and x86_64)
_PID_OFFSET = 40           # kp_proc.p_pid
_CTL_KERN, _KERN_PROC, _KERN_PROC_ALL, _KERN_PROC_PID = 1, 14, 0, 1


def _sysctl(mib):
    """Read a process list through sysctl (no `ps`: it may be unavailable, and one format is used everywhere)."""
    import ctypes
    import ctypes.util
    libc = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)
    arr = (ctypes.c_int * len(mib))(*mib)
    size = ctypes.c_size_t(0)
    if libc.sysctl(arr, len(mib), None, ctypes.byref(size), None, 0) != 0:
        raise OSError(ctypes.get_errno(), "sysctl size query failed")
    buf = ctypes.create_string_buffer(size.value + 4096)
    size = ctypes.c_size_t(len(buf))
    if libc.sysctl(arr, len(mib), buf, ctypes.byref(size), None, 0) != 0:
        raise OSError(ctypes.get_errno(), "sysctl read failed")
    return buf.raw[:size.value]


def _records(raw):
    import struct
    if len(raw) % _KINFO_SIZE != 0:
        raise OSError("unexpected process-record size")
    for i in range(0, len(raw), _KINFO_SIZE):
        rec = raw[i:i + _KINFO_SIZE]
        sec, usec = struct.unpack_from("<qi", rec, 0)
        (pid,) = struct.unpack_from("<i", rec, _PID_OFFSET)
        yield pid, "%d.%06d" % (sec, usec)


def start_of(pid):
    """The process start time as 'sec.usec' (stable for the life of the process), or None if it does not exist."""
    try:
        for p, start in _records(_sysctl([_CTL_KERN, _KERN_PROC, _KERN_PROC_PID, int(pid)])):
            if p == int(pid):
                return start
    except OSError:
        return None
    return None


def ps_table():
    """{pid: start} for every process this user may see; raises OSError if it cannot be read."""
    return {p: s for p, s in _records(_sysctl([_CTL_KERN, _KERN_PROC, _KERN_PROC_ALL, 0]))}


def _dir(state_dir):
    d = Path(state_dir) / "sessions"
    old = os.umask(0o077)
    try:
        d.mkdir(parents=True, exist_ok=True)
    finally:
        os.umask(old)
    os.chmod(d, 0o700)
    return d


def register(state_dir, profile, web, pid, start, cwd, sid=None):
    d = _dir(state_dir)
    for _ in range(50):
        s = sid or "ss_%s" % secrets.token_hex(4)
        try:
            fd = os.open(str(d / (s + ".json")), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            if sid:
                raise
            continue
        with os.fdopen(fd, "w") as fh:
            json.dump({"id": s, "profile": profile, "web": bool(web), "pid": pid, "start": start, "cwd": str(cwd)}, fh)
        return s
    raise ConflictError("could not allocate a session id")


def live(state_dir, table_fn=ps_table):
    d = Path(state_dir) / "sessions"
    if not d.is_dir():
        return []
    try:
        table = table_fn()
    except OSError:
        raise ConflictError("the process table cannot be read, so concurrent sessions cannot be ruled out. "
                            "Next: run ./machinery/bin/eng doctor") from None
    out = []
    for f in sorted(d.glob("*.json")):
        try:
            rec = json.loads(f.read_text())
            pid, start = rec["pid"], rec["start"]
        except (ValueError, KeyError, OSError):
            raise ConflictError("a launcher session file is unreadable, so concurrent sessions cannot be ruled out. "
                                "Next: run ./machinery/bin/eng doctor") from None
        if table.get(pid) == start:
            out.append(rec)
        else:
            _retire(state_dir, f)
    return out


def _retire(state_dir, f):
    """A launcher session whose process is gone and that nobody closed: keep the record (T10a: the next open writes the
    factual handoff from it) in `unclosed/`, out of the live list."""
    d = Path(state_dir) / "unclosed"
    try:
        old = os.umask(0o077)
        try:
            d.mkdir(parents=True, exist_ok=True)
        finally:
            os.umask(old)
        os.chmod(d, 0o700)
        os.replace(f, d / f.name)
    except OSError:
        try:
            f.unlink()
        except OSError:
            pass


def unclosed(state_dir):
    """[session records] of launcher sessions that ended without `eng close`, oldest name first. Never raises."""
    d = Path(state_dir) / "unclosed"
    out = []
    if not d.is_dir():
        return out
    for f in sorted(d.glob("ss_*.json")):
        try:
            rec = json.loads(f.read_text())
            if isinstance(rec, dict) and isinstance(rec.get("id"), str) and isinstance(rec.get("cwd"), str):
                out.append(rec)
        except (ValueError, OSError):
            continue
    return out


def clear_unclosed(state_dir, sid):
    try:
        (Path(state_dir) / "unclosed" / (sid + ".json")).unlink()
    except OSError:
        pass


def check_conflict(state_dir, profile, table_fn=ps_table):
    recs = live(state_dir, table_fn)
    if profile in SEALED_PROFILES and any(r["web"] for r in recs):
        raise ConflictError("a web-capable session of yours is running (%s). Next: close it first; a sealed room never "
                            "runs beside a web-capable session" % ", ".join(sorted({r["profile"] for r in recs if r["web"]})))
    if profile in WEB_PROFILES and any(r["profile"] in SEALED_PROFILES for r in recs):
        raise ConflictError("a sealed-room session is running. Next: close it before starting a web-capable session")


@contextlib.contextmanager
def locked(state_dir):
    """Serialise check-then-register so two launches cannot both pass the concurrency check (review m4)."""
    d = _dir(state_dir)
    with open(str(d / ".lock"), "w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        yield
