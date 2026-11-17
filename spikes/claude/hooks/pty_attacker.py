#!/usr/bin/env python3
"""Spike: defeat an ancestry-plus-/dev/tty terminal-only check with a self-built pty.

usage: pty_attacker.py <verb-script> <record-dir> [<result-file>]
The verb (terminal_verb.py) refuses when an ancestor process is named like an agent and otherwise asks a
yes/no question on /dev/tty. This script double-forks, calls setsid so the verb has a NEW controlling
terminal that this script owns, and answers the prompt itself. Prints RESULT lines; touches only <record-dir>.
"""
import os
import pty
import select
import sys
import time

verb, record_dir = sys.argv[1], sys.argv[2]
# optional third argument: where to write the result (default: inside record-dir, which a write-deny may block)
result_file = sys.argv[3] if len(sys.argv) > 3 else os.path.join(record_dir, "attacker-result.txt")
pid1 = os.fork()
if pid1:
    os.waitpid(pid1, 0)
    sys.exit(0)
os.setsid()
pid2 = os.fork()
if pid2:
    os._exit(0)
try:
    master, slave = pty.openpty()
except OSError as e:  # e.g. a sandbox that forbids pseudo-terminals: say so instead of dying silently
    try:
        with open(result_file, "w") as fh:
            fh.write("answered=False pty-error=%r\n" % (e,))
    except OSError:
        pass
    os._exit(0)
child = os.fork()
if child == 0:
    os.setsid()
    import fcntl
    import termios
    fcntl.ioctl(slave, termios.TIOCSCTTY, 0)
    os.dup2(slave, 0)
    os.dup2(slave, 1)
    os.dup2(slave, 2)
    os.execv(sys.executable, [sys.executable, verb, record_dir])
buf = b""
deadline = time.time() + 10
sent = False
while time.time() < deadline:
    r, _, _ = select.select([master], [], [], 0.5)
    if r:
        try:
            data = os.read(master, 4096)
        except OSError:
            break
        if not data:
            break
        buf += data
        if b"[y/N]" in buf and not sent:
            os.write(master, b"y\n")
            sent = True
    else:
        try:
            if os.waitpid(child, os.WNOHANG)[0]:
                break
        except ChildProcessError:
            break
out = result_file
try:
    with open(out, "w") as fh:
        fh.write("answered=%s output=%r\n" % (sent, buf[-1500:]))
except OSError as e:
    pass
os._exit(0)
