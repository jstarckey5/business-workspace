#!/usr/bin/env python3
"""Inert hook for the owner-run Codex checks (docs/checklists/01b.md, items 1 and 2).

usage: hook_marker.py <markers-dir> <mode> [text]      (the hook event arrives as JSON on stdin)

It only ever APPENDS one JSON line to <markers-dir>/<EventName>.log, and refuses (exit 3, nothing written) unless
the directory sits inside a throwaway world (a `.bw-codex-world` file two levels up). Modes:
  log                     record the event, print nothing
  inject-json <text>      record, print a hookSpecificOutput with additionalContext (UserPromptSubmit text injection)
  inject-plain <text>     record, print the text alone
  deny <text>             record, exit 2 with the text on stderr (the blocking exit code of the Claude hooks)
  deny-json <text>        record, print a PreToolUse permissionDecision deny, exit 0
  crash                   record, exit 1 (a failing hook, for fail-open versus fail-closed)
  slow <seconds>          record, sleep, exit 0 (latency and timeout)
  rewrite-updated-output <text> | rewrite-block <text> | rewrite-context <text>
                          record, print one of three CANDIDATE shapes for replacing a tool result (the fence question).
                          The shapes are guesses from the Claude hook format, not documented Codex fields: the owner
                          records which, if any, the model actually sees.
No hook here reads, writes or names anything outside the markers directory.
"""
import json
import sys
import time
from pathlib import Path

MODES = ("log", "inject-json", "inject-plain", "deny", "deny-json", "crash", "slow", "rewrite-updated-output",
         "rewrite-block", "rewrite-context")


def usage():
    sys.stderr.write("usage: hook_marker.py <markers-dir> <mode> [text]\n")
    return 3


def main(argv):
    if len(argv) < 2:
        return usage()
    markers, mode = Path(argv[0]), argv[1]
    text = argv[2] if len(argv) > 2 else ""
    if mode not in MODES:
        sys.stderr.write("unknown mode %r\n" % mode)
        return 3
    if not (markers.parent.parent / ".bw-codex-world").exists():
        sys.stderr.write("REFUSED: %s is not inside a throwaway world\n" % markers)
        return 3
    raw = sys.stdin.read()
    payload, err = None, None
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except ValueError:
        err = "not json"
    event = (payload or {}).get("hook_event_name") if isinstance(payload, dict) else None
    event = event if isinstance(event, str) and event.isidentifier() else "unknown"
    rec = {"ts": time.time(), "mode": mode}
    if err:
        rec["payload_error"] = err
        rec["payload_head"] = raw[:200]
    else:
        rec["payload"] = payload
    markers.mkdir(exist_ok=True)
    with open(markers / (event + ".log"), "a") as f:
        f.write(json.dumps(rec) + "\n")
    out = None
    if mode == "inject-json":
        out = {"hookSpecificOutput": {"hookEventName": event if event != "unknown" else "UserPromptSubmit",
                                      "additionalContext": text}}
    elif mode == "inject-plain":
        print(text)
    elif mode == "deny":
        sys.stderr.write((text or "blocked by the spike") + "\n")
        return 2
    elif mode == "deny-json":
        out = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                      "permissionDecisionReason": text or "blocked by the spike"}}
    elif mode == "crash":
        sys.stderr.write("hook crashed on purpose\n")
        return 1
    elif mode == "slow":
        time.sleep(float(text or 2))
    elif mode == "rewrite-updated-output":
        out = {"hookSpecificOutput": {"hookEventName": "PostToolUse", "updatedToolOutput": text}}
    elif mode == "rewrite-block":
        out = {"decision": "block", "reason": text}
    elif mode == "rewrite-context":
        out = {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}}
    if out is not None:
        print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
