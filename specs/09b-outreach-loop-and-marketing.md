# Spec 09b: Outreach piece, loop and marketing
**Depends on:** 09a, 08b. **Slice:** 2.

## Goal
Live research under the research profile, the loop closed, marketing content under the same claim rules, and door 3 for client stories.

## Design references
DESIGN 2.1 (door 3), 8.3; blueprint 13.

## In scope
- Live prospect research via the `research` profile (typed brief confirmed by the operator, public identifiers only, per-run domain allowlist, no B' in that profile) or a `drafting` session (web in both, CR-1).
- Replies and bounces imported as typed fields (a reply's raw text may also be filed as a data-labelled file, CR-4b); follow-up tasks; an unsubscribe stops further drafts (written to `consent/` through `eng approve --consent`).
- Marketing content records with sourced public claims and a public-claim register.
- **Door 3** (`eng admin relay-story`, terminal, no model): a story reaches `content/` only with a **story permission** (an `approval` of kind attest created at a terminal, bound to the story's digest, its scope, an expiry and a revocation field); editing the story invalidates it; the story carries its own approved text and no `requires` into a room.
- Impact entries: a changed price or claim names drafts and content to re-check.

## Tests (write first)
W15c door 3 (no story permission fails; permission accepted; editing invalidates; expiry and revocation honoured for future use), a reply import records typed fields and raw text only in a data-labelled file, an unsubscribe stops drafts, a public claim without a source fails, W7 holds.

## Done when
A synthetic campaign runs end to end with every send a person's act and every public claim sourced.

## Unknowns and risks
Outreach law (O-4).

## Status block
(fill at the end)
- **Owner design changes (2026-11-17):** not started; reworded for CR-1 and CR-4b.