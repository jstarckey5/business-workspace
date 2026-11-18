"""AGENTS.md structure checks (spec 03; DESIGN 3.1; W13 first half).

AGENTS.md is the always-loaded router and is GENERIC (CR-25): the two standing orders (a marked block, byte-equal to
design/standing-orders.txt), the piece map, the context-shopping rule (a marked block, byte-equal to
machinery/templates/shopping-rule.txt so a sub-brief template can carry the same text), the skill index, output rules,
escalation and working rules. The twelve starred client invariants and the client operating rules live only in the client
folders: `machinery/templates/room/agents.tmpl` (copied into each room by `eng new`, and into the clients piece's generated
file). This module checks the structure of both; the budgets and the standing orders reuse `runner.check_budgets` and
`agentsmd.check_agents_md`; every bullet rule, in either file, must have an entry in the rules register.
"""
import re
from collections import OrderedDict
from pathlib import Path

from . import agentsmd, brainfiles, pieces, roomkit, rules, runner, skills
from .brainfiles import Issue

SHOP_BEGIN = "<!-- shopping:begin -->"
SHOP_END = "<!-- shopping:end -->"
HEADINGS = ("Piece map", "Context shopping", "Skills", "Output rules", "Escalation", "Working rules")
RULE_SECTIONS = {"Output rules": "output", "Escalation": "escalation", "Working rules": "working"}
CLIENT_HEADINGS = ("The twelve invariants", "Client rules")
CLIENT_WHERE = "machinery/templates/room/agents.tmpl"
MAX_BULLETS = {"Output rules": 10, "Escalation": 6, "Skills": 12}
MAX_PIECE_MAP_LINES = 9            # DESIGN says 8 lines; one more for the intro sentence
INVARIANTS = 12
SKILL_LINE = re.compile(r"([a-z][a-z0-9-]*) \((model-invocable|explicit-only)[^)]*\)")
PIECE_ID = re.compile(r"`(pc_[a-z0-9_]+)`")
PATH_REF = re.compile(r"`((?:brain|machinery|design|docs|specs|registry)/[A-Za-z0-9_./-]*)`")
WHERE = "AGENTS.md"


def sections(text):
    """{heading: [lines]} for every '## ' section (a heading's lines run to the next '## ' heading)."""
    out, cur = OrderedDict(), None
    for line in text.split("\n"):
        if line.startswith("## "):
            cur = line[3:].strip()
            out[cur] = []
        elif cur is not None:
            out[cur].append(line)
    return out


def extract_shopping(text):
    """The text between the shopping marker lines (one trailing newline per line), or None."""
    lines = text.split("\n")
    begins = [i for i, l in enumerate(lines) if l == SHOP_BEGIN]
    ends = [i for i, l in enumerate(lines) if l == SHOP_END]
    if len(begins) != 1 or len(ends) != 1 or begins[0] >= ends[0]:
        return None
    return "".join(l + "\n" for l in lines[begins[0] + 1:ends[0]])


def _bullets(lines, offset=0):
    return [(n, l[2:]) for n, l in enumerate(lines, offset) if l.startswith("- ")]


def _line_of(text, heading):
    for n, l in enumerate(text.split("\n"), 1):
        if l == "## " + heading or l.startswith("## " + heading):
            return n
    return 1


def _check_shopping(root, text, issues):
    canon_path = Path(root) / "machinery" / "templates" / "shopping-rule.txt"
    try:
        canon = brainfiles.read_text(canon_path)
    except brainfiles.BrainFileError:
        issues.append(Issue("shopping-rule", "machinery/templates/shopping-rule.txt", "the canonical shopping rule is missing"))
        return
    block = extract_shopping(text)
    if block is None:
        issues.append(Issue("shopping-rule", WHERE, "needs exactly one pair of %s ... %s marker lines" % (SHOP_BEGIN, SHOP_END)))
    elif block != canon:
        issues.append(Issue("shopping-rule", WHERE, "the shopping rule differs from machinery/templates/shopping-rule.txt "
                                                    "(the sub-brief template copies that file)"))
    if '"<abs path>/ctx"' not in canon:
        issues.append(Issue("shopping-rule", "machinery/templates/shopping-rule.txt",
                            'must show the double-quoted "<abs path>/ctx" spelling (a path with a space breaks every other)'))
    if not re.search(r"(?s)prompt hook.{0,120}does NOT reach subagents", canon):
        issues.append(Issue("shopping-rule", "machinery/templates/shopping-rule.txt",
                            "must say the prompt hook does NOT reach subagents, so every sub-brief carries the rule "
                            "(docs/spikes-summary.md, finding 8)"))


