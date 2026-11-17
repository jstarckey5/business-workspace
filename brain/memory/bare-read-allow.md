# A bare Read allow lifts the folder confinement
Symptom: A session could read files outside its working folder after a bare Read allow rule was added.
Cause: A bare Read allow is blanket: it removes the working-directory confinement.
Fix: Never emit a bare Read allow; rely on the default in-folder read, --add-dir=<abs path> and path-scoped rules.
Tags: sandbox, paths, permissions
Source: docs/adr/0006-spike-launch-flags.md
Cost note: One short note; saves a quiet widening of what a session can read.
