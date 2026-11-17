# Spec 04a: Records, ids, validate, status, intake basics, people
**Depends on:** 00, 02a. **Slice:** 1a.

## Goal
The shared record system and the derived board, working across pieces.

## Design references
DESIGN 4.2, 4.3; blueprint 4.1 (records), 4.2 (gates), 8 (two-person); analysis 8.3, 8.12.

## In scope
- Record schemas (the five needed first: requirement, task, handoff, meeting-prep, approval; plus the CRM and outreach record types as stubs), time-prefixed namespaced **opaque** ids from `engctl new-id`, per-person files, the vendored loader (SafeLoader) or JSON, `engctl validate` (schema, duplicate keys, contradictory triage, dependency cycles, stale plan via `requirements_digest`), validate at open, close, pre-commit, pre-push (main only).
- **Compiled JSON index** built at `eng open` and `eng close`.
- `STATUS.md` generator (deterministic, within a size limit with truncate-with-pointer), the digest, freshness line, tasks and overdue per person, cheap gates recomputed and never stored, expensive runs stored with a digest and STALE.
- `eng status` (model-uncallable), `eng intake` basics (`<file>`, `--paste`), `registry/people.yaml` (identities, plan tier attestation).

## Out of scope
Approvals, close, launcher (04b).

## Tests (write first)
T5 (two clones concurrent; duplicate key; contradictory triage; cycle; forged attestation written by a session; a record with an object tag, never executed), T13a, T25 plan chain (tasks produced, overdue per person, stale plan, cycle), a record written under a human-act path by a session is rejected.

## Done when
Two clones work concurrently with no conflicts and the board is correct.

## Status block
(fill at the end)
