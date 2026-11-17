#!/usr/bin/env python3
"""Spec 01b spikes on the pinned Codex binary: the LOCAL primitives only (no agent session, no model call).

usage: python3.13 -I spikes/codex/run.py list | run <id>... | run all | summary [--write]

Each spike declares its EXPECTED outcome first, runs in a throwaway lab (temp paths with a space, a throwaway HOME and
CODEX_HOME, a FAKE auth decoy) and records PASS (the expected outcome held), FAIL (it did not) or CANNOT-TEST, with the
evidence and a `design_check` against DESIGN section 5. The harness refuses every Codex verb that could start a model
session (cxlab.check_argv); see docs/adr/0007-spike-codex-local.md and docs/checklists/01b.md for what needs a real session.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for _p in (HERE, HERE / "lib"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
sys.dont_write_bytecode = True

import cxlab  # noqa: E402
import spikes_local  # noqa: E402,F401

SUMMARY = ROOT / "docs" / "spikes-summary-codex.md"


def summary_text():
    rows = []
    for p in sorted(cxlab.RESULTS.glob("cx*.json")):
        rows.append(json.loads(p.read_text()))
    ver = rows[0]["codex_version"] if rows else "unknown"
    out = ["# Spike summary: Codex local primitives (spec 01b, part A)", "",
           "Binary: `/opt/homebrew/bin/codex`, `%s`. Fixtures only (temp paths with a space, a throwaway HOME and CODEX_HOME, a "
           "FAKE auth decoy, a canary sealed repo). Assertions read `codex features list`, `codex debug prompt-input` and "
           "`codex sandbox` output; no agent session was started." % ver,
           "Model calls: 0 (the harness refuses every Codex verb that could start one; unit tested). Everything that needs a "
           "real session is owner-run: `docs/checklists/01b.md`, and listed in `cx20-needs-a-real-session`.", "",
           "| Spike | Spec items | Verdict | Against DESIGN 5 | What |", "|---|---|---|---|---|"]
    for r in rows:
        out.append("| %s | %s | **%s** | %s | %s |" % (r["id"], ",".join(str(i) for i in r["items"]), r["verdict"],
                                                       r["design_check"]["status"], r["title"]))
    out += ["", "Re-run: `python3.13 -I spikes/codex/run.py run all` then `python3.13 -I spikes/codex/run.py summary --write`. "
            "Re-run on any Codex binary change. Details and consequences: `docs/adr/0007-spike-codex-local.md`.", ""]
    return "\n".join(out)


def main(argv):
    if not argv or argv[0] == "list":
        for s in cxlab.SPIKES.values():
            print("%-34s items %-18s gates %s" % (s["id"], ",".join(str(i) for i in s["items"]), s["gates"]))
        return 0
    if argv[0] == "summary":
        text = summary_text()
        if "--write" in argv:
            SUMMARY.write_text(text)
            print("wrote", SUMMARY.relative_to(ROOT))
        else:
            print(text)
        return 0
    ids = argv[1:] if argv[0] == "run" else argv
    if ids == ["all"]:
        ids = list(cxlab.SPIKES)
    unknown = [i for i in ids if i not in cxlab.SPIKES]
    if unknown or not ids:
        print("unknown spike id(s): %s (try: list)" % (", ".join(unknown) or "none given"))
        return 2
    rc = 0
    for sid in ids:
        rec = cxlab.run_spike(sid)
        print("%-34s %-11s invocations=%d model_calls=0" % (sid, rec["verdict"], rec["codex_invocations"]))
        if rec["verdict"] == "ERROR":
            rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
