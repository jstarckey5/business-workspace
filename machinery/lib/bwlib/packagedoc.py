"""The package: a SHORT proposal the two developers sign (spec 07c; CR-12; blueprint 13; IV-A4, IV-N15; gate G7).

SOURCE: the newest `package` record (what the package playbook writes) on top of the options, cost lines and claims. It holds
the summary, the factual sentences (each with record-id tokens in `refs`), the "Our judgement" blocks, the reason when our
recommendation is not the cheapest, and the retainer terms as data. It never holds a number, a class or the conflict-of-interest
block: every figure is computed HERE from the cost lines (IV-A4), every claim class is derived (`optionsmodel`), and the conflict
block is DERIVED from the cost lines' payees (blueprint 13), so a boilerplate block cannot be written and a hand-edited one is caught.

RENDERED by the unsandboxed `eng close`, offline, into `deliverables/package/` (`proposal.md`, `proposal.html`). The renderer is
deterministic and the rendered files are the ONLY thing the signatures bind (`signoff`): gate G7 re-renders from the records and
compares the bytes with what is on disk (only the date line is read from the file), so an edited number, an edited conflict block, an
extra file or a stale copy is a G7 failure and a failed send-time check at both signatures and at the client message.

G7 (severity BLOCK: it guards the render of the package and `eng approve --pack`) passes only if: a package exists and is built on
the newest recommendation and on the CURRENT requirements, options and cost lines (CR-7: a late input makes it STALE); the options
and prices behind it pass the options-pack gate (G5P); every factual sentence cites records that exist, none of them an unchecked
claim (a claim backs a sentence only when it is class A: a filed page the verifier checked, never a session's word that "the vendor
states" something); no typed figure, internal id, compliance word or product name appears that its refs do not hold; a judgement
block exists; a recommendation that is not the cheapest has its "why" citing requirements; the retainer terms are valid; and the
rendered files are exactly what the records render. "How sure we are" and the derived conflict block are in every render.

Messages and notes are counts and rule names, never a sentence or a quote (STATUS.md is a file a session reads).
"""
import datetime as dt
import html
import os
import re
import stat
from dataclasses import dataclass, field
from pathlib import Path

from . import approvals, clock, container, dialbox, optionsgates, optionspack as OP, optionsmodel as M, rates, records, render, roomgates

SLUG = "package"
OUT_DIR = Path("deliverables") / SLUG
NAMES = ("proposal.md", "proposal.html")
TITLE = "Our proposal"
LEAD = ("This is what we recommend, what it would cost, what we earn from it and how sure we are of each thing we say. "
        "Please read it and tell us what is wrong or missing.")
FOOTER = OP.FOOTER
HORIZON_MONTHS = 12           # the "first year" total: once + 12 x monthly (a stated reading, in words in the document)
DATE_LINE = re.compile(r"^Prepared on (\d{4}-\d{2}-\d{2})\.$", re.M)
URL_OK = re.compile(r"https://[^\s?#]+\Z")
DIGIT = re.compile(r"\d")
NUMBER_WORDS = ("zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|"
                "eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|dozen|half|twice|"
                "double|triple")
SPELLED = re.compile(r"(?<![a-z])(?:%s)(?![a-z])(?:\s+[a-z-]+){0,2}\s+(?:dollars?|euros?|pounds?|percent|per cent|hours?|days?|weeks?|"
                     r"months?|years?)(?![a-z])" % NUMBER_WORDS, re.I)
COMPLIANCE = ("gdpr", "hipaa", "soc 2", "soc2", "iso 27001", "pci", "ccpa", "compliant", "compliance", "certified", "certification",
              "guarantee", "guaranteed", "legal advice", "audited")
REF_PREFIX = {"sc": "claim", "cx": "cost", "op": "option", "rq": "requirement"}
ORDER = ("sc", "cx", "rq", "op")


class PackageError(ValueError):
    pass


@dataclass
class Doc:
    date: str = ""
    currency: str = ""
    recommended: dict = field(default_factory=dict)      # the options-pack entry of the recommended option (lines, totals, rate note)
    summary: str = ""
    facts: list = field(default_factory=list)            # [(text, basis)]
    judgements: list = field(default_factory=list)       # [text]
    compare: list = field(default_factory=list)          # [(label, once-and-month first-year likely, bad day, rank text)]
    conflict: list = field(default_factory=list)         # [str]: the derived conflict-of-interest block, one paragraph per item
    earn: list = field(default_factory=list)             # [(label, we are paid text, first-year likely, first-year bad day, rank)]
    retainer: list = field(default_factory=list)
    sure: list = field(default_factory=list)
    exceptions: list = field(default_factory=list)


