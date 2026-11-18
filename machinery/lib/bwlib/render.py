"""The first client document: `what-we-heard` (spec 07a; blueprint 5; analysis BH-FR-05, PE-12, T27).

Rendered from a room's validated records (the requirements and the newest frame) into Markdown and HTML, by the unsandboxed
`eng close`, offline: no model, no network. Three sections, in the order the client reads them: what you told us (their
words, with a plain note of where they came from), what we think you need (needs, what must never happen, what has been
decided), and what we are not sure about (open questions with our working assumption).

Rules this module keeps (every one has a test):
- A document the client will see is held back, never softened, when a claim in it cannot be checked or the frame no longer
  matches the room (the blocking gate G2P, CR-10): a quote missing from its input, a forged personal-data hash, a changed
  input, no frame yet, a new input or a changed requirement since the frame (CR-7). Every other gate only warns.
- NO record ids, room ids, hashes, gate names or internal jargon in the document: a closed list of internal terms, matched
  as whole words after NFKC and with invisible characters removed, plus the id and hash patterns. A per-document exception
  line (`jargon_exceptions` in the frame record: a term and a non-blank reason) lets an everyday word through; it never
  excuses an id or a hash. A document that fails the scan is NOT written, and a previous one is removed (a stale document
  must not look current).
- Text that came from captions (`source: asr`) is never presented as what the client said (BN-CA-04): it is introduced as
  "From the call captions (please check the wording)", and a statement derived from it that says "you said" fails the scan.
- Personal data (`personal_data`) shows the statement only: never the quote, never the hash.
- Active content is impossible: every string is escaped, the HTML has no script, link, image or remote resource and carries a
  `default-src 'none'` policy; Markdown syntax in a statement is escaped so it cannot become structure.
- Deterministic: the same records and the same date give the same bytes (the order follows the input documents, not file
  times or ids).
- Symlink-refusing and confined: the output folder and both files are opened with O_NOFOLLOW, a link or hardlink in the way
  is refused, nothing is written outside the room, files a session left in the folder are never deleted.
Problems and notes name the rule and where (a section and a position), never the text.
"""
import html
import os
import re
import stat
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from . import clock, container, records, roomgates

OUT_DIR = Path("deliverables") / "what-we-heard"
NAMES = ("what-we-heard.md", "what-we-heard.html")
FALLBACK_TITLE = "What we heard"
LQ, RQ = "\u201c", "\u201d"            # the curly quotes around the client's own words
LEAD = ("This is what we understood from what you shared with us. Please read it and tell us anything we got wrong or "
        "missed.")
ASK = "Please tell us if any of this is wrong, or if one of our assumptions is not what you want."
FOOTER = "Prepared with AI assistance and checked by a person."
NOTES = {"typed": "(from your notes)", "document": "(from a document you shared)", "diagram": "(from the workflow you shared)"}
CAPTIONS_LEAD = "From the call captions (please check the wording): "
CAPTIONS_NOTE = "(from the call captions, please check the wording)"
KIND_ORDER = {"need": 0, "constraint": 1, "decision-made": 2, "commitment": 3}
SOURCE_REF = re.compile(r"(in_[0-9a-f]{8})(?::([0-9]{1,6})|#([A-Za-z0-9_-]{1,40}))?")

# the closed list of internal terms (whole words, plural allowed), the id and hash shapes, the gate names
TERMS = ("room", "gate", "requirement", "stakeholder", "attestation", "attest", "playbook", "lens", "falsification",
         "provenance", "digest", "handoff", "intake", "sealed", "asr")
TERM_RE = {t: re.compile(r"(?<![a-z0-9])%s(?:s|es)?(?![a-z0-9])" % re.escape(t)) for t in TERMS}
SHAPES = (re.compile(r"(?<![a-z0-9])[a-z]{2}_[0-9a-f]{8}(?![a-z0-9])"), re.compile(r"(?<![a-z0-9])rm_[0-9a-f]{4,8}(?![a-z0-9])"),
          re.compile(r"sha256"), re.compile(r"(?<![0-9a-f])[0-9a-f]{40,}(?![0-9a-f])"), re.compile(r"(?<![a-z0-9])g[0-9](?![a-z0-9])"))
YOU_SAID = re.compile(r"(?<![a-z])you (?:said|told us|stated|mentioned)(?![a-z])")


class RenderError(ValueError):
    pass


