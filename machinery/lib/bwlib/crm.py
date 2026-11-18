"""The in-house CRM: consent state, the derived board and its static HTML view (spec 08a; DESIGN 2.4, 4.3, 8.2).

The CRM holds personal data (B'): this module only DERIVES views from the validated records and writes them into the
gitignored `.derived/` folder of the CRM; it creates no record and reads nothing but the record folders.

- CONSENT STATE. The `consent/` store is append-only and human-act (`eng approve --consent`). A later entry supersedes
  an earlier one for the same contact, and "later" is the writer's own stamp (`provenance.at`), never the free `date`
  field a person types: a backdated unsubscribe must not lose to an older basis. At the same stamp the safer kind wins
  (do-not-contact over unsubscribe over basis). An entry whose stamp failed its check (`untrusted`) cannot GRANT a basis
  but can still SUPPRESS: honouring a suppression of doubtful origin is safe, honouring a basis of doubtful origin is not.
  A suppression entry for a contact that no longer exists (erased) still counts: those entries survive erasure.
- THE BOARD. Pipeline by stage (all six stages of the one closed enum, in order), overdue next actions per person,
  follow-ups due (an open `follow-up` due from today through FOLLOW_UP_DAYS days out), consent flags. DETERMINISTIC: the
  same records and the same date give the same bytes. `board.json` holds typed fields only (ids, enums, dates, counts and
  registered person ids; an owner that is not registered is shown as "(unregistered)", never by its text). `board.html`
  is the page a person opens: it also shows names (escaped; it is a gitignored file inside the B' folder, read by a
  person, never delivered to a session as STATUS.md is), has no script, no link, no image and a closed content policy.
"""
import datetime as dt
import html
import json

from . import clock

STAGES = ("lead", "contacted", "in-conversation", "proposal", "not-now", "closed")
FOLLOW_UP_DAYS = 7
FOLLOWUP_DAYS = FOLLOW_UP_DAYS
BOARD_VERSION = 1
SUPPRESS = ("unsubscribe", "do-not-contact")
KIND_RANK = {"basis": 0, "unsubscribe": 1, "do-not-contact": 2}
STATE_OF = {"basis": "basis", "unsubscribe": "unsubscribed", "do-not-contact": "do-not-contact"}
SUPPRESSED_STATES = ("unsubscribed", "do-not-contact")
UNREGISTERED = "(unregistered)"
NO_BASIS_NEXT = "Next: eng approve --consent %s basis --basis <consent|legitimate-interest|existing-relationship>"


class BoardError(ValueError):
    pass


# --------------------------------------------------------------------------------------------------------- consent

def _none_state():
    return {"state": "none", "basis": None, "relisted": False, "date": None}


def consent_states(consents, contacts, untrusted=()):
    """{contact id: {state, basis, relisted, date}} for every contact AND for every contact id that only a consent entry
    names (an erased contact whose suppression survived). `state` is basis | unsubscribed | do-not-contact | none."""
    untrusted = set(untrusted)
    by = {}
    for cid, rec in consents.items():
        kind = rec.get("kind")
        if kind not in KIND_RANK:
            continue
        if kind == "basis" and (cid in untrusted or not rec.get("basis")):
            continue
        by.setdefault(rec["contact"], []).append(rec)
    out = {c: _none_state() for c in contacts}
    for contact, recs in by.items():
        recs.sort(key=lambda r: (r["provenance"]["at"], KIND_RANK[r["kind"]], r["id"]))
        last = recs[-1]
        out[contact] = {
            "state": STATE_OF[last["kind"]],
            "basis": last.get("basis") if last["kind"] == "basis" else None,
            "relisted": last["kind"] == "basis" and any(r["kind"] in SUPPRESS for r in recs[:-1]),
            "date": last["date"],
        }
    return out


def consent_overview(consents, contacts, untrusted=()):
    states = consent_states(consents, contacts, untrusted)
    known = sorted(c for c in states if c in contacts)
    return {
        "missing": [c for c in known if states[c]["state"] == "none"],
        "suppressed": [c for c in known if states[c]["state"] in SUPPRESSED_STATES],
        "relisted": [c for c in known if states[c]["relisted"]],
        "erased_suppressed": sum(1 for c, s in states.items() if c not in contacts and s["state"] in SUPPRESSED_STATES),
        "ok": sum(1 for c in known if states[c]["state"] == "basis"),
    }


def untrusted_consents(problems):
    """Ids of the consent entries that have an error-level problem which blocks them (a stamp that failed its check)."""
    out = set()
    for p in problems:
        if p.level == "error" and p.blocks and p.path.startswith("consent/") and p.path.endswith(".json"):
            out.add(p.path[len("consent/"):-len(".json")])
    return out