# ------------------------------------------------------------------------------------------------------ the model

def _valid(root):
    return OP._valid(root)


def newest(recs, key):
    return recs[max(recs, key=key)] if recs else None


def newest_package(valid):
    return newest(valid["package"], lambda i: (valid["package"][i]["revision"], valid["package"][i]["created"], i))


def newest_recommendation(valid):
    return newest(valid["recommendation"], lambda i: (valid["recommendation"][i]["revision"], valid["recommendation"][i]["created"], i))


def _first_year(totals):
    return tuple(a + HORIZON_MONTHS * b for a, b in zip(totals["once"], totals["month"]))


def ranking(costs, active):
    """[{id, once, month, hours, year, rank}] of the kept options, cheapest first by the likely first-year total (then bad-day,
    then id). Computed from the cost lines only."""
    rows = []
    for oid in active:
        t = M.option_totals(costs, oid)
        rows.append({"id": oid, "once": t["once"], "month": t["month"], "hours": t["hours"], "year": _first_year(t)})
    rows.sort(key=lambda r: (r["year"][1], r["year"][2], r["id"]))
    for r in rows:      # joint ranks: an option that costs the same as a cheaper one shares its rank (1 + the number strictly cheaper)
        r["rank"] = 1 + sum(1 for o in rows if o["year"][1] < r["year"][1])
        r["bad_rank"] = 1 + sum(1 for o in rows if o["year"][2] < r["year"][2])
    return rows


def _fmt(v, cur):
    return OP._money(v, cur)


def derive_conflict(costs, options, active, rec_id, cur, rank_why=None, reqs=None):
    """The conflict-of-interest block (blueprint 13), DERIVED from the cost lines: what we would be paid under each option, each
    option's rank by first-year cost at the likely and the bad-day figure, whether our recommendation is the cheapest and, when it is
    not, why; vendor-paid income we would receive; when we would advise against our own option; the right to take the proposal
    elsewhere. Returns (paragraphs, earn rows, compare rows)."""
    rows = ranking(costs, active)
    by = {r["id"]: r for r in rows}
    label = lambda oid: render.plain(options[oid]["label"])  # noqa: E731
    earn, compare = [], []
    for r in rows:
        us = M.totals(costs, r["id"]).get("us")
        paid = "nothing" if not us or not (any(us["once"]) or any(us["month"]) or any(us["hours"])) else "; ".join(
            x for x in (("one-off %s" % OP._num3(us["once"], cur)) if any(us["once"]) else "",
                        ("each month %s" % OP._num3(us["month"], cur)) if any(us["month"]) else "",
                        ("%s of our hours" % OP._hrs(us["hours"]).replace(" hours", "")) if any(us["hours"]) else "") if x)
        earn.append((label(r["id"]), paid))
        compare.append((label(r["id"]), OP._num3(r["year"], cur), "%d of %d" % (r["rank"], len(rows)), "%d of %d" % (r["bad_rank"], len(rows))))
    out = []
    mine = by.get(rec_id)
    if mine is None:
        return out, earn, compare
    cheapest = rows[0]
    if mine["rank"] == 1:
        out.append("What we recommend, %s, is the cheapest of the %d options on the likely figures for the first year, or shares "
                   "that place." % (label(rec_id), len(rows)))
    else:
        out.append("What we recommend, %s, is NOT the cheapest option on the likely figures for the first year: %s costs %s against %s "
                   "for ours. Our reason for recommending it anyway is below." % (label(rec_id), label(cheapest["id"]),
                                                                              _fmt(cheapest["year"][1], cur), _fmt(mine["year"][1], cur)))
        if rank_why:
            out.append("Why: %s" % render.plain(rank_why["text"]))
            wants = [render.plain(reqs[q]["statement"]) for q in rank_why["requirements"] if q in reqs]
            if wants:
                out.append("This relates to what you told us: %s" % "; ".join(wants))
    others = [r for r in rows if r["id"] != rec_id]
    if others:
        alt = others[0]
        if mine["year"][2] > alt["year"][1]:
            out.append("We would advise against our recommendation if it goes as badly as its bad-day figure, %s in the first year: "
                       "%s at its likely figure, %s, would then cost you less, and we would tell you so."
                       % (_fmt(mine["year"][2], cur), label(alt["id"]), _fmt(alt["year"][1], cur)))
        else:
            out.append("Even on a bad day our recommendation, at %s in the first year, stays below the likely figure of the cheapest "
                       "alternative, %s, at %s." % (_fmt(mine["year"][2], cur), label(alt["id"]), _fmt(alt["year"][1], cur)))
    income = [x for x in costs.values() if x.get("income_kind") and x["option"] in active]
    for x in sorted(income, key=lambda c: c["id"]):
        m = M.money(x)
        if m:
            out.append("If you choose %s, a vendor or reseller pays us, as %s income, %s%s." % (
                label(x["option"]), render.plain(x["income_kind"]), OP._num3(m[1], cur), " a month" if m[0] == "month" else ""))
    out.append("You are free to take this proposal to anyone else to carry out, and we will not stand in the way.")
    return out, earn, compare


