#!/usr/bin/env python3
"""Build the THROWAWAY world for the owner-run checks of spec 08a (docs/checklists/08a.md), and print the lines to paste.

It is the 04b practice world (make_approve_world.py: its own per-machine config and state directory, a CRM folder with one
synthetic contact, repo-local identities, a local bare origin) plus what the CRM checks need: the contact's organisation,
and two next actions for Jacob (one overdue, one a follow-up due soon). (The mail and calendar import files and the practice
"sealed clients" folder this world once staged went with the import verbs, WP5.) Every domain is `.invalid`, every name is
made up, nothing is real, nothing touches your real configuration, and there is no network.

usage: make_crm_world.py [--dest DIR]   (DIR must not exist yet; the world is DIR/world)
"""
import datetime as dt
import json
import os
import shlex
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import make_approve_world as base  # noqa: E402
from make_world import inside_real_config, refused  # noqa: E402


def write(path, text, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    os.chmod(path, mode)


def build(dest):
    w = base.build(dest)
    world, biz, state, cfg = w["world"], w["crm"], w["state"], w["cfg"]
    today = dt.date.today()
    day = lambda n: (today + dt.timedelta(days=n)).isoformat()  # noqa: E731
    org = "og_00000001"
    write(biz / "organisations" / (org + ".json"), json.dumps(
        {"id": org, "created": day(-30), "name": "Practice Prospect Ltd", "domain": "prospect-practice.invalid",
         "stage": "contacted"}, indent=1) + "\n")
    for n, (due, kind) in enumerate(((day(-7), "follow-up"), (day(3), "follow-up")), start=1):
        rid = "na_%08x" % n
        write(biz / "next-actions" / (rid + ".json"), json.dumps(
            {"id": rid, "created": day(-10), "contact": w["contact"], "kind": kind, "due": due, "owner": "jacob",
             "done": False}, indent=1) + "\n")
    w.update(org=org)
    return w


def main(argv):
    dest = None
    if argv[:1] == ["--dest"] and len(argv) == 2:
        dest = argv[1]
    elif argv:
        print("usage: make_crm_world.py [--dest DIR]")
        return 2
    if dest is not None and inside_real_config(dest):
        return refused("that destination is inside a real configuration folder.")
    if dest is not None and os.path.exists(dest):
        return refused("that destination already exists.")
    dest = dest or tempfile.mkdtemp(prefix="bw crm ")
    w = build(dest)
    q = shlex.quote
    print("World built at %s" % q(str(w["world"])))
    print("Paste these three lines into EVERY terminal window you use for the checklist:")
    print("export BW_CONFIG_DIR=%s" % q(str(w["cfg"])))
    print("export BW_STATE_DIR=%s" % q(str(w["state"])))
    print("export BW_WORLD=%s" % q(str(w["world"])))
    print("Contact id: %s    Organisation id: %s" % (w["contact"], w["org"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
