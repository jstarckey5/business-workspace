# Spec 05b: Context shop, subagents and metrics
**Depends on:** 05a, 07b. **Slice:** 2.

## Goal
Subagents shop for their own sub-problems; effort scales with cost of being wrong; the shop learns from its misses.

## In scope
- The sub-brief template with required fields (sub-problem, sub-recipe, **pointers only**, scope and seal limits, budget, return schema with receipt and unfilled needs) and a lint that rejects a brief missing one or embedding client-derived text.
- Decomposition helper reading per-setting context needs from `options/dialbox.yaml`; shared pantry bought once with per-epoch dedupe; depth cap 2; budget split; reviewer mode (sources, not the author's reasoning).
- **Fan-out in open pieces only.** Sealed fan-out only if spike 01a item 9 passed (read-only child, T1 to T4 for a child).
- Metrics (coverage, waste, time, tokens) and feedback to recipe templates (a miss adds an ingredient as a one-line lesson; an over-buy removes one).

## Tests (write first)
W6 (three-child fixture: receipts, shared items once, no sibling leakage, below baseline, within budget, a child cannot widen scope, compaction resets and the child still receives text); a child receives ids only; the lint rejects an embedded text brief.

## Done when
A three-child fan-out in an open piece passes W6 on each agent that supports it.

## Status block
(fill at the end)
