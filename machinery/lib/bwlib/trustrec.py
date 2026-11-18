"""Record-level checks for the trust records (spec 07c), called from `records.validate`: the package source, the internal call.

Rules that make a record itself untrustworthy are errors (it is left out of every derived view); a relation that is wrong is a
warning (`blocks=False`). Everything the package GATES judge (refs, classes, figures, the derived conflict block, signatures) is
NOT here: a gate names what is missing instead of the record vanishing. Messages name the file and the rule, never a value.
"""
import datetime as dt

from . import clock, records


def room_problems(recs, rel, people=None):
    P = records.Problem
    out = []
    seen = {}
    for pid, p in recs["package"].items():
        where = rel("package", pid)
        if p["revision"] < 0 or p["recommendation_revision"] < 0:
            out.append(P("error", where, "a revision must not be negative"))
        if p["recommendation"] not in recs["recommendation"]:
            out.append(P("warn", where, "names a recommendation that does not exist", blocks=False))
        seen.setdefault(p["revision"], []).append(pid)
        if "declared_lenses" in p or "lens_answers" in p or "falsification" in p:
            if not p.get("falsification"):
                out.append(P("warn", where, "the falsification list is empty (an obligation of every playbook)"))
            answers = {la["lens"]: la["answer"] for la in p.get("lens_answers", [])}
            for lens in p.get("declared_lenses", []):
                if not answers.get(lens, "").strip():
                    out.append(P("warn", where, "a declared lens has no answer"))
            if set(answers) - set(p.get("declared_lenses", [])):
                out.append(P("warn", where, "a lens answer exists for a lens that was not declared"))
    for rev, ids in seen.items():
        if len(ids) > 1:
            for pid in ids:
                out.append(P("error", rel("package", pid), "two packages have the same revision", blocks=False))
    today = clock.today()
    for cid, c in recs["internal-call"].items():
        where = rel("internal-call", cid)
        persons = [x["person"] for x in c["positions"]]
        if len(persons) != len(set(persons)):
            out.append(P("error", where, "two positions by one person (one position file per person)"))
        if people is not None and any(x not in people for x in persons):
            out.append(P("error", where, "a position is by someone who is not a registered person"))
        out_ = c.get("outcome")
        if out_:
            if out_["decided_by"] not in persons:
                out.append(P("error", where, "the outcome says who decided, and that person took no position"))
            stances = {x["stance"] for x in c["positions"]}
            if "against" in stances and out_["dissent"] == "none":
                out.append(P("error", where, "a decision over a dissent must say whether the dissent was acknowledged or "
                                             "overridden"))
        else:
            try:
                due = dt.date.fromisoformat(c["needed_by"])
            except ValueError:
                continue
            if due < today:
                out.append(P("warn", where, "the decision was needed by a date that has passed and there is no outcome yet",
                             blocks=False))
    return out
