# Spec 03: The brain (router, lenses, lessons skeleton, maps, audit)
**Depends on:** 02. **Slice:** 1.

## Goal
The shared knowledge layer with every piece in place, small, tested, and measurable.

## Design references
DESIGN 3 (all), 0; analysis section 9 (invariants) and 11.5 (traps).

## In scope
- `AGENTS.md` router completed: piece map, skill index (at most about ten root skills, one line each), context-shopping rule (DESIGN 6.6), output rules. Budget enforced by a test.
- `brain/lenses/*`: one short file each for the lenses in DESIGN 1.1 and 3.5, each stating the question, the output field, and the stop condition.
- `brain/lessons/` schema (DESIGN 3.2), a validator, the candidate → promote → approve flow stubbed against `eng approve` (full in 04), the allowlist scanner (closed vocabularies; digits only in typed numeric fields; proper nouns only from a public list).
- `brain/memory/` symptom-note schema and a lookup by symptom tag.
- `brain/maps/`: piece map, flows, `CHANGE-IMPACT.md` schema and a few real entries for the first pieces; a drift check (maps against actual clones).
- `CONTEXT.md` generator: deterministic, within a size budget with truncate-with-pointer, piece ids only, never client names.
- `machinery/audit/`: contradictions between documents, dangling references, map drift, always-loaded size, rules without a cost note, expired lessons, specs without tests.
- Cold-reviewer protocol: a script builds a bundle directory (diff + cost note, no author reasoning) and records the review; reviewer agent configurable (Claude or Codex).

## Out of scope
Injection of lessons into sessions (05); cross-agent testing (10).

## Deliverables
As above plus tests and fixtures.

## Tests (write first)
Standing-order block verbatim; `AGENTS.md` within budget; lesson with a planted identifier is rejected; a lesson without a cost note, tags or failing case is rejected; `CONTEXT.md` deterministic and name-free (plant a client name in the registry and assert it never appears); the audit flags a planted contradiction, a planted dangling reference and a planted map drift; the cold-reviewer bundle contains the diff and the cost note and not the author's notes.

## Done when
All tests pass; the owner can read `CONTEXT.md` and `AGENTS.md` and find them short and clear.

## Unknowns and risks
Rule accretion: every added rule needs a cost note and an expiry or prune rule.

## Status block
(fill at the end)
