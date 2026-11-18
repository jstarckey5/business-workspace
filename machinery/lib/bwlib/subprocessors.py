"""Spec 07d: the subprocessor register and the client disclosure schedule, generated from `registry/subprocessors.yaml`.

`docs/SUBPROCESSORS.md` lists every outside party that can see client material (each agent vendor, the host of the private
repositories, the meeting tool, the backup location) for the operators; `render_schedule` writes the SAME facts as plain client
text, only for the parties that touch client material, with a "How sure we are" line per party (IV-N15). The facts are the
owner's to confirm: a party is `unconfirmed` until the written terms for paid client work were read (question Q-C2); the
generator never says more than the registry does.

The file is JSON content in a `.yaml` file (ADR 0001). Messages name fields and rules, never values. This module reads one file
under the repository root and (only with `--write`) writes `docs/SUBPROCESSORS.md`; it makes no network call and sends nothing:
a schedule reaches a client only as a draft a person sends (IV-A6).
"""
import datetime
import os
import re
import stat
import sys
from pathlib import Path

import jsonload
import schemacheck

from . import render

SCHEMA = Path(__file__).resolve().parents[2] / "schemas" / "subprocessors.schema.json"
REGISTRY = Path("registry") / "subprocessors.yaml"
REGISTER = Path("docs") / "SUBPROCESSORS.md"
MAX_BYTES = 64 * 1024
MAX_TEXT = 600
CLIENT_FIELDS = ("name", "service", "purpose", "sees", "where", "condition")
ADDRESS = re.compile(r"[^\s@]+@[^\s@]+")
URL_CREDENTIALS = re.compile(r"://[^/\s]*:[^/\s]*@")
USAGE = "usage: eng subprocessors --check | --write | --schedule"
NEXT_WRITE = "Next: eng subprocessors --write"


class SubprocessorsError(ValueError):
    pass


def _safe(msg):
    return re.sub(r"unexpected property '.*'", "unexpected property", msg)


def _path(raw):
    raw = raw.replace("$", "", 1).lstrip(".")
    return raw or "(top level)"


def validate(data):
    """Problems (strings that name a field and a rule, never a value) with an already-parsed document."""
    schema = jsonload.load(SCHEMA)
    out = []
    for e in schemacheck.validate(data, schema):
        where, _, rule = e.partition(": ")
        out.append("subprocessors.yaml: %s: %s" % (_path(where), _safe(rule)))
    if out:
        return out
    try:
        datetime.date.fromisoformat(data["reviewed"])
    except ValueError:
        out.append("subprocessors.yaml: reviewed: not a real date (YYYY-MM-DD)")
    if not data["parties"]:
        out.append("subprocessors.yaml: parties: at least one party is required")
    seen = {}
    for i, p in enumerate(data["parties"]):
        at = "subprocessors.yaml: parties[%d]" % i
        if p["id"] in seen:
            out.append("%s.id: duplicate id (also parties[%d])" % (at, seen[p["id"]]))
        else:
            seen[p["id"]] = i
        for field, value in p.items():
            if field in ("id", "client_material", "terms"):
                continue
            if not value.strip():
                out.append("%s.%s: must not be blank" % (at, field))
            elif len(value) > MAX_TEXT:
                out.append("%s.%s: longer than %d characters" % (at, field, MAX_TEXT))
            elif ADDRESS.search(value) or URL_CREDENTIALS.search(value):
                out.append("%s.%s: holds an address or a URL with credentials (names of parties only, no contact data)" % (at, field))
            elif any(ord(c) < 32 or ord(c) == 127 for c in value):
                out.append("%s.%s: control characters are not allowed" % (at, field))
        if p["client_material"] == "conditional" and not str(p.get("condition", "")).strip():
            out.append("%s.condition: a conditional party must say its condition" % at)
        if p["client_material"] != "conditional" and "condition" in p:
            out.append("%s.condition: only a conditional party has one" % at)
        client_facing = list(CLIENT_FIELDS) + (["terms_note"] if p["terms"] == "confirmed" else [])
        for field in client_facing:
            if isinstance(p.get(field), str) and render.jargon_problems(p[field], []):
                out.append("%s.%s: client-facing text must be plain (no internal term, id or gate name)" % (at, field))
    return out


def load(root):
    """The validated document, or a SubprocessorsError that says how to fix the registry."""
    path = Path(root) / REGISTRY
    nxt = "Next: fix registry/subprocessors.yaml (an admin change the other operator approves), then eng subprocessors --check."
    try:
        lst = os.lstat(path)
    except OSError:
        raise SubprocessorsError("registry/subprocessors.yaml is missing. %s" % nxt) from None
    if stat.S_ISLNK(lst.st_mode) or not stat.S_ISREG(lst.st_mode) or lst.st_nlink > 1 or lst.st_size > MAX_BYTES:
        raise SubprocessorsError("registry/subprocessors.yaml must be a plain file of reasonable size. %s" % nxt)
    try:
        data = jsonload.load(path)
    except (ValueError, OSError):
        raise SubprocessorsError("registry/subprocessors.yaml is not valid JSON (or has a duplicate key). %s" % nxt) from None
    problems = validate(data)
    if problems:
        raise SubprocessorsError("registry/subprocessors.yaml is invalid: %s. %s" % ("; ".join(problems), nxt))
    return data


