# Spec 07g: Clients piece, Support loop (CR-15)
**Depends on:** 07f (Implement), 07c (package, signatures). **Slice:** 3.

## Goal
After delivery, a client on a **monthly retainer** sends requests; each is classified and routed back to the earlier steps, hours are tracked against the retainer, and the numbers feed the retro and the anonymous pricing history. The loop is a route into the existing steps, not a new kind of work.

## Design references
DESIGN 4.2 (late information), 8.1; specs 07a (frame), 07b (options, price), 07c (package), 07f (Implement), 10 (retro).

## In scope
- **Retainer terms** are part of the package (07c): monthly hours, the rate source (`rates.yaml` band, CR-11) and the term dates. When the package is signed by both developers (CR-12) the terms become a `retainer` record in the room.
- **`support` playbook** (explicit-only; `eng open <room> support`) and the **`support-item` record** (typed fields): `request` (the id of the filed input, an email or a note), `class` (`fix`, `change`, `question`), `estimate_hours {low, likely, bad_day}`, `actual_hours`, `state` (open, in-progress, done, routed), `routed_to`, `month`.
- **Routing rules** (each a script check, with a `Next:` line):
  - `fix` (a defect in delivered work) goes to **Implement** as a task, tests first (07f).
  - `change` (a new or changed requirement) takes the **late-information path** (CR-7): the request is filed as an input, the frame warns "N new inputs since the frame", options and price are redone only as far as the change reaches, and a **change package** (a short proposal) is signed by both developers (CR-12) before build work starts (IV-N5).
  - `question` becomes a **message draft** (CR-17) that a person sends; no step runs.
  - Work beyond the retainer's hours **warns** (never blocks, CR-10) and suggests a change package or a message draft.
- **Monthly review:** hours used against the retainer per month, computed by script from the support items; a client-facing monthly summary is a message draft whose numbers come from the items (IV-A4) and which a person sends (CR-17).
- **Feeds:** actual hours go to `actuals/` for the retro (10) and, with no client identity, to the pricing history through `eng admin relay-pricing` (07b).

## Out of scope
Automatic ticket intake from a mailbox (raw email is pasted or exported by the owner, CR-4b); billing and invoicing; service-level promises.

## Deliverables
The playbook, the `retainer` and `support-item` records, the routing check, the monthly review, tests.

## Tests (write first)
**T36**: each class routes as above (a `fix` becomes an Implement task, a `change` marks the frame's new-input count and needs a change package with both signatures before build work, a `question` makes a message draft); work over the retainer warns and does not block; the monthly summary's numbers equal the support items and a number that is not in them is refused (IV-A4); a session cannot write an approval or send a message; **T32** and **T31b** re-run for the change package and the summary message.

## Done when
On the practice client, three requests (a fix, a change, a question) are routed correctly, the month closes with a summary draft that a person sends, and the actuals reach the retro.

## Unknowns and risks
Whether a small `change` needs both signatures or a lighter route (the owner's CR-12 says both sign every package; a change package is one, so the default is both). Retainer pricing practice is untested.

## Status block
**Status: not started.** Added by the owner's design change CR-15 (2026-11-17).
