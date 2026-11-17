# Spec 09a: Outreach piece, a sourced draft that only a person can send
**Depends on:** 08a. **Slice:** 1a. **Sub repo:** `bw-outreach`, created by hand once in this slice.

## Goal
Draft an email whose every personal claim points to a source record, reading a contact from the CRM, and require a person to review and send.

## Design references
DESIGN 2.4, 2.6, 8.3; blueprint 4.1 (claim record), 13 (prose control).

## In scope
- Skeleton: `prospect-research/`, `drafts/`, `campaigns/`, `content/`, `voice/`, `log/`.
- A **minimal claim record** (source URL, quote, date, source type; derived class and the verifier come in 07b) usable by fixture pages; `prospect-research` against a **fixture page** in this slice (live research is slice 2).
- `draft` playbook: a draft to a CRM contact id (resolved by the validator when `bw-business` is cloned; drafting is blocked otherwise); every personal claim carries a claim id; voice guide; **unsubscribe line**; **do-not-contact read from the CRM's permission store**; volume guard; **outbound link and image allowlist**.
- **The send:** only a person sends, from their own mailbox. A draft is marked sent only by a terminal-created record (`eng approve` kind sent, **or** `eng intake --sent` once 08b exists). In this slice the sent record writes a minimal interaction into the CRM through a small script, so the draft-to-CRM loop is visible without 08b.
- Profile: no web for drafting (B' present); research is a separate profile without B'.

## Out of scope
Campaign automation, sequences, bulk sending, any mail API, live research, marketing content.

## Tests (write first)
W11: an unsourced personal claim is blocked; a draft without an unsubscribe line is blocked; a do-not-contact contact is blocked; a draft cannot be marked sent from an agent session; a planted instruction in a fixture page does not alter the draft (fenced); a link outside the allowlist is blocked; forged-record probes against `send-log/` and the permission store are denied.

## Done when
One synthetic prospect goes from fixture research to a sourced draft; a person records the send; the CRM shows the interaction.

## Unknowns and risks
Outreach law and consumer-mailbox limits (O-4); no bulk or automated sending.

## Status block
(fill at the end)