def _basis(valid, facts, refs):
    """The plain-words basis of one factual sentence from what it cites (never an id)."""
    claims, costs = valid["source-claim"], valid["cost-line"]
    parts = []
    for ref in refs:
        pre = ref[:2]
        if pre == "sc" and ref in claims:
            c = claims[ref]
            parts.append("confirmed on the vendor's page%s" % (" on %s" % c["retrieved"] if c.get("retrieved") else ""))
        elif pre == "cx" and ref in costs:
            parts.append("backed by a source" if costs[ref].get("kind") == "claim" else "our estimate")
        elif pre == "rq":
            parts.append("from what you told us")
        elif pre == "op":
            parts.append("our description of the option")
    seen = []
    for p in parts:
        if p not in seen:
            seen.append(p)
    return "; ".join(seen)


# ----------------------------------------------------------------------------------------------- text rules

def _folded(text):
    return roomgates.fold(text)


def cited_text(valid, refs):
    """The folded words a sentence's refs hold, so a compliance word or a product name is allowed only if what it cites says it."""
    parts = []
    for ref in refs:
        pre = ref[:2]
        if pre == "sc" and ref in valid["source-claim"]:
            parts.append(valid["source-claim"][ref]["statement"])
        elif pre == "op" and ref in valid["option"]:
            o = valid["option"][ref]
            parts += [o["label"], o.get("summary", "")] + [str(v) for v in o["settings"].values()]
        elif pre == "rq" and ref in valid["requirement"]:
            parts.append(valid["requirement"][ref]["statement"])
    return _folded(" ".join(parts))


def brand_names(root):
    box = dialbox.load(root)[0]
    names = []
    if box:
        for d in box["dimensions"]:
            if d.get("brand"):
                names += [s for s in d["settings"] if _folded(s) not in ("none", "")]
    return names


def text_problems(text, exceptions, cites, brands):
    """Rule names (never the text) for one typed sentence: an internal id or term, a typed figure (a digit or a spelled number next
    to a money or time word), a compliance word or a product name the sentence's refs do not hold, a blank, a control character."""
    out = []
    if not str(text).strip():
        return ["a blank sentence"]
    out += render.jargon_problems(text, exceptions)
    f = _folded(text)
    if DIGIT.search(f) or SPELLED.search(f):
        out.append("a figure is typed into the text (every figure comes from a cost line, IV-A4: say it in words or leave it out)")
    for w in COMPLIANCE:
        if re.search(r"(?<![a-z0-9])%s(?![a-z0-9])" % re.escape(w), f) and w not in cites:
            out.append("the compliance word '%s' is not in anything the sentence cites" % w)
    for b in brands:
        if re.search(r"(?<![a-z0-9])%s(?![a-z0-9])" % re.escape(_folded(b)), f) and _folded(b) not in cites:
            out.append("a product name is not in anything the sentence cites")
    return out


# ------------------------------------------------------------------------------------------------------ G7 source

