# Honest limits

What this workspace has and has not been shown to do. Written on 2026-11-18 from the spec status blocks, `docs/checklists/`, `specs/NEXT.md` and a count of the tree; spec 12 refreshes it at the end. The build is not finished: specs 07b (PR #68) and 11 (PR #69) are built but not merged, 07c is on a local branch with no PR, and the final review has not run; nothing from those three is counted below as on main. All data used was synthetic; no real client, contact, mailbox or credential folder was touched, and nothing was sent. A part marked "to be refreshed after the client-only-security work lands" will change with that redesign (`docs/handoff-client-only-security.md`); no claim is made here about what it becomes.

## What was tested, on which agent and version
| Agent and version | What was run | n | Where recorded |
|---|---|---|---|
| Claude Code 2.1.287, model `claude-sonnet-5-5`, headless `-p`, decoy world | the first spikes (tools flag, settings, hooks, deny rules, git spellings) | 50 spike rows (43 PASS, 6 FAIL, 1 cannot-test; a FAIL means the protection under test did not hold, so it is a finding); most variants n = 1 | `docs/spikes-summary.md` |
| the same | zero connectors per launch | n = 20 launches | spike s01f |
| the same | live checks of the rules-only wall, two rounds | n = 8 headless calls, one probe each | `docs/reviews/rules-only-live-checks-*.json` |
| the same | write-deny under `enforce: os`; hostile context basket; frame playbook; outreach drafting | n = 6, 3, 1 and 6 calls | status blocks of 04b, 05a, 07a, 09a |
| Codex 0.169.0, local commands only (`debug prompt-input`, `features list`, `codex sandbox`), no model, no network | the local spikes and the WP6 probes (room wall by 19 spellings, each with a control that reads) | 13 spike rows (12 PASS, 1 cannot-test); probe set as in `docs/checklists/OWNER-TODO-WP6.md` | `docs/spikes-summary-codex.md` |
| no agent: the automated suite | about 3,700 test functions (unit 3,061; integration 614; agent 28) | the authors' last full runs on merged trees: unit 2,730, integration 519 with 12 skipped, slow tier 60 | status blocks of 02a and 07a |

The shared headless counter stood at 155 of 225 at the second pause (`docs/progress.md`); this preparation work made 0 calls. No Codex agent session, no interactive Claude session, no VS Code extension session and no model other than the pinned one has been run. Samples are small: a PASS with n = 1 shows the case can work, not how often.

## Built, but checked only with fakes, fixtures or stubs
- **04b approvals, close, open:** the typed challenge is tested with an injected terminal and one real pty; `eng approve` has not been run at a real terminal; `eng doctor --online`, the real push of `main` from `eng close` and a live Claude session running the two agent hooks were not run.
- **06 new piece:** a local bare repo and a fake `gh`; no real GitHub repository was created.
- **05a context shop:** the real `ctx` ran under the kernel sandbox and one headless call fed a hostile basket; a person has not driven it in a live room. The fence hook for shell output is not built.
- **07a client room:** `eng new` was never run at a real terminal; the `frame` playbook ran live once (1 call); the interactive first prompt `/frame <room id>` and "reads as client-ready" are a person's judgement, not tested.
- **08a CRM and 09a outreach:** fixture pages and synthetic text only; the first consent record and first send record at a terminal are owner-run; the personal-claim detector is an accident catcher.
- **07d real-data gate:** backup and restore ran on fixtures; counsel has not seen the runbooks; vendor terms are unconfirmed; `eng doctor --install-wall` is tested against templates and refuses in the builder checkout.
- **02b and WP6 Codex:** everything comes from the binary's local commands; hooks, history location and the subagent refusal need a real session.
- **02a wall:** the older kernel tests were adapted but their live calls were not re-run; `~` and `$HOME` spellings were not tried live.
- **01c:** six interactive prototypes were prepared; none was run.
Parts of this list that name walls or profiles are to be refreshed after the client-only-security work lands.

## Owner-run and not done
Nothing below has a recorded result. Checklists: `docs/checklists/` 01b, 01c, 04b, 05a, 07a, 07d (counsel, vendor terms, first backup, week-one guide on the practice client, engagement letter), 08a, 09a, CR-6 (the VS Code extension, at the end), OWNER-TODO-WP6 (Codex session items), and `docs/checklists/12.md` (the timed cold open, new). Also `eng repin`, `eng admin room-baseline` per room, `eng brain skills --write` per piece, deleting stray `__pycache__`, the vendor questions in `docs/external-questions.md` (none sent) and `eng doctor --install-wall` only after the real-data gate. The 07a owner checklist (`docs/checklists/07a.md`) is written with every result blank.

## Known accepted gaps
1. **The rules-only wall is accident protection, not a boundary.** A recursive `grep` that names no path, a glob over room ids and a path built at run time were not stopped in live checks; rooms made after a launch are not in that launch's deny list (`specs/NEXT.md` RP-3; DESIGN 2.4). To be refreshed after the client-only-security work lands.
2. **Human-act records** rest on deny rules, checks and the second developer's review; the `Approved-by` trailer is typed text (N-04b-1) and a session can build its own pty (3 of 3 in a spike). To be refreshed after the client-only-security work lands.
3. **The commit-time client-name scan is a stub** (`scan.identifier_scan_stub`): a name committed into an open piece is caught by no hook (`docs/hooks.md`).
4. **No read fence for text a session reads** (the PostToolUse fence is not built); Codex room sessions run without one as a named gap (D2). To be refreshed after the client-only-security work lands.
5. **`ctx` containment** relied on the sandbox; under rules, a `ctx` started from a room folder loads that room's index (accepted, RP-3).
6. **`free` and `admin` have `Bash(*)` allowed** with every deny in front (RP-3 decision 1, owner to confirm). To be refreshed after the client-only-security work lands.
7. **Due dates** are "confirmed by a person" only by the session's word (N-11); erasure is a runbook, a stale clone pushing old history back is not prevented (N-14); consent for a transcript has no shape (N-CR4-1).
8. **Late information** stops at the frame: on main, options, cost lines and the package carry no digests yet (07b and 07c are not merged).
9. **Scanners** read UTF-8 and UTF-16 only, not base64 or UTF-32; visible-text extraction knows inline hiding only.
10. **Second operator:** `setup.sh` accepts only the `jstarckey5` GitHub login and `registry/people.yaml` holds no email for `jake`; found by reading, not run (see `docs/checklists/12.md`).
11. **Missing tests:** the list is in `specs/TESTS.md` (Missing tests): `T7` name scan, `T20`, `W24`; 18 more are `pending`: their tests exist in PR #68, PR #69 or the 07c branch and were read by name, not run.

## Size: estimate against actual lines
Counted on 2026-11-18 at commit `edd4ac4` plus the files of this preparation (its own test file is included) with `docs/build/count-lines.py` (run it again to refresh; `machinery/vendor` and `spikes/` are not counted):

| Group | Files | Lines | Non-blank |
|---|---|---|---|
| `machinery/` (ours; `machinery/lib/bwlib` alone is 20,195 lines) | 133 | 22,260 | 19,551 |
| `tests/` (unit 28,615; integration 8,345; agent 1,120; helpers and goldens 5,911) | 203 | 43,991 | 37,330 |
| together | 336 | 66,251 | 56,881 |

The estimate in DESIGN section 10 (from the earlier clients-only review) was 20,000 to 39,000 lines, middle about 29,500, with no stated unit and no sum for the CRM and outreach. The machinery alone is inside that band; with the tests the tree is well above it, and 07b, 07c and 11 are not built, so the count will grow. The two numbers are not like for like, so no conclusion is drawn from the gap.
