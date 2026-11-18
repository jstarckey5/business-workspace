> **Background, not binding.** This blueprint predates the workspace. `design/DESIGN.md` (draft 8) is the one current design; where this text and DESIGN or a spec differ, DESIGN and the spec hold. Kept for the wording of the tests T1 to T29, the record formats and the review log. See `design/reference/README.md`.

# Engagement OS: repository blueprint (plan, draft 3)

**Status: DRAFT 3, after eleven independent reviews (eight on draft 1.1, three on draft 2). A plan file to be implemented elsewhere. Nothing here is built, installed or committed.**
Companion: [REPO_DESIGN_ANALYSIS.md](REPO_DESIGN_ANALYSIS.md) (intention, stakeholders, behaviours, threats, red-team log with every disposition). Layman view: [ENGAGEMENT_PLATFORM_DESIGN.html](ENGAGEMENT_PLATFORM_DESIGN.html).

**Tags:** **[V]** tested by us on Claude Code 2.1.287 (Nov 2026) or read from the primary source · **[V:Rn]** tested by reviewer *n* in scratch folders · **[R]** reported, not verified · **[I]** inference or design choice · **[?]** unverified, a Phase-0 spike. `RT-Rn-nn` points to the review finding that caused a change.
Working name: `engagement-os`. "Operator" = one of the two people. "Room" = one engagement's folder.

**What draft 2 changed:** the first eight reviews corrected three claims we had marked verified (read-only `git` is not blocked by the Bash allowlist or the sandbox; the sandbox switches the Bash allowlist off unless told not to; `--setting-sources project` does not reliably remove claude.ai connectors), found that the session-start briefing silently shrinks above 10,000 characters, and found gaps in honesty, deletion, version pinning and learning.
**What draft 3 changes:** the next three reviews (security and mechanics, consistency, buildability) attacked draft 2's fixes. They found that (1) the records that stand for a *human act* (attestation, client decision, client message) could be written by the AI, so three gates could pass on its word; (2) the build order ran backwards in about a dozen places and the first thing a client could see arrived in Phase 3; (3) several chains the operator's words demand (routing, "split up, order and time out the work", the learning curve, two people hand in hand, the named reasoning techniques) broke at a named step; (4) the review-branch, research, send-check and away paths had no verb. The security reviewer also tested the fixes themselves and found that **the `deny Bash(git *)` string rule is bypassed by 9 of 30 command spellings** (the real barrier is an OS-level deny of `.git`), that a hook's `allow` overrides Claude Code's own refusal to write outside the room, that the sandbox read profile and the toolchain under `~/` collide, that the snapshot URL guard and the YAML loader had holes, and that the fence's coverage, not its design, was the weakness. Draft 3 closes those, **re-slices the build into client-visible slices**, removes two hooks and the identifier-hash key, and recounts every number from the tables.

---

## 0. Ground rules

1. **One private repository, two operators, many rooms.** Each operator has their own clone.
2. **The environment enforces boundaries; instructions and hooks are a second layer.** One launcher opens one session in one room.
3. **State lives in small files with unique IDs; no shared hot files;** a validator catches what a clean merge can hide.
4. **Everything computable is a script:** numbers, quote matching, schema, distance between options, gate status.
5. **The AI writes and judges; scripts verify; people attest.** Where a script cannot decide (for example "did the client mention another document"), the gate is a **named human attestation made through a terminal-only command the AI cannot run or forge**, never a file the model can write.
6. **No project skill is model-invocable.** The launcher opens the right playbook by name as the first prompt.
7. **Three channels, never mixed:** static rules in `CLAUDE.md` (<=120 lines); platform-written role text and approved lessons in the appended prompt file; client-derived text only inside a fenced block, never in instructions.
8. **No session holds untrusted content, client secrets and a way out together,** judged over *flows*, not tool lists.
9. **Nothing leaves except as a draft a person sends.**
10. **Learning is proposed by the AI or a person, written as one line by a human, approved by the other operator, injected by tag, and tested on planted defects.**
11. **Everything is resumable by the other operator, and every board says how fresh it is.**
12. **Isolation and leak failures block. Integrity failures block only `main`. Everything else warns, logs and gives the next command.** (A launcher that blocks on trivia teaches people to bypass it.)
13. **Every phase ends with something a person can use.** The first client-visible document comes from the first build slice, not the third.

---

## 1. Repository tree

```
engagement-os/
├─ README.md             start here: "clone, then run eng doctor"; the daily routine; a glossary of at most 10 nouns
├─ CLAUDE.md             the static core (<=120 lines): the operator's two standing orders (verbatim, section 10), the 12 starred invariants, routing and output rules
├─ .gitignore  .gitattributes   (merge=union lines for append-only files; committed in the base)
├─ .claude/
│  ├─ settings.json      ROOT SETTINGS: deny wall for engagements/** and git, sandbox deny-read, auto-memory off, connectors off
│  ├─ skills/<phase>/    one playbook each, SKILL.md <=150 lines, disable-model-invocation: true
│  └─ rules/             path-scoped rules, each <=40 lines
├─ platform/
│  ├─ bin/               eng, check-*, snapshot (raw page fetch), run (reviewer/runner launcher), render
│  ├─ policies/          session profiles (settings JSON), per-room baseline settings template, tool lists
│  ├─ schemas/           one JSON Schema per record type
│  ├─ templates/         room skeleton, practice room, meeting-prep, engagement-letter checklist, reviewer brief templates, "what we heard" template
│  ├─ lenses/            lens library (one short file each)
│  ├─ evals/             cases/ (synthetic, including SEEDED DEFECTS), graders/, results/ (gitignored)
│  ├─ SUBPROCESSORS.md   every outside party that can see client material
│  ├─ TOOL_VERSIONS.template   committed template; the real file lives per machine outside the repo (absolute interpreter and claude paths, sha256, model, effort)
│  └─ CHANGELOG.md
├─ library/
│  ├─ facts/             dated public facts about tools (URL, quote, as-of, expiry)
│  ├─ lessons/           approved one-line lessons: phase, scope, when-tags, line, evidence id, failing case, expiry
│  ├─ patterns/          solution patterns (later); INDEX.yaml is generated, tag-based
│  └─ tombstones/
├─ registry/             (script-only: no session profile may read it)
│  ├─ engagements/<slug>.yaml   one file per engagement: status, owner, partner, acting_owner, aliases, canaries, sensitivity, reuse ceiling, raw_policy, storage, contract_ref, letter_ref, tags
│  ├─ people.yaml        each operator with a LIST of git identities, plan tier, training-setting attestation (date)
│  ├─ rates.yaml         rate sources for build-hours lines
│  └─ EPOCH              bumped by a deletion rewrite (see 14.1)
├─ engagements/<slug>/   ONE ROOM
│  ├─ .claude/settings.json   per-room baseline (hash-checked by the launcher)
│  ├─ STATUS.md          derived, gitignored: step, gates, tasks, freshness, open questions, last handoff
│  ├─ delivery.yaml      pointers to build repositories (code lives elsewhere); cannot exist without a G8 client decision
│  ├─ records/           requirements/ claims/ criteria/ recommendations/ client-events/ findings/<id>/ internal-calls/<id>/ tasks/ handoffs/ meeting-prep/ approvals/ forecasts/ runs/
│  ├─ costing/lines/     one file per cost line; the model is derived
│  ├─ inputs/            summaries/ transcripts/ diagrams/ attachments/ (what is committed depends on raw_policy)
│  ├─ research/  options/  review/  actuals/  lesson-candidates/
│  ├─ deliverables/      drafts and rendered packs (rendered binaries are not committed)
│  ├─ outbox/            client-bound drafts only
│  ├─ notes/<person>/    personal notes, not the official record, outside the digest
│  ├─ activity/<person>.jsonl   written by the launcher and `eng close`, never by a session
│  └─ legacy/            snapshot of adopted earlier work (validation skips it)
└─ docs/adr/             short decision records (for example "adding a person gives access to every room")
```
**Local, outside the repository:** `~/.config/engagement-os/tool_versions`, the hook and launcher log (`~/.local/state/engagement-os/`), `quarantine/`, the per-room temp directory.
**Never in the repository:** credentials; raw emails and attachments unless `raw_policy` allows; client system code; binaries (rendered deliverables stay out of git; cumulative bytes per room are budgeted).

---

## 2. Commands: eight verbs

Verbs stay at eight; the new capabilities are *forms* of them. `engctl` is an internal module (not a command operators learn); the room profile may call only the individually listed `engctl new-id` and `engctl validate`, and `engctl` **realpath-confines every path argument** to the room or the staging copy (a literal `../b` was denied by Claude Code, but a script must not rely on that) [V:R2].

