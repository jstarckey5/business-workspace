# Spec 04: The machinery (`eng`, records, approvals, status)
**Depends on:** 02. **Slice:** 1.

## Goal
The eight verbs and the shared record system, working across pieces, with human-act records only creatable by a person at a terminal.

## Design references
DESIGN 4; blueprint 2 (verbs), 4.1 (records), 4.2 (gates), 8 (two-person), 14.1 (deletion); analysis 8.1 to 8.3, 8.14, 8.15, 9.

## In scope
- `eng status | open | close | new | intake | approve | doctor | admin` with the forms in DESIGN 4.1. `engctl new-id` and `engctl validate` (read-only in sessions).
- Record system: schemas, time-prefixed ids, per-person files, duplicate-rejecting `SafeLoader`-based loader or JSON, validate at open, close, pre-commit, pre-push (main only).
- Human-act records (`approvals`, `client-events`, `runs`): created only by terminal verbs, refuse under an agent session (detect environment and absence of a terminal), challenge typed on the terminal, bound to an `inputs_digest`, stale on input change.
- Derived `STATUS.md` and the digest (deterministic): step, gates, tasks and overdue per person, open questions, last handoff; freshness line "as of <sha>, N behind, M unpushed".
- Handoffs: factual part by script plus three human lines; unclosed-session detection; `--checkpoint`, `--for-review`, `--away --delegate`, `--exception`.
- Launcher steps (blueprint 3.4): root refusal for sealed work, bounded fetch, ancestry check, merge-pull, validate, preflight (static, then per-launch connector check, then cached denial tests), drift warnings, every block ends with `Next: <command>`.
- `eng doctor` onboarding and weekly check, including maintenance due, backup status, refusals list.
- Pre-push and pre-commit hooks as in blueprint 7 (leak failures block even on wip; integrity failures block only main).

## Out of scope
Piece-specific playbooks and gates (07 to 09); context shop (05).

## Deliverables
`machinery/bin/*`, `machinery/schemas/*`, tests, fixtures of two clones for concurrency.

## Tests (write first)
Blueprint T5 (two clones, concurrent records, no conflicts; duplicate key, contradictory triage, cycle, forged attestation, planted object tag rejected), T8, T10a, T13a, T14a, T15 basics (approve fails under an agent session and without a terminal; library or platform change cannot reach main without a non-author `Approved-by`), T12 (onboarding by a new clone and `eng doctor`), plus W12.

## Done when
Tests pass; two people can use it on two clones; no verb can create a human-act record from an agent session.

## Unknowns and risks
Detecting "not a terminal and not an agent" robustly (spike 01 item on `/dev/tty`); size of this spec: split into 04a (records and status) and 04b (approvals, close, launcher) if it exceeds one PR.

## Status block
(fill at the end)