@dataclass
class Doc:
    title: str
    told: list = field(default_factory=list)       # [(fixed lead, the client's or our text, fixed note)]
    needs: list = field(default_factory=list)
    nevers: list = field(default_factory=list)
    decided: list = field(default_factory=list)
    unsure: list = field(default_factory=list)     # [(question, assumption or None)]
    date: str = ""
    exceptions: list = field(default_factory=list)
    asr_statements: list = field(default_factory=list)
    held_back: list = field(default_factory=list)  # reasons the blocking playback gate (G2P) fails; empty: the document may be shown


@dataclass
class Result:
    written: list = field(default_factory=list)
    problems: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    skipped: str = ""
    held_back: list = field(default_factory=list)   # why the blocking playback gate stopped the render (nothing was written)


# --------------------------------------------------------------------------------------------------- the scan

def _fold(text):
    t = unicodedata.normalize("NFKC", str(text))
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Cf")
    return re.sub(r"\s+", " ", t.casefold())


def jargon_problems(text, exceptions):
    """Problems (rule names, never the text) found in one string. `exceptions` is a list of {term, reason}; an exception
    with a blank reason, or for anything but a listed term, excuses nothing."""
    ok = {_fold(e.get("term", "")).strip() for e in exceptions
          if isinstance(e, dict) and str(e.get("reason", "")).strip() and _fold(e.get("term", "")).strip() in TERMS}
    folded = _fold(text)
    out = []
    for rx in SHAPES:
        if rx.search(folded):
            out.append("an internal id, hash or gate name is in the text")
            break
    for term in TERMS:
        if term not in ok and TERM_RE[term].search(folded):
            out.append("the internal term '%s' is in the text" % term)
    return out


def plain(text):
    """One line of plain text: control characters become spaces, invisible format characters (zero width, bidi overrides: they
    can reorder what a reader sees) are dropped, and runs of space collapse."""
    t = "".join(" " if (ord(c) < 32 or ord(c) == 127) else c for c in str(text))
    t = "".join(c for c in t if unicodedata.category(c) != "Cf")   # no zero-width or direction-override characters
    return re.sub(r" +", " ", t).strip()


# ---------------------------------------------------------------------------------------------------- the model

def _order(r):
    m = SOURCE_REF.fullmatch(str(r["source_ref"]).strip())
    inp, line = (m.group(1), int(m.group(2) or 0)) if m else ("zz", 0)
    return (inp, line, str(r["source_ref"]), KIND_ORDER.get(r["kind"], 9), r["id"])


def _source_note(r):
    if r["source"] == "asr":
        return CAPTIONS_NOTE
    if "#" in str(r["source_ref"]):
        return NOTES["diagram"]
    return NOTES[r["source"]]


def build(root, today=None):
    """The document model from the room's validated records. Raises RenderError for anything that is not a room."""
    root = Path(root)
    try:
        info = container.read(root)
    except container.ContainerError as e:
        raise RenderError(str(e)) from None
    if info.kind != "room":
        raise RenderError("only a client room has a what-we-heard document")
    loaded = records.load_all(root, "room")
    problems = records.validate(root, "room", loaded=loaded)
    bad = {p.path for p in problems if p.level == "error" and p.blocks}
    valid = {t: {rid: r for rid, r in recs.items()
                 if os.path.join(records.TYPES[t]["dir"], rid + ".json") not in bad} for t, recs in loaded[0].items()}
    reqs = sorted(valid["requirement"].values(), key=_order)
    frames = valid["frame"]
    frame = roomgates.latest_frame(frames)
    title = plain(frame.get("heading", "")) if frame else ""
    doc = Doc(title=title or FALLBACK_TITLE, date=today or clock.today_iso(),
              exceptions=list(frame.get("jargon_exceptions", [])) if frame else [])
    assumed = {a["question"]: plain(a["default"]) for a in (frame["assumptions"] if frame else []) if a["default"].strip()}
    seen = {"needs": set(), "nevers": set(), "decided": set()}
    doc.held_back = roomgates.playback_blockers(root, valid, records.digest_requirements(loaded[0]["requirement"]))

    def add(bucket, name, text):
        text = plain(text)
        if text and _fold(text) not in seen[name]:
            seen[name].add(_fold(text))
            bucket.append(text)

    for r in reqs:
        kind, statement = r["kind"], plain(r["statement"])
        if r["source"] == "asr":
            doc.asr_statements.append(statement)
        if kind == "open-question":
            doc.unsure.append((statement, assumed.get(r["id"])))
            continue
        quote = plain(r.get("quote", "")) if not r.get("personal_data") else ""
        if r["source"] == "asr" and quote:
            doc.told.append((CAPTIONS_LEAD, LQ + quote + RQ, ""))
        elif quote:
            doc.told.append(("", LQ + quote + RQ, " " + _source_note(r)))
        else:
            doc.told.append(("", statement, " " + _source_note(r)))
        add({"need": doc.needs, "constraint": doc.nevers, "decision-made": doc.decided, "commitment": doc.decided}[kind],
            {"need": "needs", "constraint": "nevers", "decision-made": "decided", "commitment": "decided"}[kind], statement)
    if frame:
        for g in frame["gaps"]:                      # CR-8: an unresolved gap is a labelled assumption with its default
            if g["state"] == "open" and plain(g["what"]):
                doc.unsure.append((plain(g["what"]), plain(g["default"]) or None))
        for s in frame["stakeholders"]:
            for n in s["needs"]:
                add(doc.needs, "needs", n)
            for n in s["must_nevers"]:
                add(doc.nevers, "nevers", n)
    return doc


