# Spec 06: The new-piece skill and script
**Depends on:** 04b, 03. **Slice:** 1b.

## Goal
Growing the workspace is a skill backed by a terminal script: add, split and retire pieces safely.

## Design references
DESIGN 7, 1, 2.2; blueprint 14.1 (deletion), 3.7.

## In scope
- The skill (explicit-only on both agents): asks what the piece is for, whether it holds client information (then sealed), who needs access; shows the proposal; then tells the operator to run `eng admin new-piece` in a terminal.
- The script (no model): asserts `gh api user` equals the registry owner; requires a **typed terminal confirmation**; creates the private repo (`--private`); asserts visibility, collaborators and owner after; registers in `registry/pieces.yaml` and `brain/maps/`; adds to `setup.sh` and the ignore rules; impact entry, tags, card stub, ADR; runs `eng doctor`. A sealed piece gets its seal rules; an open piece does not. Names of client-related repos are opaque.
- `split-piece` (promote a room to its own repo with an opaque remote name; tombstone in the old) and `retire-piece` (follow the deletion runbook stub).
- Skeletons: shared (`records/`, `inputs/`, board, `handoffs/`, `notes/<person>/`, `lesson-candidates/`, `context/`) plus kind-specific.

## Tests (write first)
W8 using a **local bare repo as the remote** (no network or account in tests); a wrong GitHub owner is refused; confirmation must be typed at a terminal and cannot be given in chat or by an agent; name collision rejected; `split-piece` preserves files and leaves a tombstone; `retire-piece` refuses without confirmation.

## Done when
A fixture open piece and a fixture sealed piece can be created, used and retired; the real creation of the three sub repos is exercised only on the owner's go (they are pre-authorised in PLAN 4).

## Status block
(fill at the end)