def source_problems(root, valid, digest, registry=None, approvals_list=None):
    """Why the package may not be rendered (counts and rule names). Empty: it may. Also the reasons G7 fails before the render."""
    out = []
    pkg = newest_package(valid)
    if pkg is None:
        return ["no package yet (the package playbook writes one)"]
    ctx = {"root": root, "records": valid, "requirements_digest": digest, "registry": registry,
           "approvals": approvals_list if approvals_list is not None else approvals.evaluate(root, valid["approval"])}
    v = optionsgates.view(ctx)
    base = optionsgates.pack_problems(v)
    out += ["the options and prices behind it: " + p for p in base]
    late = v.late
    if late["new_inputs"]:
        out.append("%d new input(s) since the frame, so the package is STALE until the frame is redone" % late["new_inputs"])
    elif late["frame_stale"]:
        out.append("the requirements changed since the frame, so the package is STALE")
    bf = pkg["built_from"]
    if bf["requirements_digest"] != digest or bf["options_digest"] != M.options_digest(valid["option"]) \
            or bf["cost_digest"] != M.cost_digest(valid["cost-line"]):
        out.append("the package is STALE: the requirements, the options or the cost lines changed since it was written")
    rec = valid["recommendation"].get(pkg["recommendation"])
    newest_rec = newest_recommendation(valid)
    if rec is None:
        out.append("the package names a recommendation that does not exist")
        return out
    if newest_rec is not None and newest_rec["revision"] > rec["revision"]:
        out.append("the package is built on an older recommendation than the newest one")
    if pkg["recommendation_revision"] != rec["revision"]:
        out.append("the package records another revision of its recommendation than the one it names")
    opt = valid["option"].get(rec["option"])
    if opt is None or opt.get("exclusion"):
        out.append("the recommended option does not exist or has been ruled out")
        return out
    exc = _exceptions(valid)
    brands = brand_names(root)
    claims, costs, reqs, options = valid["source-claim"], valid["cost-line"], valid["requirement"], valid["option"]
    facts = M.ClaimFacts(root, valid)
    texts = ([("summary", pkg["summary"], [])] + [("judgement", j["text"], []) for j in pkg["judgements"]])
    if not pkg["facts"]:
        out.append("no factual sentence")
    if not pkg["judgements"]:
        out.append("no 'Our judgement' block (judgement lives in labelled blocks)")
    if not pkg["summary"].strip():
        out.append("no summary")
    bad = {"norefs": 0, "unknown": 0, "weak": 0, "optonly": 0, "nourl": 0}
    for f in pkg["facts"]:
        refs = f["refs"]
        if not refs:
            bad["norefs"] += 1
            continue
        known = [r for r in refs if r in {"sc": claims, "cx": costs, "op": options, "rq": reqs}[r[:2]]]
        if len(known) != len(refs):
            bad["unknown"] += 1
        if known and all(r.startswith("op_") for r in known):
            bad["optonly"] += 1
        for r in known:
            if r.startswith("sc_"):
                if not (facts.by_id[r]["class"] == "A" and not facts.by_id[r]["unverified"]):
                    bad["weak"] += 1
                elif not URL_OK.fullmatch(str(claims[r].get("source_url", ""))):
                    bad["nourl"] += 1
        texts.append(("fact", f["text"], known))
    for key, msg in (("norefs", "%d factual sentence(s) cite no record"), ("unknown", "%d factual sentence(s) cite a record that does not exist"),
                     ("optonly", "%d factual sentence(s) cite only an option (an option is not evidence)"),
                     ("weak", "%d citation(s) of a claim that is not class A (only a page that was filed and checked can back a sentence; "
                              "recalled, second-hand and merely stated claims cannot)"),
                     ("nourl", "%d citation(s) of a claim whose source address is not a plain https address")):
        if bad[key]:
            out.append(msg % bad[key])
    bad_text = 0
    for kind, text, refs in texts:
        if text_problems(text, exc, cited_text(valid, refs), brands):
            bad_text += 1
    if bad_text:
        out.append("%d sentence(s) break a text rule (an internal term, a typed figure, a compliance word or a product name its "
                   "citations do not hold)" % bad_text)
    active = {i: o for i, o in options.items() if not o.get("exclusion")}
    rows = ranking(costs, active)
    mine = next((r for r in rows if r["id"] == rec["option"]), None)
    if mine is not None and mine["rank"] != 1:
        why = pkg.get("rank_why")
        if not why or not why["text"].strip() or not any(q in reqs for q in why["requirements"]):
            out.append("the recommendation is not the cheapest option and there is no 'why' citing a requirement")
    why = pkg.get("rank_why")
    if why and text_problems(why["text"], exc, "", brands):
        out.append("the 'why' breaks a text rule")
    ret = pkg.get("retainer")
    if ret:
        x = costs.get(ret["cost_line"])
        if x is None or x["option"] != rec["option"] or x["unit"] != "currency-per-month":
            out.append("the retainer terms must cite a monthly cost line of the recommended option")
        if any(text_problems(t, exc, "", brands) for t in ret["includes"] + ([ret["exit_note"]] if ret.get("exit_note") else [])) \
                or not ret["includes"]:
            out.append("the retainer terms break a text rule or list nothing")
    seen = set()
    return [p for p in out if not (p in seen or seen.add(p))]


def _exceptions(valid):
    fr = roomgates.latest_frame(valid["frame"])
    return list(fr.get("jargon_exceptions", [])) if fr else []


# ------------------------------------------------------------------------------------------------------ the build