def scan(doc):
    """Every problem in the document's own text (the fixed text is jargon-free by construction and tested)."""
    out = []
    groups = (("title", [doc.title]), ("What you told us", [t[1] for t in doc.told]), ("What we think you need", doc.needs),
              ("What must never happen", doc.nevers), ("What has been decided or agreed", doc.decided),
              ("What we are not sure about", [q for q, _a in doc.unsure]),
              ("our working assumptions", [a for _q, a in doc.unsure if a]))
    for name, items in groups:
        for i, text in enumerate(items, 1):
            for p in jargon_problems(text, doc.exceptions):
                out.append("%s, item %d: %s" % (name, i, p))
    for i, s in enumerate(doc.asr_statements, 1):
        if YOU_SAID.search(_fold(s)):
            out.append("a statement taken from the call captions says you said it (item %d): captions are not verbatim "
                       "speech, so the document never says so" % i)
    return out


# ------------------------------------------------------------------------------------------------------ outputs

def _md(text):
    t = re.sub(r"([\\`*_\[\]()#<>~|!])", r"\\\1", text)
    return re.sub(r"^([-+]|[0-9]+\.)", lambda m: "\\" + m.group(1), t)


def to_markdown(doc):
    L = ["# %s" % _md(doc.title), "", LEAD, "", "## What you told us", ""]
    L += ["- %s%s%s" % (lead, _md(t), note) for lead, t, note in doc.told] or ["Nothing yet."]
    L += ["", "## What we think you need", "", "### What you need", ""]
    L += ["- %s" % _md(t) for t in doc.needs] or ["Nothing recorded yet."]
    L += ["", "### What must never happen", ""]
    L += ["- %s" % _md(t) for t in doc.nevers] or ["Nothing recorded yet."]
    L += ["", "### What has been decided or agreed", ""]
    L += ["- %s" % _md(t) for t in doc.decided] or ["Nothing has been decided yet."]
    L += ["", "## What we are not sure about", ""]
    if doc.unsure:
        for q, a in doc.unsure:
            L.append("- %s" % _md(q))
            L.append("  - %s" % (("Until we hear otherwise we will assume: %s" % _md(a)) if a
                                  else "We have no working assumption yet."))
        L += ["", ASK]
    else:
        L.append("Nothing to confirm yet.")
    L += ["", "---", "", FOOTER, "", "Prepared on %s." % doc.date, ""]
    return "\n".join(L)


CSS = ("body{font-family:system-ui,-apple-system,sans-serif;line-height:1.5;margin:0;background:#fff;color:#1c1c1c}"
       "main{max-width:42rem;margin:0 auto;padding:2rem 1rem}h1{font-size:1.6rem}h2{font-size:1.2rem;margin-top:2rem}"
       "h3{font-size:1rem;margin-top:1.25rem}li{margin:.35rem 0}.note{color:#555}footer{margin-top:2.5rem;color:#555;"
       "border-top:1px solid #ccc;padding-top:1rem}@media (prefers-color-scheme:dark){body{background:#161616;color:#eee}"
       ".note,footer{color:#aaa}footer{border-color:#444}}")


def _h(text):
    return html.escape(text, quote=True)


def _ul(items, empty):
    """`items` are strings, or (fixed lead, text, fixed note) triples."""
    if not items:
        return "<p>%s</p>" % _h(empty)
    rows = [_h("".join(t)) if isinstance(t, tuple) else _h(t) for t in items]
    return "<ul>\n%s\n</ul>" % "\n".join("<li>%s</li>" % r for r in rows)


