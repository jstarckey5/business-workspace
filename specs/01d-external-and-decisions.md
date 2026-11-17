# Spec 01d: External questions and owner decisions
**Depends on:** 00. **Slice:** 1a. Non-blocking: nothing in slice 1a waits for the answers, but the answers gate the items named.

## Goal
Get the answers and decisions the plan cannot make itself, without blocking slice 1a.

## In scope
- Draft (do not send) the questions: Anthropic and OpenAI on scripted headless use on subscription plans (gates automated research and review runners; until answered, research and review use interactive sessions in a clean bundle directory); and the counsel list (DESIGN O-4).
- Present the owner with the open decisions and recommended defaults: O-1, O-2, O-5, O-6, O-7, O-8, O-9; record the answers in `docs/decisions.md`.
- The GitHub facts: confirm the verified usernames, the free plan limits (no branch protection) and what stands in for approval during the build.

## Deliverables
`docs/external-questions.md`, `docs/decisions.md`.

## Tests (write first)
Each drafted question states what it gates and the default if unanswered; the decisions file lists every open DESIGN item with its default.

## Done when
Questions drafted and handed to the owner; decisions recorded or marked `awaiting owner` with their default.

## Status block
(fill at the end)
