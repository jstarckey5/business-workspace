"""The delta-table check (spec 03; DESIGN 3.4 and 12 W4): section 14 of DESIGN.md lists every rule of the reference
blueprint that this design overrides. A row is a violation when

  1. its 'Where specified' cell names a file or a section (heading) that does not exist, or
  2. the place it cites does not state the replacement (a phrase listed for the row in machinery/audit/delta-checks.json),
  3. a spec states the REPLACED rule: a stale pattern for the row matches a line of specs/NN*.md or specs/formats.md.

Rule 3 is data-driven on purpose: no program can decide that two sentences contradict, so each row carries the regular
expression of the old rule and an example sentence that a self-test must catch. A new row without an entry is reported
(info); an entry that matches no row is a failure (a reworded or removed row).
"""
import os
import re
from dataclasses import dataclass
from pathlib import Path

import jsonload

from . import brainfiles
from .brainfiles import Issue

DESIGN = "design/DESIGN.md"
DATA = "machinery/audit/delta-checks.json"
SPEC_FILE = re.compile(r"(?:\d\d[a-z]?-.*|formats)\.md")
EXPLAINS = re.compile(r"\b(?:blueprint|overrid\w*|replaced|retired|section 14|DESIGN 14)\b", re.I)
REF = re.compile(r"`(?P<file>[A-Za-z0-9_./-]+)`(?:\s+(?P<sec>\d+(?:\.\d+)*)(?![\w.]))?")


class DeltaError(ValueError):
    pass


@dataclass
class Row:
    index: int
    blueprint: str
    replaced_by: str
    where: str


def parse_table(text):
    lines = text.split("\n")
    start = next((i for i, l in enumerate(lines) if re.match(r"## 14\.", l)), None)
    if start is None:
        raise DeltaError("DESIGN.md has no section 14 (the table of overrides of the reference blueprint)")
    rows = []
    for l in lines[start + 1:]:
        if l.startswith("## "):
            break
        if not l.startswith("|"):
            continue
        cells = [c.strip() for c in l.strip().strip("|").split("|")]
        if all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
            continue
        if len(cells) != 3:
            raise DeltaError("a row of the section 14 table does not have three cells")
        rows.append(cells)
    if len(rows) < 2:
        raise DeltaError("DESIGN.md section 14 holds no table rows")
    return [Row(n, *cells) for n, cells in enumerate(rows[1:], 1)]       # rows[0] is the header


def where_refs(cell):
    """[(file, section or None)] for every backticked path in a 'Where specified' cell."""
    return [(m.group("file"), m.group("sec")) for m in REF.finditer(cell) if "/" in m.group("file") or "." in m.group("file")]


def section_text(text, sec):
    """The text of the section whose heading starts with the number `sec` (up to the next heading of the same or a higher
    level), or None."""
    lines = text.split("\n")
    pat = re.compile(r"(#{1,6})\s+%s(?:\.?\s|\.?$)" % re.escape(sec))
    for i, l in enumerate(lines):
        m = pat.match(l)
        if not m:
            continue
        level, body = len(m.group(1)), [l]
        for nxt in lines[i + 1:]:
            h = re.match(r"(#{1,6})\s", nxt)
            if h and len(h.group(1)) <= level:
                break
            body.append(nxt)
        return "\n".join(body)
    return None


def _load_data(root):
    try:
        d = jsonload.loads(brainfiles.read_text(Path(root) / DATA))
    except (brainfiles.BrainFileError, ValueError):
        return None, Issue("delta-table", DATA, "the delta check data is missing or cannot be read", next="restore %s" % DATA)
    rows = d.get("rows") if isinstance(d, dict) else None
    ok = isinstance(rows, list) and all(
        isinstance(r, dict) and isinstance(r.get("row"), str) and r["row"]
        and isinstance(r.get("must_contain"), list) and isinstance(r.get("stale"), list)
        and all(isinstance(s, dict) and isinstance(s.get("pattern"), str) and isinstance(s.get("example"), str)
                for s in r["stale"]) for r in rows)
    if not ok:
        return None, Issue("delta-table", DATA, "the delta check data is malformed (rows with row, must_contain and stale)")
    return rows, None


