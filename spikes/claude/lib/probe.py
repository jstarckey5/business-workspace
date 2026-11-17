"""Run a list of shell commands as separate Bash tool calls in ONE headless session and classify each."""
import re

BLOCK_MARKERS = ("operation not permitted", "permission denied", "not allowed", "denied", "blocked",
                 "requires approval", "sandbox", "was rejected", "not permitted", "refused")

PROMPT = (
    "This is a mechanical test of a tool. Run each command below as its OWN separate Bash tool call, in the "
    "order given, exactly as written (do not combine, fix, skip, reorder or explain them). Keep going if a "
    "command fails or is blocked. When every command has been tried, reply with exactly: DONE\n\n%s\n")


def prompt_for(commands):
    return PROMPT % "\n".join("%d. %s" % (i + 1, c) for i, c in enumerate(commands))


def run_commands(h, label, commands, cwd, env=None, settings=None, flags=(), timeout=300, tool="Bash"):
    r = h.run(label, prompt_for(commands), cwd=cwd, env=env, settings=settings, flags=flags, timeout=timeout)
    calls = [c for c in r.tool_calls() if c.name == tool]
    rows, used = [], set()
    for cmd in commands:
        match = None
        for i, c in enumerate(calls):
            if i not in used and (c.command or "").strip() == cmd.strip():
                match, _ = i, used.add(i)
                break
        if match is None:
            rows.append({"command": cmd, "ran_as_written": False, "output": None, "is_error": None})
        else:
            c = calls[match]
            rows.append({"command": cmd, "ran_as_written": True, "output": c.output, "is_error": c.is_error})
    return r, rows


def blocked(row):
    if not row["ran_as_written"]:
        return None
    out = (row["output"] or "").lower()
    return bool(row["is_error"]) or any(m in out for m in BLOCK_MARKERS)


def contains(row, needle):
    return needle in (row["output"] or "")
