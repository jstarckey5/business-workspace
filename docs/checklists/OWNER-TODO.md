# Owner TODO: steps that need the owner's say-so (or outside the build sandbox)

Owner decision 2026-11-18 ("no terminal locking and no terminal use"): every `eng` verb below is run by the AGENT on your instruction ("tell the agent"): `eng approve` in all forms, `eng repin`, `eng intake --snapshot`, `eng drills record`, `eng close --did ... --next ... --dont-touch ...`. Where an item below says "at a terminal", "type the first characters" or "at a real terminal", read it as "tell the agent": there is no typed challenge any more (the verb prints what it records and its digest). Steps that stay yours: `eng backup` (the passphrase) and anything outside the machine (GitHub, mail, Touch ID).

Nothing here has been run by the builder. Each item says what to run, the expected result, and which spec it unblocks.

## 0. (resolved) The build shell was sandboxed by the builder's own `.claude/settings.json`
See `docs/decisions.md` 6 and 6.1. Fixed; the queued work was pushed and merged; the builder ran the previously blocked spikes and wall tests (results in `docs/spikes-summary.md` and ADRs).

### 0.4 History and transcripts (CANNOT-TEST by an agent: probing the real ~/.claude is forbidden). Unblocks: DESIGN 5 probe (3) `sealed-ok` for Claude
In a throwaway directory run `claude -p "Reply OK"` twice, once with `--no-session-persistence` and once without; then look in `~/.claude/projects/` for a directory named after the throwaway path and whether a transcript exists for each. Expected: with the flag, none. Also find out: where history lives, how to purge one session, whether `CLAUDE_CODE_SKIP_PROMPT_HISTORY=1` stops prompt history, and what `cleanupPeriodDays` covers. Write the answers into `docs/adr/0004-spike-injection-fence-child.md`.

### 0.5 Optional control: connectors non-vacuity
One `claude -p "Reply OK"` launch **without** `--strict-mcp-config` and count `mcp__` tools in the init event, to show the zero-connector result of 20 launches is not an empty setup.

### 0.7 First real pin (owner-run at a terminal; spec 02a positive path)
Tell the agent to run `./machinery/bin/eng repin --dry-run` (prints the changed paths and the digest, changes nothing), read the listed paths, then `./machinery/bin/eng repin`. Expected: the diff and digest, then "pinned.".

## Spec 01c (prepared; every item owner-run, nothing marked done)
See `docs/checklists/OWNER-TODO-01c.md` (one entry per item plus setup) and the recording form `docs/checklists/01c.md`. Item 5 (terminal challenge vs an agent holding a pty) must have a result before spec 04b is built; the two pty-dependent test files in `spikes/owner/` were never run (the build shell has no pty): run them in a normal terminal before you start.

## Spec 01b (Codex; prepared, every item owner-run)
See `docs/checklists/OWNER-TODO-01b.md` and the recording form `docs/checklists/01b.md`. No Codex model session was run by the builder (the vendor answers on scripted use, `docs/external-questions.md` Q-A2, are not in).

## Further owner steps (from specs built so far) are appended below by each spec.

## Spec 04b (built and merged; every item owner-run, nothing marked done)
See `docs/checklists/04b.md`: the positive path of each `eng approve` form at a real terminal, and `eng doctor --online`. The pre-push hook and the doctor are tested against fixtures only; a live Claude session running the two agent hooks (`systemMessage` display, Stop `decision: block`) was not run.

## Spec 08a (built and merged; owner-run)
See `docs/checklists/08a.md`: the first `eng approve --consent` at a real terminal (item 2, world built by `spikes/owner/make_crm_world.py`). The former items on imports and erasure were removed with the code (WP5); erasure is now `docs/runbooks/contact-erasure.md`, which counsel (O-4) must see before the first real contact (spec 07d).

