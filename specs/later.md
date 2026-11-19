# Deferred: not building now (owner decision of 2026-11-18, `docs/handoff-lighten-workspace.md` WP0)
Principle (DESIGN 0.9 and 11): nothing is added back until a real failure cites it. These specs keep their files and their status blocks; their index rows read "deferred". Nothing below is deleted from the design history.

| Item | Why deferred | What replaces it for now |
|---|---|---|
| 05b context shop: subagents and metrics | the first-prompt basket and `ctx` are enough until a failure shows otherwise | none |
| 07e branded PDF renderer | HTML or Markdown first | the HTML and Markdown playback of 07a |
| 07f Implement and 07g Support loop | no real client has been through the process yet | markdown playbooks, written after one real client |
| 08b door 2, prospect conversion, follow-ups | not needed before the first real contact | manual steps |
| 09b door 3, pricing relay, outreach loop and marketing | same | manual steps |
| 10 learning metrics, ablation, `tested_on` expiry | measuring needs real use first | the lessons skeleton of spec 03 and the prompt-time injection of lessons |
| VS Code prefilled-prompt URL (CR-6) | keep `code <folder>`, the generated per-room settings and CLAUDE.md only | `code <folder>` |
| Command-bridge binary (CR-18) | a permission allowlist for `eng status`, `close` and `intake` by absolute path does the job | allowlist |
| 07c away delegation and the acknowledgement of an absence exception (`eng close --away --delegate` lists categories; the absent person's ack) | the two signatures and the exception record exist and nothing reads a delegation; the package waits (RP-2 item 10) | the exception record (7 days) and `eng close --away` as built in 04b. Trigger: a developer is away when a package must go out |
| 07c seeded-defect recall for the attack panel (G6 "when the suite exists") | no reviewer yield data yet | none. Trigger: the first real panel has run and a missed defect is named |
| 07c a fourth, separate cost-realism reviewer | the blueprint says split reviewers only after finding-yield data; `cost-realism` is an optional role in `attack.MANDATES`, not in the default roster | the one fidelity-and-cost mandate. Trigger: yield data shows the first mandate is too wide |
| 07c a lighter route for small change packages (RP-2 item 12) and a pre-push check of a package "marked signed" (RP-2 item 15) | nothing in a package record says "signed" (G8 is computed from approvals), so there is nothing for a hook to check | every package needs both signatures. Trigger: the owner asks |
| Handover guide (CR-19), O-11 (separate macOS user), O-12 (Touch ID) | not needed before the first real client | none |
| Spec 11: `eng admin archive` (retro, freeze, `retain_until`, `status` lists rooms past retention) | no room has ever been closed; trigger: the first real engagement is closed and a retention date is wanted | the retro (spec 07a) and `eng close`; delete or keep by hand |
| Spec 11: `eng admin migrate` and `eng admin adopt --phase` (records carry `schema_version`; mid-flight rooms) | no schema has changed since the first record and no pilot room is to be adopted; trigger: the first change of a record schema that already holds real records, or a real mid-flight engagement to take over | `engctl validate` names what is wrong; edit by hand on a branch |
| Spec 11: export copy of one room, the VM or devcontainer tier for sensitive rooms, `storage: sibling-repo` | the owner accepted rules-only rooms (CR-20) and the residual risk is recorded; trigger: a client whose contract needs stronger separation, or a real leak that the rules did not stop | the OS sandbox switch `enforce: os` (opt-in, handoff D3) and the Codex room wall |
| Spec 11: local-data purge per agent (a verb that deletes an agent's history for a room folder) | the vendors' purge commands are unverified (O-11 and the history probe `docs/checklists/OWNER-TODO.md` 0.4); trigger: the first real room deletion, when the by-hand step of `docs/runbooks/delete-room.md` section 5 shows what a verb would have to do | the by-hand step in the delete-room runbook |
| Spec 11: the history-purge script, `registry/EPOCH`, tombstones, a pre-push refusal of any commit descending from a purged SHA, the freeze exception to `Approved-by` (blueprint 14.1, T14b as code) | owner decision 2026-11-18 (07d): runbook only until a real failure cites it; the drill (`tests/unit/test_deletion_drill.py`) shows the runbook works and that a stale clone is recognised from the recorded epoch with one `git cat-file`; trigger: a stale clone pushes purged history back, or a second real deletion shows the by-hand steps are error-prone | `docs/runbooks/delete-room.md` and `contact-erasure.md`, the epoch line in `docs/decisions.md` |
| Spec 11: the per-launch behavioural isolation self-test (a model-run probe before each launch, blueprint 3.4) | needs a headless agent call on every open; the preflight that exists (control-plane pin, the room's `.claude` and `.codex` against the baseline, the recorded binary sha256, the real-data gate) blocks a launch when it fails (tests in `test_prelaunch_launch.py`); trigger: a launch that the preflight passed and a rule that then did not hold | `eng agents check codex` (model-free probes) and the owner checklists 01b, 01c, CR-6 |

Not deferred: everything in the handoff's work packages WP1 to WP8 (rules-only Claude generator, removal of the concurrency refusal, removal of the plan-checking scripts, the context-shop ledger, the CRM erasure and mail-import tooling, Codex parity).

## Baseline (WP0)
The handoff asked for `eng test` and `eng audit` counts in the PR. Each merged PR was tested on its own tree before merge: the last full runs were unit 2,414 to 2,535 and integration 534 to 573 (5 skipped), 0 failures after each fix; `eng audit` has 0 fail. A single clean baseline of `main` is taken once the open PRs (#45 and the rooms-and-profiles rework) have merged, because the test queue is shared (CPU limit 60%).

## Design text of the deferred items (moved out of DESIGN when it became draft 8)
DESIGN draft 8 is the one current design and states only what is being built. The passages below are the draft 7 wording of the parts that were deferred or simplified, kept verbatim so that picking an item up later starts from the full text. Where a passage and DESIGN draft 8 differ, draft 8 holds until the item is built. The table of overrides of the reference blueprint (the former DESIGN section 14) is not kept here: its content is stated in the sections of draft 8, and the old text is in git history.

### DESIGN 2.1, doors 2 and 3 (draft 7 text)
> - **Door 2: a relationship note to the CRM**, a **typed-field allowlist, never a classifier**, and exactly these fields: `room` (opaque id), `status` (closed enum: prospect, active, paused, closed), `date`, `next_action {kind (closed enum), due}`. **No free-text field, no name, no money, no invoice number crosses** (a string field is a covert channel of tens of bits per note; money stays in the room). The other operator sees the rendered note before approving. The CRM stores the opaque room id only; a human sees the display name through `eng status`, which resolves it from the sealed registry **as the human**.
> - **Door 3: a story for marketing**, only with a **story permission**: an `approval` of kind attest created at a terminal, bound to the story's digest, its scope (named or anonymous), an expiry and a revocation field. Editing the story invalidates it; door 3 copies only the approved text into `content/`. Revocation covers **future use only**: a copy already pushed to outreach history stays in that history (stated to the operator at approval time).

### DESIGN 2.1, the conversion bullet (draft 7 text)
> - **The CRM never holds a client.** A prospect who becomes a client is **converted at a terminal** (`eng admin convert-prospect`, 08b): the contact's records and any outreach research and drafts for them are removed with a tombstone, the room is created, and no name is carried over automatically. This removes the name pair of the earlier draft and the scanner conflict it caused (a prospect's name sits in open files before it is a client).

### DESIGN 2.3, One launch function (draft 7 text, with the prefilled prompt)
> - **One launch function, two front ends (CR-6).** `eng open` is the only launch function. It resolves the alias as the human, runs the pre-launch checks (the room's `.claude/` against its baseline, no extra hook able to print `allow`), writes a **per-room settings file** (deny rules, hooks, the bridge allowlist) and a **generated `CLAUDE.md`** for the room (standing orders, the command map of 4.1, a pointer to STATUS.md), then starts the session one of two ways: **(a) the terminal:** the agent is started with opaque ids only; **(b) the Claude Code VS Code extension (the expected front end):** `code <folder>` opens the room folder and the launcher opens a prefilled first prompt through `vscode://anthropic.claude-code/open?prompt=...`, **which carries only the opaque room id and the phase word** (a URL and a command line are visible to other processes), and **the person presses Enter**. What the extension must honour is documented behaviour that is **not yet tested on the pinned build**: project deny rules apply at once, hooks fire after the folder is trusted, the prefilled prompt shows in the tab. The owner-run test (`docs/checklists/CR-6.md`, with decoy data, done at the end of the implementation and during real use) settles it. Until then the launch rebuild is "built, awaiting owner verification"; **if the extension does not honour project deny rules, CR-6 and CR-20 conflict: stop and report, do not work around it.**

### DESIGN 3.2, pruning and measuring (draft 7 text)
> - **Hardening ladder:** lesson → check script → hook → impact-matrix entry, one rung at a time, only when the lower rung failed again. **Pruning per agent** by ablation on a deliberate model or tool change.
> - **Measured** by recurrence per finding category, planted-defect catch rate and conformance per agent, estimates against actuals; always with n; no trend line below about ten resolved cases.

### DESIGN 4.1, the command bridge (draft 7 text)
> **The command bridge (CR-18).** A dedicated binary, allowlisted by absolute path like `ctx` (6), that accepts a **fixed set of verbs and forms** (the table above, sessions column), no path and no environment input, resolves the room from the launcher's recorded working folder rather than from an argument, and runs as the person. It refuses `approve`, `admin`, `open` and `new` with a `Next: <exact terminal command>` line so the agent can tell the person what to type. A write or push (`close`, `intake`) asks the person first through the permission prompt (default; read-only verbs do not). Each room's generated `CLAUDE.md` carries a **command map** ("when the person says X, run Y"), and a read-only, model-invocable `commands` skill lists the same. A room's bridge reaches only its own room.
> `ctx` (6) and the bridge are the two dedicated binaries a session may run.

### DESIGN 6.6 and 6.7, the subagent shop and the ledger (draft 7 text)
> ### 6.6 Subagents shop too
> When a problem is decomposed and subagents are spawned:
> - **Never rely on inheritance.** [V:R4] A subagent read `CLAUDE.md` but not the parent's conversation, skills or appended text. Whether a prompt hook fires for a child's brief, and whether Codex children inherit `AGENTS.md` [V-local: nested repos need their own], are spikes. The rule is in `AGENTS.md` **and** in every sub-brief template.
> - **A sub-brief carries ids only**: sub-problem, sub-recipe, **pointers**, scope and seal limits, budget, return schema (answer, receipt, unfilled needs). It never embeds client-derived text, because a child's brief arrives with user privilege; the child fetches through `ctx` so text arrives as a **fenced tool result**.
> - **Shared pantry** is bought once by the parent, but **dedupe is per context epoch**, not per ledger: the ledger records (session id, context epoch) and resets after compaction or on a child's first call, so a child always gets the text unless it holds the same epoch. `must_know`, do-not-contact and safety items are **never dedupable**.
> - **Each child shops its remainder** with the same binary, scoped to its sub-problem and never wider than its parent.
> - **Sealed rooms: v1 fan-out is sequential.** The blueprint puts `Task` in no room profile; a read-only child (no Bash, no write, no web, ids-only brief) is specified and tested (T1 to T5 for a child) in spike 01a before sealed fan-out is allowed (slice 2); **Codex cannot remove its spawn tools [V-local], so there is no Codex sealed fan-out.** Fan-out in **open** pieces is allowed from slice 2.
> - Depth cap 2; the budget splits down the tree; do not fan out when parts are not independent or the overhead exceeds the saving; the parent audits receipts. **Reviewers** are a different mode: sources, not the author's reasoning.
>
> ### 6.7 The ledger
> Written by the hook or an unsandboxed wrapper, never by a session; one directory per session in `~/.local/state/business-workspace/`, mode 700, in every other session's `denyRead`; ids only, no summaries.

### DESIGN 8.1, steps 7 and 8 (draft 7 text)
> 7. **Implement (CR-14, spec 07f):** the build starts in the client room; code moves to its own repository later.
> 8. **Support loop (CR-15, spec 07g):** monthly retainer work routes back to the earlier steps.

### DESIGN 8.2, erasure (draft 7 text)
> **Erasure:** removing files is **not** erasure: git history, clones, GitHub, cards, ledgers, the static board, **raw mail text**, outreach drafts and research, interaction summaries, impact entries and backups keep the data. Erasure is `eng admin delete-room`-shaped (epoch, tombstone, fresh clones, a derived-data inventory and a **reference sweep** across pieces); a tombstone holds a **salted hash** whose salt is a per-machine secret outside every repo; `consent/` entries for unsubscribe and do-not-contact must survive erasure. **Because raw mail is now stored, the CRM erasure drill including a history purge is mandatory in spec 07d before any real contact enters.** 

### DESIGN 12 W10, conversion and erasure clauses (draft 7 text)
> ; **conversion of a prospect to a client removes every CRM and outreach trace and leaves a tombstone**; **erasure removes the contact from the working tree AND the derived-data inventory sweep finds no residue; one history-purge drill is exercised in spec 07d and the full runbook in spec 11**; door 2 accepts only typed fields.

### DESIGN 12 W24 and W25 (draft 7 text)
> - **W24** Command bridge (CR-18): each allowed verb runs through the bridge; `approve`, `open`, `new` and `admin` are refused with a `Next:` line; no path or environment input is accepted; a room's bridge cannot name another room.
> - **W25** Launch for the extension (CR-6): the per-room settings file and generated `CLAUDE.md` are written; the prefilled prompt carries only the opaque id and the phase word; `code <folder>` is the only other launch step; the terminal path leaves nothing sensitive on argv or in the environment. The extension itself is an owner-run test.

### DESIGN 13, O-11 and O-12 (draft 7 text)
> **O-11** run sealed sessions as a separate macOS user (spike; decide before the real-data gate) · **O-12** a human-presence factor (Touch ID or a second device) for human-act verbs (spike; default: sandbox write-deny plus sentinel only) · 
