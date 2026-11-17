# machinery/audit

**Holds:** the weekly audit's data and entry script (spec 03). Run it with `./machinery/bin/eng audit` or `python3 -I machinery/audit/run.py`; `eng status` shows when it is next due (weekly, no scheduler) and `eng audit --budgets` prints the files each agent loads for each working directory.

- `agent-loading.json`: what Claude and Codex load per working directory. Claude's rules are verified (DESIGN 1.1, 10); Codex's are the documented facts of DESIGN 5 used as data and **unverified** (no agent session was run).
- `delta-checks.json`: one entry per row of the delta table (DESIGN 14): phrases the cited place must state, and a pattern for the replaced rule, each with an example the self-test must catch.
- `run.py`: the audit without the `eng` wrapper.

The audit runs: content (router, rules register, skills, lenses, facts, memory, maps, `CONTEXT.md`), lessons (schema, scanner, expired, stale verdicts, opposite orders), contradictions (facts, stated budgets), budgets per agent per working directory (W13), specs without tests, the delta table (W4) and client names in the brain. A finding is `FAIL`, `WARN` or `INFO`, names the rule and the place, never a value, and ends with `Next:`. A check that crashes is a failure, never a pass; the identifier provider fails closed.

**Must never contain:** client data.
