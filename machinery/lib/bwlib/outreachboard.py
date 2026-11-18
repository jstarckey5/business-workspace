"""The outreach board: what is ready to read and send, what is blocked and why, how many drafts today (spec 09a; DESIGN 8.3).

DERIVED from the validated records and the CRM's consent store; it writes only `.derived/board.json` and `.derived/board.html`
(gitignored, rebuilt at `eng close`, `eng open` and `eng index build`), and creates no record. `board.json` holds typed fields
only (ids, enums, dates, counts, registered person ids and the closed rule names of `bwlib.outreach`); `board.html` is the page a
person opens: it also shows the contact's name and the fixed text of each blocker (escaped; no script, no link, no image, a
closed content policy), and is write-denied to every session (`policy.DERIVED_PAGES`) because a session handles untrusted
pages and must not plant markup in a file a person opens. Nothing here sends anything.
"""
import html
import json

from . import clock, container, outreach, records

BOARD_VERSION = 1


class BoardError(ValueError):
    pass


class Board:
    """`data`: the typed board (what `board.json` holds). `names`: {contact id: name} and `details`: {draft id: [message]}, for
    the HTML view only."""

    def __init__(self, data, names, details):
        self.data, self.names, self.details = data, names, details


def build(root, people=None, today=None, crm_root=None):
    info = container.read(root)
    if info.kind != "outreach":
        raise BoardError("only an outreach container has this board")
    today = today or clock.today()
    loaded = records.load_all(root, "outreach")
    problems = records.validate(root, "outreach", people=people, loaded=loaded, crm_root=crm_root)
    bad = {p.path for p in problems if p.level == "error" and p.blocks}
    valid = {t: {rid: r for rid, r in recs.items() if "%s/%s.json" % (records.TYPES[t]["dir"], rid) not in bad}
             for t, recs in loaded[0].items()}
    a = outreach.assess(root, valid, people=people, today=today, crm_root=crm_root)
    label = lambda o: o if (o and (people is None or o in people)) else ("(unregistered)" if o else "(none)")   # noqa: E731
    rows = []
    for did, d in sorted(a.drafts.items()):
        rows.append({"id": did, "status": d.status, "owner": label(d.owner), "contact": d.contact,
                     "rules": sorted({r for r, _ in d.blockers})})
    data = {"version": BOARD_VERSION, "as_of": today.isoformat(), "counts": a.counts(), "drafts": rows,
            "volume": {"limit": a.limit, "today": a.volume}, "send_log": len(valid["send-log"]),
            "crm": "missing" if a.crm_error else "ok",
            "validation": {lvl: sum(1 for p in problems if p.level == lvl) for lvl in ("error", "warn", "stale")}}
    return Board(data, dict(a.names), {i: [m for _, m in d.blockers] for i, d in a.drafts.items() if d.blockers})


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


def render_html(board):
    d = board.data
    c = d["counts"]
    out = ["<!doctype html>", '<html lang="en"><head><meta charset="utf-8">',
           '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">',
           '<meta name="viewport" content="width=device-width, initial-scale=1">',
           "<title>Outreach board</title>", "<style>%s</style></head><body>" % _CSS,
           "<h1>Outreach board</h1>",
           '<p class="muted">As of %s. Derived from the records; never committed. Nothing is sent from here: you read a draft, '
           "send it from your own mailbox, then record it with eng approve --sent.</p>" % _h(d["as_of"])]
    if d["crm"] == "missing":
        out.append('<p class="flag">The CRM (bw-business) is not cloned beside this folder, so no draft can be checked and drafting '
                   "is blocked. Run ./setup.sh.</p>")
    out.append("<p>%d ready to read and send, %d blocked, %d sent. %d send record(s).</p>"
               % (c["ready"], c["blocked"], c["sent"], d["send_log"]))
    out.append("<h2>Drafts</h2>")
    if not d["drafts"]:
        out.append("<p>none</p>")
    else:
        out.append("<table><tr><th>Draft</th><th>Contact</th><th>Owner</th><th>Status</th><th>Why blocked</th></tr>")
        for r in d["drafts"]:
            name = board.names.get(r["contact"])
            who = "%s (%s)" % (_h(name), _h(r["contact"])) if name else _h(r["contact"])
            why = "<br>".join(_h(m) for m in board.details.get(r["id"], []))
            cls = ' class="flag"' if r["status"] == "blocked" else ""
            out.append("<tr><td>%s</td><td>%s</td><td>%s</td><td%s>%s</td><td>%s</td></tr>"
                       % (_h(r["id"]), who, _h(r["owner"]), cls, _h(r["status"]), why or '<span class="muted">none</span>'))
        out.append("</table>")
    out.append("<h2>Drafts made today (limit %d per owner)</h2>" % d["volume"]["limit"])
    if not d["volume"]["today"]:
        out.append("<p>none</p>")
    else:
        out.append("<ul>%s</ul>" % "".join("<li>%s: %d</li>" % (_h(o), n) for o, n in sorted(d["volume"]["today"].items())))
    v = d["validation"]
    out.append("<h2>Validation</h2><p>%d error(s), %d warning(s), %d stale.</p></body></html>" % (v["error"], v["warn"], v["stale"]))
    return ("\n".join(out) + "\n").encode("utf-8")


def write_board(root, people=None, today=None, crm_root=None):
    """Build and write `.derived/board.json` and `.derived/board.html` atomically (symlink-refusing, gitignored)."""
    from . import index
    board = build(root, people=people, today=today, crm_root=crm_root)
    j = index.write_atomic(root, "board.json", render_json(board))
    h = index.write_atomic(root, "board.html", render_html(board))
    return j, h
