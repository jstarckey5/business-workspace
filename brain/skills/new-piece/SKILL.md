---
name: new-piece
description: Grow the workspace. Ask what a new piece is for, whether it holds client information and who needs access, show the proposal, then hand the operator the terminal command. Explicit-only.
invocation: explicit
read_only: false
scope: root
tags: [pieces, admin, playbook]
cost_note: Runs only when the operator names it; keeps a piece from being created, split or retired without the typed terminal confirmation.
---
# New piece

Start only when the operator asks for it by name. You never create, split or retire a piece yourself: a script does, at the operator's terminal, after a typed confirmation that you cannot give. Your job is the conversation before it.

1. Ask, one question at a time, and wait for each answer:
   - What is the piece for, in one line? (It is stored as the piece's purpose.)
   - Will it hold client information, anything a client told or gave us, or work built from it? If yes it is a **sealed** piece and its repo name must be opaque (no client name, no alias); if no it is an **open** piece.
   - Who needs access? Only the registered operators; this skill never adds anyone else, and sharing a repo is the owner's own decision.
   - For an open piece: which folders hold personal data (typed notes, drafts, research, send logs)? Each becomes a B' path (`dir/**` or a plain relative path; `**` for the whole piece).
2. Check the name: a short lower-case slug, not a client name or alias, not already in `registry/pieces.yaml`, not a folder under `pieces/`. If a client could be identified from it, say so and ask for another.
3. Show the proposal as plain lines: the name, `open` or `sealed`, the purpose, the B' paths, and what will be created (a private repo under the registered owner, the registry entry, the map and impact entries, an ADR, the skeleton on a review branch `setup/skeleton`). Ask the operator to confirm or change it.
4. Then give the operator the exact command to run in a terminal (a model session cannot run it):
   `eng admin new-piece <name> --kind open|sealed --purpose "<one line>" [--b-prime GLOB]...`
   Tell them it asks for a typed phrase on the terminal, creates the repo private, checks its owner, visibility and collaborators afterwards, and runs `eng doctor`.
   Tell them what comes after: `eng brain skills --write` (the new piece's own `AGENTS.md`, `CLAUDE.md` and skills and the template-hash list), a review of the diff, a commit, then `eng repin`.
5. To move a room into its own repo or to retire a piece, give `eng admin split-piece <rm_id>` or `eng admin retire-piece <pc_id>` the same way. Retiring never deletes anything on GitHub.

Return: the proposal, the command, and anything you could not decide. Do not write to `registry/`, `brain/` or `machinery/`, do not run `gh`, and never put a client name in the piece name, the purpose or your reply.