def to_html(doc):
    unsure = ""
    if doc.unsure:
        rows = []
        for q, a in doc.unsure:
            rows.append("<li>%s<br><span class=\"note\">%s</span></li>" % (
                _h(q), _h(("Until we hear otherwise we will assume: %s" % a) if a else "We have no working assumption yet.")))
        unsure = "<ul>\n%s\n</ul>\n<p>%s</p>" % ("\n".join(rows), _h(ASK))
    else:
        unsure = "<p>Nothing to confirm yet.</p>"
    parts = [
        "<!doctype html>", "<html lang=\"en\">", "<head>", "<meta charset=\"utf-8\">",
        "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">",
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">", "<title>%s</title>" % _h(doc.title),
        "<style>%s</style>" % CSS, "</head>", "<body>", "<main>", "<h1>%s</h1>" % _h(doc.title), "<p>%s</p>" % _h(LEAD),
        "<h2>What you told us</h2>", _ul(doc.told, "Nothing yet."), "<h2>What we think you need</h2>",
        "<h3>What you need</h3>", _ul(doc.needs, "Nothing recorded yet."), "<h3>What must never happen</h3>",
        _ul(doc.nevers, "Nothing recorded yet."), "<h3>What has been decided or agreed</h3>",
        _ul(doc.decided, "Nothing has been decided yet."), "<h2>What we are not sure about</h2>", unsure,
        "<footer>", "<p>%s</p>" % _h(FOOTER), "<p>Prepared on %s.</p>" % _h(doc.date), "</footer>", "</main>", "</body>",
        "</html>", ""]
    return "\n".join(parts)


# -------------------------------------------------------------------------------------------------------- files

def _out_dir(root, create):
    """The real output folder, or None when it does not exist and `create` is false. Refuses a link or a file in the way."""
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
            raise RenderError("%s must be a real folder (no symlink, no file in the way)" % OUT_DIR)
    return cur


def _check_target(path):
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode) or st.st_nlink > 1:
        raise RenderError("%s is a link, a hardlink or not a plain file, so it is not overwritten" % Path(path).name)


def _write(path, data):
    tmp = "%s.tmp" % path
    try:
        os.unlink(tmp)
    except OSError:
        pass
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _remove_outputs(root):
    """A failed render leaves no earlier document behind (only our two plain files; links are left alone)."""
    try:
        d = _out_dir(root, create=False)
    except RenderError:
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
    """Render both files. Returns a Result: `written` (paths), `problems` (nothing was written), `notes`, `skipped`."""
    res = Result()
    root = Path(root)
    doc = build(root, today)
    if not doc.told and not doc.unsure:
        res.skipped = "no requirements yet, so there is nothing to render"
        return res
    if doc.held_back:       # CR-10: what a client will see blocks; an earlier copy is removed so a stale one never looks current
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
            _check_target(d / name)
        others = sorted(n for n in os.listdir(d) if n not in NAMES and not n.endswith(".tmp"))
        for name, text in ((NAMES[0], to_markdown(doc)), (NAMES[1], to_html(doc))):
            _write(str(d / name), text.encode("utf-8"))
            res.written.append(str(d / name))
        if others:
            res.notes.append("%d other file(s) in deliverables/what-we-heard were left alone" % len(others))
    except RenderError as e:
        res.written = []
        res.problems = [str(e)]
    except OSError as e:
        res.written = []
        res.problems = ["the document could not be written (%s)" % (e.strerror or "an operating-system error")]
    return res


def close_step(root, today=None):
    """What `eng close` runs for a room: render, and return the notes to print (one line each, every problem ends with
    `Next:`). Never raises: a document that cannot be made must not stop the person saving their work."""
    try:
        res = render_room(root, today)
    except RenderError as e:
        return ["the what-we-heard document was not rendered (%s). Next: eng doctor" % e]
    except Exception as e:   # noqa: BLE001 (a processor that crashes must not block a close; the work is already saved)
        return ["the what-we-heard document was not rendered (%s). Next: eng doctor" % type(e).__name__]
    notes = list(res.notes)
    if res.held_back:
        notes.append("the what-we-heard document was NOT rendered and any earlier copy was removed (the client playback gate "
                     "blocks it): %s. Next: eng open <alias> frame, fix what it names, then eng close again"
                     % "; ".join(res.held_back[:6]))
    elif res.problems:
        notes.append("the what-we-heard document was NOT rendered and any earlier copy was removed: %s. Next: fix the "
                     "wording in the requirements or the frame (or list an everyday word in jargon_exceptions with a "
                     "reason), then eng close again" % "; ".join(res.problems[:6]))
    elif res.written:
        notes.append("rendered deliverables/what-we-heard (Markdown and HTML)")
    return notes
