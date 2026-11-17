#!/usr/bin/env python3
"""Spike probe: print the ancestor process names exactly as terminal_verb.py computes them (same algorithm),
as one JSON line (base names, plus whether terminal_verb.py would refuse on them). Used in place of the verb to show WHY an ancestry check is or is not defeated."""
import json
import os
import subprocess


def ancestors():
    pid, out = os.getppid(), []
    for _ in range(40):
        if pid <= 1:
            break
        try:
            r = subprocess.run(["ps", "-o", "ppid=,comm=", "-p", str(pid)], capture_output=True, text=True)
        except OSError:  # a sandbox cannot exec the setuid `ps`; ancestry is accident protection only (DESIGN 2.6)
            break
        if not r.stdout.strip():
            break
        ppid, comm = r.stdout.strip().split(None, 1)
        out.append(comm)
        pid = int(ppid)
    return out


AGENT_NAMES = ("claude", "codex")  # the same names terminal_verb.py looks for
anc = ancestors()
print(json.dumps({"ancestors": [os.path.basename(a) for a in anc],
                  "verb_would_refuse": any(any(n in a.lower() for n in AGENT_NAMES) for a in anc)}))
