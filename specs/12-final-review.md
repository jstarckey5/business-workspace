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
**Prepared, not finished.** PR #71 built the preparation: the implementation map in `specs/TESTS.md` (every test id mapped to a path on main or marked missing, deferred or superseded; refreshed after all PRs merged, with `T7`, `T20` and `W24` as the three known gaps), `docs/honest-limits.md` (agent versions with n, what ran only against fakes, the accepted gaps, the line count of 2026-11-18), the cold-open checklist `docs/checklists/12.md` (owner-run, blank) and the reviewer briefs in `docs/reviews/` (not run). `docs/final-report.md` is the one report for the owner; its combined-run line is for the builder to fill.

**Not done:** the fresh cold review round on the merged tree (security and mechanics on both agents, consistency, buildability and the timed cold open) and the disposition of its findings; reconciling `design/DESIGN.md` with what was built (a docs-only pass the owner scoped out of the closing docs work); the week-one guide update; the release tag and the archive of the review log. `docs/checklists/12.md` and `docs/reviews/round-4-brief.md` still carry the caveat that they were written before the client-only-security work; refresh them before use. Spec 12 stays `prepared`, not `done`.
