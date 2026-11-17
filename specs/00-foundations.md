# Spec 00: Foundations, decisions, `setup.sh`, scans
**Depends on:** none. **Slice:** 1a.

## Goal
A clean, tested skeleton: layout, conventions, test runner with tiers, the pre-commit scan, `setup.sh`, and the day-one decisions recorded.

## Design references
DESIGN 1, 1.1, 3.1, 4.2, 9; PLAN 2, 3, 6; reference blueprint 14.3.

## In scope
- **Decision list (ADR 0001, amendable by spec 01a):** one Python interpreter (record the absolute path and version; prefer one that reads TOML in the standard library) and a **vendored** pure-Python loader; a vendored minimal schema validator (type, required, enum, pattern) instead of an external package; a small TOML writer for Codex config; the `eng` entry as a generated wrapper that calls the pinned interpreter by absolute path (no PATH lookup); `unittest` plus a small runner with three tiers (unit; integration; agent-driven); the renderer toolchain (HTML via standard-library templating now; PDF later via the installed Chrome headless); mail `.eml` and calendar `.ics` parsers from the standard library.
- Repo layout per DESIGN 1.1 (empty folders carry a `README.md` saying what they hold and what must never go there). `AGENTS.md` with the standing orders (compared byte for byte to `design/standing-orders.txt`), a one-line piece map, the shopping rule skeleton; `CLAUDE.md` = `@AGENTS.md`.
- `.gitignore` and `.gitattributes` (`merge=union` for append-only logs), committed in the base.
- **Pre-commit scan:** secrets; forbidden filenames (`CLAUDE.md`, `AGENTS.md`, `.claude/`, `.codex/`, `.agents/`) **only in imported material, `inputs/`, `research/` and fixtures**, with a path-specific allow for the template-identical generated per-piece and per-room files; identifier scan stub; size budget. Hooks path is set per clone by `setup.sh`, **quoted** (the folder name contains a space).
- **`setup.sh`** (idempotent): verifies `gh api user --jq .login` equals `jstarckey5`; clones the sub repos you may see over HTTPS using the active account (never `gh auth switch` or `setup-git`); disables hooks during clone; generates per-machine local settings with absolute denies; runs the pre-launch directory check; writes the per-machine tool-versions file and the expected collaborator count (1 until the owner shares).
- A `doctor` stub that checks the tool-versions file and the marker-per-hook proof.

## Out of scope
Piece content, `eng` verbs beyond the stub, adapters.

## Deliverables
Skeleton, `AGENTS.md`, `CLAUDE.md`, ignore files, `machinery/vendor/`, test runner and README, pre-commit hook and installer, `setup.sh`, `docs/adr/0001-*.md`.

## Tests (write first)
Planted secret blocked; forbidden filename blocked in `inputs/` and fixtures and **allowed** for the template-identical generated per-piece files; `AGENTS.md` equals the standing-orders file byte for byte and is within 120 lines and 9,000 characters (first W13 check); the loader rejects a duplicate key and refuses a `!!python/object/apply` tag without executing it; the runner exits non-zero on failure; `setup.sh` twice changes nothing; `setup.sh` refuses to run when `gh` reports another account; every generated command and path is quoted (a test runs the hook with a path containing a space).

## Done when
All pass; ADR 0001 written; the owner runs one command and sees all unit tests pass.

## Unknowns and risks
The interpreter choice (re-checked by spike 01a). Keep vendored code tiny.

## Status block
(fill at the end)