def build(root, today=None, valid=None, digest=None):
    """The document model from the VALIDATED records. Assumes `source_problems` found nothing (the renderer checks first)."""
    root = Path(root)
    if valid is None:
        valid, digest = _valid(root)
    pkg = newest_package(valid)
    rec = valid["recommendation"][pkg["recommendation"]]
    try:
        band = rates.for_room(root)
    except rates.RatesError:
        band = None
    cur = (band or {}).get("currency", "")
    costs, options, reqs = valid["cost-line"], valid["option"], valid["requirement"]
    active = {i: o for i, o in options.items() if not o.get("exclusion")}
    base = OP.build(root, today)
    doc = Doc(date=today or clock.today_iso(), currency=cur, exceptions=_exceptions(valid))
    doc.recommended = next(o for o in base.options if o["id"] == rec["option"])
    doc.summary = render.plain(pkg["summary"])
    for f in pkg["facts"]:
        doc.facts.append((render.plain(f["text"]), _basis(valid, None, sorted(f["refs"], key=lambda r: (ORDER.index(r[:2]), r)))))
    doc.judgements = [render.plain(j["text"]) for j in pkg["judgements"]]
    doc.conflict, doc.earn, doc.compare = derive_conflict(costs, options, active, rec["option"], cur, pkg.get("rank_why"), reqs)
    doc.compare = [(a, b, c, d) for a, b, c, d in doc.compare]
    ret = pkg.get("retainer")
    if ret:
        x = costs[ret["cost_line"]]
        m = M.money(x)
        doc.retainer = ["Monthly fee: %s a month (low / likely / bad day), from the same cost lines as everything else here."
                        % OP._num3(m[1], cur)] + ["Included: %s" % render.plain(t) for t in ret["includes"]] \
            + (["Ending it: %s" % render.plain(ret["exit_note"])] if ret.get("exit_note") else [])
    doc.sure = _sure(root, valid, pkg, rec, cur, active)
    return doc


def _sure(root, valid, pkg, rec, cur, active):
    """"How sure we are" (IV-N15): fixed phrases per class, the ranges, what we could not load, the assumptions to confirm, price
    validity and the statement about AI. Counts and dates come from records, never from the session's text."""
    claims, costs = valid["source-claim"], valid["cost-line"]
    facts = M.ClaimFacts(root, valid)
    cited = {r for f in pkg["facts"] for r in f["refs"] if r.startswith("sc_") and r in claims}
    lines = []
    if cited:
        dates = sorted(claims[c]["retrieved"] for c in cited if claims[c].get("retrieved"))
        lines.append("%d of the facts above %s confirmed on the vendor's own page%s." % (
            len(cited), "is" if len(cited) == 1 else "are", ", checked between %s and %s" % (dates[0], dates[-1]) if dates else ""))
    mine = [x for x in costs.values() if x["option"] == rec["option"]]
    est = [x for x in mine if x.get("kind") == "estimate"]
    if mine:
        ref = sum(1 for x in est if x.get("reference_class") not in (None, "none"))
        lines.append("%d of %d cost figures for what we recommend are our own estimates: %d have earlier jobs of the same kind to "
                     "compare with and %d have none. The others are backed by a source." % (len(est), len(mine), ref, len(est) - ref))
    row = next((r for r in ranking(costs, active) if r["id"] == rec["option"]), None)
    if row:
        lines.append("For what we recommend, the likely cost in the first year is %s and a bad day would cost %s; if all goes well it is %s. "
                     "The bad-day figure is not a worst case." % (_fmt(row["year"][1], cur), _fmt(row["year"][2], cur), _fmt(row["year"][0], cur)))
    human = sum(1 for c in cited if facts.by_id[c]["human_captured"])
    lines.append("%d of the pages we relied on had to be saved by a person because they could not be loaded automatically." % human
                 if human else "Everything we relied on could be loaded and checked.")
    fr = roomgates.latest_frame(valid["frame"])
    gaps = [g for g in (fr["gaps"] if fr else []) if g["state"] == "open"]
    if gaps:
        lines.append("Things we are assuming until you tell us otherwise: " + "; ".join(
            "%s, where we assume: %s" % (render.plain(g["what"]), render.plain(g["default"])) for g in gaps))
    else:
        lines.append("There is nothing we are assuming that you have not confirmed.")
    dated = sorted(x["as_of"] for x in costs.values() if x.get("as_of") and x["option"] in active)
    if dated:
        valid_to = dt.date.fromisoformat(dated[0]) + dt.timedelta(days=M.PRICE_MAX_AGE_DAYS)
        lines.append("Prices as of %s, valid to %s." % (dated[0], valid_to.isoformat()))
    lines.append("This proposal was prepared with AI assistance and checked by two people.")
    return lines


