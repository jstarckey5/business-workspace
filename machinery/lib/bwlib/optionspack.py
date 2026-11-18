"""The options pack (spec 07b; blueprint 5, 13; IV-A4, IV-N15): the client-readable document of the options and their honest prices.

Rendered from a room's validated records (the options, their cost lines, their claims, the rate band) into Markdown and HTML by the
unsandboxed `eng close`, offline: no model, no network. Every number in it is computed HERE from the cost lines (IV-A4): a person
or a session never types a figure into the pack. For each option the client sees what it is, what it costs as a low, a likely and a
bad-day figure, WHO RECEIVES the money (the derived payee table: us, the vendor, the client or a third party), what we rely on and how
sure we are of it (the class of each claim in plain words, IV-N15), and when it pays for itself against doing nothing. Options we set
aside are listed with the reason.

Rules this module keeps (every one has a test):
- The pack is held back, never softened, while the blocking gate G5P fails (CR-10): a STALE option or cost line (a late input or a
  changed requirement, CR-7), a claim shown as fact that was not checked, any price problem. A held-back pack removes an earlier copy so a
  stale one never looks current. No options: nothing is rendered ("skipped").
- No record ids, hashes, gate names or internal jargon in the document: the same closed scan as the playback (`render.jargon_problems`),
  with the frame's `jargon_exceptions`. A document that fails the scan is NOT written and an earlier copy is removed.
- Plain text only: every string is escaped, the HTML carries a `default-src 'none'` policy and no script, link, image or remote resource.
- Deterministic: the same records and date give the same bytes. Confined and symlink-refusing, as the playback.
"""
import html
import os
import re
import stat
from dataclasses import dataclass, field
from pathlib import Path

from . import clock, container, dialbox, optionsgates, optionsmodel as M, rates, records, render, roomgates

OUT_DIR = Path("deliverables") / "options-pack"
NAMES = ("options-pack.md", "options-pack.html")
TITLE = "Your options and what they would cost"
LEAD = ("These are the ways we could meet what you told us, each with an honest range of cost. Please read them and tell us what "
        "is wrong, what is missing and which one you lean towards.")
HOW = ("For every cost we show three figures: a low one (things go well), a likely one, and a bad-day one (a lot goes wrong). "
       "Amounts for hours of our work are worked out from the hours and the hourly rate shown.")
FOOTER = "Prepared with AI assistance and checked by a person."
KIND_ORDER = ("status-quo", "delete-the-step", "zero-custom-code", "off-the-shelf", "hybrid", "custom-build")
KIND_PLAIN = {"status-quo": "Keep things as they are", "delete-the-step": "Stop doing this step",
              "zero-custom-code": "Use ready-made tools only", "off-the-shelf": "Buy a ready-made product",
              "hybrid": "A mix of both", "custom-build": "Build something for you"}
LINE_PLAIN = {"build-hours": "Our work to set it up", "client-time": "Your time", "licences": "Licences and subscriptions",
              "upkeep": "Keeping it running", "exit": "Getting out of it later", "reserve": "A reserve for surprises"}
# IV-A4: a figure reaches the client only from a cost line, or from a claim that carries its class and its source. `scan` STOPS the render
# when this pattern recognises a figure typed into a label, a summary, a setting or a reason (a claim statement may hold a sourced figure).
# It is a HEURISTIC, not a proof: digits, currency symbols and codes, amounts with a unit ("45 per seat", "50 bucks") and spelled-out
# amounts ("fifty dollars", "twenty-five euros") are recognised; a figure in another shape can slip through. The control that does not
# depend on this pattern is a person reading the pack before it is sent (checklist 07b item 7).
_UNITS = (r"dollars?|euros?|pounds?|quid|bucks|cents?|percent|pct|k|grand|hours?|hrs?|days?|weeks?|months?|years?|usd|eur|gbp|cad|aud|chf"
          r"|(?:per|a|an|each|/)\s*(?:month|year|hour|day|week|seat|user|team|licen[cs]e|head|person|unit|item|employee|client|"
          r"project|site|device|mo|yr|hr)")
