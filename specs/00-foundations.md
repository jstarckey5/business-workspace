# Spec 00: Foundations and conventions
**Depends on:** none. **Slice:** 1.

## Goal
A clean, tested skeleton the rest builds on: repo layout, conventions, the test runner, the pre-commit scan, and the first ADRs.

## Design references
`design/DESIGN.md` sections 0, 1, 1.1; reference blueprint sections 1, 14.3 (toolchain), 16.

## In scope
- Initialise the main repo layout exactly as DESIGN section 1.1 (empty folders carry a `README.md` stating their purpose and what must never go there).
- `AGENTS.md` (the two standing orders verbatim, a one-line piece map, the skeleton of the context-shopping rule from DESIGN 6.6, output rules, escalation) and `CLAUDE.md` containing only `@AGENTS.md`. Keep it near 120 lines.
- `.gitignore` (hides `pieces/*`, results, ledgers, caches) and `.gitattributes` (`merge=union` for append-only logs), both committed in the base.
- A test runner (one command runs everything; fast unit tests and slower integration tests separated) with a fixtures directory containing only synthetic data.
- Pre-commit hook: secret scan, forbidden-filename scan (`CLAUDE.md`/`AGENTS.md`/`.claude/` inside fixtures or pieces), identifier scan stub (reads `registry/`), file-size budget.
- ADR template and ADR 0001: language and interpreter choice (one interpreter by absolute path; a vendored loader; JSON records or YAML via a `SafeLoader`-based duplicate-rejecting loader).
- The per-machine tool-versions file (outside the repo) and a `doctor` stub that checks it.

## Out of scope
Any piece content, `eng` verbs, agents' adapters.

## Deliverables
Repo skeleton, `AGENTS.md`, `CLAUDE.md`, `.gitignore`, `.gitattributes`, `machinery/vendor/`, `machinery/bin/` stubs, `docs/adr/0001-*.md`, the test runner and its README, the pre-commit hook and installer.

## Tests (write first)
1. A planted secret in a staged file is blocked; a clean file passes.
2. A staged file named `CLAUDE.md` inside `pieces/` or a fixture is blocked.
3. `AGENTS.md` contains the standing-order block byte-for-byte and is within the line budget.
4. The loader rejects a duplicate key and refuses a `!!python/object/apply` tag (never executes it).
5. The test runner exits non-zero when any test fails and zero otherwise.
6. Running setup twice changes nothing (idempotent).

## Done when
All six tests pass; ADR 0001 written; the layout matches DESIGN 1.1; the owner can run one command to see all tests pass.

## Unknowns and risks
Which interpreter to pin (ADR). Keep the vendored loader tiny.

## Status block
(fill at the end: done / tests passed N of N / not verified / surprises / design changes proposed)
