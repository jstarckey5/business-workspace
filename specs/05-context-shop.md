# Spec 05: The context shop (`eng ctx`), including subagents
**Depends on:** 03, 04. **Slice:** 1 (minimal), deepened in slice 2.

## Goal
On any request, pull exactly the context the problem needs, all of it and nothing else; subagents shop for their own sub-problems; effort scales with the cost of being wrong; free work stays free.

## Design references
DESIGN 6 (all), 2.1 (seal); blueprint 3.5 (channels, fence), 7 (hooks); analysis section 11.5.

## In scope
- **Card schema** (id, piece, summary of at most 140 characters, tags, tokens, atomic unit, sealed flag, freshness, `requires[]`, `must_know`, path and selector) and a generator that builds cards from records and files; a card for each brain item.
- **Recipe template schema** (task class, keywords or tags, time class quick or deep, needs, each need's selector and whether required) and the first templates for each piece's routine tasks.
- `eng ctx plan` (the cheap router: is this a workspace request? first-guess recipe and basket), `eng ctx fetch`, `eng ctx more <id>`, `eng ctx receipt`. Read-only; individually allowlisted in session profiles; fenced output; reads no `registry/`.
- **Ledger** per session outside the repo (what was pulled, by whom, when) and a shared ledger across a parent and its children.
- **Seal enforcement**: a basket for any session never includes another room's items or any sealed item outside its room.
- **Dependency closure and atomic units**; unfilled needs flagged; "also in this aisle" pointer list.
- **Hook integration**: Claude `UserPromptSubmit` injects the first-guess basket (only if spike 01 item 7 passed); Codex relies on the `AGENTS.md` rule and the same script. Silent for non-workspace requests. Fast (target well under half a second; measure).
- **Subagent support** (DESIGN 6.5): a sub-brief template with the required fields; a decomposition helper that reads per-setting context needs from `options/dialbox.yaml`; shared-pantry purchase; depth cap and budget split; a lint that rejects a sub-brief missing a required field; reviewer mode (sources, not the author's reasoning).
- **Metrics**: coverage, waste, time, tokens per task; fed into the lessons loop as candidates (a missed ingredient becomes a recipe-template change; an over-buy comes off).

## Out of scope
Embeddings or any vector index; live connectors; a model call inside the hook.

## Deliverables
`machinery/bin/ctx`, schemas, card generator, recipe templates, hook scripts and adapter wiring, tests and labelled fixtures.

## Tests (write first)
W5, W6, W7, W13 from DESIGN 12, plus: a non-workspace request returns nothing and prints nothing; a need with no source is flagged, not guessed; a split atomic unit is impossible (a claim never arrives without its quote and date); dependency closure pulls a price's rate source; a three-child fixture (each child has a receipt; shared items bought once; no sibling leakage; total below the "everyone gets everything" baseline; time within budget); a child cannot widen its parent's scope; depth cap enforced; the ledger prevents a duplicate pull; reviewer mode excludes the author's notes.

## Done when
Tests pass on fixtures; for each agent that supports the hook the injection works and is silent when it should be; the rule text in `AGENTS.md` and the sub-brief template is verbatim DESIGN 6.6.

## Unknowns and risks
Whether the hook fires for a child's brief and whether Codex children inherit `AGENTS.md` (spike 01); under-retrieval is the dangerous failure, so tune recipes from real misses, not from guesses.

## Status block
(fill at the end)
