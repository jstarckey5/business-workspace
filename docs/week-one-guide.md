# Week-one operator guide (one page)

For a person new to this workspace. Written for the real-data gate (spec 07d); spec 12 only updates it. Everything below runs in a terminal at the workspace folder.

## Daily commands
```
./machinery/bin/eng open --free            # free work at the workspace root
./machinery/bin/eng new --name "<client>"  # make a client room (an agent can run it); then: cd <room folder> && claude
./machinery/bin/eng open <alias> [phase]   # optional: resolve an alias and start the room session, or: eng open business | eng open outreach
./machinery/bin/eng status                 # what is next, what is waiting for you, what changed since you looked
./machinery/bin/eng close                  # at the end: checks the records, writes the handoff, commits and pushes
./machinery/bin/eng doctor                 # health check when something feels off
```
Push only through `machinery/bin/bw-push` (it checks the GitHub account first). Run `export GH_CONFIG_DIR="$HOME/.config/business-workspace/gh"` in any other shell that runs `gh`.

## Free work
`eng open --free` starts a session at the workspace root: the main repo and the open pieces, no client rooms, no workflow. Use it to think, to write the brain (lessons, lenses), to read the specs. It cannot read a client's folder or the CRM's personal data by rule.

## Entering a piece
- A **client room** is a folder: `cd <room folder> && claude` (or open the folder in VS Code and start a session there). The room carries its own `.claude/settings.json` (deny rules for its human-act and generated files, and its hooks) and `CLAUDE.md`/`AGENTS.md`, so nothing else is needed; a machine-only `.claude/settings.local.json` (never committed) adds the deny rules that name other rooms, the registry and the credential folders (`eng new` writes it; `eng admin room-baseline --to <room folder>` rewrites it, which a fresh clone needs once). `eng open <alias>` still works: you type the client's alias or a few words, the registry in the sealed repo (the only place names live) resolves it, and the session starts under `dontAsk` with the same files; the first prompt carries only an opaque room id. A new client starts with `eng new --name "<name or short names, comma separated>"` (an agent can run it; with no `--name` and a terminal it asks as before; `--synthetic` makes a practice room, `--tags "a,b"` names its tags, default `unsorted`). It prints the opaque room id, the folder and the `cd` line, never the name.
- **`eng open business`** is the CRM (personal data: contacts, notes, consent), **`eng open outreach`** is prospect research and drafts. A person sends every outbound item; no session sends anything.
- Start with `eng status` and read the **Next:** lines. Every block and warning ends with one.

## What the seal means
A client room carries deny rules against other clients' folders, the credential folders and the rules themselves, in its own `.claude/` (above), so a session started in the room folder (by `cd` or by `eng open`) has them. Client names exist only in the sealed repo. These rules **catch accidents**; they are **not a boundary**: a session that a web page, a mail or a document has tricked can get around them (DESIGN 2.4). So: never paste a client name, address or secret into a session, a commit message or a chat; start a client room's session in the room folder itself (a plain `claude` started anywhere else, or `codex` by hand, gets none of the room's rules; `codex` keeps its own wall only through `eng open --agent codex`); the second developer's review of every control-plane change is part of the protection. Secrets: `docs/SECRETS-POLICY.md`.

## Rooms in the VS Code extension
The Claude Code extension for VS Code is a supported front end by design (CR-6), but the owner-run test that proves it honours the room's deny rules and hooks has not been done (`docs/checklists/CR-6.md`). The room's own `.claude/settings.json` is what the extension loads when the room folder is opened, so the same rules should apply there. Until it passes, enter rooms in a terminal with `cd <room folder> && claude` (or `eng open`); afterwards the extension is the same session in a tab. The rules still only catch accidents.

## Weekly and quarterly
`eng status` shows three reminder lines (no scheduler): the weekly `eng doctor`, the backup last verified (`eng backup`, `docs/runbooks/backup-and-restore.md`) and the quarterly drills (`eng drills`, `docs/runbooks/quarterly-drills.md`). A tool update (the agents, Python, git) is `docs/runbooks/update-tools.md`; `eng doctor` warns when a pinned tool changed or left its tested range.

## When something blocks
1. Read the last line: **Next: <exact command>**. Run it.
2. `./machinery/bin/eng doctor` says what is wrong and one fix per line.
3. A check that fails is a finding. Do not work around it: no `--no-verify`, no editing a hook, no skipping the scan. Ask the other operator.
4. `eng approve ...` (sign-offs, consent, a draft you sent): tell the agent, and it runs the verb for you (no terminal, no prompt: it prints what it recorded and the digest). Read the record before you send anything; the other developer's signature on a package is their say-so, recorded by the agent.
5. A client asks for deletion, or a contact asks to be erased: stop and read `docs/runbooks/delete-room.md` or `docs/runbooks/contact-erasure.md`.

More: `docs/how-to-run-the-tests.md`, `docs/pr-review-checklist.md`, `docs/runbooks/backup-and-restore.md`, `docs/checklists/07d.md` (what the owner runs before the first real client).
