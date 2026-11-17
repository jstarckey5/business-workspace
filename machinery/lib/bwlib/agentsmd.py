"""Checks on AGENTS.md and CLAUDE.md (first W13 checks, DESIGN 3.1)."""
from pathlib import Path

BEGIN = "<!-- standing-orders:begin -->"
END = "<!-- standing-orders:end -->"


def extract_block(text):
    """Return the text between the marker lines, or raise ValueError naming the marker problem."""
    lines = text.split("\n")
    begins = [i for i, l in enumerate(lines) if l == BEGIN]
    ends = [i for i, l in enumerate(lines) if l == END]
    if len(begins) != 1 or len(ends) != 1:
        raise ValueError("AGENTS.md must contain exactly one begin marker line and one end marker line")
    if begins[0] >= ends[0]:
        raise ValueError("AGENTS.md end marker comes before the begin marker")
    return "".join(l + "\n" for l in lines[begins[0] + 1:ends[0]])


def check_agents_md(root):
    root = Path(root)
    problems = []
    try:
        agents = (root / "AGENTS.md").read_text(encoding="utf-8")
        orders = (root / "design" / "standing-orders.txt").read_text(encoding="utf-8")
    except OSError as e:
        return ["cannot read %s" % e.filename]
    try:
        if extract_block(agents) != orders:
            problems.append("AGENTS.md: the text between the standing-orders markers differs from "
                            "design/standing-orders.txt (bytes, trailing newline included)")
    except ValueError as e:
        problems.append(str(e) + " (marker problem)")
    try:
        if (root / "CLAUDE.md").read_text(encoding="utf-8") != "@AGENTS.md\n":
            problems.append("CLAUDE.md must contain exactly '@AGENTS.md' and a newline")
    except OSError:
        problems.append("CLAUDE.md is missing")
    return problems
