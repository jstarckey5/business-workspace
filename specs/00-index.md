# Spec index, dependencies and status

**This file is the single source for dependencies, slices and stop points.** The owner's design changes of 2026-11-17 (CR-1 to CR-20, `docs/decisions.md` section 8, `specs/NEXT.md` RP-1) are applied to the spec text; every rework named here has landed (PRs #38 to #80); the status column below was brought into line with the merged tree on 2026-11-18. Update the status column at the end of every spec. Status: `not started`, `in progress`, `blocked` (say why, e.g. `blocked: owner`), `in review` (PR open), `done` (tests pass, status block filled, **last PR merged**).

| Spec | Title | Depends on | Slice | Status |
|---|---|---|---|---|
| 00 | Foundations, decisions, `setup.sh`, scans | none | 1a | done |
| 01d | Day-one questions, external questions, owner decisions | 00 | 1a | done |
| 01a | Spikes, Claude Code (agent-run) | 00, 01d | 1a | done (all spikes recorded; see docs/spikes-summary.md); item 12 (VS Code extension, owner-run, CR-6) added, not run |
| 01c | Owner-assisted interactive checklist (prototypes; `blocked: owner`) | 00 | 1a | built, awaiting owner verification (blocked: owner) |
| 02a | Neutral policy, Claude adapter, launch function, six profiles, control-plane protection, canary fixtures | 01a, 01d | 1a | built, merged (the rules-only generator and `enforce` switch, #58; client-only profiles, #75); real-launch items owner-run (`docs/checklists/OWNER-TODO.md`, CR-6) |
| CR-26 | A client room is entered by `cd` (owner decision of 2026-11-18, lane 2 of the no-terminal-lock change): `eng new --name "<name>"` runs with no prompt and no terminal (an agent can run it); every room carries static generated project files written at creation and refreshed by `eng admin room-baseline` (`bwlib/roomsettings.py`: a committed `.claude/settings.json` with `./`-relative deny rules and the two fail-open room hooks, a machine-only deny-only `.claude/settings.local.json` for the absolute-path rules, and `CLAUDE.md` importing the room's `AGENTS.md`); the pre-launch check pins both; `eng open` keeps working and adds no hook of its own; the terminal-only guards are lane 1's | 02a, 07a, CR-25 | 1a | built (tests and docs); a real `cd <room> && claude` session loading and honouring the files is owner-run (`docs/checklists/07a.md` item 1) |
| CR-23 | Security only in client rooms (handoff `docs/handoff-client-only-security.md` items 2 and 6): `free`, `crm`, `drafting`, `research` and `admin` lose the `dontAsk` allowlist, the deny-by-name commands and the blocking Stop hook; only `room` keeps its rules; a session not started by `eng open` is a normal tab | 02a, 04b | 1a | built; awaiting owner verification (a live open session with no mode; `docs/checklists/OWNER-TODO.md`); items 1, 3, 4 and 5 of the handoff are in the next row |
| CR-21/23 D | Client-only security, group D (handoff items 5, 3, 4, 1): no `Approved-by` rule and no `expected_collaborators` (item 5); no credential denies outside rooms, scan scoped to the clients repo, `bw-push` refuses nothing on account grounds (item 3); no control-plane write denies outside rooms (item 4); the CRM and outreach are ordinary folders, `b_prime` removed (item 1) | CR-23 | 1a | built; no owner-run step beyond `eng repin` and `eng brain skills --write` (`docs/checklists/OWNER-TODO.md`) |
| 04a | Records, ids, validate, status, intake basics, `people.yaml` | 00, 02a | 1a | done; the CR-4, CR-7, CR-10 rework is merged (#62, #68) |
| 04b | Approvals (accident protection plus review; no terminal, sentinel or ancestry check since 2026-11-18, N-NOTERM-1; OS write-deny under `enforce: os`), close, launcher, hooks, doctor | 04a, 01c | 1a | built, merged (#15, #23, #27, #45, #62); awaiting owner verification of the positive paths (`docs/checklists/04b.md`); the CR-5/CR-6/CR-18 launch parts are built, the command bridge is deferred (`specs/later.md`) |
| 07a | Clients piece: first document (lite) | 04b | 1a | built, merged (#26, #38, #62), awaiting owner verification (`docs/checklists/07a.md`); known gaps: the client-name scan is a stub (T7), `raw_policy` is not enforced (T20) |
| 08a | Business piece: minimal CRM | 04b | 1a | built, merged (#28 to #30, #39, #55), awaiting owner verification (`docs/checklists/08a.md`); erasure is a runbook (WP5) |
| 09a | Outreach piece: sourced draft, a person sends | 08a | 1a | built, merged (#54, #61, `bw-outreach` #1), awaiting owner verification (`docs/checklists/09a.md`) |
| 01b | Spikes, Codex (exact build, real sessions) | 00 | 1b | built, awaiting owner verification (Codex = open-pieces-only until the owner checklist passes) |
| 03 | The brain: router, lenses, lessons skeleton, maps, audit | 02a, 04a | 1b | done; CR-25 (handoff-client-only-security items 10 to 12): root `AGENTS.md` generic, client invariants and rules moved to `machinery/templates/room/agents.tmpl` (rooms and the clients piece), `CONTEXT.md` has no piece list, root skills generated and committed |
| 02b | Codex adapter, skills generation, per-piece `AGENTS.md` | 01b, 02a, 03 | 1b | built; reworked by WP6 (Codex parity: `eng open --agent codex`, rooms behind the probes); real-session items owner-run |
| 02c | Conformance harness | 02a, 02b | 1b | superseded by the WP6 probes (`bwlib/agentprobes.py`, `eng agents check`): not built as specified |
| 05a | Context shop core | 03, 04b | 1b | built, merged (#37, #60 ledger removed, #73 context shopping in every tab, #80 everyday recipes), awaiting owner verification (`docs/checklists/05a.md`) |
| 06 | The new-piece skill and script | 04b, 03 | 1b | done (real GitHub creation is owner-run; skill text generated by 02b; skill wording to rework under CR-1, CR-20) |
| 07d | Real-data gate | 07a, 06 | 1b | built, merged (#63, `eng doctor --install-wall` #66), awaiting owner verification (`docs/checklists/07d.md`); seal conformance (02c) is superseded by the WP6 probes, O-11 deferred |
| 07e | Branded PDF renderer (and the optional handover guide, CR-19) | 07a, 01d | 1b | deferred (owner decision 2026-11-18, handoff-lighten-workspace.md WP0; see specs/later.md) |
| 07b | Clients: research and options as one step, prices (rate band, pricing history), late-information staleness | 07a, 05a, 09a | 2 | built, merged (#68), awaiting owner verification (`docs/checklists/07b.md`; item 9, one real client pack, is the owner's stop rule); `eng admin relay-pricing` not built (deferred with 09b) |
| 05b | Context shop: subagents and metrics | 05a, 07b | 2 | deferred (owner decision 2026-11-18, handoff-lighten-workspace.md WP0; see specs/later.md) |
| 08b | Business: door 2, conversion, follow-ups, erasure sweep | 08a, 07a, 07d | 2 | deferred (owner decision 2026-11-18, handoff-lighten-workspace.md WP0; see specs/later.md) |
| 09b | Outreach: loop, marketing, door 3 | 09a, 08b | 2 | deferred (owner decision 2026-11-18, handoff-lighten-workspace.md WP0; see specs/later.md) |
| 07c | Clients: trust (attack, package signed by both developers, client messages, build-ready gate) | 07b | 3 | built, merged (#72), awaiting owner verification (`docs/checklists/07c.md`); the attack and verifier were tested against a stub executable only (O-3) |
| 07f | Clients: Implement (build in the room, then its own repo) | 07c, 07a, 06 | 3 | deferred (owner decision 2026-11-18, handoff-lighten-workspace.md WP0; see specs/later.md) |
| 07g | Clients: Support loop (monthly retainer routed back to earlier steps) | 07f, 07c | 3 | deferred (owner decision 2026-11-18, handoff-lighten-workspace.md WP0; see specs/later.md) |
| 10 | Learning across agents, retro (with client feedback), G9, actuals, forecasts, door 1 | 03, 05a, 07b, 07c, 07f, 07g, 02c | 4 | deferred (owner decision 2026-11-18, handoff-lighten-workspace.md WP0; see specs/later.md) |
| 11 | Hardening and operations | slices 1 to 4 | 5 | built trimmed, merged (#69), awaiting owner verification (`docs/checklists/11.md`); the deferred parts are in `specs/later.md` |
| 12 | Final review and finalisation | all | 5 | prepared (#71: the implementation map in `specs/TESTS.md`, `docs/honest-limits.md`, the cold-open checklist `docs/checklists/12.md`, the reviewer briefs in `docs/reviews/`); the final cold review and the disposition of its findings have not run; `docs/final-report.md` is written and its combined-run line is for the builder to fill |

**Stop points (report in detail):** after 09a (slice 1a), after 07e (slice 1b, which also includes 07d), after 09b (slice 2), after 07c, after 10, after 11. (07e, 09b and 10 are deferred, `specs/later.md`: their stops fall away; the stop after slice 1b is then after 07d, and after slice 2 is after 07b.) After **every** spec you open a PR and stop until the owner merges or says continue; the detailed report is only at stop points.
**Order inside a slice** is the table order. `specs/NEXT.md` holds questions and proposed additions.

## Capability ownership (nothing may be orphaned)
Rows whose owner is a deferred spec (05b, 07e, 07f, 07g, 08b, 09b, 10) are deferred with it (`specs/later.md`, handoff WP0): nothing is orphaned and nothing is built until a real failure cites it. Two rows need their own note: the command bridge is deferred as a binary (an allowlist stands in), and `eng admin relay-pricing` is deferred with 09b (the pricing history of 07b is filled by hand until then).
| Capability | Owner spec |
|---|---|
| `retro` playbook, G9, `actuals/`, forecasts, `eng status --learning` | 10 |
| internal-call (two-person decision) records and `needed_by` enforcement (an override never replaces the second package signature, IV-N5) | 07c |
| `eng approve --attest` for the gates that need a person's statement (the G1 attestation is dropped, CR-3) | 04b |
| `enforce: rules or os` switch, the rules-only generator for every profile (CR-20) | 02a |
| web in every profile but `admin`; room read scope (CR-1, CR-2) | 02a |
| launch for the VS Code extension: per-room settings file, generated `CLAUDE.md`, prefilled prompt (CR-6) | 02a (settings, prompt check), 04b (`eng open`) |
| command bridge, room command map, read-only `commands` skill (CR-18) | 04b (bridge, map), 02b (skill generation) |
| gate `severity`; the new-inputs line (CR-10, CR-7) | 04a |
| late-information staleness of options, cost lines and package (CR-7) | 07a (frame digest), 07b (options, cost lines), 07c (package) |
| frame gap tags and the batched question draft (CR-8); the `message` draft (CR-17) | 07a; the `sent` record for a client message 07c |
| package signed by both developers; build-ready gate G8 (CR-12, CR-13) | 07c |
| rate band, hours low, likely and bad-day, anonymous pricing history, `eng admin relay-pricing` (CR-11) | 07b |
| raw mail as data-labelled files; erasure of raw text and the history purge (CR-4b) | 08a (files), `docs/runbooks/contact-erasure.md` (manual erasure, WP5), 07d (the runbook exists and counsel has seen it) |
| Implement (CR-14) | 07f |
| Support loop (CR-15) | 07g |
| handover how-to guide (CR-19) | 07e |
| retro with client feedback (CR-16) | 10 |
| `brain/facts` | 03 |
| `eng admin archive`, `migrate`, `adopt` | 11 |
| `eng admin update`, `check --dry-run --all`, `eval` | 10 (11 only re-runs) |
| `SUBPROCESSORS.md` and the disclosure schedule (`eng subprocessors`), engagement-letter checklist, secrets policy and its scan rules, week-one guide (12 updates it), PR review checklist, how to run the tests, encrypted backup (`eng backup`) and its runbook, the delete-room runbook | 07d |
| PDF renderer | 07e |
| `registry/pieces.yaml` (schema, validation, `b_prime`) | 04a |
| `eng admin repin`, pin file | 02a (script), 04b (verb) |
| `eng admin convert-prospect` | 08b |
| `eng admin install-wall` (= `eng doctor --install-wall`) | 07d (`bwlib/wallinstall.py`; the owner runs it after the gate line) |
| `eng approve --consent`, `--sent` | 04b (verbs), 08a and 09a (pieces) |
| recording-consent note for a room transcript, written by `eng approve --consent` (CR-4, IV-A11; shape open, NEXT N-CR4-1) | 04b (verb), 07a (reader, T18) |
| `bw-push`, repo-local identity | 00 |
| `people.yaml`; `rates.yaml` | 04a; 07b |
| `EPOCH`, tombstone basics | 07d; hardening and the full runbook 11 |
| `eng open --free` | 04b |
| `eng doctor --fix` user-level deny (consent-gated) | 02a (offer) and 11 |
| weekly audit and maintenance reminders (shown in `status`) | 03 and 04b |
| per-piece generated `AGENTS.md`/`CLAUDE.md` | 02b |
| compiled JSON index for `ctx` and hooks | 04a |
| doors: door 1 (10), door 2 (08b), door 3 (09b) | as listed |
**Deliberately not built (reason):** live mail or calendar connectors (no connector by default, CR-4b: the owner pastes or exports mail), a recorded client decision (CR-13), `storage: sibling-repo` (a later option; `split-piece` first, CR-14), a vector index (no evidence at this size), bulk or automated sending (a person sends), leases, waivers (until a false block is observed).

## Spec template
Every spec file has at least: Depends on; Goal; In scope; Tests (write first, ids from `TESTS.md`); Done when; Status block. Design references, Out of scope, Deliverables and Unknowns appear where they apply.
