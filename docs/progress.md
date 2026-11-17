# Progress (read this first after a context compaction)

Read order after a compaction or resume: this file, `docs/decisions.md` (sections 1, 6, 6.1), `specs/00-index.md`, `docs/checklists/OWNER-TODO.md`, `specs/NEXT.md`, `docs/spikes-summary.md`, `docs/reviews/`.

**Mode:** OWNER OVERRIDE of 2026-11-17: build specs 00 to 12 in one session, builder merges each PR (merge commit) after tests pass, independent cold review per slice (`docs/reviews/`), ONE final report. Up to 4 parallel subagents (worktree isolation; they open PRs, the builder merges). PR helper: scratchpad `pr.sh`. Always `gh api user --jq .login` = jstarckey5 before any push; push via `machinery/bin/bw-push`.
**Resolved:** the mid-session sandbox was caused by a `.claude/settings.json` the builder added to its own folder (decisions.md 6.1). The wall is NOT installed in the builder folder (`.claude/settings.json` is gitignored; `eng doctor --install-wall` installs it after the real-data gate).

**Headless calls:** 121 of 150 (shared counter `~/.local/state/business-workspace/headless-calls.json`). 04b has an allowance of 6.

## State (origin/main)
| Spec | Status |
|---|---|
| 00, 01d | done |
| 01a Claude spikes | done (all items recorded, all previously blocked spikes PASS; `docs/spikes-summary.md`, ADRs 0002-0006) |
| 01c owner checklist | built, awaiting owner verification (OWNER-TODO) |
| 02a policy/adapter/launch/pin | done; agent-tier wall tests 7/7 pass; cold-review fixes merged (#16) |
| 03 brain | PR1 merged (#13); PR2 (`spec/03-brain-2`) with an author |
| 04a records/status/intake | built (PR1 #9, PR2 via queue #10) |
| 04b approvals/close/open/hooks/doctor | with an author: PR #15 open (approve + sentinel; conflicts with main after the review fixes; author asked to rebase) |
| 01b Codex | with an author (local primitives + manual owner checklist; Codex stays open-pieces-only) |
| 07a, 08a, 09a, 05a, 06, 07e, slices 2-5, 02b, 02c | not started (07a/08a/09a/05a/06 wait for 04b) |

Sub repos `bw-clients`, `bw-business`, `bw-outreach` exist (private, only the owner as collaborator) and are cloned under `pieces/` (gitignored); `registry/pieces.yaml` has `pending: false`.

## Reviews
`docs/reviews/slice-1a-partial-security-mechanics.md` (3 blockers, 5 majors, 13 minors) with dispositions in `slice-1a-partial-dispositions.md`. Open follow-ups: wire the git-author check into close/validate and a pre-push hook + doctor transport identity (04b); intake TOCTOU (m6); nested `.git` config/hooks verification (m10); Edit-glob rules for nested CLAUDE.md need a real-session probe.

## Next
1. Merge 04b PR1 after the author rebases; then 04b PR2/3, 03 PR2, 01b.
2. Then 07a, 08a, 09a (sub repos exist), 05a, 06, 07e; slice-1a cold review (full), then slices 1b to 5 with a cold review each.