_WORDS = (r"zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|"
          r"nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|dozen")
FIGURE = re.compile(
    r"[$\u20ac\u00a3\u00a5]\s*\d"                                                    # a currency symbol then a digit
    r"|(?<![a-z])(?:usd|eur|gbp|cad|aud|chf|jpy|nzd)\s*\d"                            # a currency code then a digit
    r"|\d[\d,.]*\s*(?:%|" + _UNITS + r")(?![a-z])"                                    # a number then a unit
    r"|(?<![\w.])\d{3,}(?![\w])"                                                       # any number of three digits or more
    r"|\b(?:" + _WORDS + r")(?:[\s-]+(?:" + _WORDS + r"|and))*[\s-]+(?:" + _UNITS + r")(?![a-z])",   # a spelled-out amount with a unit
    re.I)
PAYEE_PLAIN = {"us": "Us", "vendor": "The vendor", "client": "You", "third-party": "Someone else"}
BASIS_PLAIN = {"fact": "Because of something we found out", "preference": "Because of a preference we agreed"}


class PackError(ValueError):
    pass


@dataclass
class Doc:
    date: str = ""
    currency: str = ""
    options: list = field(default_factory=list)     # [dict]: see build()
    excluded: list = field(default_factory=list)    # [(label, basis text, reason, (statement, class words, url) or None)]
    sure: list = field(default_factory=list)        # [str]: the "How sure we are" lines
    exceptions: list = field(default_factory=list)
    held_back: list = field(default_factory=list)


@dataclass
class Result:
    written: list = field(default_factory=list)
    problems: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    skipped: str = ""
    held_back: list = field(default_factory=list)


# ------------------------------------------------------------------------------------------------------ the model

def _valid(root):
    loaded = records.load_all(root, "room")
    problems = records.validate(root, "room", loaded=loaded)
    bad = {p.path for p in problems if p.level == "error" and p.blocks}
    valid = {t: {rid: r for rid, r in recs.items() if os.path.join(records.TYPES[t]["dir"], rid + ".json") not in bad}
             for t, recs in loaded[0].items()}
    return valid, records.digest_requirements(loaded[0]["requirement"])


def _money(v, currency):
    return "%s%s" % (M.number(v), " " + currency if currency else "")


def _order(o):
    return (KIND_ORDER.index(o["kind"]) if o["kind"] in KIND_ORDER else 99, render.plain(o["label"]).casefold(), o["id"])


def _rate_note(costs, option_id, currency):
    rs = sorted({x["rate"] for x in costs.values() if x["option"] == option_id and x["line"] == "build-hours"
                 and x.get("rate") is not None})
    if not rs:
        return ""
    return "Our hourly rate here: %s." % " and ".join("%s an hour" % _money(r, currency) for r in rs)


