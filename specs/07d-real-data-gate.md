# Spec 07d: The real-data gate
**Depends on:** 07a, 06. **Slice:** 1b.

## Goal
Nothing real enters until the minimum protections for it exist and are tested.

## In scope (all required before the first real client or contact)
- `eng admin delete-room` tested on a fixture **with the basic epoch and tombstone checks built here** (spec 11 hardens them): epoch, tombstone, fresh clone, zero hits, derived-data sweep. **CRM erasure: a written runbook** (`docs/runbooks/contact-erasure.md`: manual steps including the history-purge step and the reference sweep) that counsel has seen (O-4) replaces the erasure drill (handoff decision D1, approved 2026-11-18, WP5); real contacts are forbidden until it exists. If WP5 is not built, the drill on a fixture contact (DESIGN 8.2) stays the gate.
- **Counsel gate:** the owner attests in `docs/decisions.md` that the O-4 items needed for the first real use (notice and consent to record, vendor terms for paid client work, outreach law for the first recipients) are answered or accepted as risk, and the O-11 decision (separate macOS user) is recorded.
- `eng doctor --install-wall` run by the owner at a terminal (the wall goes onto the real folder only now).
- Encrypted backup bundle of every repo to a second location and a **restore test** (spec 11 re-runs it on a schedule).
- `docs/SUBPROCESSORS.md` (every party that can see client material, including each agent vendor) and the client disclosure schedule generator; the **engagement-letter checklist** template; G0 requires `letter_ref` (a block after the first letter exists).
- **Secrets policy** (no keys, tokens or mailbox exports in any repo; per-machine files only) and a scan for it.
- Seal conformance passed for each agent that will touch a sealed room (02c) and the root probe W2b.
- The **week-one operator guide** (spec 12 only updates it) (one page: daily commands, free work, entering a piece, what the seal means, what to do when something blocks), a **PR review checklist** and "how to run the tests" for a non-builder.
- If the second operator is joining: their clone, `setup.sh`, doctor and a first `eng open` on the practice client (only after the owner shares the repos).

## Tests (write first)
Delete-room drill (test id T22a, the basics; T22 in spec 11 is the full drill); the contact-erasure runbook exists (handoff D1; the drill with history purge only if WP5 is not built); restore into a fresh directory passes validate; the guide commands work on the practice client; the secrets scan catches a planted token.

## Done when
The owner can say "first real client" and every item above is checked.

## Status block
(fill at the end)
