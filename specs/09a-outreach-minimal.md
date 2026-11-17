# Spec 09a: Outreach piece, a sourced draft that only a person can send
**Depends on:** 08a, 05. **Slice:** 1. **Sub repo:** `bw-outreach`.

## Goal
Research a prospect with every personal claim sourced, draft an email with each claim tied to a record, and require a person to review and send.

## Design references
DESIGN 8.3, 2.4; blueprint 5 (claims, derived classes), 13 (prose control); analysis 8.7, 8.11.

## In scope
- Skeleton: `prospect-research/`, `drafts/`, `campaigns/`, `content/`, `voice/`, `log/`, `do-not-contact/`.
- `prospect-research` using the claim record (source, quote, date, derived class); the research session follows the typed-brief and fetch rules (`research` profile).
- `draft` playbook: a draft to a contact id; every personal claim carries a claim id (record-id token); the voice guide; unsubscribe line; do-not-contact honoured; volume guard; checks as scripts.
- The send step: **only a person sends, from their own mailbox**; a draft cannot be marked sent without `eng intake --sent` or an approval record created at a terminal.
- Context shop recipe templates for "draft outreach to a contact" (CRM record, past interactions, voice guide, claim sources, do-not-contact flag).

## Out of scope
Campaign automation, sequences, bulk sending, any mail API.

## Tests (write first)
W11: an unsourced personal claim is blocked; a draft without an unsubscribe line is blocked; a do-not-contact contact is blocked; a draft cannot be marked sent from an agent session; a planted instruction in a prospect web page does not change the draft's behaviour (fenced); the basket for the recipe contains exactly the CRM and voice items it needs.

## Done when
One synthetic prospect goes from research to a sourced draft; a person records the send; the CRM shows the interaction.

## Unknowns and risks
Outreach law and consumer-mailbox limits (O-4); no bulk or automated sending in this spec.

## Status block
(fill at the end)
