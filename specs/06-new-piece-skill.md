# Spec 06: The new-piece skill
**Depends on:** 04. **Slice:** 1.

## Goal
Growing the workspace is a skill: add, split and retire pieces safely without hand-editing.

## Design references
DESIGN 7, 1; blueprint 14.1 (deletion), 3.7 (hard tier).

## In scope
- The skill (`brain/skills/new-piece/`): asks what the piece is for, whether it holds client information (then sealed), who needs access; shows the proposed name, remote, skeleton, brain parts used, recipe templates to write; waits for confirmation.
- `eng admin new-piece` (terminal script, no model): creates the private repo with `gh` (asks before any outward action), seeds the skeleton, registers it in `registry/` and `brain/maps/`, adds it to `setup.sh` and `.gitignore`, adds an impact-matrix entry, lesson tags, a card stub, an ADR, and runs `eng doctor`.
- `split-piece` (promote a client room to its own repo: new history, a tombstone in the old, registry and maps updated) and `retire-piece` (archive or delete, following the deletion runbook).
- Piece skeletons: shared (`records/`, `inputs/`, derived board, `handoffs/`, `notes/<person>/`, `lesson-candidates/`, `context/`), plus kind-specific additions (sealed room, open piece).

## Out of scope
The content of the three first pieces (07 to 09).

## Deliverables
Skill, script, skeletons, tests (using a local bare repo as the "remote" so tests need no network or account).

## Tests (write first)
W8; a sealed-piece creation also installs its seal rules and the doctor passes; an open piece does not install seal rules; `split-piece` preserves the room's files and leaves a tombstone; `retire-piece` refuses without confirmation; a name collision is rejected; nothing outward happens without confirmation.

## Done when
A new open piece and a new sealed piece can be created, used and retired in the fixture environment.

## Unknowns and risks
GitHub repo creation is outward-facing: tests use a local bare remote; the real path is exercised only on the owner's go.

## Status block
(fill at the end)
