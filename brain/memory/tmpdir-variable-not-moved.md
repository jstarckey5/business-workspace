# The agent's temp folder setting does not move the shell's temp folder
Symptom: A session still wrote scripts under the default temp folder after the agent's own temp folder setting was changed.
Cause: The agent's temp folder variable does not change the shell's TMPDIR, so the in-session script write allowance stays where it was.
Fix: Treat the default agent temp folder as a writable path in the room profile instead of relying on the variable.
Tags: sandbox, paths
Source: docs/adr/0004-spike-injection-fence-child.md
Cost note: One short note; saves a writable path nobody planned for.
