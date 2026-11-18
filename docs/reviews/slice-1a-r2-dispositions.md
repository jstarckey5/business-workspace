# Cold review round 2 (security and mechanics): dispositions, as of 2026-11-18
Report: `slice-1a-r2-security-mechanics.md` (1 blocker, 5 majors, 12 minors). State at the pause: fixes exist for every item except those marked open; the PRs named below were not all merged.
| Item | Disposition | Where |
|---|---|---|
| B1 free session writes tests/spikes/docs that the owner runs | Fixed: write-deny for every non-admin profile in both walls and the pin, sys.path order fixed | PR #43 (open) |
| M1 pre-push `Approved-by` rule inverted | Fixed on a branch, not pushed | branch `fix/04b-cold-review` (worktree a2058d08) |
| M2 G2 passes an invented personal-data requirement | Fixed: `quote_hash` recomputed from a `quote_span` | PR #38 (open, includes #35 and #36) |
| M3 damaged suppression stops suppressing | Fixed | PR #39 (merged) |
| M4 tombstone digests never consulted | Fixed (salt-independent key not built: N-08a-1) | PR #39 (merged) |
| M5 nested instruction files and CONTEXT.md writable | Fixed (both emissions, scanner in every directory) | PR #43 (open) |
| Minor 1 pre-push skips folders with `.git` | Fixed on a branch | `fix/04b-cold-review` |
| Minor 2 doctor transport check, second push URL | Fixed on a branch | `fix/04b-cold-review` |
| Minor 3 scan misses UTF-16 and two-line secrets | Fixed (UTF-32 and base64 not scanned) | PR #43 |
| Minor 4 G1 attestation digest | Dropped on purpose: CR-3 removes the attestation | PR #38 note |
| Minor 5 `eng new` domains and commit scope | Fixed | PR #38 |
| Minor 6 free text from outside in B' records | Fixed (hashed pointer); superseded in part by CR-4b raw mail | PR #39; rework in progress |
| Minor 7 unsubscribe reply with no flag | Fixed | PR #39 |
| Minor 8 erase-contact not re-runnable | Fixed | PR #39 |
| Minor 9 review-branch path list capped at 40 | Fixed on a branch | `fix/04b-cold-review` |
| Minor 10 `.bw-container.json` writable | Fixed | PR #43 |
| Minor 11 `.derived` and lesson-candidates | Decided (N-11) | PR #43 |
| Minor 12 process identity by `p_comm` (PLAUSIBLE) | Handled on a branch or recorded as a limit | `fix/04b-cold-review` |
