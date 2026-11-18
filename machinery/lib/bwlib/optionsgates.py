"""The gates of the options and price step (spec 07b; DESIGN 3.5, 4.2, 8.1): G3 (research and options, ONE gate, the old G3 and G4
merged, CR-9), G5 (price) and G5P (the options pack, the one that BLOCKS what the client will see, CR-10).

All three are CHEAP: pure functions of the room's validated records, its filed snapshots and the rates file, recomputed on every
`eng status` and stored nowhere. The one stored thing the step has, the verifier's verdict on a page, is a `run` record with the
digest of its inputs: G3 counts a verdict whose inputs changed as STALE (T13b). A gate never passes because the AI said so
(IV-N4): a claim's class, every total, every digest and every staleness is computed here or in `optionsmodel`.

Severity (CR-10): G3 and G5 WARN (they name what is missing and never stop work). G5P BLOCKS the render of the options pack: a
STALE option or cost line (a late input or a changed requirement, CR-7), an unchecked claim shown as fact and every price problem.

Notes are counts and rule names, NEVER a statement, label or quote: STATUS.md is a file a session reads.
"""
import datetime as dt
import functools

from . import approvals, clock, dialbox, optionsmodel as M, rates, roomgates
from .gates import CHEAP, Gate

NOTE_MAX = 400
ATTEST_GATES = ("G3", "G5")


# ----------------------------------------------------------------------------------------------------------- view

class View:
    """Everything the three gates read, computed once per status run (cached in the gate context)."""

    def __init__(self, ctx):
        recs = ctx["records"]
        self.root = ctx["root"]
        self.options, self.costs, self.claims = recs["option"], recs["cost-line"], recs["source-claim"]
        self.criteria = recs["criteria"]
        self.digest = ctx["requirements_digest"]
        self.attested = {(a["subject"]) for a in ctx.get("approvals", []) if a["kind"] == "attest" and a["state"] == "CURRENT"}
        self.late = roomgates.late_info(recs["frame"], recs["intake"], self.digest)
        self.active = {i: o for i, o in self.options.items() if not o.get("exclusion")}
        self.facts = M.ClaimFacts(self.root, recs)
        self.box, self.box_problems, self.box_warnings = dialbox.load(self.root)
        self.box_exists = self.box is not None or bool(self.box_problems)
        try:
            self.band, self.band_error = rates.for_room(self.root), None
        except rates.RatesError as e:
            self.band, self.band_error = None, str(e)
        self.today = clock.today()
        self.option_digests = {i: M.option_digest(o) for i, o in self.options.items()}
        self.stale_options, self.stale_costs = self._stale()

    def _stale(self):
        """Options and cost lines that are STALE (CR-7): everything after a late input or a changed requirement (the frame must be
        redone first), and, per record, an option built against other requirements, a cost line priced against another option."""
        late = self.late["new_inputs"] > 0 or self.late["frame_stale"]
        opts = {i for i, o in self.options.items() if late or o["built_from"]["requirements_digest"] != self.digest}
        costs = set()
        for i, x in self.costs.items():
            o = self.options.get(x["option"])
            if o is not None and o.get("exclusion"):
                continue        # a ruled-out option is not in the pack: its prices are not shown, so they cannot be stale
            digest = (x.get("priced_against") or {}).get("option_digest")
            if late or o is None or x["option"] in opts or digest != self.option_digests[x["option"]]:
                costs.add(i)
        return opts, costs


def view(ctx):
    if "_options_view" not in ctx:
        ctx["_options_view"] = View(ctx)
    return ctx["_options_view"]


def _n(n, noun):
    """`3 option(s)`: the codebase's way of counting in a note (no verb agreement to get wrong)."""
    return "%d %s(s)" % (n, noun)


def _safe(fn):
    """A gate that cannot be computed is a FAIL that says so (the exception's type, never its text), not a traceback out of
    `eng status` (a status board that crashes on one odd record hides every other gate)."""
    @functools.wraps(fn)
    def wrapper(ctx):
        try:
            return fn(ctx)
        except Exception as e:   # noqa: BLE001 (see the docstring)
            return False, "this gate could not be computed (%s); run engctl validate" % type(e).__name__
    return wrapper


# ------------------------------------------------------------------------------------------------------------ G3

