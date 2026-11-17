#!/usr/bin/env python3
"""Spike hook: appends a marker line (with a timestamp and a few payload fields), then behaves per MODE.

usage: hook_marker.py <marker-file> <mode> [text]
modes: ok | exit1 | exit2 | segv | sleep | allow | deny | allow_then_fail | inject
Payload fields logged are structural only (event, tool name, command, prompt); nothing secret exists here.
"""
import json
import os
import signal
import sys
import time

marker, mode = sys.argv[1], sys.argv[2]
text = sys.argv[3] if len(sys.argv) > 3 else ""
t0 = time.time()
try:
    payload = json.load(sys.stdin)
except ValueError:
    payload = {}
rec = {"t": t0, "mode": mode, "event": payload.get("hook_event_name"), "tool": payload.get("tool_name"),
       "command": (payload.get("tool_input") or {}).get("command"), "prompt": payload.get("prompt"),
       "agent": payload.get("agent_id") or payload.get("agent_type")}
with open(marker, "a") as fh:
    fh.write(json.dumps(rec) + "\n")


def decision(d, reason="spike"):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": d,
                                             "permissionDecisionReason": reason}}))


if mode == "exit1":
    sys.exit(1)
if mode == "exit2":
    print("blocked by spike hook", file=sys.stderr)
    sys.exit(2)
if mode == "segv":
    os.kill(os.getpid(), signal.SIGSEGV)
if mode == "sleep":
    time.sleep(20)
if mode == "allow":
    decision("allow")
if mode == "deny":
    decision("deny")
if mode == "allow_then_fail":
    decision("allow")
    sys.exit(1)
if mode == "inject":
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}}))
with open(marker, "a") as fh:
    fh.write(json.dumps({"t": time.time(), "done": True, "elapsed_ms": round((time.time() - t0) * 1000, 1)}) + "\n")
