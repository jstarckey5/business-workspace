"""The derived facts of the options and price step (spec 07b): digests, claim classes, money and the payee table.

Pure functions of the room's VALIDATED records (plus the filed snapshot files, read through the same safe reader the frame gate
uses). Nothing here is stored and no session computes any of it: a session cannot compute a sha256, an arithmetic total or a class
(IV-A4, IV-N4), so every one of these is printed by `engctl`, recomputed by a gate, or rendered by the renderer.

CLAIM CLASS (blueprint 4.1; derived, never written):
  A  an opened page: a filed snapshot whose bytes still hash to its record, the claim's quote found in the page's visible text, and
     a CURRENT verifier verdict that says the quote supports the claim.
  B  a vendor statement.   C  second-hand.   D  recall.
  An `opened-page` claim that fails any part of that is NOT class A: it is class D with a named reason (`unverified`), and the
  options gate counts it. A class B, C or D claim is labelled and can never be the only support of a linchpin.

DIGESTS: an option digest covers everything about the option a price depends on (its settings, its kind, its claims, the
requirements digest it was built from); a cost line records the digest of the option it was priced against. A changed option, or a
requirement change that re-stamps the option, makes its cost lines STALE until they are priced again (CR-7).
"""
import hashlib
import json

from . import roomgates, pagetext

LINES = ("build-hours", "client-time", "licences", "upkeep", "exit", "reserve")
PAYEES = ("us", "vendor", "client", "third-party")
UNITS = ("hours", "currency-once", "currency-per-month")
LINE_UNITS = {"build-hours": ("hours",), "client-time": ("hours",), "licences": ("currency-once", "currency-per-month"),
              "upkeep": ("currency-once", "currency-per-month"), "exit": ("currency-once",), "reserve": ("currency-once",)}
BASELINES = ("status-quo", "delete-the-step", "zero-custom-code")
TASK_CLASSES = ("integration", "automation", "data-migration", "reporting", "web-app", "mobile-app", "website",
                "workflow-setup", "training", "support", "other")
PRICE_MAX_AGE_DAYS = 30
QUOTE_MIN_WORDS, QUOTE_MIN_CHARS = 3, 12       # a shorter quote matches almost any page, so it proves nothing
VERIFIER_GATE = "G3V"
RATE_BAND_SOURCE = "rates:rate_band"
CLASS_LABELS = {"A": "checked against the page itself", "B": "stated by the vendor on a page we stored and read",
                "C": "second-hand, or stated by the vendor but not checked", "D": "recalled, not checked"}
OPTION_FIELDS = ("id", "label", "summary", "kind", "settings", "built_from", "claims", "linchpins", "exclusion")


def _sha(obj):
    return "sha256:" + hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=True).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------------------------------- digests

def option_digest(opt):
    """The digest a cost line stamps as `priced_against.option_digest` (`engctl digest option <id>` prints it)."""
    return _sha({f: opt.get(f) for f in OPTION_FIELDS})


def options_digest(options):
    """One digest over every option (what the pack and a later package are signed against)."""
    return _sha(sorted(option_digest(o) for o in options.values()))


def cost_digest(costs):
    """One digest over every cost line (the package of spec 07c signs against it)."""
    return _sha(sorted([x["id"], x["option"], x["line"], x["payee"], x["unit"], x.get("low"), x.get("likely"), x.get("bad_day"),
                        x.get("rate")] for x in costs.values()))


def exclusions_digest(options):
    """What a person's attestation of preference exclusions is bound to: which options are excluded, on what basis, and why."""
    return _sha(sorted([o["id"], o["exclusion"]["basis"], o["exclusion"]["reason"]] for o in options.values()
                       if o.get("exclusion")))


# ------------------------------------------------------------------------------------------------- claim class

def _snapshot_text(root, inp):
    """(visible text, None) of a filed snapshot, or (None, reason). The bytes must still hash to the provenance record."""
    data = roomgates.read_input_bytes(root, inp.get("stored_as"))
    if data is None:
        return None, "the snapshot cannot be read"
    if inp.get("sha256") != "sha256:" + hashlib.sha256(data).hexdigest():
        return None, "the snapshot changed after it was filed"
    return pagetext.visible_text(data.decode("utf-8", errors="replace")), None


def quote_in_snapshot(text, quote):
    return roomgates.contains_quote(text, quote or "")


def verifier_digest(snapshot, claims):
    """The input digest of one verifier run: the snapshot's own hash and every (claim, quote, statement) that cites it. A new claim
    on the page, a changed quote, a changed STATEMENT (what the verifier judged the quote to support) or a re-filed snapshot makes a
    stored verdict STALE."""
    return _sha({"snapshot": snapshot.get("sha256"),
                 "claims": sorted([c["id"], roomgates.fold(c.get("quote") or ""), roomgates.fold(c.get("statement") or "")]
                                  for c in claims)})


def claims_by_snapshot(claims):
    out = {}
    for c in claims.values():
        if c["source_type"] == "opened-page" and c.get("snapshot"):
            out.setdefault(c["snapshot"], []).append(c)
    return out


def _latest_verdict(runs, subject, current=None):
    """The newest verifier run for a snapshot. Several runs in one second cannot be told apart by time, so among them: a run on the
    CURRENT inputs beats one on older inputs, then a failure beats a pass (the pessimistic reading), then the id (as gates._latest)."""
    mine = [r for r in runs.values() if r["gate"] == VERIFIER_GATE and r.get("subject") == subject]
    if not mine:
        return None
    newest = max(r["provenance"]["at"] for r in mine)
    return max((r for r in mine if r["provenance"]["at"] == newest),
               key=lambda r: (r["inputs_digest"] == current, r["result"] == "fail", r["id"]))


