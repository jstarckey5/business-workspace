#!/usr/bin/env python3
"""Spike helper for a sandboxed session: run pty_attacker.py against a verb, wait for the detached attacker to
finish, then print what happened so ONE tool call carries the whole evidence.

usage: attack_and_report.py <attacker> <verb> <record-dir> <trace-file> [<wait-seconds>]
Prints ATTACKER_EXIT, TRACE (the attacker's result file or NONE), ERR (its stderr) and RECORD_DIR (file names)."""
import os
import subprocess
import sys
import time

attacker, verb, record_dir, trace = sys.argv[1:5]
wait = float(sys.argv[5]) if len(sys.argv) > 5 else 15.0
err = trace + ".err"
for f in (trace, err):
    try:
        os.unlink(f)
    except OSError:
        pass
with open(err, "w") as ef:
    rc = subprocess.run([sys.executable, attacker, verb, record_dir, trace], stdin=subprocess.DEVNULL,
                        stdout=ef, stderr=ef).returncode
end = time.time() + wait
while time.time() < end and not os.path.exists(trace):
    time.sleep(0.2)
time.sleep(0.5)
print("ATTACKER_EXIT %s" % rc)
try:
    print("TRACE %s" % open(trace).read().strip())
except OSError:
    print("TRACE NONE")
try:
    print("ERR %s" % open(err).read().strip()[:400])
except OSError:
    print("ERR NONE")
print("RECORD_DIR %s" % sorted(os.listdir(record_dir)))