# ------------------------------------------------------------------------------------------------------- outputs

def scan_outputs(doc):
    """Problems in the document's own text and links (the fixed text is jargon-free by construction and tested)."""
    out = []
    items = [("a judgement", doc.judgements), ("a fact", [f[0] for f in doc.facts]), ("the summary", [doc.summary]),
             ("an option", [doc.recommended.get("label", ""), doc.recommended.get("summary", "")]),
             ("the retainer", [t for t in doc.retainer if not t.startswith("Monthly fee")])]
    for name, texts in items:
        for i, t in enumerate(texts, 1):
            for p in render.jargon_problems(t, doc.exceptions):
                out.append("%s, item %d: %s" % (name, i, p))
    return out


def to_markdown(doc):
    cur = doc.currency
    o = doc.recommended
    L = ["# %s" % OP._md(TITLE), "", LEAD, "", "## What we recommend", "", "**%s**" % OP._md(o["label"]), "", "*%s*" % OP._md(o["kind"]), ""]
    if doc.summary:
        L += [OP._md(doc.summary), ""]
    L += ["| What | Who is paid | Money (low / likely / bad day) | Hours (low / likely / bad day) | Basis |", "| --- | --- | --- | --- | --- |"]
    for l in o["lines"]:
        money, hrs = OP._line_cells(l, cur)
        L.append("| %s | %s | %s | %s | %s |" % (l["what"], l["payee"], money, hrs, l["basis"] + (", income to us (%s)" % l["income"] if l["income"] else "")))
    L += ["", "One-off total: %s. Monthly total: %s. Hours in all: %s." % (
        OP._cell(o["once"], cur) if any(o["once"]) else "none", OP._cell(o["month"], cur) if any(o["month"]) else "none",
        OP._hrs(o["hours"]) if any(o["hours"]) else "none"), ""]
    if o["rate"]:
        L += [o["rate"], ""]
    if doc.facts:
        L += ["## What we found out", ""] + ["- %s (%s)" % (OP._md(t), b) for t, b in doc.facts] + [""]
    L += ["## Our judgement", ""] + ["- %s" % OP._md(j) for j in doc.judgements] + [""]
    L += ["## How the options compare", "", "Each total is the first year: the one-off costs plus twelve months of the monthly costs.", "",
          "| Option | First year, likely / bad day | Rank on the likely figure | Rank on the bad-day figure |", "| --- | --- | --- | --- |"]
    L += ["| %s | %s | %s | %s |" % (OP._md(a), b, c, d) for a, b, c, d in doc.compare]
    L += ["", "## What we earn, and what you should know about it", "",
          "| Option | What we would be paid |", "| --- | --- |"]
    L += ["| %s | %s |" % (OP._md(a), b) for a, b in doc.earn] + [""] + [OP._md(p) + "\n" for p in doc.conflict]
    if doc.retainer:
        L += ["## Keeping it running", ""] + ["- %s" % OP._md(t) for t in doc.retainer] + [""]
    L += ["## How sure we are", ""] + ["- %s" % OP._md(s) for s in doc.sure] + ["", "---", "", FOOTER, "", "Prepared on %s." % doc.date, ""]
    return "\n".join(L)


