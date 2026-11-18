"""The factual handoff (spec 04b; blueprint 2 and 8): what a cold reader needs, written BY SCRIPT from the records and the
git state, plus up to three lines a person types. Typed facts only: ids, enums, dates and counts (never record
prose), so a handoff cannot carry client text into a derived view by accident.

A handoff lists the tips it replaces (`based_on_handoffs`); a tip is a handoff no other handoff lists. Two tips mean
two people closed without seeing each other's handoff: both are shown and the next close supersedes both.
"""
import re

from . import records, status

LINE_MAX = 300
HEAD = re.compile(r"[0-9a-f]{7,64}")


class HandoffError(ValueError):
    pass


def tips(handoffs):
    """Sorted ids of the handoffs no other handoff supersedes. `handoffs` is {id: validated record}."""
    superseded = {h for rec in handoffs.values() for h in rec.get("based_on_handoffs", [])}
    return sorted(i for i in handoffs if i not in superseded)


def clean_line(text, what):
    t = text.strip() if isinstance(text, str) else ""
    if not t:
        raise HandoffError("the %s line is empty" % what)
    if len(t) > LINE_MAX:
        raise HandoffError("the %s line is longer than %d characters" % (what, LINE_MAX))
    if any(ord(c) < 32 or ord(c) == 127 for c in t):
        raise HandoffError("the %s line must be plain text on one line" % what)
    return t


def facts_for(container_dir, *, head, branch, people_ids=None, unclosed=0, away=None, pushed_to=None, author_check=None):
    """Typed facts about the container right now. Never raises on a record problem: the counts say how many."""
    facts = status.collect(container_dir, people=people_ids, author_check=author_check)
    out = {"head": head, "branch": branch, "counts": status.counts(facts)}
    if unclosed:
        out["recovered_unclosed_sessions"] = unclosed
    if away:
        out["away"] = away
    return out


def write(container_dir, kind, *, person, head, lines, facts):
    """Create the handoff record; returns (path, tips it supersedes)."""
    if not HEAD.fullmatch(head or ""):
        raise HandoffError("the repository has no commit to base a handoff on")
    existing = records.load_all(container_dir, kind)[0]["handoff"]
    based_on = tips(existing)
    path = records.create_record(container_dir, "handoff", {
        "person": person, "based_on_head": head, "based_on_handoffs": based_on, "facts": facts,
        "human_lines": list(lines)})
    return path, based_on
