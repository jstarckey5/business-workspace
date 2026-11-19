# Progress (read this first after a context compaction or a resume)

## FINAL STATE (2026-11-18): every planned PR is merged; what is left is owner-run
`origin/main` = `3334fa0` (#78) plus this docs PR. No agent, test run or limiter wait is running when this is written. Read next: `docs/final-report.md` (the one report), `docs/honest-limits.md`, `docs/decisions.md` sections 7 to 10, `docs/handoff-lighten-workspace.md` and `docs/handoff-client-only-security.md` (the two redesigns), `specs/00-index.md` (status per spec), `specs/later.md`, `specs/NEXT.md`, `docs/checklists/OWNER-TODO.md`.

## What is merged (PR numbers; all by merge commit under the owner's build override)
- #14 to #34: the first slices (00, 01d, 01a, 02a, 02b, 03, 04a, 04b, 06, 07a PR1, 08a, the `bw-business` skeleton).
- #37 to #53: 05a, 08a review fixes, the design re-plan and the owner's design changes CR-1 to CR-20 (#40 to #42), 07a stack (#38), wall and scan fixes (#43, #49, #50), 04b review fixes (#45), the lighten handoff start (#46 deferred list), the test-speed tier (#48), wording fixes.
- #54 to #64: 09a (#54, #61), the lighten work packages WP5 erasure runbook (#55), gh config folder (#56), WP3 plan-checks removed (#57), WP1 and WP2 rules-only generator (#58), WP4 ctx ledger removed (#60), 07a rework (#62), 07d real-data gate (#63), review fixes (#59, #64).
- #65 to #72: install-wall (#66), WP6 Codex parity (#67, fix #70), 07b options and prices (#68), spec 11 trimmed hardening (#69), spec 12 preparation (#71), 07c trust (#72).
- #73 to #80 (the client-only-security handoff): #73 group C `ctx` in every tab (items 7 to 9 start), #74 client rules into the client folders and root skills (items 10 to 12), #75 group A open profiles (items 2 and 6), #76 a UTC fix, #77 Stop hook only in rooms (item 14), #78 group D (items 5, 3, 4, 1: no `Approved-by`, no credential or control-plane denies outside rooms, CRM and outreach unlocked), #79 reframed docs (item 13), #80 everyday recipes (item 9).
- This PR (docs closing): wording fixes (`--b-prime`, CONTEXT.md approval line, router piece map), this file, `specs/00-index.md`, `specs/TESTS.md`, `docs/honest-limits.md`, `docs/final-report.md`.

## Built, awaiting the owner (every item has a blank checklist; nothing is marked done)
01b, 01c, 04b, 05a, 07a, 07b, 07c, 07d, 08a, 09a, 11, spec 12's cold open (`docs/checklists/12.md`), WP6 (`OWNER-TODO-WP6.md`), CR-6 (VS Code extension), the CR-23 and group C items in `OWNER-TODO.md`. Real-session Codex items, the first real `eng approve` flows and the real model calls (verifier, attack panel) are untried.

## Deferred (not building; each has a trigger in `specs/later.md`)
05b, 07e (PDF renderer, handover guide), 07f Implement, 07g Support loop, 08b, 09b, 10, the command bridge binary, `eng admin relay-pricing`, `archive`, `migrate`, `adopt`, `storage: sibling-repo`, away delegation, WP7 (fewer profiles).

## Known failing or unverified
- The combined run on the merged tree is recorded in `docs/final-report.md` (line `COMBINED RUN`); re-run on 2026-11-18 night at 5bf4f63 (after the no-terminal change): unit 3960, integration 544, slow 74, all green. Earlier per-PR runs were green on their own trees.
- In the owner's main checkout one audit test may fail until `eng brain skills --write` is run in each piece (the real `pieces/outreach` clone holds a stale generated `AGENTS.md`); this is an owner step, not a bug.
- Three known test gaps: `T7` client-name scan (a stub), `T20` `raw_policy` not enforced, `W24` bridge allowlist untested (`specs/TESTS.md`).
- Not run: the final cold review round (spec 12), the week-one guide update, a release tag. `docs/checklists/12.md` and `docs/reviews/round-4-brief.md` predate the client-only-security work: refresh them first.
- `AGENTS.md` line 4 still calls `CONTEXT.md` "piece ids and fixed text" although the piece map is in `AGENTS.md`; a control-plane edit left for the owner's next `AGENTS.md` change.
- Open questions with defaults: `specs/NEXT.md` RP-2, N-07a-R1 to R4, N-07b "To confirm", N-07c "To confirm", N-CR23-1, the Codex bridge, raw-mail intake into the CRM (not built).

## Owner steps, in order (nothing here was run by the builder)
1. `./machinery/bin/eng repin` (control plane changed in almost every PR). First delete stray caches: `find tests spikes machinery -name __pycache__ -type d -prune -exec rm -rf {} +`.
2. `./machinery/bin/eng brain skills --write` in the main checkout and in each cloned piece; commit what it regenerates (clients piece gets the client rules and invariants).
3. `./machinery/bin/eng admin room-baseline` per room (and `--to <room folder>` for the room `AGENTS.md`), commit, `eng close`.
4. `./setup.sh --no-clone`, then `./machinery/bin/eng doctor` (writes `machinery/bin/ctx`, the plain-tab hook and the open index).
5. Checklists, in this order: 01c, 01b, 04b, 05a, 07a, 07b (item 9 is the stop rule: one real client pack), 07c, 08a, 09a, 11, 12, OWNER-TODO-WP6, 07d (counsel, subprocessors, backup, week-one guide), CR-6 last. Write `rates.yaml` in the sealed repo for 07b first.
6. The first real `eng approve` flows (an agent can run them on your say-so; no terminal needed since 2026-11-18): `--consent`, `--domains`, `--pack package` (both developers), `--sent`.
7. The real-data gate: the last line of `docs/checklists/07d.md` written into `docs/decisions.md`; only then `eng doctor --install-wall`. Send the vendor questions in `docs/external-questions.md`. Decide O-3 (scripted headless use) before running `eng admin verify-claims` or `eng admin attack`.
8. Optional: remove `expected_collaborators` from `~/.config/business-workspace/tools.json` (ignored now).

## Account and CPU notes (owner requirements)
- This project uses ONLY `jstarckey5`, through its own gh config folder: `export GH_CONFIG_DIR="$HOME/.config/business-workspace/gh"` before any `gh` or `bw-push`; never `gh auth switch`; `jstarcke5` is never used. Push only through `machinery/bin/bw-push` (optional convenience now, still the habit); delete merged branches with `gh pr merge --delete-branch`.
- The Mac stays under 60% CPU: every full test run goes through the shared limiter `/private/tmp/bw-limiter/limit-run.sh` (copy of `docs/build/limit-run.sh`, `D="/private/tmp/bw-limiter/slots"`, 2 slots); `-k` subsets skip the queue. Use `/opt/homebrew/bin/python3.13`, never `python3`, for the eng wrapper. Headless `claude -p` calls: 155 of 225 used; this closing work made 0.
- Pre-commit in a worktree needs `BW_CONFIG_DIR` set to a throwaway tools file (e.g. `/private/tmp/bw-07b-cfg`); regenerate skills only under an EMPTY `BW_CONFIG_DIR`, never against the real sealed checkout.

## How to resume
1. Read this file, then `docs/final-report.md`. 2. Run `./machinery/bin/eng status` and `eng doctor` (any session; no terminal lock). 3. Work the owner steps above. 4. To build something deferred, pick its row in `specs/later.md`, confirm its trigger happened, write its tests first (`specs/TESTS.md` ids), one branch and one PR, tests through the limiter, merge when green. 5. To finish spec 12, run the cold review from `docs/reviews/` on the merged tree after refreshing the briefs, then update `design/DESIGN.md`, `docs/honest-limits.md` and the status block.

## History
Earlier pause and resume notes (the first and second pause, the merge procedure, the incidents) are in git history of this file (`git log -p docs/progress.md`) and in `docs/decisions.md` sections 6 to 10. Incidents worth knowing: a merged branch deleted with a plain `git push --delete` once (decisions 7); a wall-fix agent wrote two generated files into the real sealed checkout and removed exactly those (checked clean 2026-11-18). Nothing was run against a real client, contact, mailbox or credential folder; no mail or message was sent; no collaborator was added or changed.