def build(root, today=None):
    """The document model from the room's validated records. Raises PackError for anything that is not a room."""
    root = Path(root)
    try:
        info = container.read(root)
    except container.ContainerError as e:
        raise PackError(str(e)) from None
    if info.kind != "room":
        raise PackError("only a client room has an options pack")
    valid, digest = _valid(root)
    try:
        band = rates.for_room(root)
    except rates.RatesError:
        band = None
    doc = Doc(date=today or clock.today_iso(), currency=(band or {}).get("currency", ""))
    frame = roomgates.latest_frame(valid["frame"])
    doc.exceptions = list(frame.get("jargon_exceptions", [])) if frame else []
    doc.held_back = optionsgates.pack_blockers(root, valid, digest)
    facts = M.ClaimFacts(root, valid)
    box = dialbox.load(root)[0]
    dim_order = [d["name"] for d in box["dimensions"]] if box else []
    options, costs, claims = valid["option"], valid["cost-line"], valid["source-claim"]
    baseline = next((i for i, o in sorted(options.items()) if o["kind"] == "status-quo" and not o.get("exclusion")), None)
    cited = set()
    for oid, o in sorted(options.items(), key=lambda kv: _order(kv[1])):
        ex = o.get("exclusion")
        if ex:
            backing = None
            if ex.get("claim") in claims:       # IV-N15: the claim that shows why an option was ruled out carries its class too
                c = claims[ex["claim"]]
                backing = (render.plain(c["statement"]), M.CLASS_LABELS[facts.by_id[ex["claim"]]["class"]], c.get("source_url", ""))
                cited.add(ex["claim"])
            doc.excluded.append((render.plain(o["label"]), BASIS_PLAIN[ex["basis"]], render.plain(ex["reason"]), backing))
            continue
        totals = M.totals(costs, oid)
        whole = M.option_totals(costs, oid)
        lines = []
        for x in sorted((c for c in costs.values() if c["option"] == oid), key=lambda c: (M.LINES.index(c["line"]), c["id"])):
            h, m = M.hours(x), M.money(x)
            lines.append({"what": LINE_PLAIN[x["line"]], "payee": PAYEE_PLAIN[x["payee"]],
                          "hours": h, "money": m, "income": x.get("income_kind"),
                          "basis": "backed by a source" if x.get("kind") == "claim" else "our estimate"})
        rows = []
        for payee in M.PAYEES:
            t = totals.get(payee)
            if t:
                rows.append((PAYEE_PLAIN[payee], t["once"], t["month"], t["hours"]))
        reliance = []
        behind = [ref for x in costs.values() if x["option"] == oid for ref in (x.get("claim"), x.get("rate_source"))
                  if isinstance(ref, str) and ref.startswith("sc_")]
        for cid in o.get("claims", []) + [c for lp in o.get("linchpins", []) for c in lp["supports"]] + behind:
            if cid in claims and cid not in [r[3] for r in reliance]:
                c = claims[cid]
                reliance.append((render.plain(c["statement"]), M.CLASS_LABELS[facts.by_id[cid]["class"]],
                                 c.get("source_url", ""), cid))
                cited.add(cid)
        be = M.break_even(costs, oid, baseline) if baseline and baseline != oid else None
        doc.options.append({"id": oid, "label": render.plain(o["label"]), "kind": KIND_PLAIN[o["kind"]], "summary": render.plain(o.get("summary", "")),
                            "settings": [(render.plain(k), render.plain(v)) for k, v in sorted(
                                o["settings"].items(), key=lambda kv: (dim_order.index(kv[0]) if kv[0] in dim_order else 99, kv[0]))
                                         if render.plain(v).casefold() != "none"],
                            "lines": lines, "payee_rows": rows, "once": whole["once"], "month": whole["month"],
                            "hours": whole["hours"], "rate": _rate_note(costs, oid, doc.currency), "break_even": be,
                            "reliance": reliance, "linchpins": [render.plain(lp["what"]) for lp in o.get("linchpins", [])]})
    by_class = {}
    for cid in cited:
        by_class[facts.by_id[cid]["class"]] = by_class.get(facts.by_id[cid]["class"], 0) + 1
    for k in "ABCD":
        if by_class.get(k):
            doc.sure.append("%d of the facts we rely on %s %s." % (by_class[k], "is" if by_class[k] == 1 else "are",
                                                                    M.CLASS_LABELS[k]))
    doc.sure.append("Every cost is an estimate unless it says it is backed by a source. The bad-day figure is not a worst case; "
                    "it is what a rough patch would look like.")
    return doc


def url_problem(url):
    """Why a source address may not be printed for a client (cold review, minor 13): not plain printable ASCII (a bidi override or a
    zero-width character could reorder or hide what a reader sees), or it carries an internal id or a hash (a URL is authored by a
    session that holds room secrets). Empty when it may be shown."""
    if not url:
        return ""
    if not url.startswith("https://") or not all(0x21 <= ord(c) <= 0x7e for c in url) or render.plain(url) != url:
        return "a source address is not plain printable ASCII"
    if any(rx.search(url.lower()) for rx in render.SHAPES[:4]):
        return "a source address carries an internal id or a hash"
    return ""


