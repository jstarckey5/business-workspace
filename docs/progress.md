# Progress (read this first after a context compaction)

Read order after a compaction or resume: this file, `docs/decisions.md` (sections 1 and 6), `specs/00-index.md`, `docs/checklists/OWNER-TODO.md`, `specs/NEXT.md`, `docs/spikes-summary.md`.

**Mode:** OWNER OVERRIDE of 2026-11-17 (decisions.md section 1): build specs 00 to 12 in one session, builder merges, cold review per slice, ONE final report. Up to 4 parallel subagents allowed (worktree isolation). **Since mid-session the shell is sandboxed (decisions.md section 6): no `gh`/push/PR/merge, no state-dir writes, so no headless calls and no counter updates. Work is committed locally and queued on `build/queued-*` branches; the owner pushes (OWNER-TODO 0.1).**

**Headless calls:** 97 of 150 at last count (shared counter file; the builder used 20, spike authors 77). No more can be made from a sandboxed shell.

## State
| Spec | Status | Where |
|---|---|---|
| 00 foundations | done, merged (#1-#3) | origin/main |
| 01d decisions | done, merged (#4) | origin/main |
| 01a Claude spikes | built (partly awaiting owner verification): items 1-9, 11 recorded (ADR 0002, 0003, 0004, 0006; `docs/spikes-summary.md`); s04o, s08b, s09 not run; item 10 (ADR 0005) (ADR 0005, merged locally) | PRs #5, #8 merged; hooks + injection branches merged locally on `build/queued-1` |
| 01c owner checklist | built, awaiting owner verification: `docs/checklists/01c.md`, `OWNER-TODO-01c.md`, `spikes/owner/` (merged locally); item 5 must be done before 04b | local |
| 02a policy/adapter | PR1 merged (#7); PR2 (adapter, launch, prelaunch, sessions) and PR3 (pin, repin, W14; agent-tier wall tests written, NOT run) committed on `build/queued-1`: built, awaiting owner verification (OWNER-TODO 0.6, 0.7) | local |
| 04a records | PR1 merged (#9); PR2 (status, index, intake, people, pieces validation) by an author on branch `spec/04a-records-2` | local worktree |
| 04b, 07a, 08a, 09a (slice 1a rest) | not started | |
| slices 1b to 5 | not started | |

Tests on `build/queued-1`: 476 unit + 81 integration, all green (`./machinery/bin/eng test --all`).

## Not built (stopped here; see the final report)
04b (approvals, close, launcher verbs, hooks, doctor), 07a/08a/09a (they need `gh repo create`, which the sandbox blocks), slices 1b to 5, the cold reviews. 04a PR2 was with a parallel author (branch `spec/04a-records-2` in worktree agent-ae8688d830ee69d2b); if it finished, merge it locally into `build/queued-1`.

## Next
0. The owner pushes `build/queued-1` (OWNER-TODO 0.1) and runs 0.3, 0.6, 0.7 and the 01c items.
1. Collect the two remaining authors (item 10 + 01c; 04a PR2): merge their local branches into the queue.
2. 02a PR3 (control plane, pin/repin, root settings, `docs/hooks`-relevant rules from ADR 0003 R1-R7), then 04b, 07a, 08a, 09a, then the slice-1a cold review (`docs/reviews/`).
3. The owner pushes the queue (OWNER-TODO 0.1) and runs the unrun spikes (0.3).
