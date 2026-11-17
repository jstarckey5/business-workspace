# Spec index, dependencies and status

**This file is the single source for dependencies, slices and stop points.** Update the status column at the end of every spec. Status: `not started`, `in progress`, `blocked` (say why, e.g. `blocked: owner`), `in review` (PR open), `done` (tests pass, status block filled, **last PR merged**).

| Spec | Title | Depends on | Slice | Status |
|---|---|---|---|---|
| 00 | Foundations, decisions, `setup.sh`, scans | none | 1a | done |
| 01d | Day-one questions, external questions, owner decisions | 00 | 1a | done |
| 01a | Spikes, Claude Code (agent-run) | 00, 01d | 1a | built; partly awaiting owner verification (OWNER-TODO 0.3) |
| 01c | Owner-assisted interactive checklist (prototypes; `blocked: owner`) | 00 | 1a | built, awaiting owner verification (blocked: owner) |
| 02a | Neutral policy, Claude adapter, launch function, six profiles, control-plane protection, canary fixtures | 01a, 01d | 1a | built, awaiting owner verification (agent-tier tests not run); PR2, PR3 queued locally |
| 04a | Records, ids, validate, status, intake basics, `people.yaml` | 00, 02a | 1a | built (PR1 merged; PR2 queued locally on build/queued-1); open items: index/STATUS writers are wired at open/close by 04b |
| 04b | Approvals (OS write-deny + sentinel), close, launcher, hooks, doctor | 04a, 01c | 1a | not started |
| 07a | Clients piece: first document (lite) | 04b | 1a | not started |
| 08a | Business piece: minimal CRM | 04b | 1a | not started |
| 09a | Outreach piece: sourced draft, a person sends | 08a | 1a | not started |
| 01b | Spikes, Codex (exact build, real sessions) | 00 | 1b | not started |
| 03 | The brain: router, lenses, lessons skeleton, maps, audit | 02a, 04a | 1b | not started |
| 02b | Codex adapter, skills generation, per-piece `AGENTS.md` | 01b, 02a, 03 | 1b | not started |
| 02c | Conformance harness | 02a, 02b | 1b | not started |
| 05a | Context shop core | 03, 04b | 1b | not started |
| 06 | The new-piece skill and script | 04b, 03 | 1b | not started |
| 07d | Real-data gate | 07a, 06 | 1b | not started |
| 07e | Branded PDF renderer | 07a, 01d | 1b | not started |
| 07b | Clients: options and prices | 07a, 05a, 09a | 2 | not started |
| 05b | Context shop: subagents and metrics | 05a, 07b | 2 | not started |
| 08b | Business: door 2, conversion, follow-ups, erasure sweep | 08a, 07a, 07d | 2 | not started |
| 09b | Outreach: loop, marketing, door 3 | 09a, 08b | 2 | not started |
| 07c | Clients: trust | 07b | 3 | not started |
| 10 | Learning across agents, retro, G9, actuals, forecasts, door 1 | 03, 05a, 07b, 02c | 4 | not started |
| 11 | Hardening and operations | slices 1 to 4 | 5 | not started |
| 12 | Final review and finalisation | all | 5 | not started |

**Stop points (report in detail):** after 09a (slice 1a), after 07e (slice 1b, which also includes 07d), after 09b (slice 2), after 07c, after 10, after 11. After **every** spec you open a PR and stop until the owner merges or says continue; the detailed report is only at stop points.
**Order inside a slice** is the table order. `specs/NEXT.md` holds questions and proposed additions.

## Capability ownership (nothing may be orphaned)
| Capability | Owner spec |
|---|---|
| `retro` playbook, G9, `actuals/`, forecasts, `eng status --learning` | 10 |
| internal-call (two-person decision) records and `needed_by`/`owner_override` enforcement | 07c |
| G1 attestation via `eng approve --attest` | 07a |
| `brain/facts` | 03 |
| `eng admin archive`, `migrate`, `adopt` | 11 |
| `eng admin update`, `check --dry-run --all`, `eval` | 10 (11 only re-runs) |
| `SUBPROCESSORS.md`, engagement-letter checklist, secrets policy, week-one guide (12 updates it) | 07d |
| PDF renderer | 07e |
| `registry/pieces.yaml` (schema, validation, `b_prime`) | 04a |
| `eng admin repin`, pin file | 02a (script), 04b (verb) |
| `eng admin convert-prospect` | 08b |
| `eng admin install-wall` | 02a (07d: owner runs it) |
| `eng approve --consent`, `--sent` | 04b (verbs), 08a and 09a (pieces) |
| `bw-push`, repo-local identity | 00 |
| `people.yaml`; `rates.yaml` | 04a; 07b |
| `EPOCH`, tombstone basics | 07d; hardening and the full runbook 11 |
| `eng open --free` | 04b |
| `eng doctor --fix` user-level deny (consent-gated) | 02a (offer) and 11 |
| weekly audit and maintenance reminders (shown in `status`) | 03 and 04b |
| per-piece generated `AGENTS.md`/`CLAUDE.md` | 02b |
| compiled JSON index for `ctx` and hooks | 04a |
| doors: door 1 (10), door 2 (08b), door 3 (09b) | as listed |
**Deliberately not built (reason):** live mail or calendar connectors (seal), a vector index (no evidence at this size), bulk or automated sending (a person sends), leases, waivers (until a false block is observed).

## Spec template
Every spec file has at least: Depends on; Goal; In scope; Tests (write first, ids from `TESTS.md`); Done when; Status block. Design references, Out of scope, Deliverables and Unknowns appear where they apply.