def scan(doc):
    """Every problem in the document's own text (the fixed text is jargon-free by construction and tested)."""
    out = []
    urls = [r[2] for o in doc.options for r in o["reliance"]] + [e[3][2] for e in doc.excluded if e[3]]
    for i, u in enumerate(urls, 1):
        if url_problem(u):
            out.append("source address %d: %s" % (i, url_problem(u)))
    groups = [("an option", [x for o in doc.options for x in
                             [o["label"], o["summary"]] + [a for kv in o["settings"] for a in kv] + o["linchpins"]
                             + [r[0] for r in o["reliance"]]]),
              ("an option set aside", [t for e in doc.excluded for t in (e[0], e[2]) + ((e[3][0],) if e[3] else ())])]
    for name, items in groups:
        for i, text in enumerate(items, 1):
            for p in render.jargon_problems(text, doc.exceptions):
                out.append("%s, item %d: %s" % (name, i, p))
    typed = [t for o in doc.options for t in [o["label"], o["summary"]] + [a for kv in o["settings"] for a in kv]]
    typed += [e[0] for e in doc.excluded] + [e[2] for e in doc.excluded]
    for i, text in enumerate(typed, 1):
        if FIGURE.search(text):
            out.append("a figure looks typed into the text of an option or a reason (item %d): every figure comes from a cost line "
                       "(IV-A4), so say it in words or put it in a cost line" % i)
    return out


# ----------------------------------------------------------------------------------------------------- outputs

def _num3(vals, cur):
    return " / ".join(_money(v, cur) for v in vals)


def _cell(vals, cur):
    return "-" if not vals or all(v == 0 for v in vals) else _num3(vals, cur)


def _hrs(vals):
    return "-" if not vals or all(v == 0 for v in vals) else " / ".join(M.number(v) for v in vals) + " hours"


def _be_text(be):
    if be is None:
        return ""
    if be == "now":
        return "It costs no more up front than keeping things as they are."
    if be == "never":
        return "On the likely figures it does not pay for itself compared with keeping things as they are."
    return "On the likely figures it pays for itself against keeping things as they are in about %s months." % M.number(round(be, 1))


def _line_cells(l, cur):
    if l["money"]:
        cadence, vals = l["money"]
        return _num3(vals, cur) + (" a month" if cadence == "month" else ""), _hrs(l["hours"]) if l["hours"] else "-"
    return "-", _hrs(l["hours"]) if l["hours"] else "-"


def _md(text):
    return render._md(text)


def _backing_text(b):
    if not b:
        return ""
    stmt, cls, url = b
    return " Based on: %s (%s%s)." % (stmt, cls, "; source: %s" % url if url else "")


def _backing_md(b):
    if not b:
        return ""
    stmt, cls, url = b
    return " Based on: %s (%s%s)." % (_md(stmt), cls, "; source: %s" % _md(url) if url else "")


def to_markdown(doc):
    cur = doc.currency
    L = ["# %s" % _md(TITLE), "", LEAD, "", HOW, ""]
    for n, o in enumerate(doc.options, 1):
        L += ["## Option %d: %s" % (n, _md(o["label"])), "", "*%s*" % _md(o["kind"]), ""]
        if o["summary"]:
            L += [_md(o["summary"]), ""]
        if o["settings"]:
            L += ["What it involves:", ""] + ["- %s: %s" % (_md(k), _md(v)) for k, v in o["settings"]] + [""]
        L += ["### What it would cost", "", "| What | Who is paid | Money (low / likely / bad day) | Hours (low / likely / bad day) | Basis |",
              "| --- | --- | --- | --- | --- |"]
        for l in o["lines"]:
            money, hrs = _line_cells(l, cur)
            L.append("| %s | %s | %s | %s | %s |" % (l["what"], l["payee"], money, hrs, l["basis"] + (", income to us (%s)" % l["income"]
                                                                                                       if l["income"] else "")))
        L += ["", "One-off total: %s. Monthly total: %s. Hours in all: %s." % (
            _cell(o["once"], cur) if any(o["once"]) else "none", _cell(o["month"], cur) if any(o["month"]) else "none",
            _hrs(o["hours"]) if any(o["hours"]) else "none"), ""]
        if o["rate"]:
            L += [o["rate"], ""]
        if o["payee_rows"]:
            L += ["Who receives the money:", "", "| Who | One-off | Each month | Hours |", "| --- | --- | --- | --- |"]
            for who, once, month, hrs in o["payee_rows"]:
                L.append("| %s | %s | %s | %s |" % (who, _cell(once, cur), _cell(month, cur), _hrs(hrs)))
            L.append("")
        if _be_text(o["break_even"]):
            L += [_be_text(o["break_even"]), ""]
        if o["reliance"]:
            L += ["What we are relying on:", ""]
            for stmt, cls, url, _cid in o["reliance"]:
                L.append("- %s (%s%s)" % (_md(stmt), cls, "; source: %s" % _md(url) if url else ""))
            L.append("")
    if doc.excluded:
        L += ["## Options we set aside", ""] + ["- %s. %s: %s%s" % (_md(lab), basis, _md(reason), _backing_md(b))
                                               for lab, basis, reason, b in doc.excluded] + [""]
    L += ["## How sure we are", ""] + ["- %s" % s for s in doc.sure] + ["", "---", "", FOOTER, "", "Prepared on %s." % doc.date, ""]
    return "\n".join(L)


