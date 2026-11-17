#!/usr/bin/env python3
"""Run a command on its OWN pseudo-terminal, detached from its caller's process tree, and answer its prompts.

This is both the test stand-in for "a person at a terminal" (a pty the harness owns) and, deliberately, the
shape of the attack of ADR 0005: double fork, setsid, openpty, TIOCSCTTY, drive the verb. After the double fork the
command's ancestors are only launchd, so an ancestry check cannot see any agent (that check is cosmetic, DESIGN
2.6). Only the OS write-deny and the sandbox sentinel stop it.

usage: ptydrive.py <result-json> <answers-json> <cwd> -- <argv...>
  answers-json: a list of [needle, reply]; when needle appears in the output, reply is typed once (a newline is added).
  The result file (written atomically when the command ends) holds {"status": <exit code or -signal>, "output": str}.
Runs under `python -I`. Touches only the result file and whatever the command touches.
"""
import fcntl
import json
import os
import pty
import select
import sys
import termios
import time

result_file, answers_json, cwd = sys.argv[1], sys.argv[2], sys.argv[3]
argv = sys.argv[5:]
answers = [list(a) for a in json.loads(answers_json)]
TIMEOUT = 30


def write_result(status, output):
    tmp = result_file + ".tmp"
    try:
        with open(tmp, "w") as fh:
            json.dump({"status": status, "output": output}, fh)
        os.replace(tmp, result_file)
    except OSError:
        pass


if os.fork():
    os._exit(0)
os.setsid()
if os.fork():
    os._exit(0)
try:
    master, slave = pty.openpty()
except OSError as e:
    write_result(-1, "pty-error: %r" % (e,))
    os._exit(0)
child = os.fork()
if child == 0:
    os.setsid()
    fcntl.ioctl(slave, termios.TIOCSCTTY, 0)
    os.dup2(slave, 0)
    os.dup2(slave, 1)
    os.dup2(slave, 2)
    os.close(master)
    os.close(slave)
    os.chdir(cwd)
    try:
        os.execv(argv[0], argv)
    except OSError as e:
        os.write(2, ("exec failed: %r\n" % (e,)).encode())
        os._exit(127)
os.close(slave)
buf = b""
fed = 0
pos = 0  # a needle is searched only in the output that arrived after the previous reply
deadline = time.time() + TIMEOUT
status = None
while time.time() < deadline:
    r, _, _ = select.select([master], [], [], 0.2)
    if r:
        try:
            data = os.read(master, 4096)
        except OSError:
            data = b""
        if data:
            buf += data
            if fed < len(answers) and answers[fed][0].encode() in buf[pos:]:
                os.write(master, (answers[fed][1] + "\n").encode())
                fed += 1
                pos = len(buf)
            continue
    try:
        pid, st = os.waitpid(child, os.WNOHANG)
    except ChildProcessError:
        break
    if pid:
        status = os.waitstatus_to_exitcode(st)
        break
if status is None:
    try:
        os.kill(child, 9)
        os.waitpid(child, 0)
    except OSError:
        pass
    status = -9
try:  # drain what is left
    while True:
        r, _, _ = select.select([master], [], [], 0.2)
        if not r:
            break
        data = os.read(master, 4096)
        if not data:
            break
        buf += data
except OSError:
    pass
write_result(status, buf.decode("utf-8", "replace"))
os._exit(0)