def _dialbox_problems(v):
    out = []
    if not v.box_exists and v.options:
        out.append("no dial box (options/dialbox.yaml)")
    out += list(v.box_problems)
    box = v.box
    if box is None:
        return out
    names = [d["name"] for d in box["dimensions"]]
    kept = box["kept"]
    off = 0
    for o in v.options.values():
        s = o["settings"]
        if set(s) != set(names) or any(s[k] not in next(d["settings"] for d in box["dimensions"] if d["name"] == k)
                                       for k in s if k in names) or s not in kept:
            off += 1
    if off:
        out.append("%s not one of the kept combinations of the dial box" % _n(off, "option"))
    nonbrand = [d for d in box["dimensions"] if not d.get("brand")]
    if len(nonbrand) < dialbox.MIN_DISTANCE and len(v.active) > 1:
        out.append("the dial box has fewer than %d dimensions that are not just a brand" % dialbox.MIN_DISTANCE)
    close = 0
    ids = sorted(v.active)
    for a in range(len(ids)):
        for b in range(a + 1, len(ids)):
            if dialbox.distance(v.active[ids[a]]["settings"], v.active[ids[b]]["settings"], box) < dialbox.MIN_DISTANCE:
                close += 1
    if close:
        out.append("%s of options differ on fewer than %d dimensions (a brand alone does not count)"
                   % (_n(close, "pair"), dialbox.MIN_DISTANCE))
    return out


def _exclusion_problems(v):
    out = []
    ex = [o for o in v.options.values() if o.get("exclusion")]
    no_claim = sum(1 for o in ex if o["exclusion"]["basis"] == "fact"
                   and o["exclusion"].get("claim") not in v.claims)
    if no_claim:
        out.append("%s ruled out by a fact without a claim that shows it" % _n(no_claim, "option"))
    prefs = [o for o in ex if o["exclusion"]["basis"] == "preference"]
    blank = sum(1 for o in ex if not o["exclusion"]["reason"].strip())
    if blank:
        out.append("%s ruled out with no reason" % _n(blank, "option"))
    if prefs and "G3" not in v.attested:
        out.append("%s ruled out by preference with no current attestation (eng approve --attest G3)"
                   % _n(len(prefs), "option"))
    return out


def cited_claims(v):
    """The claims a client reads about: those the kept options cite or build a linchpin on, and the claim that shows why an option was
    ruled out (it is printed in the pack, so it needs its class and a check like any other, IV-N15)."""
    ids = set()
    for o in v.active.values():
        ids.update(o.get("claims", []))
        for lp in o.get("linchpins", []):
            ids.update(lp["supports"])
    for o in v.options.values():
        if o.get("exclusion") and o["exclusion"].get("claim"):
            ids.add(o["exclusion"]["claim"])
    return {i for i in ids if i in v.claims}


def _blank_problems(v):
    """What would show as a blank in the client pack: an option with no name, a cited claim with no statement."""
    out = []
    unnamed = sum(1 for o in v.active.values() if not o["label"].strip())
    if unnamed:
        out.append("%s with no name" % _n(unnamed, "option"))
    nostatement = sum(1 for c in cited_claims(v) if not v.claims[c]["statement"].strip())
    if nostatement:
        out.append("%s cited with no statement" % _n(nostatement, "claim"))
    return out


def claim_problems(v):
    out = []
    cited = cited_claims(v)
    bad = [i for i in cited if v.facts.by_id[i]["unverified"]]
    if bad:
        reasons = {}
        for i in bad:
            reasons[v.facts.by_id[i]["reason"]] = reasons.get(v.facts.by_id[i]["reason"], 0) + 1
        out.append("%s cited as an opened page but not checked (%s)" % (
            _n(len(bad), "claim"), "; ".join("%d: %s" % (n, r) for r, n in sorted(reasons.items()))))
    if v.facts.stale_runs:
        out.append("%s STALE (the page or its claims changed)" % _n(v.facts.stale_runs, "verifier verdict"))
    weak = 0
    for o in v.active.values():
        for lp in o.get("linchpins", []):
            if not any(c in v.claims and v.facts.by_id[c]["class"] == "A" for c in lp["supports"]):
                weak += 1
    if weak:
        out.append("%s rest only on claims of class B, C or D (a linchpin needs a checked page)" % _n(weak, "linchpin"))
    return out


def _criteria_problems(v):
    out = []
    rev0 = [r for r in v.criteria.values() if r["revision"] == 0]
    if (v.options or v.costs) and not rev0:
        out.append("no criteria record (revision 0) yet")
    if rev0 and v.costs:
        first = min(x["created"] for x in v.costs.values())
        if min(r["created"] for r in rev0) > first:
            out.append("the criteria (revision 0) were written after pricing began")
    return out


def stale_problems(v):
    out = []
    if (v.options or v.costs) and v.late["new_inputs"]:
        out.append("%s since the frame, so the options and cost lines are STALE until the frame is redone"
                   % _n(v.late["new_inputs"], "new input"))
    elif (v.options or v.costs) and v.late["frame_stale"]:
        out.append("the requirements changed since the frame, so the options and cost lines are STALE")
    return out