def _spec_files(root):
    d = Path(root) / "specs"
    try:
        names = sorted(n for n in os.listdir(d) if SPEC_FILE.fullmatch(n))
    except OSError:
        return []
    return [d / n for n in names]


def check(root):
    root = Path(root)
    try:
        design = brainfiles.read_text(root / DESIGN, max_bytes=2_000_000)
        rows = parse_table(design)
    except brainfiles.BrainFileError:
        return [Issue("delta-table", DESIGN, "design/DESIGN.md cannot be read, so the delta table cannot be checked")]
    except DeltaError as e:
        return [Issue("delta-table", DESIGN, str(e))]
    issues = []
    data, bad = _load_data(root)
    if bad:
        issues.append(bad)
    places = {}                       # row index -> text of the places it cites (None when a reference is broken)
    for r in rows:
        refs = where_refs(r.where)
        if not refs:
            issues.append(Issue("delta-table", DESIGN, "row %d: 'Where specified' names no file or heading" % r.index))
            places[r.index] = None
            continue
        texts, broken = [], False
        for f, sec in refs:
            parts = Path(f).parts
            if Path(f).is_absolute() or ".." in parts:
                issues.append(Issue("delta-table", DESIGN, "row %d: 'Where specified' names %s, a path outside the repo" % (r.index, f)))
                broken = True
                continue
            try:
                body = brainfiles.read_text(root / f, max_bytes=2_000_000)
            except brainfiles.BrainFileError:
                issues.append(Issue("delta-table", DESIGN, "row %d: 'Where specified' names %s, which does not exist" % (r.index, f),
                                    next="fix the cell, or restore the file"))
                broken = True
                continue
            if sec:
                part = section_text(body, sec)
                if part is None:
                    issues.append(Issue("delta-table", DESIGN, "row %d: %s has no section %s" % (r.index, f, sec),
                                        next="fix the cell, or restore the heading"))
                    broken = True
                    continue
                body = part
            texts.append(body)
        places[r.index] = None if broken else "\n".join(texts)
    if data is None:
        return issues
    issues += _check_entries(root, rows, data, places)
    return issues


def _check_entries(root, rows, data, places):
    issues, matched = [], {}
    for entry in data:
        hits = [r for r in rows if entry["row"].lower() in r.blueprint.lower()]
        if len(hits) != 1:
            issues.append(Issue("delta-table", DATA, "check entry %r matches %s of the table (a reworded, removed or ambiguous "
                                                     "row)" % (entry["row"], "no row" if not hits else "more than one row"),
                                next="update %s to match DESIGN section 14" % DATA))
            continue
        matched[hits[0].index] = entry
    for r in rows:
        if r.index not in matched:
            issues.append(Issue("delta-table", DESIGN, "row %d: no check entry in %s" % (r.index, DATA), level="info",
                                next="add an entry for this row to %s" % DATA))
    specs = [(p, p.read_text(encoding="utf-8", errors="replace").split("\n")) for p in _spec_files(root)]
    for idx, entry in sorted(matched.items()):
        row = rows[idx - 1]
        text = places.get(idx)
        if text is not None:
            low = text.lower()
            for phrase in entry["must_contain"]:
                if phrase.lower() not in low:
                    issues.append(Issue("delta-table", DESIGN, "row %d: the place it cites does not state the replacement "
                                                               "(missing: %s)" % (idx, phrase),
                                        next="make 'Where specified' point at the text that states: %s" % row.replaced_by[:80]))
        for s in entry["stale"]:
            try:
                rx = re.compile(s["pattern"], re.I)
            except re.error:
                issues.append(Issue("delta-table", DATA, "check entry %r has an invalid regular expression" % entry["row"]))
                continue
            for path, lines in specs:
                for n, line in enumerate(lines, 1):
                    if rx.search(line) and not EXPLAINS.search(line):
                        issues.append(Issue("delta-table", "specs/%s:%d" % (path.name, n),
                                            "row %d: this spec states a rule that DESIGN section 14 replaces (%s); the table "
                                            "says: %s" % (idx, row.blueprint[:60], row.replaced_by[:80]),
                                            next="state the replacement in the spec, or update the row"))
    return issues
