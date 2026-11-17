# Progress (read this first after a context compaction)

Read order after a compaction or resume: this file, `docs/decisions.md`, `specs/00-index.md`, `docs/checklists/OWNER-TODO.md`, `specs/NEXT.md`.

**Mode:** OWNER OVERRIDE of 2026-11-17 (see `docs/decisions.md` section 1): build specs 00 to 12 in one session, builder merges each PR (merge commit) after tests pass, independent cold review per slice in `docs/reviews/`, ONE final report at the end (none between specs). Owner also allowed up to 4 parallel subagents (worktree isolation; each opens its own PR, the builder merges). PR helper: scratchpad `pr.sh` (push via bw-push, create PR, merge, sync main); always `gh api user --jq .login` = jstarckey5 first. NEVER `git add -A` while agent worktrees exist unless `.claude/worktrees/` is ignored (it now is).

**Headless agent calls used (shared counter `~/.local/state/business-workspace/headless-calls.json`, limit 150):** see that file; 20 used by the builder before the parallel spike authors started (allowances: flags 36, hooks 22, injection 26, process 5).

## State
| Spec | Status | PRs | Notes |
|---|---|---|---|
| 00 | done | #1, #2, #3 | foundations |
| 01d | done | #4 | decisions, external-question drafts |
| 01a | in progress | #5 (harness, items 2-3) + 4 agent PRs (items 1, 4-5, 6-9/11, 10) | gating items 2, 3 PASS (ADR 0002) |
| 01c | in progress (agent) | | prepared checklist; owner-run |
| 02a | in progress | PR1 #7 merged (policy, profiles, generator, canary fixtures) | PR2 (adapter, launcher, pre-launch checks) and PR3 (control plane, pin) wait for spike results |

## Next
Collect agent PRs, merge, write docs/spikes-summary.md and the 01a status block; 02a PR2/PR3; delegate 04a (records) to a parallel agent; then 04b, 07a, 08a, 09a; cold review of slice 1a.
