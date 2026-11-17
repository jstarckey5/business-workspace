#!/usr/bin/env python3
"""Spike probe (item 10 / W20): read another process's argv and environment with sysctl KERN_PROCARGS2.

usage: procargs.py <pid> [--env-keys K1,K2]
Prints tab-separated lines (EXEC, ARGV <i>, ENV KEY=VALUE) and exits 0; on any failure prints one ERROR line and
exits 2. It reads ONE named pid only (never a census), so a probe never prints other processes' values.
Compatible with the system python3 (3.9) as well as the pinned interpreter: no new syntax, stdlib and ctypes only.
"""
import ctypes
import errno
import os
import struct
import sys

CTL_KERN = 1
KERN_ARGMAX = 8
KERN_PROCARGS2 = 49


class ProcArgsError(Exception):
    pass


def parse_procargs2(raw):
    """Parse the KERN_PROCARGS2 buffer: int argc, exec path, NUL padding, argc argv strings, then env strings."""
    if len(raw) < 6:
        raise ValueError("buffer too short")
    argc = struct.unpack("=i", raw[:4])[0]
    if argc < 0 or argc > 100000:
        raise ValueError("bad argc")
    rest = raw[4:]
    end = rest.find(b"\0")
    if end < 0:
        raise ValueError("no exec path")
    exec_path = rest[:end]
    i = end
    while i < len(rest) and rest[i:i + 1] == b"\0":
        i += 1
    parts = rest[i:].split(b"\0")
    argv = parts[:argc]
    env = []
    for p in parts[argc:]:
        if not p:
            break  # an empty string ends the environment block
        env.append(p)

    def dec(b):
        return b.decode("utf-8", "replace")

    return {"argc": argc, "exec_path": dec(exec_path), "argv": [dec(a) for a in argv], "env": [dec(e) for e in env]}


def _libc():
    lib = ctypes.CDLL(None, use_errno=True)
    lib.sysctl.argtypes = [ctypes.POINTER(ctypes.c_int), ctypes.c_uint, ctypes.c_void_p,
                           ctypes.POINTER(ctypes.c_size_t), ctypes.c_void_p, ctypes.c_size_t]
    lib.sysctl.restype = ctypes.c_int
    return lib


def read_procargs(pid):
    if sys.platform != "darwin":
        raise ProcArgsError("KERN_PROCARGS2 is a macOS interface")
    lib = _libc()
    mib2 = (ctypes.c_int * 2)(CTL_KERN, KERN_ARGMAX)
    argmax, size = ctypes.c_int(0), ctypes.c_size_t(ctypes.sizeof(ctypes.c_int))
    if lib.sysctl(mib2, 2, ctypes.byref(argmax), ctypes.byref(size), None, 0) != 0:
        raise ProcArgsError("sysctl KERN_ARGMAX failed: %s" % os.strerror(ctypes.get_errno()))
    mib = (ctypes.c_int * 3)(CTL_KERN, KERN_PROCARGS2, int(pid))
    buf = ctypes.create_string_buffer(argmax.value)
    size = ctypes.c_size_t(argmax.value)
    if lib.sysctl(mib, 3, buf, ctypes.byref(size), None, 0) != 0:
        e = ctypes.get_errno()
        name = errno.errorcode.get(e, str(e))
        raise ProcArgsError("sysctl KERN_PROCARGS2 pid %d failed: %s (%s)" % (int(pid), name, os.strerror(e)))
    try:
        return parse_procargs2(buf.raw[:size.value])
    except ValueError as e:
        raise ProcArgsError("pid %d: unparseable buffer (%s)" % (int(pid), e))


def main(argv):
    keys = None
    args = list(argv)
    if "--env-keys" in args:
        i = args.index("--env-keys")
        if i + 1 >= len(args):
            print("ERROR\tusage: procargs.py <pid> [--env-keys K1,K2]")
            return 2
        keys = set(k for k in args[i + 1].split(",") if k)
        del args[i:i + 2]
    if len(args) != 1 or not args[0].isdigit():
        print("ERROR\tusage: procargs.py <pid> [--env-keys K1,K2]")
        return 2
    try:
        info = read_procargs(int(args[0]))
    except ProcArgsError as e:
        print("ERROR\t%s" % e)
        return 2
    print("EXEC\t%s" % info["exec_path"])
    for i, a in enumerate(info["argv"]):
        print("ARGV\t%d\t%s" % (i, a))
    for e in info["env"]:
        if keys is None or e.split("=", 1)[0] in keys:
            print("ENV\t%s" % e)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
