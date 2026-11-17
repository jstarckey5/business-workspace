# A subagent starts without the shopping rule
Symptom: A subagent worked without the context-shopping rule or the pre-fetched basket the parent had.
Cause: The prompt hook does not fire for a subagent's brief, and a child inherits only the always-loaded files, not the parent's conversation, skills or appended text.
Fix: Copy the whole shopping rule into every sub-brief and give the child ids, never text; it fetches its own context itself.
Tags: subagents, context, shopping
Source: docs/adr/0004-spike-injection-fence-child.md
Cost note: One short note; saves a child that guesses instead of shopping.
