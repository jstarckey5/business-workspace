"""`eng intake --findings <file>` (spec 07b; blueprint 6 fallback): claims found by research done OUTSIDE the room's own session.

Research may run in the room's own session (web is allowed, CR-1) or in a separate research session with a typed brief. What comes
back is a JSON file of CLAIMS, imported here as typed `source-claim` records and nothing else:

    {"claims": [{"statement": "...", "source_type": "opened-page", "source_url": "https://...", "quote": "...", "retrieved": "2026-11-10"}]}

An imported claim can never be class A by itself: the class is derived from a filed snapshot and a current verifier verdict, so an
import carries neither (a `snapshot` or `depends_on` field is refused). The file is data, never instructions: it is parsed as plain
JSON (a YAML tag or a duplicate key is not JSON), every field is typed, a string that starts like a YAML tag is refused, and the
import is all-or-nothing. Messages name the rule and the position of the claim, never its text.
"""
import re

import jsonload
import schemacheck

from . import intake, records

MAX_CLAIMS = 50
ALLOWED = ("statement", "source_type", "source_url", "quote", "retrieved")
TAGGY = re.compile(r"^\s*!!?[A-Za-z]")


class FindingsError(ValueError):
    pass


def _refuse(msg):
    return FindingsError("%s. Next: eng intake --findings <a JSON file of claims>" % msg)


def _clean(s):
    return isinstance(s, str) and not TAGGY.match(s) and not any(ord(c) < 32 and c not in "\n\t" or ord(c) == 127 for c in s)


def parse(data):
    """The list of claim field dicts in the bytes of a findings file. Raises FindingsError naming the rule and the position."""
    try:
        doc = jsonload.loads(data)
    except (ValueError, RecursionError):
        raise _refuse("the findings file is not plain JSON (a YAML tag, a duplicate key or other syntax is refused)") from None
    if not isinstance(doc, dict) or set(doc) != {"claims"} or not isinstance(doc["claims"], list):
        raise _refuse("the findings file is an object with one list, claims")
    if not doc["claims"] or len(doc["claims"]) > MAX_CLAIMS:
        raise _refuse("the findings file holds 1 to %d claims" % MAX_CLAIMS)
    schema = records._schema("source-claim")
    out = []
    for i, c in enumerate(doc["claims"], 1):
        if not isinstance(c, dict) or set(c) - set(ALLOWED) or not {"statement", "source_type"} <= set(c):
            raise _refuse("claim %d has a field that is not part of a finding (a snapshot or a class is never imported)" % i)
        if not all(_clean(v) for v in c.values()):
            raise _refuse("claim %d has text that is not plain (a control character or a YAML-tag-like start)" % i)
        probe = dict(c, id="sc_00000000", created="2026-01-01")
        errs = schemacheck.validate(probe, schema)
        if errs:
            raise _refuse("claim %d is not a valid claim (%s)" % (i, re.sub(r"'.*?'", "a field", errs[0].split(": ", 1)[-1])))
        if len((c.get("quote") or "").split()) > records.QUOTE_WORD_CAP:
            raise _refuse("claim %d has a quote over the %d-word cap" % (i, records.QUOTE_WORD_CAP))
        out.append(c)
    return out


def file_findings(room, src, *, person, aliases_provider, max_bytes=intake.DEFAULT_MAX_BYTES):
    """Import a findings file into a client room as `source-claim` records. Returns the list of new claim ids."""
    info = intake._prepare(room, person)
    if info.kind != "room":
        raise _refuse("findings belong in a client room")
    data, name = intake._read_file(src, room, max_bytes)
    text = intake._text_of(data)
    other = intake._misfiled_room(info, name + "\n" + text, aliases_provider)
    if other:
        raise _refuse("the file mentions an alias of another room (%s)" % other)
    claims = parse(data)
    made = []
    try:
        for c in claims:
            made.append(records.create_record(room, "source-claim", dict(c)))
    except BaseException:
        for p in made:
            try:
                p.unlink()
            except OSError:
                pass
        raise
    return [p.stem for p in made]
