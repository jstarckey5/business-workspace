# A hook that prints allow and then crashes still allows
Symptom: A hook printed an allow decision and then exited with an error, yet the tool ran.
Cause: The printed allow is honoured even when the hook exits non-zero, and every hook failure except exit code 2 lets the tool run.
Fix: A hook never prints allow; it blocks with exit 2 or a deny output, and wraps the whole guard so any crash exits 2. Treat hooks as accident protection, never as the boundary.
Tags: hooks, permissions
Source: docs/adr/0003-spike-hooks-and-bash-rules.md
Cost note: One short note; saves a guard that fails open without anyone noticing.
