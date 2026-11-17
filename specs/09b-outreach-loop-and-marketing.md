# Spec 09b: Outreach piece, loop and marketing
**Depends on:** 09a, 08b. **Slice:** 2.

## Goal
Close the loop (sent mail logged, follow-ups, replies), add marketing content under the same claim rules, and wire door 3 for client stories.

## In scope
- Replies and bounces imported fenced; follow-up tasks; stop on unsubscribe; per-campaign view.
- Marketing content records (site copy, posts, case studies) with sourced public claims; a claim register for what we publish publicly.
- Door 3: a story from a client room reaches `content/` only if the client record is `referenceable` and written permission is on file; the other operator approves; a story never names a client without that permission.
- Impact entries: a changed price or claim names the content and drafts to re-check.

## Tests (write first)
A reply import is fenced and creates a CRM interaction; an unsubscribe stops further drafts; door 3 refuses a story with no permission and accepts one with permission; a public claim without a source fails; W7 still holds.

## Done when
A synthetic campaign runs end to end with every send a person's action and every public claim sourced.

## Status block
(fill at the end)