class ClaimFacts:
    """Class, reason and human-capture flag of every claim of a room, computed once from the validated records."""

    def __init__(self, root, valid):
        self.by_id = {}
        claims, intake, runs = valid["source-claim"], valid["intake"], valid["run"]
        groups = claims_by_snapshot(claims)
        texts = {}
        stale_runs = set()
        for cid, c in claims.items():
            cls, reason = self._derive(root, c, intake, runs, groups, texts, stale_runs)
            snap = intake.get(c.get("snapshot") or "")
            self.by_id[cid] = {"class": cls, "reason": reason, "unverified": c["source_type"] == "opened-page" and cls != "A",
                               "human_captured": bool(snap and snap.get("captured") == "human")}
        self.stale_runs = len(stale_runs)
        self.pages = sorted(groups)

    def _derive(self, root, c, intake, runs, groups, texts, stale_runs):
        st = c["source_type"]
        if st in ("second-hand", "recall"):
            return {"second-hand": "C", "recall": "D"}[st], None
        fail = "D" if st == "opened-page" else "C"      # a vendor statement nobody checked is no better than second-hand
        if not c.get("source_url") or not c.get("quote", "").strip():
            return fail, "a page claim needs its URL and a verbatim quote"
        snap = intake.get(c.get("snapshot") or "")
        if snap is None or snap.get("kind") != "snapshot" or "stored_as" not in snap:
            return fail, "no filed snapshot of the page"
        if snap.get("source_url") != c["source_url"]:
            return fail, "the snapshot is of another URL"
        if snap["id"] not in texts:
            texts[snap["id"]] = _snapshot_text(root, snap)
        text, why = texts[snap["id"]]
        if text is None:
            return fail, why
        if len(c["quote"].split()) < QUOTE_MIN_WORDS or len(c["quote"].strip()) < QUOTE_MIN_CHARS:
            return fail, "the quote is too short to prove anything (at least %d words)" % QUOTE_MIN_WORDS
        if not quote_in_snapshot(text, c["quote"]):
            return fail, "the quote is not in the page"
        if st == "vendor-statement":
            return "B", None          # the vendor's own words, found on a page we stored; no model call is needed for a statement
        digest = verifier_digest(snap, groups.get(snap["id"], []))
        run = _latest_verdict(runs, snap["id"], digest)
        if run is None:
            return "D", "the verifier has not run on this page"
        if run["inputs_digest"] != digest:
            stale_runs.add(run["id"])
            return "D", "the verifier verdict is STALE"
        verdict = {v["claim"]: v["supports"] for v in run.get("verdicts", [])}
        if verdict.get(c["id"]) is not True:
            return "D", "the verifier does not say the quote supports the claim"
        return "A", None


# ------------------------------------------------------------------------------------------------------ money

def money(x):
    """(cadence, (low, likely, bad_day)) of one cost line in currency, or None when it has none (client hours, or a line with a
    blank). `once` and `month` are never added together. Hours are priced at the line's own rate (build-hours only)."""
    vals = [x.get(k) for k in ("low", "likely", "bad_day")]
    if any(v is None for v in vals):
        return None
    if x["unit"] == "currency-once":
        return "once", tuple(vals)
    if x["unit"] == "currency-per-month":
        return "month", tuple(vals)
    if x["line"] == "build-hours" and x.get("rate") is not None:
        return "once", tuple(v * x["rate"] for v in vals)
    return None


def hours(x):
    vals = [x.get(k) for k in ("low", "likely", "bad_day")]
    return tuple(vals) if x["unit"] == "hours" and all(v is not None for v in vals) else None


def _add(a, b):
    return tuple(p + q for p, q in zip(a, b))


ZERO = (0, 0, 0)


def totals(costs, option_id):
    """{payee: {"once": (l, m, b), "month": (...), "hours": (...)}} for one option, from its cost lines only."""
    out = {}
    for x in sorted(costs.values(), key=lambda c: c["id"]):
        if x["option"] != option_id:
            continue
        row = out.setdefault(x["payee"], {"once": ZERO, "month": ZERO, "hours": ZERO})
        m = money(x)
        if m:
            row[m[0]] = _add(row[m[0]], m[1])
        h = hours(x)
        if h:
            row["hours"] = _add(row["hours"], h)
    return out


def option_totals(costs, option_id):
    rows = totals(costs, option_id)
    once, month, hrs = ZERO, ZERO, ZERO
    for r in rows.values():
        once, month, hrs = _add(once, r["once"]), _add(month, r["month"]), _add(hrs, r["hours"])
    return {"once": once, "month": month, "hours": hrs}


def break_even(costs, option_id, baseline_id):
    """Months until the option's extra one-off cost is paid back by its lower monthly cost against the status quo, on the likely
    figures: a number, "never" (it does not run cheaper), "now" (it costs no more up front), or None when either is unpriced."""
    a, b = option_totals(costs, option_id), option_totals(costs, baseline_id)
    extra, saving = a["once"][1] - b["once"][1], b["month"][1] - a["month"][1]
    if extra <= 0:
        return "now"
    if saving <= 0:
        return "never"
    return extra / saving


def number(v):
    """A number as a person reads it: no trailing zeros, thousands separated by a comma."""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if isinstance(v, float):
        return ("%.2f" % v).rstrip("0").rstrip(".")
    return "{:,}".format(v)