def g3_problems(v):
    out = []
    if not v.options:
        return ["no options yet"]
    out += _dialbox_problems(v)
    out += _blank_problems(v)
    kinds = {o["kind"] for o in v.options.values()}
    missing = [k for k in M.BASELINES if k not in kinds]
    if missing:
        out.append("missing baseline option(s): %s" % ", ".join(missing))
    out += _exclusion_problems(v)
    out += claim_problems(v)
    out += _criteria_problems(v)
    out += stale_problems(v)
    n = len([i for i in v.stale_options if not (v.late["new_inputs"] or v.late["frame_stale"])])
    if n:
        out.append("%s STALE (built against other requirements)" % _n(n, "option"))
    return out


@_safe
def _g3(ctx):
    v = view(ctx)
    problems = g3_problems(v)
    if problems:
        return False, "; ".join(problems)[:NOTE_MAX]
    cited = cited_claims(v)
    human = sum(1 for c in cited if v.facts.by_id[c]["human_captured"])
    classes = {}
    for c in cited:
        k = v.facts.by_id[c]["class"]
        classes[k] = classes.get(k, 0) + 1
    note = "%s kept, claims %s" % (_n(len(v.active), "option"),
                                   ", ".join("%s %d" % kv for kv in sorted(classes.items())) or "none cited")
    if human:
        note += "; %d rest on a copy a person captured" % human
    if v.box_warnings:
        note += " (warning: %s)" % "; ".join(v.box_warnings)
    return True, note[:NOTE_MAX]


# ------------------------------------------------------------------------------------------------------------ G5

def _is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _solid(v, claim_id):
    """A claim a PRICE may say it is backed by: a page that was opened and checked (class A) or a vendor statement (class B)."""
    f = v.facts.by_id.get(claim_id)
    return bool(f) and f["class"] in ("A", "B") and not f["unverified"]


def price_problems(v):
    out = []
    if not v.costs:
        return ["no cost lines yet"]
    unknown = sum(1 for x in v.costs.values() if x["option"] not in v.options)
    if unknown:
        out.append("%s for an option that does not exist" % _n(unknown, "cost line"))
    gaps = 0
    for oid in v.active:
        have = {x["line"] for x in v.costs.values() if x["option"] == oid}
        gaps += sum(1 for ln in M.LINES if ln not in have)
    if gaps:
        out.append("asymmetric: %s missing across the kept options (every option is priced on the same lines; put 0 where "
                   "a line costs nothing)" % _n(gaps, "line"))
    blank = unordered = unit = unlabelled = noclaim = noref = rate_missing = rate_out = no_source = 0
    stale_price = nourl = future = weak = 0
    for x in (c for c in v.costs.values() if c["option"] in v.active):
        vals = [x.get(k) for k in ("low", "likely", "bad_day")]
        if any(not _is_num(a) for a in vals):
            blank += 1
        elif not vals[0] <= vals[1] <= vals[2]:
            unordered += 1
        if x["unit"] not in M.LINE_UNITS[x["line"]]:
            unit += 1
        kind = x.get("kind")
        if kind is None or (kind == "estimate" and x.get("claim")) or (kind == "claim" and x.get("reference_class")):
            unlabelled += 1
        elif kind == "claim":
            c = v.claims.get(x.get("claim"))
            if c is None:
                noclaim += 1
            else:
                if not _solid(v, x["claim"]):
                    weak += 1
                if not c.get("source_url"):
                    nourl += 1
                if not x.get("as_of"):
                    stale_price += 1
                else:
                    age = (v.today - dt.date.fromisoformat(x["as_of"])).days
                    if age > M.PRICE_MAX_AGE_DAYS:
                        stale_price += 1
                    elif age < 0:
                        future += 1
        elif not x.get("reference_class"):
            noref += 1
        if x["line"] == "build-hours":
            src = x.get("rate_source")
            if not _is_num(x.get("rate")):
                rate_missing += 1
            elif not src:
                no_source += 1
            elif src == M.RATE_BAND_SOURCE:
                if v.band is None or not rates.within(v.band, x["rate"]):
                    rate_out += 1
            elif src not in v.claims:
                no_source += 1
            elif x["payee"] == "us" and (v.band is None or not rates.within(v.band, x["rate"])):
                rate_out += 1          # our own rate is the band's business whatever claim is cited; only a vendor's rate may differ
            elif not _solid(v, src):
                weak += 1
    for n, msg in ((blank, "%s with a blank (low, likely and bad-day are all needed)"),
                   (unordered, "%s whose range is not low, likely, bad-day in order"),
                   (unit, "%s in a unit that does not fit the line"),
                   (unlabelled, "%s not labelled as a claim or an estimate"),
                   (noclaim, "%s marked as a claim with no claim behind it"),
                   (noref, "%s that are estimates with no reference class (say none if there is none)"),
                   (weak, "%s resting on a claim that was not checked, or is only second-hand or recalled"),
                   (nourl, "%s rest on a claim with no source URL"),
                   (stale_price, "%s with a stale price (older than " + str(M.PRICE_MAX_AGE_DAYS) + " days, or undated)"),
                   (future, "%s dated in the future"),
                   (rate_missing, "%s of build hours with no rate"),
                   (no_source, "%s of build hours that cites no rate source"),
                   (rate_out, "%s of build hours at a rate outside the rate band")):
        if n:
            out.append(msg % _n(n, "cost line"))
    if any(x["line"] == "build-hours" and x.get("rate_source") == M.RATE_BAND_SOURCE for x in v.costs.values()) \
            and v.band is None:
        out.append("no valid rate band on file (%s)" % v.band_error)
    stale = len(v.stale_costs)
    if stale:
        out.append("%s STALE (priced against another version of its option, or before a late input)"
                   % _n(stale, "cost line"))
    sq = [i for i, o in v.active.items() if o["kind"] == "status-quo"]
    if not sq or all(M.option_totals(v.costs, i)["once"] == M.ZERO and M.option_totals(v.costs, i)["month"] == M.ZERO
                     for i in sq):
        out.append("the status quo is not priced, so no break-even can be shown")
    income = [x for x in v.costs.values() if x.get("income_kind")]
    if income and "G5" not in v.attested:
        out.append("%s of income (referral or resale) with no current attestation (eng approve --attest G5)"
                   % _n(len(income), "cost line"))
    return out