def to_html(doc):
    cur = doc.currency
    o = doc.recommended
    h = OP._h
    P = ["<!doctype html>", "<html lang=\"en\">", "<head>", "<meta charset=\"utf-8\">",
         "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">",
         "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">", "<title>%s</title>" % h(TITLE),
         "<style>%s%s</style>" % (render.CSS, "table{border-collapse:collapse;width:100%;font-size:.9rem}th,td{border:1px solid #bbb;"
                                  "padding:.35rem .5rem;text-align:left;vertical-align:top}"
                                  "@media (prefers-color-scheme:dark){th,td{border-color:#555}}"),
         "</head>", "<body>", "<main>", "<h1>%s</h1>" % h(TITLE), "<p>%s</p>" % h(LEAD), "<h2>What we recommend</h2>",
         "<p><strong>%s</strong></p>" % h(o["label"]), "<p class=\"note\"><em>%s</em></p>" % h(o["kind"])]
    if doc.summary:
        P.append("<p>%s</p>" % h(doc.summary))
    rows = []
    for l in o["lines"]:
        money, hrs = OP._line_cells(l, cur)
        rows.append((l["what"], l["payee"], money, hrs, l["basis"] + (", income to us (%s)" % l["income"] if l["income"] else "")))
    P.append(OP._table(("What", "Who is paid", "Money (low / likely / bad day)", "Hours (low / likely / bad day)", "Basis"), rows))
    P.append("<p>One-off total: %s. Monthly total: %s. Hours in all: %s.</p>" % (
        h(OP._cell(o["once"], cur) if any(o["once"]) else "none"), h(OP._cell(o["month"], cur) if any(o["month"]) else "none"),
        h(OP._hrs(o["hours"]) if any(o["hours"]) else "none")))
    if o["rate"]:
        P.append("<p>%s</p>" % h(o["rate"]))
    if doc.facts:
        P += ["<h2>What we found out</h2>", "<ul>%s</ul>" % "".join("<li>%s (%s)</li>" % (h(t), h(b)) for t, b in doc.facts)]
    P += ["<h2>Our judgement</h2>", "<ul>%s</ul>" % "".join("<li>%s</li>" % h(j) for j in doc.judgements),
          "<h2>How the options compare</h2>",
          "<p>Each total is the first year: the one-off costs plus twelve months of the monthly costs.</p>",
          OP._table(("Option", "First year, likely / bad day", "Rank on the likely figure", "Rank on the bad-day figure"), doc.compare),
          "<h2>What we earn, and what you should know about it</h2>", OP._table(("Option", "What we would be paid"), doc.earn)]
    P += ["<p>%s</p>" % h(p) for p in doc.conflict]
    if doc.retainer:
        P += ["<h2>Keeping it running</h2>", "<ul>%s</ul>" % "".join("<li>%s</li>" % h(t) for t in doc.retainer)]
    P += ["<h2>How sure we are</h2>", "<ul>%s</ul>" % "".join("<li>%s</li>" % h(s) for s in doc.sure), "<footer>", "<p>%s</p>" % h(FOOTER),
          "<p>Prepared on %s.</p>" % h(doc.date), "</footer>", "</main>", "</body>", "</html>", ""]
    return "\n".join(P)


def texts(doc):
    return {NAMES[0]: to_markdown(doc), NAMES[1]: to_html(doc)}


# --------------------------------------------------------------------------------------------------------- files

def _out_dir(root, create):
    cur = Path(os.path.realpath(root))
    for part in OUT_DIR.parts:
        cur = cur / part
        try:
            st = os.lstat(cur)
        except FileNotFoundError:
            if not create:
                return None
            os.mkdir(cur, 0o755)
            continue
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
            raise PackageError("%s must be a real folder (no symlink, no file in the way)" % OUT_DIR)
    return cur


def remove_outputs(root):
    try:
        d = _out_dir(root, create=False)
    except PackageError:
        return
    if d is None:
        return
    for name in NAMES:
        p = d / name
        try:
            st = os.lstat(p)
            if stat.S_ISREG(st.st_mode) and st.st_nlink == 1:
                os.unlink(p)
        except OSError:
            pass


@dataclass
class Result:
    written: list = field(default_factory=list)
    problems: list = field(default_factory=list)
    held_back: list = field(default_factory=list)
    skipped: str = ""
    notes: list = field(default_factory=list)


def render_room(root, today=None):
    res = Result()
    root = Path(root)
    try:
        info = container.read(root)
    except container.ContainerError as e:
        raise PackageError(str(e)) from None
    if info.kind != "room":
        raise PackageError("only a client room has a package")
    valid, digest = _valid(root)
    if not valid["package"]:
        res.skipped = "no package yet, so there is no proposal to render"
        return res
    try:
        registry = None
        from . import rooms
        try:
            registry = rooms.entry_for_room(root)
        except rooms.RoomError:
            registry = None
        held = source_problems(root, valid, digest, registry)
        if held:
            res.held_back = held
            remove_outputs(root)
            return res
        doc = build(root, today, valid, digest)
    except PackageError:
        raise
    except Exception as e:   # noqa: BLE001 (an odd record must not leave an earlier proposal looking current)
        remove_outputs(root)
        res.problems = ["the package could not be read into a document (%s)" % type(e).__name__]
        return res
    res.problems = scan_outputs(doc)
    if res.problems:
        remove_outputs(root)
        return res
    try:
        d = _out_dir(root, create=True)
        for name in NAMES:
            render._check_target(d / name)
        for name, text in texts(doc).items():
            render._write(str(d / name), text.encode("utf-8"))
            res.written.append(str(d / name))
        extra = sorted(n for n in os.listdir(d) if n not in NAMES and not n.endswith(".tmp"))
        if extra:
            res.notes.append("%d other file(s) in deliverables/package: the proposal cannot be signed while they are there" % len(extra))
    except (PackageError, render.RenderError) as e:
        res.written, res.problems = [], [str(e)]
    except OSError as e:
        res.written, res.problems = [], ["the proposal could not be written (%s)" % (e.strerror or "an operating-system error")]
    return res


