# Spec 07d: The real-data gate
**Depends on:** 07a, 06. **Slice:** 1b.

## Goal
Nothing real enters until the minimum protections for it exist and are tested.

## In scope (all required before the first real client or contact)
- `eng admin delete-room` tested on a fixture (epoch, tombstone, fresh clone, zero hits, derived-data sweep).
- Encrypted backup bundle of every repo to a second location and a **restore test**.
- `docs/SUBPROCESSORS.md` (every party that can see client material, including each agent vendor) and the client disclosure schedule generator; the **engagement-letter checklist** template; G0 requires `letter_ref` (a block after the first letter exists).
- **Secrets policy** (no keys, tokens or mailbox exports in any repo; per-machine files only) and a scan for it.
- Seal conformance passed for each agent that will touch a sealed room (02c) and the root probe W2b.
- The **week-one operator guide** (one page: daily commands, free work, entering a piece, what the seal means, what to do when something blocks), a **PR review checklist** and "how to run the tests" for a non-builder.
- If the second operator is joining: their clone, `setup.sh`, doctor and a first `eng open` on the practice client (only after the owner shares the repos).

## Tests (write first)
Delete-room drill; restore into a fresh directory passes validate; the guide commands work on the practice client; the secrets scan catches a planted token.

## Done when
The owner can say "first real client" and every item above is checked.

## Status block
(fill at the end)
