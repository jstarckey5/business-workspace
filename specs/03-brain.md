# Spec 03: The brain (router, lenses, lessons skeleton, maps, audit)
**Depends on:** 02a, 04a. **Slice:** 1b. Two PRs if large: content (lenses, memory, maps, facts, CONTEXT.md) and tooling (lessons validator, audit, cold-reviewer).

## Goal
The shared knowledge layer, small, tested and measurable.

## Design references
DESIGN 3 (all), 0, 2.2; analysis 9 (invariants) and 11.5 (traps).

## In scope
- `AGENTS.md` router completed within the numeric budgets (DESIGN 3.1): standing orders, the 12 starred invariants in one line each, a piece map, the shopping rule, a skill index (at most 12 entries; only read-only root skills are model-invocable), output rules, escalation.
- `brain/lenses/*` (question, output field, stop condition each); `brain/facts/` schema (URL, quote, as-of, expiry); `brain/memory/` symptom notes with lookup; `brain/maps/` (piece map, flows, `CHANGE-IMPACT.md` over facts with opaque ids) and a drift check.
- Lessons schema and validator (DESIGN 3.2), the scanner (closed vocabularies; digits only in typed numeric fields; proper nouns only from a public list), the candidate and promote stubs against `eng approve`.
- `CONTEXT.md` generator: deterministic, ≤ 6,000 characters, piece ids and static text only (no client names, counts or status).
- Audit (`machinery/audit/`): contradictions, dangling references, map drift, always-loaded budgets, rules without a cost note, expired lessons, specs without tests, **the DESIGN 14 delta table**; its weekly due date shows in `status`.
- Cold-reviewer protocol script: a bundle directory with the diff and the cost note, never the author's notes; reviewer agent configurable.

## Tests (write first)
W3, W4 (a planted contradiction, a planted map drift, a rule with no cost note, a lesson missing a field, a spec without tests, a delta-table violation), W13 (budgets per agent per working directory; standing orders equal the canonical file), a lesson with a planted identifier is rejected, a lesson without a cost note, tags or failing case is rejected, the cold-review bundle excludes the author's notes.

## Done when
All pass; `AGENTS.md` and `CONTEXT.md` are short and clear to the owner.

## Unknowns and risks
Rule accretion: every rule needs a cost note and a prune path.

## Status block
(fill at the end)