# ---------------------------------------------------------------------------------------------------------- facts

def _date(s):
    try:
        return dt.date.fromisoformat(s) if isinstance(s, str) else None
    except ValueError:
        return None


def followups_due(next_actions, today, window=FOLLOW_UP_DAYS):
    """Open follow-ups due from today through `window` days out, soonest first (overdue ones are on the overdue list)."""
    out = []
    for nid, na in next_actions.items():
        due = _date(na.get("due"))
        if na.get("done") or na.get("kind") != "follow-up" or due is None:
            continue
        days = (due - today).days
        if 0 <= days <= window:
            out.append({"id": nid, "contact": na["contact"], "owner": na["owner"], "due": na["due"], "in_days": days})
    out.sort(key=lambda a: (a["due"], a["id"]))
    return out


def _label(name, people):
    if not isinstance(name, str):
        return UNREGISTERED
    if people is not None:
        return name if name in people else UNREGISTERED
    import re
    return name if re.fullmatch(r"[a-z][a-z0-9-]{1,31}", name) else UNREGISTERED


class Board:
    """`data`: the typed board (what `board.json` holds). `names`: {record id: name}, for the HTML view only."""

    def __init__(self, data, names):
        self.data, self.names = data, names


def authorship(root, people):
    """(author_of, session_emails) for the git-author check of human-act records (DESIGN 2.6 second layer), or (None, None)
    when there is no registry of people to name a session identity from. Outside a git repository `author_of` answers None
    for every file, so nothing is flagged (the OS write-deny of `consent/` stays the control; this is the second layer)."""
    if not people:
        return None, None
    from . import checks, records
    return records.git_author_of(root), checks.session_emails(people)


def _valid(root, people):
    from . import records
    loaded = records.load_all(root, "crm")
    author_of, emails = authorship(root, people)
    problems = records.validate(root, "crm", people=people, author_of=author_of, session_emails=emails, loaded=loaded)
    bad = {p.path for p in problems if p.level == "error" and p.blocks}
    valid = {t: {rid: r for rid, r in recs.items() if "%s/%s.json" % (records.TYPES[t]["dir"], rid) not in bad}
             for t, recs in loaded[0].items()}
    return loaded[0], valid, problems


def build(root, people=None, today=None):
    """The board of the CRM at `root` as of `today` (default: the clock's date). Reads the record folders only."""
    from . import container
    info = container.read(root)
    if info.kind != "crm":
        raise BoardError("only a CRM container has a board")
    today = today or clock.today()
    loaded, valid, problems = _valid(root, people)
    contacts, orgs = valid["contact"], valid["organisation"]
    pipeline = []
    for stage in STAGES:
        pipeline.append({"stage": stage,
                         "contacts": sorted(c for c, r in contacts.items() if r["stage"] == stage),
                         "organisations": sum(1 for r in orgs.values() if r["stage"] == stage)})
    overdue = {}
    for nid, na in sorted(valid["next-action"].items()):
        due = _date(na["due"])
        if na["done"] or due is None or due >= today:
            continue
        overdue.setdefault(_label(na["owner"], people), []).append(
            {"id": nid, "contact": na["contact"], "kind": na["kind"], "due": na["due"], "late": (today - due).days})
    for items in overdue.values():
        items.sort(key=lambda i: (i["due"], i["id"]))
    followups = followups_due(valid["next-action"], today)
    for f in followups:
        f["owner"] = _label(f["owner"], people)
    # every schema-valid entry takes part; one whose stamp failed cannot grant (see consent_states)
    consent = consent_overview(loaded["consent"], contacts, untrusted_consents(problems))
    data = {"version": BOARD_VERSION, "as_of": today.isoformat(), "pipeline": pipeline,
            "overdue": {p: overdue[p] for p in sorted(overdue)}, "followups_due": followups, "consent": consent,
            "validation": {lvl: sum(1 for p in problems if p.level == lvl) for lvl in ("error", "warn", "stale")}}
    names = {rid: r["name"] for rid, r in list(contacts.items()) + list(orgs.items())}
    return Board(data, names)


# ---------------------------------------------------------------------------------------------------------- views

def render_json(board):
    return (json.dumps(board.data, indent=1, sort_keys=True) + "\n").encode("utf-8")


