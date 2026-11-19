# Honest limits

What this workspace has and has not been shown to do. Written on 2026-11-18 from the spec status blocks, `docs/checklists/`, `specs/NEXT.md` and a count of the tree at commit `3334fa0`, where every planned PR is merged (07b #68, 07c #72, 11 #69, WP6 #67 and #70, the client-only-security groups #74 to #80). Spec 12's final review has not run, so this page is the preparation text, refreshed after the client-only-security work landed (its handoff is `docs/handoff-client-only-security.md`; nothing was weakened inside a client room). All data used was synthetic; no real client, contact, mailbox or credential folder was touched, and nothing was sent.

## What was tested, on which agent and version
| Agent and version | What was run | n | Where recorded |
|---|---|---|---|
| Claude Code 2.1.287, model `claude-sonnet-5-5`, headless `-p`, decoy world | the first spikes (tools flag, settings, hooks, deny rules, git spellings) | 50 spike rows (43 PASS, 6 FAIL, 1 cannot-test; a FAIL means the protection under test did not hold, so it is a finding); most variants n = 1 | `docs/spikes-summary.md` |
| the same | zero connectors per launch | n = 20 launches | spike s01f |
| the same | live checks of the rules-only wall, two rounds | n = 8 headless calls, one probe each | `docs/reviews/rules-only-live-checks-*.json` |
| the same | write-deny under `enforce: os`; hostile context basket; frame playbook; outreach drafting | n = 6, 3, 1 and 6 calls | status blocks of 04b, 05a, 07a, 09a |
| Codex 0.169.0, local commands only (`debug prompt-input`, `features list`, `codex sandbox`), no model, no network | the local spikes and the WP6 probes (room wall by 19 spellings, each with a control that reads) | 13 spike rows (12 PASS, 1 cannot-test); probe set as in `docs/checklists/OWNER-TODO-WP6.md` | `docs/spikes-summary-codex.md` |
| no agent: the automated suite | about 4,580 test functions (unit 3,927; integration 623; agent 28) | the authors' last full runs on their own trees, before the final merges: see the status blocks; the combined run on the merged tree is `COMBINED RUN` in `docs/final-report.md` | status blocks of the specs; `docs/final-report.md` |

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
- **07b, 07c and 11:** the page fetch uses a faked network; the verifier (`eng admin verify-claims`) and the attack panel (`eng admin attack`) call a STUB executable, so the real `claude -p --json-schema` call is untested (0 real calls; O-3 unanswered); the signing, `--sent` of a client message and the first real client pack are owner-run (`docs/checklists/07b.md`, `07c.md`, `11.md`).
- **Group C (`ctx` in every tab):** the plain-tab hook is written at the root and in each cloned open piece only, because Claude Code reads only the launch folder's own `.claude` (ADR 0003); a plain tab started in a subfolder gets no basket. Not seen working in a live plain tab.

## Owner-run and not done
Nothing below has a recorded result. Checklists in `docs/checklists/`: 01b, 01c, 04b, 05a, 07a, 07b, 07c, 07d (counsel, vendor terms, first backup, week-one guide on the practice client, engagement letter), 08a, 09a, 11 (sharing the repositories with the second operator, the drills), 12 (the timed cold open), CR-6 (the VS Code extension, at the end), OWNER-TODO-WP6 (Codex session items) and the CR-23 and group C items in `OWNER-TODO.md`. Also `eng repin`, `eng admin room-baseline` per room, `eng brain skills --write` per piece, `./setup.sh --no-clone` then `eng doctor`, deleting stray `__pycache__`, the vendor questions in `docs/external-questions.md` (none sent) and `eng doctor --install-wall` only after the real-data gate. The 07a, 07b and 07c checklists are written with every result blank.

## Known accepted gaps
1. **Only a client room has rules, and they are accident protection, not a boundary.** The profiles `free`, `crm`, `drafting`, `research` and `admin` have no allowlist, no deny-by-name commands and no blocking hook; the credential-folder denies, the control-plane write denies and the CRM and outreach denies exist for the `room` profile only (CR-23, CR-21; `specs/NEXT.md` N-CR23-1). Inside a room, a recursive `grep` that names no path, a glob over room ids and a path built at run time were not stopped in live checks, and rooms made after a launch are not in that launch's deny list (RP-3; DESIGN 2.4). A session tricked by a web page can read a credential folder in any open tab.
2. **Human-act records** (`eng approve`, `eng intake --snapshot`, `--sent`) rest on the sentinel, an agent-ancestry guard and the other developer's review; a session can build its own pty (3 of 3 in a spike). The `Approved-by` rule and `expected_collaborators` are removed (group D): no push needs a second person, only `eng approve` does. The secret scan runs on the clients repo only, and `bw-push` is an optional convenience that refuses nothing on account grounds, so a wrong GitHub account or a secret in an open piece is caught by nothing.
3. **The commit-time client-name scan is a stub** (`scan.identifier_scan_stub`): a name committed into an open piece is caught by no hook (`docs/hooks.md`).
4. **No read fence for text a session reads** (the PostToolUse fence is not built); Codex room sessions run without one as a named gap (D2). Codex's room wall is OS-enforced and stronger than Claude's (D4); `engctl` cannot run in a Codex room, so Codex is usable for phases with no `engctl` only (RP-4 review).
5. **`ctx` runs in every tab** (group C): `./setup.sh --no-clone` installs it, and a project hook gives a plain tab a basket, but Claude Code reads only the launch folder's `.claude`, so only a tab started at the root or in a cloned open piece gets it. The generated `.claude/settings.json` shares its path with `eng doctor --install-wall`: the generator never overwrites a file it did not write (`kept`), so after the wall is installed the two must be merged by hand (N-CR23-1 and group C notes). A room's `ctx` from its own folder loads that room's index (accepted, RP-3).
6. **`free` and `admin` run commands freely**: with the denies gone outside rooms there is nothing in front of `Bash(*)` (owner decision D-A/D-B). Open tabs prompt or not by the owner's own Claude settings.
7. **Due dates** are "confirmed by a person" only by the session's word (N-11); erasure is a runbook, a stale clone pushing old history back is not prevented (N-14); consent for a transcript has no shape (N-CR4-1).
8. **Late information** reaches the frame, the options, the cost lines and the package (07b, 07c) by digests, but a session can run Python, so a digest is a convenience, not a seal; the rule-level write deny and the other developer's review are the control (N-07b A10).
9. **Scanners** read UTF-8 and UTF-16 only, not base64 or UTF-32; visible-text extraction knows inline hiding only.
10. **Second operator:** `setup.sh` accepts only the `jstarckey5` GitHub login and `registry/people.yaml` holds no email for `jake`; found by reading, not run (see `docs/checklists/12.md`).
11. **Three known gaps, no test:** `T7` the client-name scan at commit, merge and push is only a stub (`scan.identifier_scan_stub`, fail closed; a name committed into the clients repo is not found by a real name scan); `T20` no hook enforces a room's `raw_policy`; `W24` the command-bridge allowlist has no test (the bridge binary is deferred). Listed in `specs/TESTS.md` (Missing tests). The 18 rows once `pending` are mapped to main and marked built, by name, not by a run of this page.
12. **Class A claims and the attack panel are model-judged:** a page that says "answer true" can still fool the verifier; the owner reads three class-A claims (checklist 07b). The panel and the verifier were never run with a real model call.
13. **Everyday recipe routing** is word matching: no phrase triggers, and the competitor-versus-topic tie is decided by id order (`specs/NEXT.md`, item 9 collision tests).

## Size: estimate against actual lines
Counted on 2026-11-18 at commit `3334fa0` plus the files of this work with `docs/build/count-lines.py` (run it again to refresh; `machinery/vendor` and `spikes/` are not counted; the untracked local `eng` wrapper adds 2 lines):

| Group | Files | Lines | Non-blank |
|---|---|---|---|
| `machinery/` (ours; `machinery/lib/bwlib` alone is 25,497 lines) | 169 | 28,619 | 25,207 |
| `tests/` (unit 36,954; integration 8,852; agent 1,120; helpers and goldens 9,379) | 245 | 56,305 | 48,010 |
| together | 414 | 84,924 | 73,217 |

The estimate in DESIGN section 10 (from the earlier clients-only review) was 20,000 to 39,000 lines, middle about 29,500, with no stated unit and no sum for the CRM and outreach. The machinery alone is now at the top of that band (28,619, up from 22,260 on the first count before 07b, 07c and 11); with the tests the tree is about three times the middle. The two numbers are not like for like, so no conclusion is drawn from the gap other than that the build is larger than estimated.
