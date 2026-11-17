# Spec 04a: Records, ids, validate, status, intake basics, people
**Depends on:** 00, 02a. **Slice:** 1a. PRs: (1) ids, schemas, validate; (2) status, index, intake, people, pieces.

## Goal
The shared record system and the derived board, working across pieces.

## Design references
DESIGN 4.2, 4.3; blueprint 4.1 (records), 4.2 (gates), 8 (two-person); analysis 8.3, 8.12.

## In scope
- Record schemas (the five needed first: requirement, task, handoff, meeting-prep, approval; plus **full field lists for the 1a CRM and outreach types** (contact, organisation with the one `stage` enum, interaction, next-action, consent, claim, draft, send-log) taken from `specs/formats.md`; the same schema validator checks them), **opaque** ids `<type>_<8 random hex>` from `engctl new-id` (exclusive-create, retry on collision, no timestamp; records carry `created`), per-person files, the vendored loader (SafeLoader) or JSON, `engctl validate` (schema, duplicate keys, contradictory triage (an item marked both accepted and rejected, or two dispositions for one finding), dependency cycles, stale plan via `requirements_digest`), validate at open, close, pre-commit, pre-push (main only).
- **Compiled JSON index** built at `eng open` and `eng close`.
- `STATUS.md` generator (deterministic, within a size limit with truncate-with-pointer), the digest, freshness line, tasks and overdue per person, cheap gates recomputed and never stored, expensive runs stored with a digest and STALE.
- `eng status` (model-uncallable), `eng intake` basics (`<file>`, `--paste`), `registry/people.yaml` (identities; `eng` maps the invoking person from the repo-local git email), **`registry/pieces.yaml`** (owner of its schema and validation, including each piece's `b_prime` path set and a `pending` flag), and a clock seam for overdue tests. `STATUS.md` is truncated at 200 lines with a pointer. A record whose path is a human-act path is **rejected by `validate` if it lacks the provenance stamp** the terminal verbs write (verb name, person, time) **and** is rejected if the file was created by a session (checked by git author of a model session branch and by path); the stamp is not a security boundary (the OS write-deny is, DESIGN 2.6).

## Out of scope
Approvals, close, launcher (04b).

## Tests (write first)
T5 (two clones concurrent; duplicate key; contradictory triage; cycle; forged attestation written by a session; a record with an object tag, never executed), T13a, T25 plan chain (overdue per person, stale plan, cycle, with a fixture of hand-written tasks; "tasks produced" re-runs in 07a), a record written under a human-act path by a session is rejected.

## Done when
Two clones work concurrently with no conflicts and the board is correct.

## Status block
(fill at the end)
