# Progress (read this first after a context compaction or a resume)

## PAUSED by the owner (2026-11-18, second pause): everything is stopped, resume from here
No agent, test run, limiter wait or monitor is running. `origin/main` = `de1cd48` (#64). No PR is open. Read also: `docs/decisions.md` sections 7 to 10, `docs/handoff-lighten-workspace.md` (the live plan), `specs/later.md` (deferred), `specs/NEXT.md` (RP-1 to RP-3, N-07a-R1 to R4), `docs/checklists/OWNER-TODO.md`, `docs/reviews/` (round 3: `slice-r3-security-mechanics.md`), `docs/build/README.md`.

**Account and CPU rules (owner requirements):** this project uses ONLY `jstarckey5`, through its own gh config folder `~/.config/business-workspace/gh` (tools file key `gh_config_dir`, decisions.md section 10): `export GH_CONFIG_DIR="$HOME/.config/business-workspace/gh"` before any `gh`/`bw-push`; never run `gh auth switch`. The Mac stays under 60% CPU: every full test run goes through ONE shared limiter, `docs/build/limit-run.sh` copied to `/private/tmp/bw-limiter/limit-run.sh` with `D="/private/tmp/bw-limiter/slots"` (2 slots; `-k` subsets bypass the queue); unit, then integration, then `--slow` on the merged tree; the session scratchpad gets wiped, so keep helpers under `/private/tmp/bw-*` and in `docs/build/`. Headless `claude -p`: 155 of 225 used.

**Merged since the first pause:** #43 wall and scan fixes, #38 07a stack, #45 04b fixes, #46 WP0, #48 slow-test tier, #49 and #50 scanner and pre-push fixes, #51 to #53 wording, #54 09a (and `bw-outreach` #1), #55 WP5 (CRM erasure and mail import removed, runbook), #56 gh config folder, #57 WP3 (plan-checking scripts removed, DESIGN draft 8), #58 WP1 and WP2 (rules-only Claude generator, `enforce: rules|os`, web allowed except admin), #59 round-3 review report, #60 WP4 (ctx ledger removed), #61 09a review fixes, #62 07a rework (no G1, one frame gate, light intake, severity warn or block), #63 07d (real-data gate docs, subprocessors, backup, runbooks), #64 rooms review fixes. Round-3 majors: M1, M3, M4, M5 fixed, M2 accepted (CR-20).

**Unmerged work (nothing lost):**
| What | Branch / worktree | State | Next step |
|---|---|---|---|
| `eng doctor --install-wall` (owner-run, refuses in the builder checkout and before the real-data gate) | `admin/install-wall`, worktree `.claude/worktrees/install-wall`, commit `3b4f59f` (the other Claude window, `business-workspace-9a`) | built, 36 tests green, clean, NOT pushed; full tiers killed mid-run | merge main, run unit, integration, `--slow` via the limiter, push via bw-push, PR, merge |
| WP6 Codex parity (`eng open --agent codex`, probes replacing the room refusals, hooks or fallback file) | `wp6/codex-parity`, worktree `.claude/worktrees/agent-a4c738ec5e08ad0e1` (agent `a4c738ec5e08ad0e1`), 7 commits ahead of main, pushed, no PR | in progress, tests not yet run in full | resume the agent (SendMessage), finish, full tiers, PR |
| 07b options and prices | not started (its first agent was stopped before it created a worktree) | none | start per `specs/07b`, trimmed by `specs/later.md` |
Stale local worktrees of merged work remain under `.claude/worktrees/` (harmless; `git worktree remove` when clean).

## Left to build (in order)
1. Finish install-wall and WP6 (above). WP7 (fewer profiles) is skipped unless wanted.
2. 07b, then 07c (the package, signed by both developers, CR-12), then spec 11 (hardening: check how much the cuts left) and spec 12 (final review and finalisation).
3. A last cold security round, a consistency and buildability check of the final docs, then the ONE final report.
Deferred (not building): `specs/later.md`. Open questions with defaults: `specs/NEXT.md` RP-2, N-07a-R1 to R4 (consent note shape, G2P blocking, late input holds back the playback, `meeting-prep` kept as an ordinary note), raw-mail intake into the CRM (not built; decide later), the `Bash(*)` allow for free and admin.

## Owner steps (nothing here was run by the builder)
After the merges: `eng brain skills --write` in each piece and commit (the real `pieces/outreach` clone holds a stale generated `AGENTS.md`, so one audit test fails in the main checkout only), `eng admin room-baseline` per room, delete `__pycache__` under `tests/`, `spikes/` and `machinery/`, then `eng repin`. Checklists: 01b, 01c, 04b, 05a, 07a, 07d (including install-wall and the subprocessor facts, O-11), 08a, 09a (first real `eng approve --sent`); the VS Code extension test (`docs/checklists/CR-6.md`) at the end; the vendor questions in `docs/external-questions.md`; `eng doctor --install-wall` only after the real-data gate.

## Earlier notes (history)

Read order: this file, `docs/decisions.md` (sections 1, 6, 7, 8), `specs/00-index.md`, `docs/checklists/OWNER-TODO.md`, `specs/NEXT.md` (RP-1 re-plan, RP-2 open questions), `docs/spikes-summary.md`, `docs/reviews/`, `docs/build/README.md`.

## RESUMED 2026-11-18 (the pause notes below are kept for history; the live plan is the handoff `docs/handoff-lighten-workspace.md`, decisions.md section 9)
No agent, test run, monitor or limiter is running. The owner said: stop everything and be ready to resume tomorrow. `origin/main` = after #41 (docs rewrite) and #42 (invariants). Nothing was merged after the pause request.

**Mode:** owner override of 2026-11-17 (builder merges each PR with a merge commit after tests pass; cold review per slice; ONE final report at the end). Caps set by the owner: up to 6 parallel subagents (the CPU limit makes 3 to 4 the useful number), headless `claude -p` cap 225 (145 used at the pause). **CPU requirement: the Mac stays under 60%**: every test run goes through `docs/build/limit-run.sh` (copy it to a scratchpad and fix its `D=` path; 2 slots, lower to 1 if CPU passes 60%; a `-k` subset skips the queue). Short subsets while developing; full unit and integration tiers once before a push and once after merging main. Owner waivers (decisions.md section 8): Jake's approval is not needed for the `AGENTS.md` pre-commit wording and the test-runner changes; the owner relayed Jake's approval of the design brief. The owner's two answers: no profile keeps the OS sandbox (every profile is deny rules plus hooks, with the OS generator kept behind a switch); the VS Code extension test (CR-6) is done at the end of the implementation and during real use.

**Merge procedure that works:** test the PR on its own tree (`<tree>/machinery/lib/eng.py`, never the `machinery/bin/eng` wrapper, which points at the main checkout), merge `origin/main` into it, test again (full tiers when code changed; the relevant `-k` subsets when only docs or generated files changed), then merge on GitHub. Stacked PRs: merge main into the top PR, test once, retarget it to `main`, merge, close the lower ones as contained. Pre-commit in a worktree needs `BW_CONFIG_DIR` set to a throwaway tools file whose `sealed_repo_path` is the real sealed checkout (never run `eng brain skills --write` with it: it writes into the real sealed repo). Always `gh api user --jq .login` = jstarckey5 before a push; push only via `machinery/bin/bw-push`; delete merged branches with `gh pr merge --delete-branch`.

## Merged on main
00, 01d, 01a, 02a, 02b, 03, 04a, 04b (PR1 to PR3), 05a, 06, 07a PR1, 08a (with the review fixes, #39), the `bw-business` skeleton, the re-plan (#40), the spec and DESIGN rewrite for CR-1 to CR-20 (#41), the invariants edit (#42). Built and waiting for the owner at a terminal: 01b, 01c.

## Open work at the pause (nothing lost; each worktree is under `.claude/worktrees/`)
| What | Branch / PR | State | Next step on resume |
|---|---|---|---|
| Wall and scan fixes (review B1, M5, minors 3, 10, 11; one list emitted as sandbox entries and Edit rules) | PR #43, branch `fix/wall-scan-secmech` | pushed; unit 2414 and integration 534 green on its own tree after merging main at #41 | merge main (invariants #42), re-run, merge. After merge the owner runs `eng repin` and deletes `__pycache__` under `tests/`, `spikes/`, `machinery/` |
| 07a stack: frame playbook, renderer, review fixes (M2, minor 5) | PR #38 (contains #35 and #36); local head `7e8614a` in worktree `agent-abf63fb25884d3ce8` is 8 commits ahead of the remote | main (#41, #42) merged locally with the 07a spec conflict resolved; related `-k` subsets green; NOT pushed, full tiers not re-run since | push via bw-push, run both tiers via the limiter, retarget #38 to main, merge, close #35 and #36 as contained |
| 04b review fixes (M1 pre-push approval rule, minors 1, 2, 9, 12) | branch `fix/04b-cold-review`, worktree `agent-a2058d0800515c623` | built, not pushed, no PR; its last full runs were interrupted | run both tiers via the limiter, push, open the PR, merge |
| 08a rework for CR-4b (raw email in contact notes, erasure and history note) | branch `rework/08a-rp3`, worktree `agent-ad47e772f13b61c0a` | in progress, not pushed | resume the agent (SendMessage to its id) or read the worktree, finish, test, PR |
| 09a outreach with CR-1 and CR-17 | worktree `agent-adaf789d0c95a0486` (1 uncommitted file) | in progress, not pushed | resume, finish, test, PR (also the `bw-outreach` skeleton PR in that repo) |
| 02c conformance harness | worktree `agent-a170e3dd8a9286b6f` (5 uncommitted files) | just started; must be rescoped to rules-only rooms (CR-20) | rescope, then continue |
| Test-runner speed-up (`--durations`, slow tier in `tests/slow-tests.json`) | branch `admin/test-tiers` (commit `b6b024f`), worktree `.claude/worktrees/test-tiers`, another Claude window (`business-workspace-3f`) | tests and runner changes written, never run; the slow list is empty; no measurements | that window said it would not merge without the owner's direct confirmation in its own window: the owner pastes the waiver there (text in the last builder reply), then it runs `-k test_runner`, measures with `--durations`, fills the list, opens the PR |

## Next, in order (re-plan RP-1 section 5)
1. Merge the open PRs above (one tested round).
2. Rooms and profiles rework (CR-1, CR-20, CR-2: every profile deny rules plus hooks, `enforce: rules|os` switch, web allowed, room blocks only other rooms), then the VS Code launch (CR-6, CR-5, CR-18). One author at a time: they share `policy.py`, `launch.py`, `approve.py`.
3. 07a rework (CR-3, CR-4, CR-8, CR-13, CR-7 path), 07e with the handover guide (CR-19), 08a rework, 09a, 05a room-index widening, 02c rescoped, 07d adapted (raw mail makes the erasure and history drills mandatory).
4. Slices 2 to 5: 07b options and pricing (CR-9, CR-10, CR-11), 05b, 08b, 09b, 07c package signed by both (CR-12, CR-13), new 07f Implement and 07g Support loop, 10 (client feedback in retro, CR-16), 11, 12. Cold reviews: consistency and buildability lenses still to run; one after the rooms rework (the biggest change to the safety model); one at the end of each slice; one before 12.
5. The RP-2 open questions in `specs/NEXT.md` (16, each with the default the docs use) are proceeding on their defaults; the owner may change any. One needs an answer: whether the command bridge may run `eng close` for a session (default: no).
Estimated remaining: 12 to 16 hours, mostly test-queue time.

## Owner steps (nothing here was run by the builder)
`docs/checklists/OWNER-TODO.md`: `eng repin` (AGENTS.md changed in #42; again after #43), the 01b, 01c, 04b, 08a, 07a, 05a checklists, the history/transcripts probe, the vendor questions in `docs/external-questions.md` (none sent), the CR-6 VS Code test (`docs/checklists/CR-6.md`, at the end), `eng doctor --install-wall` and the real-data gate (07d).

## Incidents and honest notes
- A merged branch was deleted with a plain `git push --delete` once (decisions.md 7); fixed procedure.
- A wall-fix agent ran `eng brain skills --write` with the builder config and wrote two generated files into the real sealed checkout, then deleted exactly those; checked on 2026-11-18: `pieces/clients` holds only `README.md` and `.git`.
- Nothing was run against a real client, contact, mailbox or credential folder; all data is synthetic. No mail or message was sent. No collaborator was added or changed.

## Live state after the resume (2026-11-18, later)
Merged since the pause: #43 wall and scan fixes, #38 07a stack (with #35, #36), #46 WP0 (deferred list). Open: #45 04b review fixes (tests running on the merged tree). Authors running: rooms and profiles = WP1 and WP2 (agent `a612c7431a2278d9a`), WP3 (`a2e62cb6a9cd6ffa3`), WP5 (`ab6259439b56368ac`), 09a (`adaf789d0c95a0486`); the other window (`business-workspace-9a`) has the test-runner speed-up and a read-only consistency review. Stopped and superseded: the 08a CR-4b rework (WP5 removes that tooling), 02c (rescoped by WP6). Queued: WP4 after WP1; WP6 after WP1; WP7 optional. D5 (Jake) approved by the owner's word. Limiter: 2 slots, copy in `docs/build/limit-run.sh` (recreate the scratchpad copy and fix its `D=` path).

