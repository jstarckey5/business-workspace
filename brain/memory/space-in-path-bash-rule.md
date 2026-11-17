# A Bash rule for a path with a space never matches
Symptom: An allow rule for a command in a folder whose path contains a space never matches, and a deny rule for it does not block.
Cause: The rule parser splits on whitespace; only the form with the path in double quotes matched, and a quoted deny blocks only that one spelling.
Fix: Write the path in double quotes inside the rule, Bash("<abs path>":*), keep a positive and a negative probe, and never rest a protection on a Bash deny rule.
Tags: bash, paths, permissions
Source: docs/adr/0003-spike-hooks-and-bash-rules.md
Cost note: One short note; saves a silent permission failure that looks like it works.