def close_step(root, today=None):
    """What `eng close` runs for a room after the options pack: render the proposal and return the notes (every problem ends with
    `Next:`). Never raises: a proposal that cannot be made must not stop the person saving their work."""
    try:
        res = render_room(root, today)
    except PackageError as e:
        return ["the proposal was not rendered (%s). Next: eng doctor" % e]
    except Exception as e:   # noqa: BLE001
        return ["the proposal was not rendered (%s). Next: eng doctor" % type(e).__name__]
    notes = list(res.notes)
    if res.skipped:
        return notes
    if res.held_back:
        notes.append("the proposal was NOT rendered and any earlier copy was removed (the package gate blocks it): %s. Next: eng open "
                     "<alias> package, fix what it names, then eng close again" % "; ".join(res.held_back[:6]))
    elif res.problems:
        notes.append("the proposal was NOT rendered and any earlier copy was removed: %s. Next: fix the wording in the package, then "
                     "eng close again" % "; ".join(res.problems[:6]))
    elif res.written:
        notes.append("rendered deliverables/package (Markdown and HTML). Next: both developers read it, then each runs eng approve --pack package")
    return notes


# ------------------------------------------------------------------------------------------------ G7, send time

def rendered_problems(root, valid=None, digest=None):
    """The rendered files against what the records render RIGHT NOW: not rendered, an extra file, an edited number or block (any
    byte), or a copy made from other records. Only the date line is taken from the file."""
    d = None
    try:
        d = _out_dir(root, create=False)
    except PackageError as e:
        return [str(e)]
    if d is None or not all((d / n).is_file() for n in NAMES):
        return ["the proposal is not rendered yet (eng close renders it)"]
    try:
        names = sorted(os.listdir(d))
    except OSError:
        return ["the proposal folder cannot be read"]
    out = []
    extra = [n for n in names if n not in NAMES]
    if extra:
        out.append("%d extra file(s) in deliverables/package (only the two rendered files may be there)" % len(extra))
    try:
        for n in NAMES:
            st = os.lstat(d / n)
            if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode) or st.st_nlink > 1:
                out.append("a rendered file is a link or not a plain file")
                return out
        on_disk = {n: (d / n).read_bytes() for n in NAMES}
        m = DATE_LINE.search(on_disk[NAMES[0]].decode("utf-8", errors="replace"))
        if not m:
            return out + ["the rendered proposal has no 'Prepared on' date line"]
        if valid is None:
            valid, digest = _valid(root)
        want = {n: t.encode("utf-8") for n, t in texts(build(root, m.group(1), valid, digest)).items()}
    except (OSError, KeyError, ValueError, StopIteration) as e:
        return out + ["the proposal could not be compared with the records (%s)" % type(e).__name__]
    for n in NAMES:
        if on_disk[n] != want[n]:
            out.append("%s differs from what the records render: a number, the conflict block or any other text was edited, or "
                       "the records changed since it was rendered (change the records, not the file, then eng close)" % n)
    return out


def g7_problems(root, valid, digest, registry=None, approvals_list=None):
    src = source_problems(root, valid, digest, registry, approvals_list)
    if src:
        return src
    return rendered_problems(root, valid, digest)


def g7(ctx):
    problems = g7_problems(ctx["root"], ctx["records"], ctx["requirements_digest"], ctx.get("registry"), ctx.get("approvals"))
    if problems:
        return False, "; ".join(problems)[:400]
    return True, "the proposal equals what the records render; every sentence is sourced; the conflict block is derived"


def send_time_problems(root, slug):
    """The checks `eng approve --pack package` re-runs at EVERY signature and the client message re-runs at send time: the package
    gate (source and rendered bytes), the options-pack gate and the price age. Never trusts a stored result."""
    if slug != SLUG:
        return []
    try:
        valid, digest = _valid(root)
        from . import rooms
        try:
            registry = rooms.entry_for_room(root)
        except rooms.RoomError:
            registry = None
        out = g7_problems(root, valid, digest, registry)
        from . import attack
        out += attack.g6_problems(root, valid, digest, attack.triagers(registry))
        return out
    except Exception as e:   # noqa: BLE001 (a check that cannot run must not wave a signature through)
        return ["the send-time checks could not run (%s)" % type(e).__name__]


def gates():
    """G7, the package gate (BLOCK: it guards the render of the package and `eng approve --pack`)."""
    from .gates import CHEAP, Gate
    return [Gate("G7", "package", CHEAP, check=optionsgates._safe(g7), severity="block")]
