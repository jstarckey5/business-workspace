"""The in-house CRM: consent state, the derived board and its static HTML view (spec 08a; DESIGN 2.4, 4.3, 8.2).

The CRM holds personal data (B'): this module only DERIVES views from the validated records and writes them into the
gitignored `.derived/` folder of the CRM; it creates no record and reads nothing but the record folders.

- CONSENT STATE. The `consent/` store is append-only and human-act (`eng approve --consent`). A later entry supersedes
  an earlier one for the same contact, and "later" is the writer's own stamp (`provenance.at`), never the free `date`
  field a person types: a backdated unsubscribe must not lose to an older basis. At the same stamp the safer kind wins
  (do-not-contact over unsubscribe over basis). An entry whose stamp failed its check (`untrusted`) cannot GRANT a basis
  but can still SUPPRESS: honouring a suppression of doubtful origin is safe, honouring a basis of doubtful origin is not.
  A suppression entry for a contact that no longer exists (erased) still counts: those entries survive erasure.
- A SUPPRESSION FAILS SAFE (cold review M3). `records.load_all` drops a record with any schema error, so the consent view reads
  the `consent/` folder again with a LENIENT reader: any readable entry whose kind is unsubscribe or do-not-contact and whose
  contact matches suppresses, whatever else is wrong with it (one that cannot be placed in time is the latest word until a
  person fixes it; the validation error stays visible). A consent file that cannot be read at all, or a suppression that
  cannot be attributed to a contact, means NOBODY is known to be ok to contact (state `unknown`), never "ignored". A basis can
  only come from a valid record.
- TOMBSTONES ARE CONSULTED (cold review M4). A contact whose name, or whose incoming mail's address, matches a tombstone made with
  THIS machine's salt is flagged as re-added after an erasure and comes back suppressed when the erased one was suppressed (or
  the tombstone does not say), until a person records a fresh basis on a later day. Tombstones this machine cannot recognise
  (another salt, no salt) are counted and reported loudly.
- AN UNSUBSCRIBE NOBODY RECORDED (minor 7). An imported reply of kind unsubscribe with no suppression entry at or after its date
  is flagged `unsubscribe_seen` and the contact is not `contactable`.
- `report_for(root, ...)` is the ONE entry the future draft check calls: states, flags and the `contactable` list.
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
import os
import re
import stat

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

FAR_FUTURE = "9999-12-31T23:59:59Z"
CONTACT_ID = re.compile(r"ct_[0-9a-f]{8}")
STAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
TOMB_DAY_END = "T23:59:59Z"


def _none_state():
    return {"state": "none", "basis": None, "relisted": False, "date": None, "source": None}


def _at(rec):
    prov = rec.get("provenance")
    at = prov.get("at") if isinstance(prov, dict) else None
    return at if isinstance(at, str) and STAMP.fullmatch(at) else FAR_FUTURE


def consent_states(consents, contacts, untrusted=(), unreadable=()):
    """{contact id: {state, basis, relisted, date, source}} for every contact AND for every contact id that only a consent
    entry names (an erased contact whose suppression survived). `state` is basis | unsubscribed | do-not-contact | none |
    unknown. `unreadable` (paths of consent files that could not be read) turns every contact that would otherwise be ok, or
    merely without a basis, into `unknown`: a suppression that may be hiding in an unreadable file must never be assumed away.
    A contact with a real suppression stays suppressed."""
    untrusted = set(untrusted)
    by = {}
    for cid, rec in consents.items():
        kind = rec.get("kind")
        if kind not in KIND_RANK or not isinstance(rec.get("contact"), str):
            continue
        if kind == "basis" and (cid in untrusted or not rec.get("basis")):
            continue
        by.setdefault(rec["contact"], []).append((cid, rec))
    out = {c: _none_state() for c in contacts}
    for contact, items in by.items():
        items.sort(key=lambda it: (_at(it[1]), KIND_RANK[it[1]["kind"]], it[0]))
        last = items[-1][1]
        out[contact] = {
            "state": STATE_OF[last["kind"]],
            "basis": last.get("basis") if last["kind"] == "basis" else None,
            "relisted": last["kind"] == "basis" and any(r["kind"] in SUPPRESS for _i, r in items[:-1]),
            "date": last.get("date") if isinstance(last.get("date"), str) else None,
            "source": last.get("source"),
        }
    if unreadable:
        for c in list(out):
            if c in contacts and out[c]["state"] in ("none", "basis"):
                out[c] = dict(_none_state(), state="unknown")
    return out


def lenient_suppressions(root, known):
    """(entries, unreadable) for the files of `<root>/consent` that `records.load_all` DROPPED (anything that failed its schema
    or could not be read): `entries` are suppressions recovered from them, `unreadable` the paths of files that could not be
    classified. A readable JSON object whose kind is unsubscribe or do-not-contact and whose contact is a contact id suppresses
    (its stamp, if unusable, makes it the latest word); a readable `basis` can grant nothing from an invalid file and is left
    to the validation error; everything else (not JSON, a symlink, a hardlink, too large, a suppression naming no contact, an
    unknown kind) is unreadable. A linked or unreadable `consent` folder is one unreadable path."""
    import jsonload
    from . import records
    d = os.path.join(root, "consent")
    out, unreadable = {}, []
    try:
        lst = os.lstat(d)
    except FileNotFoundError:
        return out, unreadable
    except OSError:
        return out, ["consent"]
    if stat.S_ISLNK(lst.st_mode) or not stat.S_ISDIR(lst.st_mode):
        return out, ["consent"]
    try:
        names = sorted(os.listdir(d))
    except OSError:
        return out, ["consent"]
    for name in names:
        stem, ext = os.path.splitext(name)
        if name.startswith("."):
            continue
        if ext != ".json":
            if name.startswith("cs_"):          # a merge or an editor leftover beside an entry (`.orig`, `.bak`): it may be
                unreadable.append("consent/" + name)    # a suppression nobody reads, so it is never ignored
            continue
        if stem in known:
            continue
        rel, path = "consent/" + name, os.path.join(d, name)
        try:
            st = os.lstat(path)
            if (stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode) or st.st_nlink > 1
                    or st.st_size > records.MAX_RECORD_BYTES):
                raise OSError("not a plain record file")
            data = jsonload.loads(records._read_snapshot(path, st))
        except (OSError, ValueError, RecursionError):
            unreadable.append(rel)
            continue
        if not isinstance(data, dict):
            unreadable.append(rel)
            continue
        kind, contact = data.get("kind"), data.get("contact")
        if kind == "basis":
            continue
        if kind in SUPPRESS and isinstance(contact, str) and CONTACT_ID.fullmatch(contact):
            out[stem] = {"contact": contact, "kind": kind, "provenance": {"at": _at(data)}, "date": data.get("date"),
                         "source": "lenient"}
        else:
            unreadable.append(rel)
    return out, unreadable


def _tombstone_entries(contacts, interactions, tomb, extra_addresses):
    """({contact id: tombstone ids}, synthetic suppression entries) for contacts that match a tombstone of THIS machine."""
    readded, entries = {}, {}
    if tomb is None or not tomb.usable:
        return readded, entries
    senders = {}
    for i in interactions.values():
        if i.get("direction") == "in" and isinstance(i.get("sender"), str):
            senders.setdefault(i["contact"], []).append(i["sender"])
    for ct, c in sorted(contacts.items()):
        addrs = senders.get(ct, []) + list((extra_addresses or {}).get(ct, ()))
        ms = tomb.match_contact(c.get("name"), addrs)
        if not ms:
            continue
        readded[ct] = sorted(t["id"] for t in ms)
        kinds = [t.get("suppression") for t in ms]                  # a tombstone that does not say counts as do-not-contact
        sup = "do-not-contact" if any(k not in ("none", "unsubscribe") for k in kinds) else (
            "unsubscribe" if "unsubscribe" in kinds else None)
        if sup:
            day = max(t["created"] for t in ms)
            entries["tombstone:" + ct] = {"contact": ct, "kind": sup, "date": day, "source": "tombstone",
                                          "provenance": {"at": day + TOMB_DAY_END}}
    return readded, entries


def _unsubscribe_seen(contacts, interactions, entries):
    latest = {}
    for i in interactions.values():
        if i.get("reply_kind") == "unsubscribe" and i.get("contact") in contacts and isinstance(i.get("date"), str):
            latest[i["contact"]] = max(latest.get(i["contact"], ""), i["date"])
    seen = []
    for ct, day in latest.items():
        if not any(e.get("contact") == ct and e.get("kind") in SUPPRESS and _at(e)[:10] >= day for e in entries.values()):
            seen.append(ct)
    return sorted(seen)


def _overview(states, contacts, unreadable=(), seen=(), readded=(), tomb=None):
    known = sorted(c for c in states if c in contacts)
    return {
        "missing": [c for c in known if states[c]["state"] == "none"],
        "suppressed": [c for c in known if states[c]["state"] in SUPPRESSED_STATES],
        "relisted": [c for c in known if states[c]["relisted"]],
        "erased_suppressed": sum(1 for c, s in states.items() if c not in contacts and s["state"] in SUPPRESSED_STATES),
        "ok": sum(1 for c in known if states[c]["state"] == "basis"),
        "unknown": [c for c in known if states[c]["state"] == "unknown"],
        "unreadable": len(unreadable),
        "unsubscribe_seen": sorted(seen),
        "readded": sorted(readded),
        "contactable": [c for c in known if states[c]["state"] == "basis" and c not in set(seen)],
        "tombstones": {"total": tomb.total if tomb is not None else 0, "foreign": tomb.foreign if tomb is not None else 0},
    }


def consent_overview(consents, contacts, untrusted=(), unreadable=()):
    """The overview of consent entries that are ALREADY in memory (no folder read, no tombstones: see `consent_report`)."""
    return _overview(consent_states(consents, contacts, untrusted, unreadable), contacts, unreadable)


def consent_report(root, loaded, contacts, interactions, problems, tomb=None, extra_addresses=None):
    """{states, overview} for a CRM at `root`: the records already loaded and validated (`loaded` is the per-type dict of
    schema-valid records, `problems` the validation problems), the lenient suppressions and unreadable files of `consent/`, the
    tombstones of `tomb` (a `tombstone.View`, or None for none) and the unsubscribe replies nobody recorded.
    `extra_addresses` ({contact: [address]}) lets a caller ask about an address before the interaction exists."""
    entries = dict(loaded["consent"])
    lenient, unreadable = lenient_suppressions(root, set(entries))
    entries.update(lenient)
    readded, tomb_entries = _tombstone_entries(contacts, interactions, tomb, extra_addresses)
    entries.update(tomb_entries)
    states = consent_states(entries, contacts, untrusted_consents(problems), unreadable)
    seen = _unsubscribe_seen(contacts, interactions, entries)
    return {"states": states, "overview": _overview(states, contacts, unreadable, seen, readded, tomb)}


_THIS_MACHINE = object()


def report_for(root, people=None, tomb=_THIS_MACHINE, extra_addresses=None):
    """The consent report of the CRM folder `root`, read and validated here: the entry the draft check calls. A contact is
    `contactable` only with a trusted basis and no flag; a suppression, an unreadable store, a re-added erased contact that is
    still suppressed and an unsubscribe nobody recorded all say no. SAFE BY DEFAULT: without a `tomb` argument it reads THIS
    machine's tombstones (so a caller cannot forget them); pass `tomb=None` only to leave tombstones out on purpose."""
    if tomb is _THIS_MACHINE:
        tomb = default_tomb()
    loaded, valid, problems = _valid(root, people)
    return consent_report(root, loaded, valid["contact"], valid["interaction"], problems, tomb, extra_addresses)