def _sentence(text):
    t = " ".join(str(text).split())
    return t if t[-1:] in ".!?" else t + "."


def render_register(data):
    """docs/SUBPROCESSORS.md: the operators' register (generated: edit the registry, then `eng subprocessors --write`)."""
    out = ["# Subprocessors", "",
           "Generated from `registry/subprocessors.yaml` by `eng subprocessors --write`: do not edit this file by hand "
           "(`eng subprocessors --check` fails if it differs). Last reviewed: %s." % data["reviewed"], "",
           "Every outside party that can see client material, including each agent vendor. A party is **unconfirmed** until "
           "someone has read its written terms for paid client work (question Q-C2, `docs/external-questions.md`); the real-data "
           "gate (`specs/07d-real-data-gate.md`) asks the owner to confirm or accept the risk before any real client material "
           "reaches it. The client-facing version is `eng subprocessors --schedule`: it is sent to a client only as a draft a "
           "person sends.", "",
           "| Party | Service | Why we use it | What it can see | Where | Client material | Terms |",
           "|---|---|---|---|---|---|---|"]
    label = {"yes": "yes", "conditional": "conditional", "not-yet": "not yet", "no": "no"}
    for p in data["parties"]:
        cm = label[p["client_material"]]
        if p["client_material"] == "conditional":
            cm += ": " + p["condition"]
        out.append("| %s | %s | %s | %s | %s | %s | %s: %s |" % (
            p["name"], p["service"], p["purpose"], p["sees"], p["where"], cm, p["terms"], p["terms_note"]))
    out += ["", "## Rules", "",
            "- A party that is `not yet` or `no` is listed so nobody wonders; it gets no client material (an agent vendor whose "
            "room checks have not passed is not used for client rooms).",
            "- Adding a party, or changing what one can see, is an admin change to the registry that the other operator approves.",
            "- The schedule never claims more than the `terms` field: `unconfirmed` is printed to clients as \"not yet confirmed\".",
            ""]
    return "\n".join(out)


def render_schedule(data):
    """The client disclosure schedule: plain sentences, only the parties that touch client material."""
    parties = [p for p in data["parties"] if p["client_material"] in ("yes", "conditional")]
    out = ["Who may see your material", "",
           "This schedule lists the outside services that may see the material you give us while we work for you. "
           "It was last reviewed on %s." % data["reviewed"], ""]
    if not parties:
        out.append("At the moment no outside service sees your material.")
        return "\n".join(out) + "\n"
    for p in parties:
        out.append(p["name"])
        out.append("What it is: %s" % _sentence(p["service"]))
        out.append("Why we use it: %s" % _sentence(p["purpose"]))
        out.append("What it can see: %s" % _sentence(p["sees"]))
        out.append("Where it is kept: %s" % _sentence(p["where"]))
        if p["client_material"] == "conditional":
            out.append("When: %s" % _sentence(p["condition"]))
        if p["terms"] == "confirmed":
            out.append("How sure we are: confirmed. %s" % _sentence(p["terms_note"]))
        else:
            out.append("How sure we are: not yet confirmed. We have not yet checked this service's written terms for client work.")
        out.append("")
    return "\n".join(out)


def check(root):
    """Problems with the committed register (empty list = it is what the generator writes)."""
    try:
        data = load(root)
    except SubprocessorsError as e:
        return [str(e)]
    path = Path(root) / REGISTER
    try:
        have = path.read_text(encoding="utf-8")
    except OSError:
        return ["docs/SUBPROCESSORS.md is missing. %s" % NEXT_WRITE]
    if have != render_register(data):
        return ["docs/SUBPROCESSORS.md differs from what the registry generates (a hand edit, or the registry changed). %s"
                % NEXT_WRITE]
    return []


def main(argv, root):
    forms = ("--check", "--write", "--schedule")
    if len(argv) != 1 or argv[0] not in forms:
        print(USAGE, file=sys.stderr)
        return 2
    form = argv[0]
    if form == "--check":
        problems = check(root)
        for p in problems:
            print(p, file=sys.stderr)
        if not problems:
            print("subprocessors: the register matches the registry")
        return 1 if problems else 0
    try:
        data = load(root)
    except SubprocessorsError as e:
        print(str(e), file=sys.stderr)
        return 1
    if form == "--schedule":
        sys.stdout.write(render_schedule(data))
        return 0
    path = Path(root) / REGISTER
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(render_register(data), encoding="utf-8")
        os.replace(tmp, path)
    except OSError as e:
        print("subprocessors: cannot write docs/SUBPROCESSORS.md (%s). Next: check that docs/ exists and is writable" % e.__class__.__name__,
              file=sys.stderr)
        return 1
    print("subprocessors: wrote docs/SUBPROCESSORS.md")
    return 0