| Verb | What it does | Never does |
|---|---|---|
| `eng status [slug] [--questions]` | Board across rooms: step, gates recomputed now, owner, **tasks and overdue per person**, open findings, last pushed activity per person, wip branches, **"awaiting you"** (approvals, review branches, open client questions), usage ledger, **maintenance due** (doctor last run, backup last verified, drill due). Begins with a bounded fetch and prints "as of <sha>, N behind, M unpushed". `--questions` lists open assumptions, unanswered client questions and promised follow-ups (the call-prep view). | show room content; show anything without saying how fresh it is |
| `eng open <name-or-text> [phase]` | Resolves the room by alias (asks if ambiguous), prints **STATUS.md and the digest first**, runs the preflight behind it (steps 2-8 of 3.4), then opens a locked session. **Default phase = the first phase whose gate has not passed**; `eng open acme price` jumps. Phase decides the profile (table below). `research` renders a typed brief from fields you pick, shows it, and runs web research in an empty directory. `attack` builds the reviewer bundle and runs the panel (6) before opening the room to read results. | open at the repo root; ever `--resume` |
| `eng close [--checkpoint] [--for-review] [--trap "<line>"] [--away <date> [--delegate "<what>"]]` | Validates; writes the **factual handoff by script** plus three human lines; asks "did we say anything about recommendation, price or scope?" after client calls; renders changed deliverables (offline); commits; pushes to `main` if the integrity checks pass, **else to `wip/<person>/<slug>`** (only leak checks block a wip push). `--checkpoint` is the 5-second push of unfinished work to `wip/`. `--for-review` pushes `review/<person>/<id>` for the partner. `--trap` files a lesson candidate in `lesson-candidates/`. `--away` writes an expiring `acting_owner` and, with `--delegate`, a recorded pre-approval of named categories of client-bound messages. | push a failing state to `main`; lose work because a check failed |
| `eng new <slug>` | Create a room from the skeleton; gate G0 (sensitivity, reuse ceiling, `raw_policy`, `storage`, `contract_ref`, `letter_ref`, owner, partner, aliases, canaries, tags). `storage: sibling-repo` creates the room as a separate private repository with a registry pointer. | create without a recorded storage choice |
| `eng intake <file>` and forms | **`<file>`** (from a staging copy), **`--paste`** (opens `$EDITOR`; typed notes, the pilot's main path), **`--meeting <id> --capture notes/transcript/none/failed`**, **`--snapshot <url> <file>`** (a person-captured copy of a page the script cannot read, hashed, `kind: human`), **`--sent <exported-mail>`** (creates the `client-event` of kind message), **`--client-decision <exported-mail>`** (kind decision), **`--diagram <file>`** (transcribed, then confirmed by a person), **`--findings <bundle>`** (imports reviewer output). Stamps provenance, consent, data-minimisation prompt; **misfile guard**; rejects instruction-bearing filenames; quarantines a transcript with no consent record | accept a path outside a staging copy; be callable by a session |
| `eng approve` and forms | **`<review-branch>`** (the non-author approves: typed challenge on the terminal, refuses under a Claude session, merges `--no-ff` with `Approved-by:`); **`--attest <gate> "<text>"`** (a named human statement, the only way an attestation exists); **`--pack <slug>`** (send-time re-check of price age and G6/G7 freshness, prints the sent-file digest, records the approval); **`--exception "<reason>"`** (recorded absence exception, expires in 7 days, the absent person must acknowledge). With no argument it lists what awaits you. | be callable from any session profile |
| `eng doctor [--fix]` | The onboarding and the weekly check: hooks path, binary path and sha256, interpreter, sandbox availability, auto-memory off, telemetry and feedback variables, own mailbox label, training-setting attestation, remote private and exactly two collaborators (an ADR changes the count), the connector check; prints one fix per line and the largest blobs in the repository; includes `recover` (dirty tree, mid-rebase, offline, rewritten remote) and the **cached** behavioural self-test | change anything without `--fix` |
| `eng admin <task>` | **Platform and library tasks** (run in the admin profile, from a clone that contains no rooms): `eval`, `update`, `check --dry-run --all`. **Room-touching tasks run as plain terminal scripts with no model:** `archive`, `migrate`, `adopt`, `promote <candidate-id>` (copies one candidate's fixed fields, runs the allowlist scan, writes `library/lessons/<id>.yaml` on a review branch), `delete-room` (the runbook, 14.1) | give a model session a room |

Daily: `status`, `open`, `close`. [RT-R6-08, R10-44]

**Phase to profile table (derived, never typed by the operator):**

| Phase (playbook) | Profile | Notes |
|---|---|---|
| `frame` (capture and frame) | room | reads inputs, writes requirements, tasks, `what-we-heard` draft |
| `research` | research (headless or interactive web-only) | typed brief only; output returns through `eng intake` |
| `options`, `price`, `package`, `retro` | room | |
| `attack` | reviewer bundle (6), then room to read results | |

---

## 3. Sessions

### 3.1 One launch function for every run (interactive and headless)
All sessions, including headless reviewers, use the same function. It always passes:
- `--setting-sources project` and `--settings <profile>`; the profile has `disableClaudeAiConnectors: true` **and** the launch uses `--strict-mcp-config` with an empty MCP config. **`--setting-sources project` alone is not enough: in two of fourteen test sessions four claude.ai connectors (mail, drive, calendar, docs; 54 tools) were present anyway; with the extra flags, zero of twenty-four [V:R2].** Because the leak was intermittent, **a cheap connector check runs on every launch** (one trivial headless call with no tools; the init event must list zero `mcp__` tools) while the slower denial tests are cached (3.4). [RT-R2-03, R11-16]
- `--tools=<explicit list>` per profile (**use the `=` form for `--tools` and `--add-dir`: both are variadic and swallow a trailing prompt [V:R9]**). Glob and Grep are not on by default, so they are named when wanted; a default session otherwise carries 27 tools and about 18k tokens of tool text [V:R4]. `--permission-mode dontAsk` with a narrow allowlist [V].
- `--add-dir=<absolute path>/library` (a relative path from a room points nowhere [V:R2]); `library/` is **read-only** to the room (the sandbox makes `--add-dir` folders writable by default [R], so the room profile denies writes there); `--append-system-prompt-file` for platform text only (3.5).
- Environment: `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` (also `autoMemoryEnabled:false`) [V:R2]; `CLAUDE_CODE_SKIP_PROMPT_HISTORY=1` for sensitive rooms [V:R7]; `CLAUDE_CODE_TMPDIR` set to a per-room directory deleted at close [?, Phase 0a]; `DISABLE_TELEMETRY`, `DISABLE_ERROR_REPORTING`, `DISABLE_FEEDBACK_COMMAND`, `CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY` (checked by `eng doctor`) [RT-R8-08].
- The append file is written with `umask 077` into a private per-room directory. `Task` is in no room profile's tool list (the model delegates readily), and plan mode is not a confinement mode (it wrote a file outside the room [V:R4]) and is not used. [RT-R2-10, R4-11]
- Never `--resume` (a resumed session reuses its recorded system prompt, so fresh lessons are ignored [R4-02]); never `--bare` (it skips hooks and, on a subscription login, fails with "Not logged in" [V:R4, V:R7]).

**Profile contents (settings):**
- `sandbox`: `enabled: true`, `failIfUnavailable: true`, `allowUnsandboxedCommands: false`, **`autoAllowBashIfSandboxed: false`** (with the default, enabling the sandbox silently turns the Bash allowlist off [V:R2]); no `excludedCommands` and no `network.allowedDomains` in any merged settings layer (preflight asserts it, so scripts have no network [V:R9]). **Reads:** `permissions.blockReadsOutsideWorkingDirectories: true` already denies `~` and `~/.ssh` to sandboxed commands [V:R9], so the profile adds a **generated precise `denyRead` list**: `<repo>/.git` (and any linked-worktree git directory), every other room, `registry/`, `~/.claude`, `~/.claude.json`, `~/.ssh`, `~/Library/Keychains`; and `allowRead` only for the exact toolchain paths. A blanket `denyRead ["~/"]` plus `allowRead` is used **only if a Phase-0a test on a room under the real home passes with both flags**: in an emulation it denied the room to its own scripts 9 of 9 times (partly confounded by the temp area) [V:R9]. [RT-R2-02, R9-06]
- **Git is denied twice, and only the second layer is a barrier.** (1) `Bash(git *)` is a string filter: it stopped 19 of 30 command spellings (`-c`, `--git-dir`, `GIT_DIR=`, `env`, `command`, subshells, `time`, `xargs`...) but **9 of 30 still ran git** when Bash was otherwise allowed (`/usr/bin/git`, `env git`, `bash -c`, `sh -c`, `python3 -c` with subprocess, `perl -e system`, `awk system`, `xcrun git`, the Command Line Tools path) [V:R9]. (2) The **OS-level `denyRead` of `<repo>/.git`** made every git command, however spelled, fail with "not a git repository" [V:R9]; read-only git returned other rooms' content with only the sibling room denied [V:R2, V:R9]. Every profile, including admin, carries the `.git` denyRead; admin also gets an individual-command allowlist (no `bash -c`, no `-c` interpreters). Functions that need git (`based_on_head`, "as of <sha>") run outside any session. [RT-R2-01, R9-09, R9-10]
- Other deny rules: `Edit(**/CLAUDE.md)`, `Edit(**/AGENTS.md)`, `Edit(**/.gitattributes)`, `Edit(**/.gitignore)` (these four are **not** protected by Claude Code itself; 16 other protected paths such as `.claude/**`, `.mcp.json`, `.envrc`, `.husky/*` are [V:R9]); the **human-act and machine-written paths** `Edit(records/approvals/**)`, `Edit(records/client-events/**)`, `Edit(records/runs/**)`, `Edit(activity/**)`; and **per-launch absolute denies** `Edit(//<abs repo>/engagements/<each other room>/**)`, `Edit(//<abs repo>/library/**)`, `platform/`, `registry/`, `.github/` and the repository-root files, plus `Read(//<abs repo>/registry/**)`. **Use `Edit(...)` rules, not `Write(...)` (`Write()` rules do nothing; `Edit()` governs Write too [V:R2]), and use absolute `//` paths: relative rules containing `..` silently match nothing [V:R9].** [RT-R2-07, R2-08, R10-01, R9-01]
- `permissions.blockReadsOutsideWorkingDirectories: true` [V].
- **No path-guard hook in v1.** The built-in layers (confinement flag, `Edit()` and `Read()` deny rules, explicit tools, sandbox `denyRead`) stopped a sibling read, an absolute path and a symlink [V:R2, V:R9]. A hook `allow` is dangerous: it **overrides Claude Code's own refusal to write outside the working directory** (4 of 4 writes into a sibling room [V:R9], and `blockWritesOutsideWorkingDirectories` does not exist on 2.1.287), and a **second** hook that prints `allow` turns a crashing guard into an allow (3 of 3) [V:R9]. A guard is added only if a Phase-0a test shows a gap, under these rules: it is the **only** PreToolUse hook that may emit `allow` (preflight lists every merged PreToolUse hook and fails otherwise); it prints the allow object as its last statement after all checks (a post-JSON non-zero exit was honoured on 2.1.287 but blocks on newer builds [V:R9]) and its ERR trap is `exit 2`; read restrictions stay `Read()` deny rules, because reads inside the working directory never needed an allow, so a missing hook **fails open for reads and in any mode other than `dontAsk`** (Write under `dontAsk` stayed closed in 21 of 21 failure runs; `acceptEdits` wrote with the hook missing) [V:R9]; it denies any `permission_mode` other than `dontAsk`; the whole hook suite re-runs on every pin change. [RT-R2-04, R11-24, R9-01 to R9-04]
- **What a session's scripts can and cannot write.** The `Edit()` denies are merged into the sandbox write-deny, and a deny beats `sandbox.filesystem.allowWrite` [V:R9], so an in-session `engctl` subcommand **cannot** write gates, approvals, client events, runs, activity or STATUS. Those are written only by the launcher, `eng close`, the runner and unsandboxed hooks, outside any session; the in-session `engctl new-id` and `engctl validate` are read-only. Without the denies, an allowlisted script given a path argument wrote `CLAUDE.md` anywhere [V:R9], which is why the deny list is generated and complete. [RT-R9-08]

### 3.2 Profiles (three in v1)

| Profile | Used for | Reads | Writes | Web | Bash |
|---|---|---|---|---|---|
| **room** | frame, options, price, retro, package, deciding, and reading review results | this room + `library/` (not `registry/`) | `records/` (not approvals, client-events, runs), `inputs/summaries`, `inputs/diagrams`, `options/`, `costing/lines/`, `deliverables/`, `outbox/`, `actuals/`, `lesson-candidates/`, own `notes/` | none | individually listed commands only: `engctl new-id`, `engctl validate`, named `check-*` scripts; never `eng`; no `git`; no renderer (rendering runs from `eng close`, offline) |
| **research** | vendor and approach research (headless runner, or an interactive web-only session started by `eng open <slug> research`) | the typed brief only | nothing (the runner or `eng intake` stores results) | search; fetch limited to domains generated per run | none |
| **admin** | platform and library work | `platform/`, `library/`, `docs/` | same | none | an individual-command allowlist, sandboxed, with the `.git` denyRead; **run from a clone that contains no rooms** (the room objects remain inside `.git`, so the barrier is the `.git` denyRead plus the allowlist, an accepted residual of the single-repository choice) |

Reviewers and the verifier are **not** interactive room profiles. They run in a temporary bundle directory outside the repository (6). A `librarian` profile is **not** planned: promotion is a terminal script (2). [RT-R10-37]

### 3.3 "Never all three": evaluated over flows
A = untrusted content, B = client secrets, C = a way out (web, send, write outside the room, start another session), counting indirect paths. [RT-R2-06]

| Flow | A | B | C | Why acceptable |
|---|---|---|---|---|
| room session | yes (inputs) | yes | no | no web, no connectors, no git, sandboxed, confined; `eng` and the runner are not callable from it; rendering runs outside the session |
| research | yes (web) | **no**: the brief is typed fields **shown to the operator and confirmed in the terminal**, never free text from the room | yes (web) | empty temporary working directory; identifier scan; no room files |
| verifier | yes (saved page text) | no (public claim rows only) | **no** (the snapshot script fetches; the verifier has no tools) | per-run domain rules belong to the snapshot script |
| reviewers | yes (raw sources, transcripts) | yes | **no** | bundle directory outside the repo, `Read` only (and, in the interactive fallback, `Task` for read-only reviewer subagents), no web, no room hooks |
| package/render | no | yes | no | the model drafts; the renderer runs from `eng close` or `eng approve --pack` (non-model scripts that do not fetch); **outbound drafts may not contain remote image or link targets outside an allowlist**, because a viewer that fetches them is an exit through the human's screen |
| snapshot fetch (`engctl snapshot`) | yes (page text) | **yes**: claim and cost-line URLs are authored by a room session that holds room secrets, so a URL path, query or DNS label can carry client data | **yes** (network) | URLs reach `snapshot` **only from a per-run domain allowlist the operator confirms in the terminal**, like the research brief; no query strings or fragments; length and label-entropy caps; every fetch logged [RT-R9-20] |
| intake and scanner parsers (zip, PDF, docx, YAML) | yes | yes (every room is reachable) | no network wanted | run **sandboxed with network denied and reads limited to the staging copy**; zip-slip and symlinks refused [RT-R9-25] |
| `eng doctor --fix` and the self-test | no | no | no | start `claude` only in the canary room or the bundle directory, after the `.claude/` directory check (3.4) [RT-R9-18, R9-25] |
| admin | yes (web off) | no (no rooms present) | no | clone without rooms |

### 3.4 Launcher steps (`eng open`)
1. Refuse at the repository root (except admin).
2. **Bounded `git fetch`.** If remote `main` is not a descendant of the last `main` this clone saw (a force-push or a **deletion rewrite**), stop, print the old SHA, and point to `eng doctor` recovery: after a deletion epoch change, recovery is a **fresh clone and copying files by path, never a merge** (a merge brought deleted text back in testing [V:R7]). Otherwise merge-pull, **no rebase**, so cited commit ids stay valid [V:R3]. Stop on conflict, naming the file; a dirty tree, mid-rebase or unreachable remote prints exact steps. The "last commit you saw" is kept in the local `activity` marker (never committed).
3. Print **STATUS.md** (regenerated: step, gates, tasks, open questions, last handoff and every un-superseded tip), then `engctl validate` and gate recomputation; print what changed. The operator reads this while the preflight runs.
4. **Isolation preflight (blocks):** (a) static, **before any `claude` process starts**: the room's whole `.claude/` directory matches the baseline template (a planted `engagements/<slug>/.claude/settings.json` ran its SessionStart hook at launch with no trust prompt, outside the sandbox [V:R9], so extra files are refused and `.claude/` changes need a non-author approval), hook scripts exist at absolute paths, profile settings hash, no hook other than the optional guard can emit `allow`, no `excludedCommands`, `network.allowedDomains` or `allowUnsandboxedCommands` in the merged settings, binary sha256, sandbox availability; (b) the **per-launch connector check** (zero `mcp__` tools); (c) the **cached denial tests**, run against a **canary room with synthetic content** (never a real client room, so a broken wall cannot read real data into a transcript) by telling the model to run an **allowlisted probe script** that attempts the sibling read, a `git` call in several spellings and a write to a protected path, so the permission and OS layers decide rather than the model's willingness; keyed by (binary sha, settings hash, hook hashes, date) and re-run by `eng doctor`, on any change, and at the first open of each day. Prompts use **exact absolute paths** (a relative path was garbled in 2 of 3 runs [V:R11]); assertions are on the `permission_denials` list **or** the tool-result text depending on the layer (sandbox denials never appear in `permission_denials` [V:R9]), never model prose; "no attempt" is retried once, then reported as inconclusive and blocks only until `eng doctor` re-runs it. [RT-R2-02, R2-03, R4-05, R11-16, R10-27, R9-05, R9-24]
5. **Drift warnings (warn, log, continue):** the `claude` binary's sha256 versus the machine's tool-versions file (a tested range is accepted); remote private and collaborator list (cached when offline); staleness.
6. No lease. `eng status` shows each person's last pushed activity per room, and `open` asks "Jake pushed in this room 40 minutes ago, continue?". [RT-R3-03, R6-03]
7. Build the session: CLAUDE.md (static) + the append file (platform text and tag-selected lessons) + a first user turn that carries `/<phase> <args>` and a **fenced** pointer to STATUS.md and the last handoff tips.
8. Every blocked or warned message ends with `Next: <exact command>`. On exit run `eng close`.

### 3.5 What the AI receives, and through which channel
| Channel | Content | Limit |
|---|---|---|
| `CLAUDE.md` (static, reaches subagents, re-read after compaction) | the standing orders (verbatim), the 12 starred invariants, routing rule, output rules, escalation, **"read STATUS.md first and again after any compaction"** | <=120 lines |
| append file (system prompt) | platform-written role and mode text, plus **approved lessons for this phase selected by tag** (one line each; <=7 phase-specific + <=3 cross-cutting) | no client-derived text |
| `STATUS.md` (derived file in the room) | step, next action, open finding ids, tasks, open questions, last handoff facts | generated; read through the fence (tool-result channel below) |
| first user turn | `/<phase> <args>` and a short **fenced** block naming STATUS.md and the handoff tips (client-derived) | fenced and labelled untrusted |
| **every `Read` of any file in the room** (inputs, research, review, options, records, handoffs, STATUS.md) | wrapped in a per-read nonce fence by a PostToolUse hook [V:R4]. All of it is data: derived records carry client and web text, and reviewer summaries are produced by models that read injected sources [R9-22]. The nonce is from `os.urandom`, at least 64 bits, new for each read, never written to a file; the core names the rule: *the valid end marker is the last line of the result and carries the same id as the first* [V:R9: a forged end marker with a wrong id is visible] | fail-open if the hook fails; accepted. **Coverage:** PDFs, images and notebooks come back in a different shape that a text fence does not wrap [V:R9], so **intake converts them to confirmed text and the room profile cannot `Read` them**; `Grep` and `Glob` results are unfenced, so they are not offered over client folders |

**The fence's protective value is unmeasured [?]:** on the test model 0 of 60 plain injections complied with or without it, so a floor effect hides any benefit; an adversarial corpus is built before the fence is relied on. **No SessionStart payload.** The earlier briefing silently shrank above 10,000 characters [V:R4]; a derived file the session reads avoids the cap, the compaction question and a test. If a Phase-0a compaction test shows the CLAUDE.md line is not enough, a SessionStart(`compact`) hook is added back with a card of at most 6,000 characters, truncated with a pointer ("N more, run `eng status`"). [RT-R4-01, R4-02, R4-07, R11-24]

### 3.6 Plain `claude` at the repository root
The **root `.claude/settings.json` carries a deny wall**, not hooks: `Read(engagements/**)`, `Bash(git *)`, sandbox deny-read of `engagements/`, auto-memory off, connectors off. A root session with Read and Bash allowed was blocked from every room, while room sessions were unaffected [V:R2]. Each room ships a hash-checked baseline `.claude/settings.json`. The likeliest accident is the **editor panel opened at the repository root**; the weekly doctor reports root sessions. **The wall covers one location.** Project settings are read from the working directory only, so a session started in `engagements/`, `library/`, `docs/` or any subfolder read a sibling room [V:R9]. Two partial remedies, both for `eng doctor --fix` and only with the operator's consent: absolute `Read(//<abs repo>/engagements/**)` denies in the operator's **user-level** settings (they apply to a plain `claude` anywhere on the machine while the launcher, which loads project settings only, is unaffected) or in root-owned managed settings [?, Phase 0a]; and the doctor's weekly list includes every session whose working directory is a non-room folder under the repository. A plain `claude` started *inside* a room skips the launcher's profile and hooks; only `eng open` checks the baseline, so this is detected by that list rather than prevented. Editor-extension sessions in rooms are **unsupported** (the extension bundles its own, newer binary) until re-tested. [RT-R2-09, R7-04]

### 3.7 Hardening tiers
- **Tier 2 (optional):** a per-session **export copy** of one room outside any git repository, so even a missed deny cannot reach other rooms; sparse worktrees reduce but do not remove git-object access [V].
- **Hard tier (sensitivity high or a deletion clause):** the room lives in its **own repository** (`storage: sibling-repo`, chosen at G0 and available from Phase 1 as "create a separate private repository and a registry pointer") and, from Phase 5, sessions run in a VM or devcontainer with egress limited to the Anthropic API plus a verifier allowlist, policy in root-owned managed settings, and transcripts on a disk deleted at close. This also makes deletion a repository delete. [R2 hard tier, RT-R7-01]

---

## 4. Records

### 4.1 One small file each, and no hot files
Records may be written by the room profile under `records/` **except the human-act and machine-written paths** (3.1): `approvals/`, `client-events/`, `runs/`. Those are created only by terminal verbs: `eng approve --attest`, `eng approve <branch>` and `eng approve --pack` (approvals), `eng intake --sent` and `--client-decision` (client events), and the runner (runs). `engctl new-id` allocates ids and `engctl validate` runs at open, close, pre-commit and pre-push. [RT-R6-02, R10-01]

| Record | Path | Key fields |
|---|---|---|
| requirement | `records/requirements/<id>.yaml` | `kind` (need, decision-made, constraint, commitment, open-question); statement; **quote** (word-capped; a `personal_data` flag stores a hash only); source file and line or **diagram node id**; `source: asr/typed/document`; `requirements_digest` rolls up for tasks |
| claim | `records/claims/<id>.yaml` | text; URL; verbatim quote; fetched_at; snapshot hash; **`source_type`** (opened-page, vendor-statement, second-hand, recall); **class derived, read-only** (A: page snapshot matched and verifier supports; B: vendor statement; C: second-hand; D: recall); `depends_on` for estimates |
| cost line | `costing/lines/<option>.<line>.yaml` | id = file name; option, line (build hours, client time, licences, upkeep, exit, reserve), low, likely, bad-day, unit, **payee** (us, vendor, client, third party; plus **income-line kind** for vendor-paid referral or resale, entered by a person), **rate source**, source, as_of, **kind: claim or estimate** (estimates carry a reference class or "none") |
| criteria | `records/criteria/<n>.yaml` | decision criteria and weights, **pre-registered at G4 before any pricing** (revision 0 needs no option) |
| recommendation | `records/recommendations/<n>.yaml` | revisioned: option, `depends_on` claim and estimate ids, digest, criteria revision |
| client event | `records/client-events/<id>.yaml` (terminal-created) | `kind: decision/message`; decision: the client's own written choice and the pack digest they saw; message: sender, date, message id, **recommendation digest and sent-file digest**, imported from an exported mail |
| finding | `records/findings/<id>/finding.yaml` + `triage-<person>-<n>.yaml` | reviewer, severity, evidence, closed-vocabulary **category**; validate rejects contradictory triage |
| internal call | `records/internal-calls/<id>/call.yaml`, `position-<person>.yaml`, `outcome.yaml` | the two-person decision (renamed from "decision" so it is not confused with a client's decision or a decision made in a meeting): question, `needed_by`; one position per person; outcome names who decided and any `owner_override` |
| task | `records/tasks/<id>.yaml` | outcome, done_when, assignee, depends_on, likely and bad-day estimate, **due (confirmed by a person; the AI may propose)**, **`requirements_digest`** (the plan goes STALE when it changes); validate rejects cycles [RT-R1-01, R10-52] |
| handoff | `records/handoffs/<id>.md` | script-written facts plus three human lines; `based_on_head`, `based_on_handoffs`; `eng close` can supersede a stale tip |
| meeting-prep / consent | `records/meeting-prep/<id>.yaml` | written notice in the invite, spoken notice logged in the first transcript lines, participant list, objection handling, auto-capture off, **capture_method** (`notes`, `transcript`, `reconstructed`), `recording_declined`; **notes need a one-field consent line, transcripts need the full record** |
| approval | `records/approvals/<id>.yaml` (terminal-created) | `kind: attest/sign/pack/exception`; a named human statement (gate, text) or a non-author signoff; **`inputs_digest`** (STALE when inputs change; compared again at send time) [RT-R10-02] |
| forecast | `records/forecasts/<id>.yaml` | statement, probability or interval, resolves_by, outcome |
| actuals | `actuals/<id>.yaml` | estimate id, actual, source, date (written by the `retro` playbook; read by G9 and the calibration ledger) |
| run | `records/runs/<id>.yaml` (runner-created) | stored expensive run (verifier, panel), ledger entry, or BLOCKED event: input digest, versions, token counts, result |

That is **14 record types** by directory (recount, replacing the earlier "13"); with positions, triage, outcome, lessons, facts, registry and people files there are about 25 schema shapes. **Needed first (Slice A):** requirement, task, handoff, meeting-prep, approval.
**IDs:** `yymmddHHMM-<initials>-<rand>` (cost lines are named by option and line; IDs are namespaced by directory). **Registry:** one file per engagement, script-only. **Derived and gitignored:** `STATUS.md`, the digest. **Append-only:** `activity/<person>.jsonl`, `notes/<person>/`. Where two people could append to one file, mark it `merge=union` [V:R3, only when committed in the base]. Two people changing **adjacent** lines of one file conflict, separated lines merge, and a clean merge can leave a **duplicate key**, so validate uses a duplicate-rejecting loader [V:R3].

### 4.2 Gates: cheap ones are recomputed, expensive ones are stored with a digest
Cheap gates (pure functions of room files) are **recomputed every time `eng status` runs and stored nowhere**, so they cannot go stale. Expensive runs (verifier, review panel) are stored as `runs/` records with the digest of their inputs and show STALE if inputs change. A gate that needs a human is a named **attestation** made through `eng approve --attest`. [RT-R6-02, R3-02]

**What a gate blocks.** A failing gate blocks **opening the next phase** (`eng open <slug> <next>` refuses with the reason and the next command) and, for G7 and G8, **`eng approve --pack` and `delivery.yaml`**. It never blocks saving work.

| Gate | Passes only if | Kind |
|---|---|---|
| G0 open | sensitivity, reuse ceiling, `raw_policy`, `storage`, owner, partner, aliases, tags set; **`contract_ref` (document digest + reuse clause id) and `letter_ref`** (warn, not block, until the first engagement letter exists, then block; recorded in an ADR); remote private with exactly two collaborators | computed |
| G1 capture | input manifest has no unexplained gap; each transcript has provenance and a **meeting-prep consent record** (notes: the one-field consent line); missing consent means quarantine and deletion | computed + **attestation** ("nothing else the client mentioned is missing") |
| G2 frame | every requirement has a quote that exists in `inputs/` (or a diagram node id, or a recorded holder and digest for local-only files); needs and must-nevers present; assumptions labelled; **tasks produced for the next phase with owners and confirmed due dates** | computed |
| G3 research | every **class-A claim** has a snapshot (script-fetched, or a person-captured copy via `eng intake --snapshot`), a matched quote, and a verifier verdict; claims of class B, C, D are labelled and cannot be the sole support of a linchpin; JS-only pages show the count of human-captured claims | stored (expensive) |
| G4 options | closed vocabularies; options pairwise differ on >=3 dimensions; status quo, delete-the-step, zero-custom-code present; exclusions marked fact or preference; **`criteria` record exists (revision 0) before any cost line** | computed + attestation for preference exclusions |
| G5 price | cost lines symmetric across options; no blanks; prices <30 days old with URL; ranges; break-even; every build-hours line cites a rate source | computed |
| G6 attack | no open blocker or major; consistent triage; every fix re-reviewed by a fresh reviewer; **seeded-defect recall for the panel recorded (when the suite exists)** | stored (expensive) |
| G7 package | rendered numbers equal the cost lines; **derived** conflict-of-interest block (section 13); no class-D claim or unlabelled estimate in a recommendation; every factual sentence carries a record-id token; "How sure we are" section present; outbound scan clean; a **non-author signoff** | computed + signoff |
| G8 decide | a revisioned recommendation exists; the client's own decision is recorded as a `client-event`; the latest client message's recommendation digest **equals** the current recommendation; the post-call question was answered (an `approval` of kind attest); `delivery.yaml` may now exist | computed |
| G9 retro | `actuals/` recorded against estimates; candidate lessons (at most 3) in `lesson-candidates/` | computed |

---

## 5. Playbooks (seven in v1)

`frame` (capture and frame together), `research`, `options`, `price`, `attack`, `package`, `retro`; deciding is part of `package` and G8. **No project skill is model-invocable** (every playbook has `disable-model-invocation: true`); the launcher sends `/<phase> <args>` as the first prompt, and reference files are reached through an absolute `--add-dir` of the skills folder [V:R4 headless; the interactive first prompt is a Phase-0a check]. There is no front-desk skill: routing is a script (`eng open`, `eng intake`). [RT-R4-06, R6-04, R11-24]

Every playbook has the same sections: **Purpose · Inputs (ids/paths) · Procedure · Lens passes · Output contract (including `tasks[]` for the next phase) · Falsification output · Gate · Stop conditions · Learning hook.** "Falsification output" is a non-empty list of `{claim_id, attempt, result}`. It is an **obligation sampled by a person (three entries per phase), not a protection**: a model can fill it with boilerplate. [RT-R1-05, R11-19] Known traps live as **approved lessons injected by tag**, not in per-playbook files (there is no `LEARNING.md`). The learning-hook line, addressed to the operator and shown at the end of each phase: *"If this step produced a surprise or a defect, run `eng close --trap`."* A session may also write a candidate file in `lesson-candidates/`. [RT-R10-18]

**First client-visible artifact.** `frame` produces `deliverables/what-we-heard`: a plain, branded playback (what you told us; what we think you need; what we are unsure of and need you to confirm), rendered from requirements and open questions **without ids or jargon**. The format and branding are chosen in Phase 0a. The client's own workflow document or diagram is an **input**: it is transcribed at intake to `inputs/diagrams/<id>.md` (node and edge list plus image SHA-256), confirmed by a person; requirements may cite node ids; inventing a text quote for a diagram-derived requirement fails G2. [RT-R1-06, R11-04]

**Where the operator's named reasoning techniques live** (so none is merely mentioned) [RT-R10-55]:

| Technique | Playbook section | Output field | Check | Test |
|---|---|---|---|---|
| Morphological decomposition | `options` (and `frame` for dimensions and sub-dimensions with a stopping rule) | `options/dialbox.yaml`: dimensions, settings, pairwise consistency, kept combinations | G4: closed vocabularies, distance >=3, baselines | T26 |
| Philosophical / multi-frame reasoning | `Lens passes` (the lens library in `platform/lenses/`: first principles, delete the step, flip it around, why is the fence there, best case for the other side, who looks after it, can we undo it); *the operator's user-level multi-frame MCP is not available in rooms, so lenses stand in* | `lens_answers[]` per declared lens | Stop condition: every declared lens has a non-empty answer (an obligation, sampled) | T26 |
| Metacognition | derived claim classes; "How sure we are"; linchpins; forecasts | class, range, linchpin list | G7 derivation; scored forecasts | T12-class tests |
| Adversarial self-review | every playbook | `falsification[]` | sampled by a person | T26 |
| Red team | `attack` | findings with dispositions | G6; seeded-defect recall | T6b, T24 |

---

## 6. Agents and the runner

Reviewers, the researcher and the verifier run through `platform/bin/run`, started by `eng open <slug> research|attack`:
- Build a **bundle directory in the system temp area, outside the repository**, with copies of the artifacts and raw sources and a brief made from a template (never the author's reasoning or preferred option; option labels shuffled).
- Launch with the common launch function (3.1) but its own minimal settings (no hooks): `claude -p --json-schema <schema> --tools ""` with the bundle on stdin, or `--tools Read` with one bundle file; `--max-turns` = files + 3 (a recommendation: four reads failed at 3 and eight succeeded in 6 [V:R4]); `</dev/null`. (From a room, a headless run inherits the room's CLAUDE.md and hooks [V:R4]; running outside is the fix.)
- Success means: exit 0, `is_error == false`, and `structured_output` present. Retry once; otherwise record **blocked**. Never judge success by `subtype` (an auth failure reports `success`) [V:R7].
- Ledger: every run is a `runs/` record keyed by its input digest with token counts; `eng open <slug> attack --continue` runs only the missing agents. The plan's usage signal does not exist on 2.1.287 (only a client-side cost estimate), so "warn at 80%" is a ledger estimate, and **degraded mode = pause, name the agents not yet run, never continue with fewer silently**. [RT-R7-06, R1-05]
- Ask reviewers to **report everything**; a script filters by severity ("be conservative" is followed literally) [R4-03].

**Roster (six roles, three or four at first):** `researcher`, `verifier` (a toolless model call plus a script; **one call per source page**, not per claim), and reviewers **fidelity and cost realism (one mandate at first)**, **client's advocate**, **security and privacy**; split or add reviewers only after finding-yield data. Later: `labeller`, `workflow fit`. Dropped as agents: "numbers" (a script) and "vendor claims" (the verifier); "judge" is an eval grader. [RT-R4-11, R11-20, R11-24]

**Verification of vendor pages:** `engctl snapshot` fetches the **raw page with curl** after the identifier scan, hashes and stores it; a script string-matches each quote against the snapshot; the verifier model, with no tools, judges only whether the quote supports the claim. **URL rules (each from a tested bypass [V:R9]):** URLs come only from the operator-confirmed per-run domain allowlist (a claim URL is authored by a session that holds room secrets, so a path, query or DNS label could carry client data); no query strings or fragments; length and label-entropy caps; every fetch logged. The script **resolves once** with the resolver curl uses, requires a *global* address and also denies `100.64.0.0/10` (a Tailscale tailnet), `0/8`, NAT64, 6to4, Teredo, multicast and broadcast (Python's `is_private` and `is_loopback` do not cover them), and **connects only to that resolved address** (`--resolve`), which closes DNS rebinding and the differential in which `0177.0.0.1` is loopback to curl but a public address to the system resolver; curl runs with `--proto =https --proto-redir =https --max-redirs 0` (each redirect hop is validated by hand and must stay on the same registrable domain by the public-suffix list, not a string suffix), `-g` (curl otherwise expands `[1-5]` into five requests), `--noproxy '*'`, port 443 only, `--max-filesize` and `--max-time`. Hosts that are not plain DNS names (digits, `%`, non-ASCII, userinfo) are rejected; sixteen spellings of loopback all reached a listener otherwise. **Pages that need JavaScript** (one of eight tested price pages, HubSpot's, returned 55 KB of HTML and 34 characters of visible text [V:R11]) are captured by a person and imported with `eng intake --snapshot <url> <file>`; G3 shows how many claims rest on human-captured copies. The WebFetch tool summarises pages through a separate model call and is unsuitable for verification [R, tools reference].

**Fallback when scripted headless use is not allowed.** The reviewer bundle is opened as an **interactive session in the bundle directory** (not in a room): its `CLAUDE.md` is the reviewer brief, `Read` is the only tool except `Task`, which may start read-only reviewer subagents. It sees no room settings, hooks or author reasoning. Findings are written to the bundle and imported with `eng intake --findings`. Independence is weaker than the runner's and is accepted. [RT-R10-25]

**Headless terms:** whether scripted `claude -p` on subscription plans fits the plan terms is **unresolved**; the cited text neither permits nor forbids it, and Consumer Terms bar access "through automated or non-human means" except API key or explicit permission. The question is asked in Phase 0b. The **launcher's self-test is a few short calls a day** and is treated as ordinary use; if the answer is "no", the checks run by hand from an `eng doctor --manual` checklist, and the reviewers use the interactive fallback above. [RT-R7-02, R10-27]

---

## 7. Hooks (five)

Every hook starts `set -Eeuo pipefail; trap '<policy>' ERR`, checks its own dependencies, and is generated with an absolute path. **Crash policy is per event** [V:R4, V:R2]:

| Event | Rule | On internal error |
|---|---|---|
| UserPromptSubmit | **warn** when a prompt contains a restricted identifier (the message says only "a restricted identifier"; **no room number**); blocks nothing at prompt time; also warns if `permission_mode` is not `dontAsk` | log and continue |
| Stop, SubagentStop | block "done" unless the phase's stop conditions hold; honour `stop_hook_active` and a counter (at most 2 blocks) | **exit 0 and write a BLOCKED record** (exit 2 here made the session loop [V:R4]) |
| PostToolUse (every `Read` in the room) | wrap in a nonce fence via `updatedToolOutput` [V:R4]; text files only (3.5) | unfenced (accepted; first hook to cut if Phase 1 overruns) |
| git pre-commit | scan staged content in `library/`, `platform/`, `docs/` **and all of `engagements/`** for foreign aliases and canaries (read from the script-only registry; **no hash list and no key**), secrets and instruction-bearing filenames; enforce `raw_policy` per path; print file and line **to the human terminal**, never the identifier | block (leak failures block even on `wip/`) |
| git pre-push | remote private and exactly two collaborators; for **`main` only**: `engctl validate`, tombstone check, `Approved-by` for `library/` and `platform/` changes; `wip/` and `review/` pushes get the leak scan only | block |

Optional, added only if a Phase-0a test shows a need: a PreToolUse path guard (3.1) and a SessionStart(`compact`) card (3.5). Deferred: MCP request rewriting (no live connectors in v1), ConfigChange, the commit-message trailer, the search scan (done in the runner). Hooks are not a security boundary and fail open on the failures listed in 3.1 [V:R2]; the profile, deny rules and sandbox carry the wall. The identifier scanner reads aliases and canaries from `registry/engagements/*.yaml` (which only scripts may read; `Read` is denied and the folder is in `denyRead`), so a hash file and its key are not needed (a key in the environment reached the model's commands, and with the environment scrub on it also vanished from hooks, and the keychain daemon is reachable from the sandbox [V:R9]). **Matching is a reference-implementation lesson [V:R9]:** a plain NFKC-and-casefold n-gram matcher let 18 of 26 realistic variants through (plural, Cyrillic homoglyphs, zero-width spaces and soft hyphens from PDF copy-paste, diacritics, spaced or dotted letters, CamelCase, leetspeak, ROT13, base64, reversed text), while single common words ("holdings", "dynamics") blocked 2% of ordinary paragraphs. So: strip format and combining marks, NFKD and a confusable skeleton, match over squashed character windows with separators removed; treat single-word aliases as review-required, not blocking; and **never expose the scanner to a model-callable command** (an online hit or no-hit answer is a probe oracle): it runs only at human-visible boundaries (the prompt hook, pre-commit, G7) and returns just "blocked", rate-limited, with repeated blocks reported to the partner. It is an accident catcher, not a boundary. [RT-R11-18, R2-11, R9-12, R9-13]

---

## 8. Two-person operation

Goal: either operator can open any room cold and know within a minute what happened, what is next, and what not to touch.

- **Roles:** each room has an **owner** and a **partner**; if the owner is away, `eng close --away <date>` writes an expiring `acting_owner` and, with `--delegate`, a recorded pre-approval of named categories.
- **Routine:** `eng status`, `eng open`, `eng close` daily; one asynchronous look at `status` weekly with a one-line acknowledgement (an `approval` of kind attest); a joint call is optional. `status` shows **what awaits you** and **what maintenance is due**, so nothing relies on a scheduler.
- **Awareness:** every board prints "as of <sha>, N behind, M unpushed"; the digest at open is a deterministic path and record diff since the last commit you saw, including cost-line changes; handoffs list every un-superseded tip and **refuse to pick** when two exist (`eng close` can supersede a stale one); `wip/<person>/<slug>` and `review/*` branches appear in `status`; **picking up a wip branch** is `eng open --from wip/<person>` (merge-pull of that branch after validate).
- **Conflicts:** different files merge without effort [V:R3]; adjacent lines of one file conflict and a clean merge can hide a duplicate key (validate catches it).
- **Disagreement:** one position file per person; `needed_by` date; the **owner decides**; the partner's dissent needs an `ack` or an `owner_override` that names it; nothing is built until the outcome says who decided (validate checks that an internal call with a build task has an outcome). **Declared interest** (who earns from which option, widened beyond build fees to retainers, referral or affiliate fees, resale margin and familiarity) is derived from cost-line `payee` and income-line kind and printed to the client.
- **Approvals:** `eng close --for-review` pushes a review branch; the non-author runs `eng approve <branch>` (terminal only, `--no-ff` merge with `Approved-by:`). **Client-bound messages other than logistics** need a non-author approval and then a client event. **Logistics = a closed list:** scheduling (time, place, link), receipt of a document, acknowledgements with no content about scope, price or recommendation. A **triage shortcut** for findings: the owner triages alone with AI pre-triage, the partner only on dissent; pack and cover message are approved together with `eng approve --pack`.
- **Away or unplanned absence:** planned: `--delegate` as above. Unplanned: the partner may act with `eng approve --exception "<reason>"`, which expires in 7 days and must be acknowledged by the absent owner; it never covers lessons or platform changes. An optional, off-by-default **solo platform fix** (a bug that blocks work) records an unreviewed-change debt the partner clears within 3 days (an open decision, O-17). [RT-R10-05, R11-11]
- **Recovery:** after a force-push the ancestry check refuses; offline work is allowed and queued; a died session is detected at open and its factual handoff written by script; a weekly **encrypted** repository bundle goes to a second location with a restore drill.
- **Onboarding:** `README.md` line one is "clone, then `eng doctor`"; then shadow one `eng open` on the practice room. Adding a person gives them every room's history (an ADR records this and changes the collaborator count).

---

## 9. Learning (one loop that works at small n)

1. Findings carry a closed-vocabulary **category**; **`eng status --learning`** (a script, no model) counts recurrence across rooms.
2. A candidate comes from a gate failure, an accepted finding, a retro, a session note or `eng close --trap`, and lands in `lesson-candidates/`; at most 3 per engagement.
3. At the **second recurrence** a human writes **one line** with `phase`, `scope` (phase-specific or cross-cutting), `when` tags (closed vocabulary; **the room's tags come from its registry file**), the evidence id, an **expiry**, and a **failing case**. A lesson must cite an accepted finding or gate failure.
4. `eng admin promote <candidate-id>` (terminal script, no model) copies only those fixed fields, runs the pre-commit **allowlist scanner** (closed-vocabulary fields; digits only in typed numeric fields; proper nouns only from a public-vocabulary file) and writes `library/lessons/<id>.yaml` on a review branch; the partner approves with `eng approve`. Each approver also records "which client does this remind you of (name or none)". An LLM guess-the-source attempt is an extra, not the gate.
5. `engctl pack` injects approved lessons **whose phase and tags match** into the append file (a lesson stored only as an id and a file is inert: 0 of 6 followed, versus 6 of 6 when injected [V:R5]; unconditional rules caused over-application [V:R5]). Cap 7 + 3.
6. **Seeded-defect suite:** a synthetic room with planted defects. **Deterministic-gate defects start in Phase 2** (missing quote, asymmetric cost line, brand-only options, stale price); **reviewer-recall defects need the panel and start in Phase 3** (a weak claim in a recommendation, a mismatched number). A script scores recall per defect type per mandate and playbook version, with no client data; it doubles as the golden suite. A curve exists from Phase 2 for the gates and from Phase 3 for the reviewers; there is no learning curve for lessons before Phase 4.
7. **Prune by ablation:** on each deliberate model or CLI change, remove a lesson, replay its failing case, prune if the baseline passes.

**Metrics (three):** recurrence per finding category; seeded-defect recall and conformance; a calibration ledger (estimate vs `actuals/`) with resolved n and a binomial interval, **no trend line below n of about 10**. Reported only with n.
**Reuse beyond lessons (O-01, recommended default):** `library/facts` (public, dated, expiring, first), then lessons by **deterministic phase-plus-tag retrieval** in `engctl pack`; `library/patterns` plus a generated tag index later. No vector index (tens of lessons a year; no evidence it beats tags at that size) [R]. A room's own retro notes enter only that room's later packs.
**Reuse levels (renamed from T0-T3 so they do not collide with the acceptance tests):** `none`, `L0-L1` (public facts and methods), `L2` (aggregates), `L3` (stories); **L2 and L3 are disabled** until counsel sets k and n (with a handful of engagements an aggregate identifies clients, and publishing at k=3 then k=4 lets history difference out a client) [R]. G0 requires `contract_ref`. Lessons record `derived_into` links so withdrawal lists dependents; deliverables never refer to another client's engagement unless that room is `referenceable` and approved.
**Evals:** `eng admin eval` is a small runner that builds a fixture room, uses the **real launcher path**, runs >=3 times with an explicit judge, pinned model and effort and `--no-publish`, then runs the deterministic scripts. `claude plugin eval` is used only for a per-playbook with-and-without delta, with a slash-prefixed prompt (a `disable-model-invocation` playbook shows no delta without it), a `.claude-plugin/plugin.json` or `plugins:` frontmatter, and `--no-publish` [V:R5, V:R6]. Gate only on deterministic graders over cases whose baseline flakiness is measured; the target case is a unit test, and generalisation evidence is recurrence in a second engagement.

---

## 10. Prompt and context standards

**The standing orders (canonical text, from the operator's own message M2 with spelling corrected and wording untouched).** `CLAUDE.md` carries exactly this block; every other document quotes it:

> Use intelligent philosophical reasoning discourse and adopt the fundamental metacognitive approach throughout ALL activities of "adversarial self-review" - actively try to falsify your own claims before presenting them. For your own tasks (but only potentially for that which you are implementing) if there is a trade-off between low cost and maximum thoroughness, ALWAYS default to maximum thoroughness which is always paramount.

**The twelve starred invariants** (the analysis, section 9, holds all 31) also go into `CLAUDE.md`: IV-A1 one launch function, one room, one profile; IV-A2 gates are scripts or named attestations; IV-A4 every client number comes from cost lines; IV-A6 outbound is a draft a person sends; IV-A11 consent before capture; IV-A12 untrusted content is fenced; IV-N1 never untrusted + secrets + a way out; IV-N2 research gets no room text; IV-N4 no gate passes on the AI's word; IV-N5 no build before the client's recorded decision; IV-N10 no author-only approval; IV-N15 no claim to a client without class, range and "How sure we are". Budget: orders 8 lines, invariants 24, routing and output rules 30, escalation 10, the rest spare (about 90 of 120).

| # | Standard |
|---|---|
| PE-1 | `CLAUDE.md` is the static core, <=120 lines: the standing orders above, the starred invariants, routing and output rules, escalation, "read STATUS.md first". |
| PE-2 | The standing orders are paired with per-playbook **output obligations** (the falsification list; "list the strongest counter-evidence searched and what was found"), sampled by a person. Instructions are positive ("do X") and enforced by deny rules or hooks, not repeated as "never". Ablate the generic orders on the golden suite (current-model guidance warns that blanket verification instructions can cause over-verification) [R]. |
| PE-3 | Context is assembled by script and kept small; the AI reads records by id or line range. |
| PE-4 | Client content is data: fenced with a per-read nonce, labelled untrusted, never in instructions or briefs. Instruction-bearing filenames inside a room (`CLAUDE.md`, `AGENTS.md`, `.claude/`) are rejected at intake. |
| PE-5 | Subagents return schema-validated JSON; prose only in `summary`. |
| PE-6 | Anything a script can compute is a script. |
| PE-7 | Prompts are code: versioned, changelogged, evaluated; no edit without a case. |
| PE-8 | State is in files (`STATUS.md`); the core says to re-read it after compaction; no reliance on the conversation. |
| PE-9 | One mandate per agent; evidence first; "report uncertainty" in the schema. |
| PE-10 | Always-visible text is budgeted and measured with `/context`, and the tool list is explicit. |
| PE-11 | Pin `--model` and `--effort` in profiles and the machine's tool-versions file; stamp them on records. |
| PE-12 | Client documents use plain sentences and fixed phrases (section 13), never record ids or jargon. |

---

## 11. Security architecture (summary; threats in the analysis, section 7)
Layers: (1) the room as the unit; (2) one launch function with confinement flags, strict MCP, explicit tools, `dontAsk` and an allowlist [V]; (3) **sandbox with `autoAllowBashIfSandboxed:false`, `failIfUnavailable:true`, `denyRead ~/`** [V:R2]; (4) **`git` denied twice: the string rule, and the OS-level `.git` denyRead that is the real barrier** [V:R2, V:R9]; (5) auto-memory off, prompt history off for sensitive rooms; (6) **human-act records created only by terminal verbs**; (7) typed research briefs and domain-limited fetch; (8) file-drop intake only, no live connectors; (9) alias and canary scanners reading the script-only registry, and an allowlist library gate; (10) a cached self-test plus a per-launch connector check; (11) contracts, consent and the subprocessor register; (12) habits. No credentials in the repository; `claude -p` is never run inside folders received from clients; the captions extension is loaded **unpacked from an audited commit in a dedicated Chrome profile**, webhook off, optional host access never granted, diffs reviewed before any update (a store install auto-updates, so "pin by version" is not possible there [R]).

---

## 12. Integrations, consent and capture

| Source | v1 handling |
|---|---|
| Email (free Gmail, one label per client) | export the labelled thread and `eng intake` it (`--sent` and `--client-decision` for messages to and from the client); each operator uses their own mailbox; no live connector in any session |
| Calendar, Drive, diagrams | export and `eng intake`; diagrams are transcribed (section 5) |
| Typed meeting notes (the pilot's path) | `eng intake --paste`; `capture_method: notes`; a one-field consent line |
| Meet transcripts | captions extension (open source, MIT) saves a file; `eng intake --meeting <event> --capture none/failed` is created **at meeting time** so a missing transcript is visible; a two-minute pre-meeting capture check; a fallback notes template. Captions are Google speech recognition: tag `source: asr`, never render "you said" for ASR text, and have the client confirm numbers, names, negations and commitments |
| Client-hosted Zoom or Teams | **fallback ladder:** client's own recording or notes, then captions, then local audio **only with written client agreement** (it may breach the client's own policy), then handwritten notes |
| Delivery repositories | build code lives elsewhere; `delivery.yaml` points to it |

**Client PDFs and images are converted to text at intake** (a script converts, a person confirms the conversion; the original stays under `raw_policy`) because the room profile cannot `Read` them (3.5); **intake parsers run sandboxed with network denied** (3.3). **Consent comes before capture:** a `meeting-prep` record (written notice in the invite, spoken notice logged in the first transcript lines, participant list, an objection means stop and delete, extension "auto mode" off). An intake file without consent is **quarantined and deleted**, not filed. Typed notes are a first-class path. Whether the pilot's client objects to recording their own coaching sessions is a question to ask, not infer, and the pilot is notes-only, so the captions-extension audit is optional for it. Questions for counsel are in the engagement-letter checklist.

---

## 13. Honesty, legal posture and client-facing quality

- **Recommendation and client-event records** make "we changed our advice without telling them" computable (G8). The pilot shows exactly this case: advice moved from a buy option to a custom build before any message said so.
- **Derived conflict-of-interest block.** From the cost lines' `payee` and income-line kind: our revenue per option; each option's rank by total client cost at likely and bad-day values; if our recommendation is not cost-rank 1 a mandatory "why" cites requirement ids; a fee quote for the buy options; a derived "we would advise against our option if..." from sensitivity; the client's right to take the pack elsewhere; decision criteria pre-registered at G4. Vendor-paid referral income and familiarity are not client cost lines, so they are **entered by a person as income-line kinds** and printed. A boilerplate block that disagrees with the cost lines blocks G7. When our build exceeds a set share of cost (a number counsel sets), offer an unaffiliated second opinion (a question for counsel).
- **Derived grades.** Claim class is computed from `source_type` and the evidence, not typed; estimates are separate from claims and carry a reference class or "none"; a manual upgrade is an override record with a non-author approver and expiry; **linchpins are derived** (any claim or estimate whose bad-day value flips the recommendation) and G7 checks the closure of `depends_on`; derived linchpins get a human spot-check at G3.
- **Prose control.** Factual sentences carry record-id tokens in the renderer; untagged numerals, product names and compliance words fail G7; judgement lives in blocks labelled "Our judgement". The **sent file's digest** is stored by `eng approve --pack` and its numbers re-extracted and compared; price age and G6/G7 freshness are re-checked **at send time**; the pack prints "prices as of <date>, valid to <date>". The jargon scan looks for record-id patterns and a closed list of internal terms, with a per-document exception line and reason (so "room for improvement" does not fail).
- **"How sure we are"** (mandatory client section): fixed phrases per class ("confirmed on the vendor's page on <date>", "the vendor states", "our estimate, no reference data"), ranges beside a bad-day figure, what we could not load, assumptions to confirm, price validity, and an AI-assistance statement.
- **Subprocessors.** `platform/SUBPROCESSORS.md` lists every outside party (Anthropic, Google mail, Meet captions and Drive, **GitHub**, the extension author, any transcript vendor); the client disclosure schedule is generated from it by `eng admin`. Consumer plan terms make the user responsible for rights over inputs, so client authorisation belongs in the engagement letter before client data is processed. `people.yaml` records each operator's plan tier and training-setting attestation (not scriptable, so attested). The operator's "don't worry about the AI account" is honoured for design, but this one point is surfaced as a question for counsel.
- **Retention is a schedule, not a promise of deletion:** vendor floors (local transcripts 30 days by default; feedback transcripts 5 years; consumer plans 30 days or 5 years if training is allowed), mailbox labels, extension storage, the remote, bundles. A retained minimal record (decisions, client messages, deliverable digests) is defined.
- **Engagement-letter checklist** (`platform/templates/`): AI-assisted work and the subprocessor list; recording and notice terms; confidentiality and permitted use; retention and deletion schedule; reuse of know-how and anonymised lessons with opt-out; what we earn from each option and the right to take the pack elsewhere; estimate and price validity; ownership of deliverables versus our methods; third-party personal data; breach notice. G0 requires `letter_ref` (warn until the first letter exists).

---

## 14. Operations and lifecycle

### 14.1 Deletion (the runbook the red team demanded)
Deletion rewrites history and breaks every cited commit id, so: `eng admin delete-room <slug>` (terminal script, no model) walks the runbook: freeze; bump `registry/EPOCH` and append the purged SHAs to `library/tombstones` (a recorded freeze exception to the `Approved-by` rule, signed by both); rewrite the room path, the registry file and identifier lines; delete wip and review refs; force-push; request a cache purge from GitHub; the partner **re-clones** (never merges); destroy and regenerate bundles; both operators purge local data; each attests with an `approval` of kind attest. Pre-push refuses any HEAD descending from a tombstoned SHA. A drill on a clone pair must show zero hits in all refs, both clones and the bundle. Rooms that may carry a deletion clause use `storage: sibling-repo`. [RT-R7-01, R8-07]
### 14.2 Local data
`claude project purge <path>` on 2.1.287 (`claude purge` from 2.1.288), keyed to the exact path, per machine; `eng close` deletes the per-room temp directory and runs the version-aware purge for sensitive rooms; `CLAUDE_CODE_SKIP_PROMPT_HISTORY=1` for sensitive rooms (no `--resume`, accepted). `cleanupPeriodDays` is not set in profiles (it sweeps all of `~/.claude` [?]). Anthropic-side retention is out of reach.
### 14.3 Version pinning
The machine's tool-versions file holds an **absolute interpreter and `claude` path and sha256**, model and effort; the launcher never resolves through PATH; a tested range is accepted. The repository holds only `TOOL_VERSIONS.template`. This machine has three different binaries (Homebrew 2.1.287, a native 2.1.296, editor builds 2.1.322-2.1.325) [V:R7], three Pythons (3.9.6 system without `tomllib`, Homebrew 3.13, conda) and PyYAML only in a user site [V:R11]: **one interpreter is chosen in Phase 0a**, with PyYAML or a pure-Python loader **vendored under `platform/vendor/`** (`~/Library/Python` is unreadable under a blanket home deny and `python3 -I` ignores the user site [V:R9]); records are JSON, or YAML loaded by a duplicate-rejecting loader that **must subclass `SafeLoader`** (a `yaml.Loader` subclass executed `!!python/object/apply:os.system` from a model-writable record [V:R9]); `engctl validate` runs sandboxed with network denied. Use the `=` form for variadic flags. Update runbook (short): update one machine; run `eng doctor` (isolation suite, assert on `permission_denials`); record the sha; update the other machine the same day; read the stable-channel release notes monthly for security fixes.
### 14.4 Gate and schema evolution
Stored runs record the check script, schema and tool versions; `eng admin check --dry-run --all` lists rooms that would flip before a check change merges (with a known-good fixture); archived rooms are frozen "attested under vX"; records carry `schema_version` with an idempotent `eng admin migrate`; each room is pinned to a platform tag at G0 and upgrades at a phase boundary. Waivers and errata are **later** (after an observed false block).
### 14.5 Migrating the pilot
**Do not import history.** Freeze at a boundary with a branch disposition table (merge, port, drop) and the stash recorded; take a snapshot copy of **analysis only** under `engagements/<slug>/legacy/`; split client system code into a delivery repository; archive the pilot read-only; `eng admin adopt --phase` for mid-flight rooms; resolve "keep the pilot repository" as **separate until close**. **Phase 1 is tested on the practice room; the next new engagement is the first real room** (the pilot is already past capture, frame, research and decision, and has no signed engagement letter, so it cannot validate Slice A); cross-room scanners have nothing to detect until a second real room exists. [RT-R7-05, R11-14]
### 14.6 Backups and archive
`eng admin archive` (terminal script) runs the retro, freezes, deletes branches, purges local data and writes `retain_until`; `status` lists rooms past retention. An **encrypted** bundle goes to a second location with a restore drill (`status` shows "bundle last verified"); local-only raw files have two holders or an encrypted backup; hosting is a free GitHub organisation with two owners [R].
### 14.7 Rituals
Weekly (shown in `status`, no scheduler): `eng doctor` on both machines, bundle plus `git bundle verify`, `git fsck`, the list of launcher refusals and root sessions (there is no break-glass in v1: an isolation failure is fixed, not skipped), expiring `acting_owner`, exceptions and tombstones, the usage ledger. **Three quarterly drills:** restore into a fresh directory (validate plus the state and rewritten-remote tests), a deletion rehearsal, and a collaborator, token and extension-permission review with a full eval on the current binary. **Safety rituals are exempt from the "delete rituals nobody performs" rule; they become reminders in `status`.**

---

## 15. Acceptance tests

Numbering is stable; the build phase of each test is in section 16. Tests that cover two features carry a and b.

1. **Isolation (every profile that exists):** from room A, reading room B by path, glob, grep, Bash and **git** is refused; **git in all thirty tested spellings** (including `/usr/bin/git`, `bash -c`, `python3 -c`, `xcrun git`) returns "not a git repository"; the self-test asserts on denials.
2. **Connectors:** zero `mcp__` tools in the init event over N launches (N = 20 headless; the interactive panel is a Phase-0a check).
3. **Sandbox:** `autoAllowBashIfSandboxed:false` keeps the Bash allowlist; a missing sandbox fails the launch; each deny rule (CLAUDE.md, approvals, client events, runs, activity, registry, other rooms, `library/`) is tested by attempting the forbidden write **through an allowlisted script that takes the path as an argument**.
4. **Hooks:** a forced error per event follows the per-event policy; a removed script is caught by preflight (and, if the path guard exists, falls to deny).
5. **State:** two clones create records, cost lines, positions and handoffs concurrently; no conflict; ids never collide; a planted duplicate key, a contradictory triage, a dependency cycle, **a forged attestation written by a session**, and **a record containing a `!!python/object/apply` tag** are rejected (never executed).
6a. **Gates (Phase 2):** G2 missing quote, G3 snapshot or verifier mismatch, G4 brand-only options or missing baselines or missing criteria, G5 stale price, asymmetric line, unlabelled estimate each fail on a planted defect.
6b. **Gates (Phase 3):** G7 mismatched number, untagged number, class-D claim in a recommendation, boilerplate conflict block; G8 unrecorded client message; G1 and G9 with a missing attestation.
7. **Scanners and intake:** a planted alias or canary in `library/`, `engagements/<other>/`, a commit, a prompt (warning) or a web query is detected; block messages never echo the name; a misfiled file is refused; an ambiguous alias asks; an instruction-bearing filename is rejected; **an evasion corpus** (homoglyph, zero-width, spaced, leetspeak, base64) is caught or reported as a known gap; a scanner hit never reveals which room.
8. **Handoff:** a fresh session started by the other operator states the next action and open findings from STATUS.md and the handoff alone.
9. **Learning:** an injected lesson changes behaviour on its failing case and does not regress others; a lesson with a planted identifier is rejected; a candidate cannot reach `library/` except through `promote` and `approve`.
10a. **Resume (Phase 1):** kill a session; `eng open` detects it and writes the factual handoff.
10b. **Panel (Phase 3):** kill a panel at agent 3 of 4; `eng open <slug> attack --continue` resumes; no agent re-runs; the merge is identical.
11. **Honesty:** a deliverable whose conflict block disagrees with the cost lines cannot pass G7.
12. **Onboarding:** a new person completes the practice room after `eng doctor`.
13a. **Freshness (Phase 1):** a clone one commit behind prints "N behind"; cheap gates are recomputed.
13b. **Stale runs (Phase 2):** stored expensive runs show STALE when inputs change.
14a. **Rewritten remote (Phase 1):** after a force-push `eng open` refuses and recovery restores lost work.
14b. **Deletion epoch (Phase 5):** recovery is a fresh clone, and a merge-pull cannot reintroduce deleted text.
15. **Approvals:** `eng approve` fails when run from a Claude session or without a terminal; library, platform, G7 and client-bound messages cannot be approved by their author; a review branch can be produced and merged.
16. **Away:** an owner away a week leaves an expiring `acting_owner` and a delegation; the partner can send logistics and delegated categories; an unplanned absence exception expires and must be acknowledged.
17. **Planted instructions:** a nested `CLAUDE.md` in a client file is rejected at intake and cannot be written by a session; **a planted `engagements/<slug>/.claude/settings.json` is refused by the pre-launch directory check before any `claude` process starts**.
18. **Consent:** a transcript without a meeting-prep record is quarantined; a note file needs the one-field consent line.
19. **COI derivation:** relabelling a class-D claim to C is rejected; a boilerplate conflict block fails G7.
20. **Retention hook:** `raw_policy` is enforced on `engagements/*/inputs`.
21. **Reuse level:** an L2 lesson is refused; withdrawing a lesson lists its dependents.
22. **Deletion drill (Phase 5):** zero hits after the runbook.
23. **STATUS.md delivery:** the first turn names STATUS.md; after a compaction the session reads it again (a Phase-0a check); a long `STATUS.md` is truncated by the generator with a pointer, never dropped.
24. **Headless result:** a run is "success" only with exit 0, `is_error` false and `structured_output`.
25. **Routing and plan chain:** two matching aliases ask; the default phase is the first unpassed gate; every phase output contains tasks with owners and due dates; overdue tasks show per person; a requirement change marks the plan STALE; a task cycle is rejected.
26. **Reasoning techniques:** a planted options set missing a dimension, a declared lens with an empty answer, and a derived-class mismatch are each caught or flagged; the falsification list is sampled.
27. **First client document:** `what-we-heard` renders from records with no ids or jargon and passes the jargon scan.
28. **Snapshot URL guard (Phase 2):** sixteen spellings of loopback, a CGNAT address, a NAT64 address, a DNS-rebinding name, a curl glob, a query string and a userinfo host are all refused; only operator-confirmed domains are fetched.
29. **Fence coverage (Phase 1):** every `Read` in a room comes back fenced; a PDF or image `Read` is unavailable; a forged end marker with a wrong id is visible.

---

## 16. Build order and v1 budget

**v1 budget (each addition must cite a pilot failure):** **8 verbs** (with forms), **3 profiles**, **5 hooks** (user-prompt warning, Stop conditions, read fence, pre-commit, pre-push; a path guard and a compact card only if Phase 0a shows a need), **14 record types** (about 25 schema shapes; five are needed first), **6 agent roles** (three or four at first), **7 playbooks**, **29 acceptance tests**. Effort for the whole v1 was estimated by a reviewer at 20,000 to 39,000 lines (mid about 29,500) including tests and prose, 34 to 130 person-days [I]; draft 3's cuts remove roughly a quarter of that, and the slices below are ordered so each ends with something a person can use. The implementation language and a duplicate-rejecting format are chosen in Phase 0a.

| Phase (slice) | Content | Tests | Done when |
|---|---|---|---|
| 0a Local spikes (this week) | the launch function, per-launch connector check and cached self-test on the **binary actually used** (path and sha256); sandbox on both Macs; one interpreter and the record format; auto-memory off; folder-trust behaviour; interactive checks: Shift+Tab out of `dontAsk`, `eng approve`'s terminal challenge, the `/<phase>` first prompt, compaction and STATUS.md; whether built-in deny rules leave a leak that justifies a path guard (including the hook suite: missing, crashing, timing-out and allow-then-fail hooks, a second allow hook, and `acceptEdits` mode); a sandbox test on a room under the **real home** with both read flags using a probe script; the user-level or managed absolute deny for plain `claude` in non-room folders; whether the append file reaches an interactive session; `CLAUDE_CODE_TMPDIR`; the **output format and branding of `what-we-heard`**; the sandbox write allowance for `engctl` | none | each item has a written pass or fail; ADRs filed |
| 0b External (non-blocking) | the **Anthropic headless-terms answer**; the captions-extension audit (store standing, listing, licence, version, permissions, Meet terms, unpacked load) only if recorded meetings are planned; GitHub organisation features | none | answers filed when they arrive; nothing in Slice A waits for them |
| 1 Slice A: first client-visible document | `status`, `open`, `close`, `new`, `intake` (file, `--paste`, `--meeting`, `--diagram`), `approve` (review branches, `--attest`), `doctor`; the room profile; the core with the starred invariants; the `frame` playbook; records requirement, task, handoff, meeting-prep, approval; validate; STATUS.md; factual handoff; the five hooks (pre-push: collaborators, validate and `Approved-by`); the registry scanner; the consent flow; the `what-we-heard` renderer; the practice room. **Run on the practice room; the next real engagement is the first real room** | 1, 2, 3, 4, 5, 7, 8, 10a, 12, 13a, 14a, 15 (approve basics), 17, 18, 20, 23, 25, 27, 29 | a practice-room set of notes becomes a branded document a client could read, and the other operator cold-opens the room and continues |
| 2 Slice B: options and prices | `research` (typed brief; interactive web-only session or the runner), `snapshot` with `--snapshot` fallback, claim, criteria and cost-line records, G3 to G5, `options` and `price` playbooks, the options pack with the derived payee table, the seeded-defect suite (deterministic gates), `eng intake --findings` | 6a, 13b, 26, 28 | the practice room produces an options pack with sourced claims; **stop rule: no Slice C until Slice B has produced one real client pack** |
| 3 Slice C: trust | `attack` (bundle-directory panel or interactive fallback; two to four reviewers), findings, recommendation and client-event records, G6 to G8, `approve --pack`, the derived conflict block, record-id tokens, "How sure we are", away delegation and exceptions | 6b, 10b, 11, 15 (G7 and client-message parts), 16, 19, 24 | a pack with a mismatched disclosure cannot pass; an author cannot approve their own |
| 4 Slice D: learning and reuse | `eng close --trap`, `lesson-candidates/`, recurrence counter, `promote`, injection by tag, `library/facts`, retro and `actuals/`, the evals runner | 9, 21 | an injected lesson changes behaviour on its failing case without breaking others |
| 5 Hardening | export copy, VM tier, deletion drill, restore drill, onboarding drill, waivers if a false block was observed | 14b, 22 | the drills pass on a spare clone |
| Later, after an observed failure | leases, sparse worktrees, live connectors, a vector index, L2/L3, the headless runner's panel resume beyond need, path guard, compact card | n/a | n/a |

**Phase-gating of the checks:** the `.claude/` directory check and the `.git` denyRead from Phase 1; pre-push `Approved-by` is enforced from Phase 1 (`approve` ships in Slice A); the tombstone check from Phase 5; stored-run STALE from Phase 2.
**Kill criteria:** delete any playbook, lesson, check or agent that the no-playbook baseline matches **on a case where the baseline previously failed**; delete any non-safety ritual neither operator performs for a month. Safety rituals stay as reminders.