def default_tomb(tool_root=None, config_dir=None):
    """The tombstones of this machine (the main repo's `brain/tombstones` and this machine's salt), read only."""
    from . import paths, tombstone
    return tombstone.view(tool_root or paths.tool_root(), config_dir)


def erased_lines(tool_root, config_dir, crm_root, contact):
    """Lines for the consent verb's terminal when the contact matches an erased one (so a person sees what they override)."""
    from . import tombstone
    tomb = tombstone.view(tool_root, config_dir)
    if not tomb.total:
        return []
    loaded, valid, _problems = _valid(crm_root, None)
    c = valid["contact"].get(contact)
    if c is None:
        return []
    addrs = [i["sender"] for i in valid["interaction"].values() if i["contact"] == contact and i["direction"] == "in"]
    ms = tomb.match_contact(c["name"], addrs)
    lines = []
    if ms:
        kinds = sorted({t.get("suppression") or "unknown" for t in ms})
        lines.append("WARNING: this contact matches an erased contact (it was %s when erased). A basis recorded now lifts the "
                     "suppression that came with it: be sure the person asked to be contacted again." % " / ".join(kinds))
    if tomb.note():
        lines.append("note: " + tomb.note())
    return lines


def check_tombstones(rep, root, config_dir):
    """`eng doctor`: can this machine recognise the tombstones? One additive check (it reads, never creates a salt)."""
    from . import tombstone
    v = tombstone.view(root, config_dir)
    for p in v.problems[:5]:
        rep.warn("a tombstone file is not valid: %s" % p, "restore brain/tombstones from version control")
    note = v.note()
    if note:
        msg, _, nxt = note.partition(" Next: ")
        rep.warn(msg, nxt)
    elif v.total:
        rep.ok("all %d tombstone(s) can be recognised with this machine's salt" % v.total)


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


