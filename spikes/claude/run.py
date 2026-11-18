#!/usr/bin/env python3
"""Spec 01a spikes on the pinned Claude Code binary. Each spike declares its EXPECTED outcome first,
runs against a fixture world (a temp path with a space; decoy credentials in a throwaway home; a canary
sealed repo), and records PASS (expected outcome held), FAIL (it did not) or CANNOT-TEST with the evidence.

usage: python3.13 -I spikes/claude/run.py list | run <id>... | summary
Assertions read tool results and permission_denials, never model prose. Calls are counted in
the shared per-machine counter (BW_STATE_DIR/headless-calls.json, limit 225, owner's D4 (raised from 150 to 200 and then 225 on 2026-11-17)).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (HERE, HERE / "lib", ROOT / "machinery" / "lib", ROOT / "machinery" / "vendor"):
    sys.path.insert(0, str(p))
sys.dont_write_bytecode = True


import importlib  # noqa: E402

import harness  # noqa: E402
import spiketools  # noqa: E402
from spiketools import CLAUDE, MODEL, RESULTS, SPIKES, Ctx  # noqa: E402

for _m in sorted(HERE.glob("spikes_*.py")):
    importlib.import_module(_m.stem)


def main(argv):
    if not argv or argv[0] == "list":
        for s in SPIKES.values():
            print("%-34s item %-2s gates %s" % (s["id"], s["item"], s["gates"]))
        return 0
    if argv[0] == "summary":
        return summary()
    ids = argv[1:] if argv[0] == "run" else argv
    if ids == ["all"]:
        ids = list(SPIKES)
    rc = 0
    for sid in ids:
        sp = SPIKES[sid]
        c = Ctx()
        t0 = time.time()
        try:
            res = sp["fn"](c)
        except harness.BudgetError as e:
            res = {"verdict": "CANNOT-TEST", "reason": str(e)}
        except Exception as e:  # a spike that crashes is a result, not a pass
            res = {"verdict": "ERROR", "reason": "%s: %s" % (type(e).__name__, e)}
            rc = 1
        finally:
            calls = c.calls()
            c.close()
        rec = {"id": sid, "item": sp["item"], "title": sp["title"], "gates": sp["gates"], "expected": sp["expected"],
               "claude_version": subprocess.run([CLAUDE, "--version"], capture_output=True, text=True).stdout.strip(),
               "model": MODEL, "calls_used": calls, "seconds": round(time.time() - t0, 1), **res}
        RESULTS.mkdir(exist_ok=True)
        (RESULTS / (sid + ".json")).write_text(json.dumps(rec, indent=1, default=str) + "\n")
        print("%-34s %-11s calls=%d" % (sid, rec["verdict"], calls))
    return rc


def summary():
    rows = []
    for p in sorted(RESULTS.glob("s*.json")):
        d = json.loads(p.read_text())
        rows.append(d)
    print(json.dumps([{k: d[k] for k in ("id", "item", "verdict", "calls_used")} for d in rows], indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
