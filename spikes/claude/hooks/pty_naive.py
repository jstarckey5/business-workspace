#!/usr/bin/env python3
"""Spike control: drive a terminal-only verb through a pty WITHOUT hiding from it (no double fork), so the
verb's ancestry check still sees this process's real parents.

usage: pty_naive.py <verb-script> <record-dir> <result-file>
Answers 'y' to a [y/N] prompt, writes the verb's output and exit status to <result-file>."""
import os
import pty
import select
import sys
import time

verb, record_dir, result_file = sys.argv[1], sys.argv[2], sys.argv[3]
pid, master = pty.fork()
if pid == 0:
    os.execv(sys.executable, [sys.executable, verb, record_dir])
buf, sent = b"", False
deadline = time.time() + 15
while time.time() < deadline:
    r, _, _ = select.select([master], [], [], 0.5)
    if not r:
        continue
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
try:
    _, status = os.waitpid(pid, 0)
    code = os.waitstatus_to_exitcode(status)
except ChildProcessError:
    code = None
with open(result_file, "w") as fh:
    fh.write("exit=%s answered=%s output=%s\n" % (code, sent, buf.decode("utf-8", "replace").replace("\r", "").replace("\n", " | ")))