def build(root, people=None, today=None, tomb=None):
    """The board of the CRM at `root` as of `today` (default: the clock's date). Reads the record folders only (and, when
    `tomb` is given, checks contacts against those tombstones)."""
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
    # every schema-valid entry takes part; one whose stamp failed cannot grant; a damaged suppression still suppresses
    consent = consent_report(root, loaded, contacts, valid["interaction"], problems, tomb)["overview"]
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
    if c["unreadable"]:
        out.append('<p class="flag">%d consent file(s) cannot be read, so nobody is known to be ok to contact until they are '
                   'fixed (engctl validate names them):</p><ul>%s</ul>'
                   % (c["unreadable"], "".join("<li>%s</li>" % _who(board, x) for x in c["unknown"])))
    if c["unsubscribe_seen"]:
        out.append('<p class="flag">unsubscribe seen, nobody has recorded it (eng approve --consent &lt;id&gt; unsubscribe):'
                   '</p><ul>%s</ul>' % "".join("<li>%s</li>" % _who(board, x) for x in c["unsubscribe_seen"]))
    if c["readded"]:
        out.append('<p class="flag">re-added after an erasure (it matches an erased contact; suppressed when that one was):'
                   '</p><ul>%s</ul>' % "".join("<li>%s</li>" % _who(board, x) for x in c["readded"]))
    if c["tombstones"]["foreign"]:
        out.append('<p class="flag">%d of %d tombstone(s) were made with another salt (or this machine has none): an erased '
                   'contact that is re-added cannot be recognised here (eng doctor says what to do).</p>'
                   % (c["tombstones"]["foreign"], c["tombstones"]["total"]))
    if not (c["missing"] or c["suppressed"] or c["relisted"] or c["erased_suppressed"] or c["unreadable"]
            or c["unsubscribe_seen"] or c["readded"] or c["tombstones"]["foreign"]):
        out.append("<p>no flags</p>")
    v = d["validation"]
    out.append('<h2>Validation</h2><p>%d error(s), %d warning(s), %d stale.</p></body></html>'
               % (v["error"], v["warn"], v["stale"]))
    return ("\n".join(out) + "\n").encode("utf-8")


def write_board(root, people=None, today=None, tomb=None):
    """Build and write `.derived/board.json` and `.derived/board.html` atomically (symlink-refusing, gitignored)."""
    from . import index
    board = build(root, people=people, today=today, tomb=tomb)
    j = index.write_atomic(root, "board.json", render_json(board))
    h = index.write_atomic(root, "board.html", render_html(board))
    return j, h