def _h(text):
    return html.escape(str(text), quote=True)


def _table(head, rows):
    th = "".join("<th scope=\"col\">%s</th>" % _h(c) for c in head)
    body = "\n".join("<tr>%s</tr>" % "".join("<td>%s</td>" % _h(c) for c in r) for r in rows)
    return "<table>\n<thead><tr>%s</tr></thead>\n<tbody>\n%s\n</tbody>\n</table>" % (th, body)


def to_html(doc):
    cur = doc.currency
    parts = ["<!doctype html>", "<html lang=\"en\">", "<head>", "<meta charset=\"utf-8\">",
             "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">",
             "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">", "<title>%s</title>" % _h(TITLE),
             "<style>%s%s</style>" % (render.CSS, "table{border-collapse:collapse;width:100%;font-size:.9rem}th,td{border:1px solid "
                                      "#bbb;padding:.35rem .5rem;text-align:left;vertical-align:top}"
                                      "@media (prefers-color-scheme:dark){th,td{border-color:#555}}"),
             "</head>", "<body>", "<main>", "<h1>%s</h1>" % _h(TITLE), "<p>%s</p>" % _h(LEAD), "<p>%s</p>" % _h(HOW)]
    for n, o in enumerate(doc.options, 1):
        parts += ["<h2>Option %d: %s</h2>" % (n, _h(o["label"])), "<p class=\"note\"><em>%s</em></p>" % _h(o["kind"])]
        if o["summary"]:
            parts.append("<p>%s</p>" % _h(o["summary"]))
        if o["settings"]:
            parts += ["<p>What it involves:</p>", "<ul>%s</ul>" % "".join("<li>%s: %s</li>" % (_h(k), _h(v)) for k, v in o["settings"])]
        parts.append("<h3>What it would cost</h3>")
        rows = []
        for l in o["lines"]:
            money, hrs = _line_cells(l, cur)
            rows.append((l["what"], l["payee"], money, hrs, l["basis"] + (", income to us (%s)" % l["income"] if l["income"] else "")))
        parts.append(_table(("What", "Who is paid", "Money (low / likely / bad day)", "Hours (low / likely / bad day)", "Basis"), rows))
        parts.append("<p>One-off total: %s. Monthly total: %s. Hours in all: %s.</p>" % (
            _h(_cell(o["once"], cur) if any(o["once"]) else "none"), _h(_cell(o["month"], cur) if any(o["month"]) else "none"),
            _h(_hrs(o["hours"]) if any(o["hours"]) else "none")))
        if o["rate"]:
            parts.append("<p>%s</p>" % _h(o["rate"]))
        if o["payee_rows"]:
            parts += ["<p>Who receives the money:</p>", _table(("Who", "One-off", "Each month", "Hours"),
                                                              [(w, _cell(a, cur), _cell(b, cur), _hrs(c)) for w, a, b, c in o["payee_rows"]])]
        if _be_text(o["break_even"]):
            parts.append("<p>%s</p>" % _h(_be_text(o["break_even"])))
        if o["reliance"]:
            parts += ["<p>What we are relying on:</p>", "<ul>%s</ul>" % "".join(
                "<li>%s (%s%s)</li>" % (_h(s), _h(c), _h("; source: " + u) if u else "") for s, c, u, _ in o["reliance"])]
    if doc.excluded:
        parts += ["<h2>Options we set aside</h2>", "<ul>%s</ul>" % "".join(
            "<li>%s. %s: %s%s</li>" % (_h(a), _h(b), _h(c), _h(_backing_text(d))) for a, b, c, d in doc.excluded)]
    parts += ["<h2>How sure we are</h2>", "<ul>%s</ul>" % "".join("<li>%s</li>" % _h(s) for s in doc.sure), "<footer>",
              "<p>%s</p>" % _h(FOOTER), "<p>Prepared on %s.</p>" % _h(doc.date), "</footer>", "</main>", "</body>", "</html>", ""]
    return "\n".join(parts)


