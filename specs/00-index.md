# Spec index, dependencies and status

**This file is the single source for dependencies, slices and stop points.** Update the status column at the end of every spec. Status: `not started`, `in progress`, `blocked` (say why), `done` (tests pass, status block filled, PR merged).

| Spec | Title | Depends on | Slice | Status |
|---|---|---|---|---|
| 00 | Foundations, decisions, `setup.sh`, scans | none | 1a | not started |
| 01a | Spikes, Claude Code (agent-run) | 00 | 1a | not started |
| 01c | Owner-assisted interactive checklist | 00 | 1a | not started |
| 01d | External questions and owner decisions | 00 | 1a | not started |
| 02a | Neutral policy, Claude adapter, launch function, root and open profiles, control-plane protection | 01a | 1a | not started |
| 04a | Records, ids, validate, status, intake basics, `people.yaml` | 00, 02a | 1a | not started |
| 04b | Approvals (terminal-only), close, launcher, hooks, doctor | 04a, 01c | 1a | not started |
| 07a | Clients piece: first document (lite) | 04b | 1a | not started |
| 08a | Business piece: minimal CRM | 04b | 1a | not started |
| 09a | Outreach piece: sourced draft, a person sends | 08a | 1a | not started |
| 01b | Spikes, Codex (exact build, real sessions) | 00 | 1b | not started |
| 02b | Codex adapter, skills generation, per-piece `AGENTS.md` | 01b, 02a | 1b | not started |
| 02c | Conformance harness | 02a, 02b | 1b | not started |
| 03 | The brain: router, lenses, lessons skeleton, maps, audit | 02a, 04a | 1b | not started |
| 05a | Context shop core | 03, 04b | 1b | not started |
| 06 | The new-piece skill and script | 04b, 03 | 1b | not started |
| 07d | Real-data gate | 07a, 06 | 1b | not started |
| 07b | Clients: options and prices | 07a, 05a | 2 | not started |
| 05b | Context shop: subagents and metrics | 05a, 07b | 2 | not started |
| 08b | Business: door 2, follow-ups, erasure | 08a, 07a | 2 | not started |
| 09b | Outreach: loop, marketing, door 3 | 09a, 08b | 2 | not started |
| 07c | Clients: trust | 07b | 3 | not started |
| 10 | Learning across agents, retro, G9, actuals, forecasts, door 1 | 03, 05a, 07b, 02c | 4 | not started |
| 11 | Hardening and operations | slices 1 to 4 | 5 | not started |
| 12 | Final review and finalisation | all | 5 | not started |

**Stop points (report in detail):** after 09a (slice 1a), after 07d (slice 1b), after 09b (slice 2), after 07c, after 10, after 11. After **every** spec you open a PR and stop until the owner merges or says continue; the detailed report is only at stop points.
**Order inside a slice** is the table order. `specs/NEXT.md` holds questions and proposed additions.

## Capability ownership (nothing may be orphaned)
| Capability | Owner spec |
|---|---|
| `retro` playbook, G9, `actuals/`, forecasts, `eng status --learning` | 10 |
| internal-call (two-person decision) records and `needed_by`/`owner_override` enforcement | 07c |
| G1 attestation via `eng approve --attest` | 07a |
| `brain/facts` | 03 |
| `eng admin archive`, `migrate`, `adopt` | 11 |
| `eng admin update`, `check --dry-run --all`, `eval` | 10 and 11 |
| `SUBPROCESSORS.md`, engagement-letter checklist, secrets policy, week-one guide | 07d |
| `people.yaml`; `rates.yaml` | 04a; 07b |
| `EPOCH`, tombstone checks | 11 |
| `eng open --free` | 04b |
| `eng doctor --fix` user-level deny (consent-gated) | 02a (offer) and 11 |
| weekly audit and maintenance reminders (shown in `status`) | 03 and 04b |
| per-piece generated `AGENTS.md`/`CLAUDE.md` | 02b |
| compiled JSON index for `ctx` and hooks | 04a |
| doors: door 1 (10), door 2 (08b), door 3 (09b) | as listed |
**Deliberately not built (reason):** live mail or calendar connectors (seal), a vector index (no evidence at this size), bulk or automated sending (a person sends), leases, waivers (until a false block is observed).

## Spec template
Every spec file has at least: Depends on; Goal; In scope; Tests (write first, ids from `TESTS.md`); Done when; Status block. Design references, Out of scope, Deliverables and Unknowns appear where they apply.
