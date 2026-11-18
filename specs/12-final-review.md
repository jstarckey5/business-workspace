# Spec 12: Final review and finalisation
**Depends on:** all. **Slice:** 5.

## Goal
Close the design: attack what was built, reconcile the documents with reality, and record what is and is not verified.

## In scope
- A fresh review round (at least: security and mechanics against the built system on both agents; internal consistency by script and by reading; buildability and the two-person experience, including a timed cold open). Reviewers see only the repo and the tests, not the builder's notes. Report everything; disposition every finding (accepted, accepted with changes, deferred with a trigger, rejected with a reason).
- Reconcile `design/DESIGN.md` with what was built (draft 7): every `[?]` resolved or listed as unverified; counts recounted from the tables; every cross-reference checked by the audit script.
- The honest limits page: what was tested on which agent and version, with n; the size estimate against actual lines.
- Update the week-one guide that 07d wrote (adding a piece and anything learnt since); do not write a second one.
- Tag a release and archive the review log.

## Tests (write first)
The audit script runs clean; every spec is `done`; every acceptance test is mapped to an owner in `specs/TESTS.md` and exists, and every spec has a Tests section (checked by hand: no script checks either any more); every dispositioned finding has a change or a recorded reason.

## Done when
No open blocker or major finding; remaining items are listed with owners.

## Status block
(fill at the end)