# ------------------------------------------------------------------------------------------------------- files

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
            raise PackError("%s must be a real folder (no symlink, no file in the way)" % OUT_DIR)
    return cur


def _remove_outputs(root):
    try:
        d = _out_dir(root, create=False)
    except PackError:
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


def render_room(root, today=None):
    """Render both files. Returns a Result: `written`, `problems` (nothing was written), `notes`, `skipped`, `held_back`."""
    res = Result()
    root = Path(root)
    try:
        doc = build(root, today)
    except PackError:
        raise
    except Exception as e:   # noqa: BLE001 (an odd record must not leave an earlier pack looking current)
        _remove_outputs(root)
        res.problems = ["the options could not be read into a document (%s)" % type(e).__name__]
        return res
    if not doc.options:
        res.skipped = "no options yet, so there is no options pack"
        return res
    if doc.held_back:       # CR-10: what a client will see blocks; an earlier copy goes so a stale one never looks current
        res.held_back = list(doc.held_back)
        _remove_outputs(root)
        return res
    res.problems = scan(doc)
    if res.problems:
        _remove_outputs(root)
        return res
    try:
        d = _out_dir(root, create=True)
        for name in NAMES:
            render._check_target(d / name)
        others = sorted(n for n in os.listdir(d) if n not in NAMES and not n.endswith(".tmp"))
        for name, text in ((NAMES[0], to_markdown(doc)), (NAMES[1], to_html(doc))):
            render._write(str(d / name), text.encode("utf-8"))
            res.written.append(str(d / name))
        if others:
            res.notes.append("%d other file(s) in deliverables/options-pack were left alone" % len(others))
    except (PackError, render.RenderError) as e:
        res.written = []
        res.problems = [str(e)]
    except OSError as e:
        res.written = []
        res.problems = ["the document could not be written (%s)" % (e.strerror or "an operating-system error")]
    return res


def close_step(root, today=None):
    """What `eng close` runs for a room after the playback: render the options pack and return the notes to print (every problem
    ends with `Next:`). Never raises: a pack that cannot be made must not stop the person saving their work."""
    try:
        res = render_room(root, today)
    except PackError as e:
        return ["the options pack was not rendered (%s). Next: eng doctor" % e]
    except Exception as e:   # noqa: BLE001 (a processor that crashes must not block a close; the work is already saved)
        return ["the options pack was not rendered (%s). Next: eng doctor" % type(e).__name__]
    notes = list(res.notes)
    if res.held_back:
        notes.append("the options pack was NOT rendered and any earlier copy was removed (the options-pack gate blocks it): %s. "
                     "Next: eng open <alias> options, fix what it names, then eng close again" % "; ".join(res.held_back[:6]))
    elif res.problems:
        notes.append("the options pack was NOT rendered and any earlier copy was removed: %s. Next: fix the wording in the options "
                     "or claims (or list an everyday word in the frame's jargon_exceptions with a reason), then eng close again"
                     % "; ".join(res.problems[:6]))
    elif res.written:
        notes.append("rendered deliverables/options-pack (Markdown and HTML)")
    return notes