@_safe
def _g5(ctx):
    v = view(ctx)
    problems = price_problems(v)
    if problems:
        return False, "; ".join(problems)[:NOTE_MAX]
    return True, "%s priced on the same lines, every range and rate checked" % _n(len(v.active), "option")


# ----------------------------------------------------------------------------------------------------------- G5P

def pack_problems(ctx_or_view):
    """Why the options pack may not be shown to the client yet (CR-10: this BLOCKS). Counts and rule names only. Not here: the
    dial box shape, the baselines or the criteria (internal reasoning, G3 warns about them)."""
    v = ctx_or_view if isinstance(ctx_or_view, View) else view(ctx_or_view)
    out = []
    if not v.options:
        return []           # no pack to hold back: the renderer skips it ("no options yet"), G3 says so
    out += stale_problems(v)
    stale_options = len([i for i in v.stale_options if not (v.late["new_inputs"] or v.late["frame_stale"])])
    if stale_options:
        out.append("%s STALE (built against other requirements)" % _n(stale_options, "option"))
    out += _blank_problems(v)
    out += _exclusion_problems(v)      # a fact needs a claim that shows it; a preference renders only when a person attested it
    out += claim_problems(v)
    out += price_problems(v)
    seen = set()
    return [p for p in out if not (p in seen or seen.add(p))]


@_safe
def _g5p(ctx):
    if not view(ctx).options:
        return True, "no options pack yet"
    problems = pack_problems(ctx)
    if problems:
        return False, "the options pack is held back: " + "; ".join(problems)[:NOTE_MAX]
    return True, "every number in the options pack comes from a current cost line"


def pack_blockers(root, valid, requirements_digest, registry=None, approvals_list=None):
    """For the renderer: the reasons the options pack may not be rendered, from the room's VALIDATED records."""
    ctx = {"root": root, "records": valid, "requirements_digest": requirements_digest, "registry": registry,
           "approvals": approvals_list if approvals_list is not None else approvals.evaluate(root, valid["approval"])}
    return pack_problems(ctx)


# ------------------------------------------------------------------------------------------------------------ API

def gates():
    return [Gate("G3", "research-and-options", CHEAP, check=_g3), Gate("G5", "price", CHEAP, check=_g5),
            Gate("G5P", "options-pack", CHEAP, check=_g5p, severity="block")]


# a person's statement about preference exclusions (G3) or about income lines (G5) is bound to exactly what it is about, so a
# changed exclusion or a new income line makes it STALE (`eng approve --attest`)
def _g3_inputs(root):
    from . import records
    recs, _ = records.load_all(root, "room")
    return M.exclusions_digest(recs["option"])


def _g5_inputs(root):
    from . import records
    recs, _ = records.load_all(root, "room")
    return M._sha(sorted([x["id"], x["option"], x["income_kind"], x.get("low"), x.get("likely"), x.get("bad_day")]
                         for x in recs["cost-line"].values() if x.get("income_kind")))


# read by `approvals` ON DEMAND (never registered as an import side effect: a real `eng approve` process imports `approve`, not this
# module, so a registration done here was invisible to it and every G3 and G5 attestation was STALE on arrival)
GATE_INPUTS = {"G3": _g3_inputs, "G5": _g5_inputs}
