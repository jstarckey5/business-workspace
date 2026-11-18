# Spec 07d: The real-data gate
**Depends on:** 07a, 06. **Slice:** 1b.

## Goal
Nothing real enters until the minimum protections for it exist and are tested.

## In scope (all required before the first real client or contact)
- **Room deletion is a manual runbook, `docs/runbooks/delete-room.md`** (owner-approved scope decision, 2026-11-18, the same treatment as contacts: nothing is built until a real failure cites it; no `eng admin delete-room` verb, which now refuses and points at the runbook; no epoch or tombstone code). The runbook exists, names freeze, the sealed registry entry, the reference sweep, the history purge on a mirror clone, the fresh-clone-never-merge rule, local agent data, backups, the epoch (purged SHAs recorded in `docs/decisions.md`) and what must survive; counsel (O-4) has seen it and the owner records that in `docs/decisions.md`. Spec 11 re-runs it as a drill on a throwaway clone pair. **The CRM erasure runbook `docs/runbooks/contact-erasure.md` exists and counsel (O-4) has seen it** (WP5, owner decision D1, 2026-11-18: this replaces the CRM erasure drill with a history purge; the tombstone and erasure tooling was removed until the first real contact). Real contacts are forbidden until the runbook exists and counsel has seen it, and the owner records that in `docs/decisions.md`.
- **Counsel gate:** the owner attests in `docs/decisions.md` that the O-4 items needed for the first real use (notice and consent to record, vendor terms for paid client work, outreach law for the first recipients) are answered or accepted as risk, and the O-11 decision (separate macOS user) is recorded.
- `eng doctor --install-wall` run by the owner at a terminal (the wall goes onto the real folder only now).
- Encrypted backup bundle of every repo to a second location and a **restore test** (spec 11 re-runs it on a schedule).
- `docs/SUBPROCESSORS.md` (every party that can see client material, including each agent vendor) and the client disclosure schedule generator; the **engagement-letter checklist** template; G0 requires `letter_ref` (a block after the first letter exists).
- **Secrets policy** (no keys, tokens or mailbox exports in any repo; per-machine files only) and a scan for it.
- Seal conformance passed for each agent that will touch a sealed room (02c) and the root probe W2b.
- The **week-one operator guide** (spec 12 only updates it) (one page: daily commands, free work, entering a piece, what the seal means, what to do when something blocks), a **PR review checklist** and "how to run the tests" for a non-builder.
- If the second operator is joining: their clone, `setup.sh`, doctor and a first `eng open` on the practice client (only after the owner shares the repos).

## Tests (write first)
The delete-room runbook check (T22a, `tests/unit/test_delete_room_runbook.py`; T22 in spec 11 is the drill on a clone pair); the runbook file exists and names the history purge, the reference sweep and what must survive (`tests/unit/test_erasure_runbook.py`); restore into a fresh directory passes validate; the guide commands work on the practice client; the secrets scan catches a planted token.

## Done when
The owner can say "first real client" and every item above is checked.

## Status block
(fill at the end)
