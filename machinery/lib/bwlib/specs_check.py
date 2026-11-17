"""Specs without tests (spec 03; DESIGN 3.4, W4).

Every numbered spec file (`specs/NN[a-z]-name.md`, not the index) must have a section whose heading contains 'Tests'
with real content (not empty and not a placeholder). `specs/TESTS.md` is the single owner table: every owner it names
must be a spec file that exists (a dangling reference), and a test id a spec cites or owns that the other side does not
list is a warning.
"""
import os
import re
from pathlib import Path

from . import brainfiles
from .brainfiles import Issue

SPEC = re.compile(r"(\d\d[a-z]?)-.+\.md")
PLACEHOLDER = re.compile(r"(?i)^\s*(?:tbd|todo|none|n/a|\(?fill at the end\)?|\.\.\.)\s*\.?\s*$")
TEST_ID = re.compile(r"\b([WT]\d+[a-z]?(?:-[A-Za-z']+)?)\b")
ROW = re.compile(r"^\|(?P<first>[^|]+)\|\s*(?P<owner>\d\d[a-z]?)\b", re.M)
STEM = re.compile(r"[WT]\d+")
MIN_CHARS = 12


def _specs(root):
    d = Path(root) / "specs"
    try:
        names = sorted(os.listdir(d))
    except OSError:
        return {}
    out = {}
    for n in names:
        m = SPEC.fullmatch(n)
        if m and n != "00-index.md":
            out[m.group(1)] = d / n
    return out


def _tests_section(text):
    """The lines under the first heading that contains 'Tests', or None."""
    lines = text.split("\n")
    for i, l in enumerate(lines):
        if re.match(r"#{2,4}\s", l) and "Tests" in l:
            body = []
            for nxt in lines[i + 1:]:
                if re.match(r"#{1,4}\s", nxt):
                    break
                body.append(nxt)
            return body
    return None


def check(root):
    root = Path(root)
    issues = []
    specs = _specs(root)
    cited = {}
    for num, path in specs.items():
        where = "specs/" + path.name
        try:
            text = brainfiles.read_text(path, max_bytes=300_000)
        except brainfiles.BrainFileError:
            issues.append(Issue("spec-without-tests", where, "the spec cannot be read as text, so its tests cannot be checked"))
            continue
        body = _tests_section(text)
        if body is None:
            issues.append(Issue("spec-without-tests", where, "the spec has no Tests section (a spec without tests is not built)",
                                next="add a '## Tests (write first)' section naming ids from specs/TESTS.md"))
            continue
        content = [l for l in body if l.strip() and not PLACEHOLDER.match(l)]
        if sum(len(l.strip()) for l in content) < MIN_CHARS:
            issues.append(Issue("spec-without-tests", where, "the Tests section is empty or a placeholder",
                                next="name the tests, with ids from specs/TESTS.md"))
            continue
        cited[num] = set(TEST_ID.findall("\n".join(body)))
    try:
        table = brainfiles.read_text(root / "specs" / "TESTS.md", max_bytes=300_000)
    except brainfiles.BrainFileError:
        return issues + [Issue("dangling-reference", "specs/TESTS.md", "the test ownership table is missing or unreadable")]
    listed = {}                                     # test id -> owner spec number (a row can name several ids)
    for m in ROW.finditer(table):
        for tid in TEST_ID.findall(m.group("first")):
            listed.setdefault(tid, m.group("owner"))
        if m.group("owner") not in specs:
            first = TEST_ID.findall(m.group("first"))
            issues.append(Issue("dangling-reference", "specs/TESTS.md", "%s is owned by spec %s, which is not a spec file in specs/"
                                % (first[0] if first else "a test", m.group("owner"))))
    stems = {STEM.match(t).group(0) for t in listed}
    for num, ids in sorted(cited.items()):
        for tid in sorted(ids):
            if tid not in listed and STEM.match(tid).group(0) not in stems:
                issues.append(Issue("test-ownership", "specs/" + specs[num].name,
                                    "the Tests section cites %s, which specs/TESTS.md does not list" % tid, level="warn",
                                    next="add the test to specs/TESTS.md or fix the id"))
    for tid, owner in sorted(listed.items()):
        stem = STEM.match(tid).group(0)
        if owner in cited and not any(STEM.match(c).group(0) == stem for c in cited[owner]):
            issues.append(Issue("test-ownership", "specs/" + specs[owner].name,
                                "specs/TESTS.md gives %s to spec %s, but its Tests section does not cite %s" % (tid, owner, stem),
                                level="warn", next="cite the test in the spec's Tests section"))
    return issues
