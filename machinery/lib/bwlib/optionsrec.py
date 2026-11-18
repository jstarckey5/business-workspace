"""Record-level checks for the options and price records (spec 07b), called from `records.validate`.

The vendored schema checker has no minimum, no unique items and no map-of-strings, so those rules live here. They are the rules
that make a record itself untrustworthy (an error: the record is left out of every derived view) or a relation that is wrong
(a warning, `blocks=False`: the records stay on the board so the problem can be seen). Everything the price and options GATES
judge (symmetry, blanks, ranges, stale prices) is NOT here: a gate names what is missing instead of the record vanishing.

Messages name the file and the rule, never the record's values (they may be client text).
"""
import re

from . import records

QUOTE_WORD_CAP = records.QUOTE_WORD_CAP
NUMBER_FIELDS = ("low", "likely", "bad_day", "rate")


def _num_ok(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and v not in (float("inf"), float("-inf"))


def _fold(name):
    return re.sub(r"\s+", " ", str(name).strip().casefold())


def room_problems(recs, rel):
    """Problems for the room records of 07b: `recs` is {type: {id: record}}, `rel(type, id)` the record's relative path."""
    P = records.Problem
    out = []
    claims, options, costs = recs["source-claim"], recs["option"], recs["cost-line"]
    for cid, c in claims.items():
        where = rel("source-claim", cid)
        if len((c.get("quote") or "").split()) > QUOTE_WORD_CAP:
            out.append(P("error", where, "quote is over the %d-word cap" % QUOTE_WORD_CAP))
        for d in c.get("depends_on", []):
            if d not in claims:
                out.append(P("warn", where, "depends on an unknown claim", blocks=False))
    for oid, o in options.items():
        where = rel("option", oid)
        s = o["settings"]
        if not s or not all(isinstance(k, str) and k.strip() and isinstance(v, str) and v.strip() for k, v in s.items()):
            out.append(P("error", where, "settings must be a non-empty map of dimension to setting, both plain non-empty strings"))
        for ref in o.get("claims", []):
            if ref not in claims:
                out.append(P("warn", where, "cites an unknown claim", blocks=False))
        for lp in o.get("linchpins", []):
            if any(ref not in claims for ref in lp["supports"]):
                out.append(P("warn", where, "a linchpin rests on an unknown claim", blocks=False))
        ex = o.get("exclusion")
        if ex and ex.get("claim") and ex["claim"] not in claims:
            out.append(P("warn", where, "an exclusion cites an unknown claim", blocks=False))
    for xid, x in costs.items():
        where = rel("cost-line", xid)
        for f in NUMBER_FIELDS:
            if f in x and (not _num_ok(x[f]) or x[f] < 0):
                out.append(P("error", where, "%s must be a number that is not negative" % f))
        if x["option"] not in options:
            out.append(P("warn", where, "prices an unknown option", blocks=False))
        for f in ("claim", "rate_source"):
            ref = x.get(f)
            if ref and ref.startswith("sc_") and ref not in claims:
                out.append(P("warn", where, "%s names an unknown claim" % f, blocks=False))
    seen = {}
    for rid, r in recs["criteria"].items():
        where = rel("criteria", rid)
        names = [_fold(c["name"]) for c in r["criteria"]]
        if r["revision"] < 0:
            out.append(P("error", where, "the revision must not be negative"))
        if (not r["criteria"] or any(c["weight"] < 1 for c in r["criteria"]) or any(not n for n in names)
                or len(names) != len(set(names))):
            out.append(P("error", where, "criteria need at least one entry, a weight of 1 or more and a distinct name each"))
        seen.setdefault(r["revision"], []).append(rid)
    for rev, ids in seen.items():
        if len(ids) > 1:
            for rid in ids:
                out.append(P("error", rel("criteria", rid), "two criteria records have the same revision", blocks=False))
    seen = {}
    for rid, r in recs["recommendation"].items():
        where = rel("recommendation", rid)
        if r["revision"] < 0 or r["criteria_revision"] < 0:
            out.append(P("error", where, "a revision must not be negative"))
        if r["option"] not in options:
            out.append(P("warn", where, "names an unknown option", blocks=False))
        for d in r["depends_on"]:
            if d not in claims and d not in costs:
                out.append(P("warn", where, "depends on a record that does not exist", blocks=False))
        seen.setdefault(r["revision"], []).append(rid)
        if "declared_lenses" in r or "lens_answers" in r or "falsification" in r:
            if not r.get("falsification"):
                out.append(P("warn", where, "the falsification list is empty (an obligation of every playbook)"))
            answers = {la["lens"]: la["answer"] for la in r.get("lens_answers", [])}
            for lens in r.get("declared_lenses", []):
                if not answers.get(lens, "").strip():
                    out.append(P("warn", where, "a declared lens has no answer"))
            if set(answers) - set(r.get("declared_lenses", [])):
                out.append(P("warn", where, "a lens answer exists for a lens that was not declared"))
    for rev, ids in seen.items():
        if len(ids) > 1:
            for rid in ids:
                out.append(P("error", rel("recommendation", rid), "two recommendations have the same revision", blocks=False))
    return out


def pricing_problems(recs, rel):
    """The anonymous pricing history (CR-11) in a CRM container: ordered, non-negative hours. The schema already has no field
    that could hold a room id, free text or an exact date."""
    P = records.Problem
    out = []
    for pid, p in recs["pricing"].items():
        where = rel("pricing", pid)
        h = p["hours"]
        vals = [h["low"], h["likely"], h["bad_day"]] + ([p["actual_hours"]] if "actual_hours" in p else [])
        if not all(_num_ok(v) and 0 <= v <= 10000 for v in vals):
            out.append(P("error", where, "hours must be numbers from 0 to 10000"))
        elif any(v * 4 != int(v * 4) for v in vals):
            out.append(P("error", where, "hours are in quarter hours (a longer fraction could carry an identifying mark)"))
        elif not h["low"] <= h["likely"] <= h["bad_day"]:
            out.append(P("error", where, "hours must run low, likely, bad-day (low at most likely at most bad-day)"))
    return out
