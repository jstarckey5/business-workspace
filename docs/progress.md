# Progress (read this first after a context compaction)

Read order after a compaction or resume: this file, `docs/decisions.md` (sections 1, 6, 6.1, 7), `specs/00-index.md`, `docs/checklists/OWNER-TODO.md`, `specs/NEXT.md`, `docs/spikes-summary.md`, `docs/reviews/`.

**Mode:** OWNER OVERRIDE of 2026-11-17: build specs 00 to 12 in one session, builder merges each PR (merge commit) after tests pass, independent cold review per slice (`docs/reviews/`), ONE final report. Up to **6** parallel subagents (raised from 4 by the owner; worktree isolation; they open PRs, the builder merges). Common sub-brief: scratchpad `BRIEF-COMMON.md`. PR helper: scratchpad `pr.sh`. Always `gh api user --jq .login` = jstarckey5 before any push; push via `machinery/bin/bw-push`.
**Test procedure:** run each tree's own `machinery/lib/eng.py` (the `machinery/bin/eng` wrapper in a worktree points at the main checkout), unit and integration as two parallel processes; test the PR tree, merge main into it, test again, then merge on GitHub. Pre-commit in a worktree needs `BW_CONFIG_DIR` set to a throwaway tools file whose `sealed_repo_path` is the real sealed checkout.
**Resolved:** the mid-session sandbox was caused by a `.claude/settings.json` the builder added to its own folder (decisions.md 6.1). The wall is NOT installed in the builder folder (`.claude/settings.json` is gitignored; `eng doctor --install-wall` installs it after the real-data gate).

**Headless calls:** 130 of 225 (cap raised from 150 to 200 and then 225 by the owner on 2026-11-17; shared counter `~/.local/state/business-workspace/headless-calls.json`). Allowances this round: 05a 8, 07a 6, 09a 6, 02b its own.

**Owner stop and resume (2026-11-17):** the owner paused the build, then said to continue; the four stopped authors were resumed and finished (04b PR3, 07a PR1, 08a PR2/3; 02b still running).

## State (origin/main = after #30)
| Spec | Status |
|---|---|
| 00, 01d | done |
| 01a Claude spikes | done (`docs/spikes-summary.md`, ADRs 0002-0006) |
| 01c owner checklist | built, awaiting owner verification |
| 02a policy/adapter/launch/pin | done; wall tests 7/7; cold-review fixes merged (#16) |
| 03 brain | done (#13, #20) |
| 04a records/status/intake | done |
| 04b approvals, close, open, hooks, pre-push, doctor | built and merged (#15, #23, #27); awaiting owner verification of positive paths (`docs/checklists/04b.md`) |
| 06 new-piece | done (#25); real GitHub creation owner-run |
| 07a clients first document | PR1 merged (#26: registry, `eng new`, frame record, G0 to G2, routing); PR3 (frame playbook), PR4 (renderer) with an author; PR2 (intake/consent), PR5 (seal checks), PR6 (verification), `bw-clients` skeleton to come |
| 08a CRM | built and merged (#28 to #30; `bw-business` #1); awaiting owner verification (`docs/checklists/08a.md`) |
| 01b Codex | built, awaiting owner verification |
| 02b Codex adapter and skills generation | with an author |
| 05a context shop core | with an author |
| 09a outreach | with an author |
| 02c, 07d, 07e, slices 2 to 5 | not started |

Sub repos `bw-clients`, `bw-business` (skeleton merged), `bw-outreach` exist (private, only the owner as collaborator) and are cloned under `pieces/` (gitignored). The main repo has 2 collaborators (expected; `expected_collaborators` in the per-machine tools file, decisions.md 7).

## Reviews
- `docs/reviews/slice-1a-partial-security-mechanics.md` (3 blockers, 5 majors, 13 minors) with dispositions in `slice-1a-partial-dispositions.md`.
- A cold security+mechanics review of 04b, 07a PR1 and 08a is running; its report and dispositions go to `docs/reviews/`.
- Open follow-ups: intake TOCTOU (m6); nested `.git` config/hooks verification (m10); Edit-glob rules for nested CLAUDE.md need a real-session probe; NEXT.md N-5 (the room profile's `writes` list is not enforced by the wall).

## Next
1. Merge 07a PR3/PR4, 05a, 09a, 02b as they arrive (test, merge main, test, merge).
2. Then 07a PR2/PR5/PR6, 07e, 02c, 07d; slice 1a and 1b cold reviews (consistency and buildability lenses still to run); then slices 2 to 5 (07b, 05b, 08b, 09b, 07c, 10, 11, 12) with a cold review each.
3. Owner-run steps stay in `docs/checklists/OWNER-TODO.md`; nothing marked done that a person must run.
