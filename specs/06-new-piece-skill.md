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

## Owner design changes (2026-11-17)
- `new-piece`, `split-piece` and `retire-piece` stay **human-only** admin tasks (CR-18 default): the command bridge refuses them with a `Next:` line.
- `split-piece` is the route by which a project built in a client room leaves it (spec 07f, CR-14); the old repo keeps its history, so a delete does not erase it (07d covers erasure).
- The generated skill text and the skeleton's seal rules must not describe web denial or an OS sandbox (CR-1, CR-20): "seal rules" means the generated deny rules. No other rework.

## Tests (write first)
W8 using a **local bare repo as the remote** (no network or account in tests); a wrong GitHub owner is refused; confirmation must be typed at a terminal and cannot be given in chat or by an agent; name collision rejected; `split-piece` preserves files and leaves a tombstone; `retire-piece` refuses without confirmation.

## Done when
A fixture open piece and a fixture sealed piece can be created, used and retired; the real creation of the three sub repos is exercised only on the owner's go (they are pre-authorised in PLAN 4).

## Status block
**Status: done for everything automatable; the real-terminal path is owner-run** (merged by the builder under the override).
- **Built:** `bwlib/newpiece.py` (`create`, `split_piece`, `retire_piece`, `default_services`) and `bwlib/adminpieces.py` (`eng admin new-piece | split-piece | retire-piece`, behind the same sentinel and agent-ancestry guard as `eng approve`). Create: validates the name (also against client aliases via the identifier provider), asserts `gh api user` equals the registry owner, refuses collisions (registry, folder, remote), needs a **typed phrase on the controlling terminal** (`create bw-<name>`; no confirm service means refusal, never a default yes), creates a **private** repo only under the owner, verifies visibility, owner and collaborators afterwards (a bad result is not registered), clones with hooks off, writes the skeleton (shared dirs, `.bw-piece.json`, card stub; sealed pieces also get `registry/rooms/` and `tombstones/`), pushes only the branch `setup/skeleton` through the push seam (bw-push), then registers in `registry/pieces.yaml`, `brain/maps/PIECES.md` and `CHANGE-IMPACT.md`, writes an ADR and runs doctor. Split: moves a room into a new sealed repo with an opaque name (`bw-r<hex>`), preserves the files byte for byte, tombstone in the old repo on branch `split/<room>` (nothing deleted). Retire: typed confirmation, unregisters, tombstones with a salted hash of the repo name (salt in the per-machine config dir, outside every repo), moves the clone to the state dir, prints the archive runbook (never archives or deletes on GitHub).
- **Tests (W8):** 25 unit tests with a fake `gh` backed by local bare repos (`tests/fakegh.py`): happy paths for an open and a sealed piece, wrong owner refused before anything, confirmation refusal, name collisions, bad names and kinds, public repo / extra collaborator not registered, failure midway leaves the registry unchanged, split preserves files, retire refuses without confirmation, the three core pieces cannot be retired. 1467 unit + integration green.
- **Not built / not verified:** the explicit-only `new-piece` skill (the model-facing text that asks what the piece is for) is generated per agent by spec 02b; the REAL creation of a new GitHub repo is owner-run and was not exercised (the three sub repos were created earlier by the PLAN 4 recipe); the real `/dev/tty` challenge path is covered by the terminal module's own tests (04b). The skeleton commit bypasses the pre-commit hook by design (generated template content); every later commit in the clone is scanned. `eng admin` tasks `archive`, `migrate`, `adopt` remain unbuilt (spec 11).
- **Surprises:** `container.py` accepts only room/crm/outreach markers, so a generic piece uses `.bw-piece.json`, not `.bw-container.json`.
- **Owner design changes (2026-11-17):** built and done as recorded; **only the skill text and seal wording to rework under CR-1 and CR-20** (the generated text comes from `brain/skills`, regenerated by `eng brain skills --write` and re-pinned). `split-piece` gains a role in spec 07f.