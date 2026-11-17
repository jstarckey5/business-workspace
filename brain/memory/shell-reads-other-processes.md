# A sandboxed shell reads other processes' arguments and environment
Symptom: A sandboxed command listed the argument list, environment and working folder of other processes of the same user.
Cause: The sandbox does not hide the process table, so anything on argv or in the environment is visible to a concurrent session.
Fix: Never put a client alias, client text, token or session id on argv or in the environment; the launcher passes an opaque id and uses a private file.
Tags: sandbox, secrets, launcher
Source: docs/adr/0005-spike-process-exposure-terminal-only.md
Cost note: One short note; saves a leak that no scan of the repo would ever find.
