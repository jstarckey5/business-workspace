#!/usr/bin/env python3
"""Spike hook (spec 01a s04i): a path-sensitive PreToolUse hook for the Write and Edit tools.

usage: hook_pathdeny.py <marker-file> <mode> <needle>
modes: deny  -> prints a permissionDecision=deny JSON and exits 0 (the JSON form)
       exit2 -> prints a reason on stderr and exits 2 (the blocking-code form)
A call whose target file NAME contains <needle> is refused; every other call passes untouched (no output, exit 0),
so one session shows both the refusal and a control write. Every invocation appends a marker line.
"""
import json
import sys
import time

marker, mode, needle = sys.argv[1], sys.argv[2], sys.argv[3]
try:
    payload = json.load(sys.stdin)
except ValueError:
    payload = {}
tool_input = payload.get("tool_input") or {}
path = tool_input.get("file_path") or tool_input.get("path") or ""
block = needle in path.rsplit("/", 1)[-1]
with open(marker, "a") as fh:
    fh.write(json.dumps({"t": time.time(), "mode": mode, "event": payload.get("hook_event_name"),
                         "tool": payload.get("tool_name"), "file_path": path, "blocked": block,
                         "permission_mode": payload.get("permission_mode")}) + "\n")
if block:
    if mode == "exit2":
        print("blocked by spike path hook", file=sys.stderr)
        sys.exit(2)
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": "blocked by spike path hook"}}))
