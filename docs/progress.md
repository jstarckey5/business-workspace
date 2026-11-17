# Progress (read this first after a context compaction)

Read order after a compaction or resume: this file, `docs/decisions.md`, `specs/00-index.md`, `docs/checklists/OWNER-TODO.md`, `specs/NEXT.md`.

**Mode:** OWNER OVERRIDE of 2026-11-17 (see `docs/decisions.md` section 1): build specs 00 to 12 in one session, builder merges each PR (merge commit) after tests pass, independent cold review per slice in `docs/reviews/`, ONE final report at the end (none between specs). PR helper: scratchpad `pr.sh` (push via bw-push, create PR, merge, sync main); always `gh api user --jq .login` = jstarckey5 first.

**Headless agent calls used so far:** 0 of 150

## State
| Spec | Status | PRs | Notes |
|---|---|---|---|
| 00 | done | #1, #2, #3 | 129 unit + 70 integration tests; real `setup.sh` run once; doctor green |
| 01d | done | #4 | docs/decisions.md, docs/external-questions.md; 11 tests |

## Next
01a (Claude spikes; headless budget), 01c (owner checklist), 02a ...
