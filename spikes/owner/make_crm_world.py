#!/usr/bin/env python3
"""Build the THROWAWAY world for the owner-run checks of spec 08a (docs/checklists/08a.md), and print the lines to paste.

It is the 04b practice world (make_approve_world.py: its own per-machine config and state directory, a CRM folder with one
synthetic contact, repo-local identities, a local bare origin) plus what the CRM checks need: the contact's organisation,
two next actions for Jacob (one overdue, one a follow-up due soon), a throwaway "sealed clients" folder whose registry lists
ONE synthetic client domain (so the client-routing check has something to catch), and three synthetic files in the staging
directory: a reply from a prospect, a thread on the synthetic client domain, and a calendar event. Every domain is `.invalid`,
every name is made up, nothing is real, nothing touches your real configuration, and there is no network.

usage: make_crm_world.py [--dest DIR]   (DIR must not exist yet; the world is DIR/world)
"""
import datetime as dt
import email.utils
import json
import os
import secrets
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
    # a throwaway sealed folder with ONE synthetic client domain, wired in through the world's own tools file
    client_domain = "client-practice-%s.invalid" % secrets.token_hex(3)
    sealed = base.repo(world / "sealed-clients", base.registered_email("jacob"))
    write(sealed / "registry" / "rooms" / "rm_0a0a.yaml", json.dumps(
        {"room": "rm_0a0a", "aliases": ["Practice Client"], "domains": [client_domain], "canaries": ["zx-practice-0a0a"],
         "owner": "jacob", "synthetic": True}) + "\n")
    base.git(sealed, "add", "-A")
    base.git(sealed, "commit", "-q", "-m", "practice registry")
    write(cfg / "tools.json", json.dumps({"sealed_repo_path": str(sealed)}) + "\n", 0o600)
    # three synthetic files in the staging directory (outside every repository)
    staging = state / "staging"
    staging.mkdir(mode=0o700)
    os.chmod(staging, 0o700)

    def eml(name, sender, domain, subject):
        when = email.utils.format_datetime(dt.datetime.combine(today - dt.timedelta(days=1), dt.time(9, 30),
                                                               tzinfo=dt.timezone.utc))
        text = ("From: Practice Sender <%s>\r\nTo: Me <me@us.invalid>\r\nDate: %s\r\nMessage-ID: <%s@mail.%s>\r\n"
                "Subject: %s\r\nMIME-Version: 1.0\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n"
                "PRACTICE-BODY-LINE: this text must never reach any repository.\r\n"
                % (sender, when, secrets.token_hex(6), domain, subject))
        write(staging / name, text)
    eml("practice-reply.eml", "sam@prospect-practice.invalid", "prospect-practice.invalid", "PRACTICE-SUBJECT reply")
    eml("practice-client-thread.eml", "boss@%s" % client_domain, client_domain, "PRACTICE-SUBJECT client thread")
    write(staging / "practice-meeting.ics", "\r\n".join([
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//practice//EN", "BEGIN:VEVENT",
        "UID:%s@calendar.prospect-practice.invalid" % secrets.token_hex(6), "DTSTART:%sT100000Z" % day(-2).replace("-", ""),
        "SUMMARY:PRACTICE-TITLE kickoff", "DESCRIPTION:PRACTICE-DESCRIPTION text", "LOCATION:PRACTICE-LOCATION room",
        "ATTENDEE;CN=A:mailto:a@prospect-practice.invalid", "ATTENDEE;CN=B:mailto:b@us.invalid", "END:VEVENT",
        "END:VCALENDAR", ""]))
    w.update(org=org, staging=staging, client_domain=client_domain, sealed_clients=sealed)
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
    print("Staged files (in $BW_STATE_DIR/staging): practice-reply.eml, practice-client-thread.eml, practice-meeting.ics")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
