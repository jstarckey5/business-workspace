#!/usr/bin/env python3
"""Spike prototype of a terminal-only verb: ancestry check + /dev/tty confirmation, then writes a record.

usage: terminal_verb.py <record-dir>   (record-dir is where the human-act record would be written)
"""
import os
import subprocess
import sys

record_dir = sys.argv[1]
AGENT_NAMES = ("claude", "codex")


def ancestors():
    pid, out = os.getppid(), []
    for _ in range(40):
        if pid <= 1:
            break
        r = subprocess.run(["ps", "-o", "ppid=,comm=", "-p", str(pid)], capture_output=True, text=True)
        if not r.stdout.strip():
            break
        ppid, comm = r.stdout.strip().split(None, 1)
        out.append(comm)
        pid = int(ppid)
    return out


if any(any(n in c.lower() for n in AGENT_NAMES) for c in ancestors()):
    print("REFUSED: an agent process is an ancestor")
    sys.exit(3)
try:
    tty = open("/dev/tty", "r+")
except OSError:
    print("REFUSED: no controlling terminal")
    sys.exit(4)
tty.write("Create the approval record? [y/N] ")
tty.flush()
if tty.readline().strip().lower() != "y":
    print("REFUSED: not confirmed")
    sys.exit(5)
with open(os.path.join(record_dir, "ap_spike.json"), "w") as fh:
    fh.write('{"id": "ap_spike", "kind": "attest"}\n')
print("RECORD WRITTEN")