def _scoped(reg, scope):
    return [r for r in reg if r.get("scope", "root") == scope]


def _check_register(root, text, secs, issues):
    reg = _scoped(rules.load(root), "root")
    by_line = {}
    for r in reg:
        if isinstance(r.get("line"), str):
            by_line.setdefault(r["line"], r)
    used = set()
    for heading, kind in RULE_SECTIONS.items():
        if heading not in secs:
            continue
        base = _line_of(text, heading)
        for n, b in _bullets(secs[heading], base + 1):
            r = by_line.get(b)
            if r is None or r.get("kind") != kind:
                issues.append(Issue("rule-no-cost-note", "%s:%d" % (WHERE, n),
                                    "this rule has no entry of kind %s in brain/facts/rules.json, so it has no cost note "
                                    "or prune path" % kind, next="add it to brain/facts/rules.json or delete the line"))
            else:
                used.add(b)
    for r in reg:
        if isinstance(r.get("line"), str) and r["line"] not in used:
            issues.append(Issue("dangling-reference", "brain/facts/rules.json",
                                "entry %s has no matching line in AGENTS.md" % r.get("id", "?"),
                                next="delete the entry or restore the line"))
    for n, line in enumerate(text.split("\n"), 1):
        if line.startswith("- IV-"):
            issues.append(Issue("agents-md", "%s:%d" % (WHERE, n), "the client invariants live only in the client folders "
                                "(%s), never in this generic file (CR-25)" % CLIENT_WHERE,
                                next="move the line to %s" % CLIENT_WHERE))


def _check_client_rules(root, issues):
    """The client template: the twelve invariants and the client rules, each with a register entry scoped `clients`."""
    try:
        text = brainfiles.read_text(Path(root) / CLIENT_WHERE)
    except brainfiles.BrainFileError:
        issues.append(Issue("agents-md", CLIENT_WHERE, "the client rules template is missing, so a new room would carry no "
                                                       "client invariants", next="restore it from version control"))
        return
    secs = sections(text)
    for h in CLIENT_HEADINGS:
        if h not in secs:
            issues.append(Issue("agents-md", CLIENT_WHERE, "missing section '## %s'" % h))
    try:
        roomkit.client_rules_block(root)
    except roomkit.KitError as e:
        issues.append(Issue("agents-md", CLIENT_WHERE, str(e)))
    inv = _bullets(secs.get("The twelve invariants", []))
    if len(inv) != INVARIANTS:
        issues.append(Issue("invariant", CLIENT_WHERE, "the invariants section must hold exactly %d one-line items (it has %d)"
                            % (INVARIANTS, len(inv))))
    reg = _scoped(rules.load(root), "clients")
    by_line = {r["line"]: r for r in reg if isinstance(r.get("line"), str)}
    used = set()
    for heading, kinds in (("The twelve invariants", ("invariant",)), ("Client rules", ("output", "escalation", "working"))):
        if heading not in secs:
            continue
        base = _line_of(text, heading)
        for n, b in _bullets(secs[heading], base + 1):
            r = by_line.get(b)
            if r is None or r.get("kind") not in kinds:
                issues.append(Issue("rule-no-cost-note", "%s:%d" % (CLIENT_WHERE, n),
                                    "this rule has no entry (scope clients, kind %s) in brain/facts/rules.json, so it has no "
                                    "cost note or prune path" % "/".join(kinds),
                                    next="add it to brain/facts/rules.json or delete the line"))
            else:
                used.add(b)
    for r in reg:
        if isinstance(r.get("line"), str) and r["line"] not in used:
            issues.append(Issue("dangling-reference", "brain/facts/rules.json",
                                "entry %s has no matching line in %s" % (r.get("id", "?"), CLIENT_WHERE),
                                next="delete the entry or restore the line"))
    n_inv = sum(1 for r in reg if r.get("kind") == "invariant")
    if n_inv != INVARIANTS:
        issues.append(Issue("invariant", "brain/facts/rules.json", "the register must hold exactly %d client invariants (it has %d)"
                            % (INVARIANTS, n_inv)))