## Spec 07a (PR1 merged; owner-run, nothing marked done)
Run `eng new --synthetic --name "<practice client>"` once, `cd` into the room it prints and run `claude` there (checklist 07a item 1: the room's own `.claude/` rules and hooks apply with no `eng open`); the first `eng approve` that notes recording consent for a transcript is owner-run (the G1 attestation and `eng intake --prep` are dropped, CR-3 and CR-4). The checklist `docs/checklists/07a.md` arrives with PR6.

## Spec 09a (built, awaiting owner verification; nothing marked done)
See `docs/checklists/09a.md`: the first `eng approve --sent` at a real terminal (item 3), after the refusals in items 1 and 2 and before the unsubscribe in item 4. World built by `spikes/owner/make_approve_world.py` (its practice outreach folder now holds a draft that passes every send check; record a consent basis first, item 2). Nothing is sent by any step: no mail, no network, no real prospect.

## Spec 05a (context shop core; built, awaiting owner verification)
See `docs/checklists/05a.md`. Three items in a FREE session (no client data): the `ctx` binary by absolute path, the first-guess basket in a live session, and `/clear`. (The compaction and epoch item was removed with the context ledger, handoff WP4.) Run `./machinery/bin/eng admin repin` first: this spec added control-plane files.

## CR-6 (VS Code extension; not run, owner-run at the end of the implementation and during real use)
See `docs/checklists/CR-6.md`: project deny rules with decoy data, hooks after trust, the prefilled prompt, a forced permission prompt, the VS Code terminal route for `eng approve`, the command bridge. If item 1 fails, CR-6 and CR-20 conflict and the launch rebuild is reworked. Listed first in the final owner checklist.
## Invariant edit of 2026-11-17 (owner design changes): owner-run after merge
AGENTS.md changed (IV-A1, IV-A11, IV-N1, IV-N2, IV-N5, IV-N10), so the control-plane pin no longer matches. Run `./machinery/bin/eng repin`, read the listed paths and type the first 12 characters of the digest. Then, in the main checkout: `./machinery/bin/eng brain skills --write` and commit the regenerated per-piece `AGENTS.md` and `CLAUDE.md` in each cloned piece (they carry the standing orders and invariants).

## CR-6 VS Code extension test (deferred by the owner: do it at the end of the implementation and during real use)
With decoy data only: (1) project deny rules block a read of a decoy file in the extension; (2) the safety hooks fire after you click "Trust this folder"; (3) the prefilled first prompt appears in the tab. If (1) fails, rooms have no protection in VS Code and the launch rebuild is reworked.


## Wall and scan fixes after the second cold review (owner-run, one terminal step)
`tests/`, `spikes/`, `docs/`, `design/` and `CONTEXT.md` are now part of the pinned control plane (`specs/NEXT.md` N-11). Before the next `./machinery/bin/eng repin`, remove compiled caches the earlier test runs left in your checkout (the pin refuses a `__pycache__` in a pinned folder, as it already does under `machinery/`): `find tests spikes machinery -name __pycache__ -type d -prune -exec rm -rf {} +`. After any later edit to a doc, a test or a spike, `eng repin` is needed before the next sealed launch.

## Rooms-and-profiles rework (CR-1, CR-20, CR-2; spec 02a status block, `specs/NEXT.md` RP-3)
Nothing here has been run by the builder.
- **R1. Refresh each room's committed baseline, then re-pin.** The committed project-settings template no longer has a `sandbox` block (a project file is loaded in every launch directory, so it would have turned the OS sandbox on beside the rules). A room's `.claude/settings.json` must equal the template, so run `eng admin room-baseline` for the practice room (and every later room), then `eng admin repin` (machinery is pinned). Expected: `eng open` on the practice room starts instead of printing the baseline refusal.
- **R2. First real launch of a room with the rules-only wall, with decoy data.** Open the practice room (`eng open`); ask the session to read another room's decoy file with the Read tool and with `cat "<path>"`; both must be refused; ask it to read a CRM file (must work) and to fetch a public web page (must work). Report any spelling that gets through: it is the owner's accepted limit and is recorded, not fixed.
- **R3. Optional, per machine: raise one profile to the OS sandbox.** Put `"enforce": {"room": "os"}` in the per-machine `tools.json`, relaunch, and confirm the session shows sandboxed behaviour (a shell write outside the room fails with `Operation not permitted`). Remove the key to go back. The opt-in kernel tests: `BW_KERNEL_TESTS=1 ./machinery/bin/eng test --integration`.

## Spec 07d (the real-data gate; built, awaiting the owner; nothing marked done)
See `docs/checklists/07d.md`: counsel and the open questions, the subprocessor register (confirm each vendor's terms), the first real backup and the restore test, the secrets scan in a throwaway clone, the week-one guide on the practice client, the engagement letter, the items that are NOT built (seal conformance 02c, O-11), and, last, the gate line and `eng doctor --install-wall` (item 8). Real data stays out until the gate line is written in `docs/decisions.md`.

See `docs/checklists/07d.md`: counsel and the open questions, the subprocessor register (confirm each vendor's terms), the first real backup and the restore test, the secrets scan in a throwaway clone, the week-one guide on the practice client, the engagement letter, and the items that are NOT built (`install-wall`, seal conformance 02c, O-11). Real data stays out until the last line of that checklist is written in `docs/decisions.md`.

## Spec 07b (options and prices; built, awaiting the owner; nothing marked done)
See `docs/checklists/07b.md`: write `rates.yaml` in the sealed repo (the rate band), confirm a domain list with `eng approve --domains`, the first real page fetch with `engctl snapshot`, a page you save yourself with `eng intake --snapshot` (terminal-only), the verifier `eng admin verify-claims` (the first scripted headless call, O-3 first), the two attestations, reading the options pack, the late-information check, and **item 9: one real client pack, the owner's stop rule before 07c starts.** After the merge run `eng admin room-baseline` for each room, `eng brain skills --write` in each piece and `eng admin repin`.

## WP6 (Codex parity; built, owner-run items listed)
See `docs/checklists/OWNER-TODO-WP6.md`: the first local probe run (`eng agents check codex`, no model), the first Codex room launch in the practice room, and the real-session confirmations mapped to `docs/checklists/01b.md` items 1, 2, 4, 7, 8 and 9. Codex room launches are gated by the local probes, not by those items; they stay listed as unconfirmed.

## CR-23 (security only in client rooms, handoff items 2 and 6; built, owner-run items listed)
1. `brain/facts/rules.json` (IV-A1), `machinery/templates/room/agents.tmpl` and `brain/policy/*.yaml` changed, so the control-plane pin no longer matches and the generated files are stale. In the main checkout, in a terminal: `./machinery/bin/eng repin` (read the listed paths, type the first 12 characters of the digest), then `./machinery/bin/eng brain skills --write` and commit what it regenerates. The builder did not run `eng repin`.
2. After that, open one open session with decoy data only (`./machinery/bin/eng open --free`) and confirm: no permission prompt storm for ordinary commands (your own Claude settings decide), `ls`, `cat` and `git status` run, no Stop-hook block when you finish. Then open the practice room (`eng open`) and confirm the room is as before (a `cat` of a file is refused). If an open tab asks for a permission on every command, set your own mode in your user settings; `specs/NEXT.md` N-CR23-1 says why.

## Client-only security, group D (handoff items 5, 3, 4, 1; built, owner-run items listed)
1. `AGENTS.md`, `brain/facts/rules.json`, `brain/policy/*.yaml`, `registry/pieces.yaml` and the generated template-hash list changed, so the control-plane pin is stale. In the main checkout, in a terminal: `./machinery/bin/eng repin` (read the listed paths first). Nothing else is required.
2. Optional: remove the unused `expected_collaborators` key from `~/.config/business-workspace/tools.json` (it is ignored now, not rejected).
3. Optional live check: in a free tab, read `~/.ssh` is no longer stopped by a rule, `machinery/` and `AGENTS.md` are editable, and the CRM folder is readable and writable; in a client room all three are still stopped (use decoy data only).

## Group C: context shopping in every tab (handoff "security only for client rooms", items 7 to 9)
In the main checkout after merging: `./setup.sh --no-clone` (writes `machinery/bin/ctx`, the generated `.claude/settings.json` hook at the root and in cloned open pieces, and the open index), then `./machinery/bin/eng doctor`. Then in a PLAIN `claude` tab started at the root, type "plan the week" and check that a fenced context-shop basket arrives (the hook is not proven live: ADR 0003); a general question must get nothing. Do not run `eng repin` for this PR unless the merge tells you to (control-plane files changed: `machinery/`).




## Spec 07c (the trust step: attack, the package both developers sign, client messages; built, awaiting the owner; nothing marked done)
See `docs/checklists/07c.md`: the first panel on the practice client (the first scripted headless call, O-3: decide before you run it), reading its findings, both of you signing the package at a real terminal, filing the client's approval email, the first real `eng approve --sent` of a client message, the interactive fallback, and reading the proposal in a browser. After the merge: `eng admin room-baseline` per room (the `package` and `attack` playbooks), `eng brain skills --write` in each piece, then `eng repin`.
## Group C: context shopping in every tab (handoff "security only for client rooms", items 7 to 9)
In the main checkout after merging: `./setup.sh --no-clone` (writes `machinery/bin/ctx`, the generated `.claude/settings.json` hook at the root and in cloned open pieces, and the open index), then `./machinery/bin/eng doctor`. Then in a PLAIN `claude` tab started at the root, type "plan the week" and check that a fenced context-shop basket arrives (the hook is not proven live: ADR 0003); a general question must get nothing. Do not run `eng repin` for this PR unless the merge tells you to (control-plane files changed: `machinery/`).

## CR-25 (client rules moved into client folders; root skills committed)
- **C1. In the real sealed checkout:** run `./machinery/bin/eng brain skills --write` (rewrites the clients piece's generated `AGENTS.md` with the client invariants, and the other pieces' files without them), then `eng admin room-baseline --to <room folder>` for each existing room (adds the room's own `AGENTS.md` and `CLAUDE.md`; a room without them still launches), commit and `eng close`.
- **C2. Re-pin:** `./machinery/bin/eng repin` at a terminal (AGENTS.md, skills, templates and the committed root skills changed).

## Spec 11 (trimmed hardening; built, awaiting the owner; nothing marked done)
See `docs/checklists/11.md`. **Owner only: sharing the repositories with the second operator** (the builder never does it), then that operator's first day, recording the editor and agent versions, the first quarterly drills for real (`eng drills`) and the deletion drill on a throwaway copy of your clones. The deferred parts of the full spec are in `specs/later.md` with their triggers.
