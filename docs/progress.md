# Progress (read this first after a context compaction)

Read order after a compaction or resume: this file, `docs/decisions.md` (sections 1, 6, 6.1), `specs/00-index.md`, `docs/checklists/OWNER-TODO.md`, `specs/NEXT.md`, `docs/spikes-summary.md`, `docs/reviews/`.

**Mode:** OWNER OVERRIDE of 2026-11-17: build specs 00 to 12 in one session, builder merges each PR (merge commit) after tests pass, independent cold review per slice (`docs/reviews/`), ONE final report. Up to 4 parallel subagents (worktree isolation; they open PRs, the builder merges). PR helper: scratchpad `pr.sh`. Always `gh api user --jq .login` = jstarckey5 before any push; push via `machinery/bin/bw-push`.
**Resolved:** the mid-session sandbox was caused by a `.claude/settings.json` the builder added to its own folder (decisions.md 6.1). The wall is NOT installed in the builder folder (`.claude/settings.json` is gitignored; `eng doctor --install-wall` installs it after the real-data gate).

**Headless calls:** 130 of 225 (cap raised from 150 to 200 and then 225 by the owner on 2026-11-17; shared counter `~/.local/state/business-workspace/headless-calls.json`). 04b has an allowance of 6.

## State (origin/main)
| Spec | Status |
|---|---|
| 00, 01d | done |
| 01a Claude spikes | done (all items recorded, all previously blocked spikes PASS; `docs/spikes-summary.md`, ADRs 0002-0006) |
| 01c owner checklist | built, awaiting owner verification (OWNER-TODO) |
| 02a policy/adapter/launch/pin | done; agent-tier wall tests 7/7 pass; cold-review fixes merged (#16) |
| 03 brain | done (#13, #20) |
| 04a records/status/intake | built (PR1 #9, PR2 via queue #10) |
| 04b approvals/close/open/hooks/doctor | PR1+PR2 merged (#23); PR3 (hooks, doctor) with an author |
| 01b Codex | built, awaiting owner verification (#19; Codex stays open-pieces-only) |
| 02b Codex adapter, 07a clients, 08a CRM | with authors (parallel) |
| 09a, 05a, 06, 07e, 02c, slices 2-5 | not started |

Sub repos `bw-clients`, `bw-business`, `bw-outreach` exist (private, only the owner as collaborator) and are cloned under `pieces/` (gitignored); `registry/pieces.yaml` has `pending: false`.

## Reviews
`docs/reviews/slice-1a-partial-security-mechanics.md` (3 blockers, 5 majors, 13 minors) with dispositions in `slice-1a-partial-dispositions.md`. Open follow-ups: wire the git-author check into close/validate and a pre-push hook + doctor transport identity (04b); intake TOCTOU (m6); nested `.git` config/hooks verification (m10); Edit-glob rules for nested CLAUDE.md need a real-session probe.

## Next
1. Merge 04b PR1 after the author rebases; then 04b PR2/3, 03 PR2, 01b.
2. Then 07a, 08a, 09a (sub repos exist), 05a, 06, 07e; slice-1a cold review (full), then slices 1b to 5 with a cold review each.


## STOPPED BY THE OWNER (2026-11-17): resume here
The owner asked to stop everything. All four background agents were stopped (04b PR3, 02b, 07a, 08a) and their orphan test runners killed. Nothing is running. **Nothing was merged or pushed after PR #25** (spec 06). `origin/main` = 2566689.

**Headless calls:** 130 of 225 (cap raised from 150 to 200 and then 225 by the owner on 2026-11-17).

**Done and merged on origin/main:** 00, 01d, 01a, 02a, 03, 04a, 04b PR1+PR2 (#23), 06 (#25), 01b (built, owner-run), 01c (built, owner-run); sub repos `bw-clients`, `bw-business`, `bw-outreach` created and cloned; two cold-review rounds of 1a (partial) fixed.

**Stopped mid-work (uncommitted or unpushed in agent worktrees under `.claude/worktrees/`; nothing lost, resume by reading the worktree):**
| Worktree | Branch | State |
|---|---|---|
| agent-a2058d0800515c623 | `spec/04b-approvals-3` | 04b PR3 (hooks, doctor): 3 unpushed commits, clean tree |
| agent-ad469bbdb77429787 | `worktree-agent-ad469bbdb77429787` | 02b (Codex adapter, skills generation): 26 uncommitted files |
| agent-abf63fb25884d3ce8 | `spec/07a-1-room` | 07a PR1 (clients room): 32 uncommitted files |
| agent-ad47e772f13b61c0a | `spec/08a-2-import-erasure` | 08a PR2 (import, erasure): 15 uncommitted files + 1 unpushed commit |
To resume: either continue each agent (SendMessage to its id if still addressable) or start a fresh agent per worktree with the same brief (see this file's earlier sections and the specs), then merge their PRs the same way (`pr.sh`).

**Not started:** 05a (context shop core), 09a (outreach), 07e (PDF renderer, needs 07a), 02c (conformance harness), 07d, slices 2 to 5, the full slice-1a/1b cold reviews. Open follow-ups from the review: wire the git-author check into close/validate, a pre-push hook + doctor transport identity (04b PR3), intake TOCTOU (m6), Edit-glob nested CLAUDE.md probe in a real session.