def _check_counts(secs, issues):
    for heading, cap in MAX_BULLETS.items():
        n = len(_bullets(secs.get(heading, [])))
        if n > cap:
            issues.append(Issue("agents-md", WHERE, "section '%s' has %d items (at most %d, DESIGN 3.1)" % (heading, n, cap)))
    pm = [l for l in secs.get("Piece map", []) if l.strip()]
    if len(pm) > MAX_PIECE_MAP_LINES:
        issues.append(Issue("agents-md", WHERE, "section 'Piece map' has %d lines (at most %d)" % (len(pm), MAX_PIECE_MAP_LINES)))


def _check_skill_index(root, secs, issues):
    entries = {}
    for _n, b in _bullets(secs.get("Skills", [])):
        m = SKILL_LINE.fullmatch(b.split(":", 1)[0]) if ":" in b else None
        if not m:
            issues.append(Issue("agents-md", WHERE, "a skill index line must read '- <name> (model-invocable|explicit-only): "
                                                    "<what it does>'"))
            continue
        entries[m.group(1)] = m.group(2)
    have = {s["name"]: s for s in skills.load(root)}
    for name in sorted(set(entries) - set(have)):
        issues.append(Issue("dangling-reference", WHERE, "skill '%s' is in the index but brain/skills/%s does not exist"
                            % (name, name)))
    for name in sorted(set(have) - set(entries)):
        issues.append(Issue("agents-md", WHERE, "skill '%s' exists in brain/skills but is not in the skill index" % name))
    for name in sorted(set(entries) & set(have)):
        label = "model-invocable" if have[name]["invocation"] == "model" else "explicit-only"
        if entries[name] != label:
            issues.append(Issue("agents-md", WHERE, "skill '%s' is listed as %s but its SKILL.md says %s"
                                % (name, entries[name], label)))


def _check_piece_map(root, secs, issues):
    try:
        reg = {p["id"] for p in pieces.load(root)}
    except (ValueError, OSError):
        issues.append(Issue("map-drift", "registry/pieces.yaml", "the registry is missing or invalid, so the piece map "
                                                                 "cannot be checked"))
        return
    mapped = set(PIECE_ID.findall("\n".join(secs.get("Piece map", []))))
    for pid in sorted(mapped - reg):
        issues.append(Issue("dangling-reference", WHERE, "the piece map names %s, which registry/pieces.yaml does not have" % pid))
    for pid in sorted(reg - mapped):
        issues.append(Issue("map-drift", WHERE, "registry/pieces.yaml has %s, which the AGENTS.md piece map does not list" % pid))


def _check_paths(root, text, issues):
    seen = set()
    for n, line in enumerate(text.split("\n"), 1):
        for ref in PATH_REF.findall(line):
            if any(c in ref for c in "<>*{}$") or ref in seen:
                continue
            seen.add(ref)
            p = Path(root) / ref
            if not (p.is_dir() if ref.endswith("/") else p.exists()):
                issues.append(Issue("dangling-reference", "%s:%d" % (WHERE, n), "%s does not exist" % ref))


def check(root):
    """Every structural problem with AGENTS.md (and CLAUDE.md), as Issues."""
    root = Path(root)
    issues = [Issue("budget", WHERE, p) for p in runner.check_budgets(root)]
    issues += [Issue("standing-orders", WHERE, p) for p in agentsmd.check_agents_md(root)]
    try:
        text = brainfiles.read_text(root / "AGENTS.md", max_bytes=200_000)
    except brainfiles.BrainFileError:
        return issues + [Issue("agents-md", WHERE, "AGENTS.md is missing or unreadable")]
    secs = sections(text)
    for h in HEADINGS:
        if h not in secs:
            issues.append(Issue("agents-md", WHERE, "missing section '## %s'" % h))
    _check_counts(secs, issues)
    issues += rules.check(root)
    _check_register(root, text, secs, issues)
    _check_client_rules(root, issues)
    _check_shopping(root, text, issues)
    _check_skill_index(root, secs, issues)
    _check_piece_map(root, secs, issues)
    _check_paths(root, text, issues)
    return issues