_CSS = ("body{font:14px/1.4 -apple-system,system-ui,sans-serif;margin:1.5rem;color:#1a1a1a;background:#fff}"
        "h1{font-size:1.3rem}h2{font-size:1.05rem;margin-top:1.6rem}table{border-collapse:collapse}"
        "td,th{border:1px solid #bbb;padding:.2rem .6rem;text-align:left;vertical-align:top}"
        ".flag{color:#8a1c00;font-weight:600}.muted{color:#666}"
        "@media (prefers-color-scheme:dark){body{background:#161616;color:#e8e8e8}td,th{border-color:#555}"
        ".flag{color:#ff9b7a}.muted{color:#999}}")


def _h(text):
    return html.escape(str(text), quote=True)


def _who(board, rid):
    name = board.names.get(rid)
    return "%s (%s)" % (_h(name), _h(rid)) if name else _h(rid)


def render_html(board):
    d = board.data
    out = ["<!doctype html>", '<html lang="en"><head><meta charset="utf-8">',
           '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">',
           '<meta name="viewport" content="width=device-width, initial-scale=1">',
           "<title>CRM board</title>", "<style>%s</style></head><body>" % _CSS,
           "<h1>CRM board</h1>", '<p class="muted">As of %s. Derived from the records; never committed.</p>' % _h(d["as_of"]),
           "<h2>Pipeline</h2>", "<table><tr><th>Stage</th><th>Contacts</th><th>Organisations</th></tr>"]
    for p in d["pipeline"]:
        who = "<br>".join(_who(board, c) for c in p["contacts"]) or '<span class="muted">none</span>'
        out.append("<tr><td>%s</td><td>%s</td><td>%d</td></tr>" % (_h(p["stage"]), who, p["organisations"]))
    out.append("</table>")
    out.append("<h2>Overdue next actions</h2>")
    if not d["overdue"]:
        out.append("<p>none</p>")
    for person, items in d["overdue"].items():
        out.append("<p><strong>%s</strong>: %d overdue</p><table><tr><th>Action</th><th>Contact</th><th>Kind</th>"
                   "<th>Due</th><th>Late</th></tr>" % (_h(person), len(items)))
        for i in items:
            out.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%d day%s</td></tr>"
                       % (_h(i["id"]), _who(board, i["contact"]), _h(i["kind"]), _h(i["due"]), i["late"],
                          "" if i["late"] == 1 else "s"))
        out.append("</table>")
    out.append("<h2>Follow-ups due (next %d days)</h2>" % FOLLOW_UP_DAYS)
    if not d["followups_due"]:
        out.append("<p>none</p>")
    else:
        out.append("<table><tr><th>Action</th><th>Contact</th><th>Owner</th><th>Due</th></tr>")
        for f in d["followups_due"]:
            out.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s (%s)</td></tr>"
                       % (_h(f["id"]), _who(board, f["contact"]), _h(f["owner"]), _h(f["due"]),
                          "today" if f["in_days"] == 0 else "in %d days" % f["in_days"]))
        out.append("</table>")
    c = d["consent"]
    out.append("<h2>Consent</h2>")
    out.append("<p>%d contact(s) with a recorded basis.</p>" % c["ok"])
    if c["missing"]:
        out.append('<p class="flag">no consent basis recorded (record one with eng approve --consent):</p><ul>%s</ul>'
                   % "".join("<li>%s</li>" % _who(board, x) for x in c["missing"]))
    if c["suppressed"]:
        out.append('<p class="flag">unsubscribed or do-not-contact (never contact):</p><ul>%s</ul>'
                   % "".join("<li>%s</li>" % _who(board, x) for x in c["suppressed"]))
    if c["relisted"]:
        out.append("<p>basis recorded again after an unsubscribe or do-not-contact (check it was meant):</p><ul>%s</ul>"
                   % "".join("<li>%s</li>" % _who(board, x) for x in c["relisted"]))
    if c["erased_suppressed"]:
        out.append("<p>%d suppression entr%s kept for erased contacts.</p>"
                   % (c["erased_suppressed"], "y" if c["erased_suppressed"] == 1 else "ies"))
    if not (c["missing"] or c["suppressed"] or c["relisted"] or c["erased_suppressed"]):
        out.append("<p>no flags</p>")
    v = d["validation"]
    out.append('<h2>Validation</h2><p>%d error(s), %d warning(s), %d stale.</p></body></html>'
               % (v["error"], v["warn"], v["stale"]))
    return ("\n".join(out) + "\n").encode("utf-8")


def write_board(root, people=None, today=None):
    """Build and write `.derived/board.json` and `.derived/board.html` atomically (symlink-refusing, gitignored)."""
    from . import index
    board = build(root, people=people, today=today)
    j = index.write_atomic(root, "board.json", render_json(board))
    h = index.write_atomic(root, "board.html", render_html(board))
    return j, h
