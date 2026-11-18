# Test ownership (single source)

Every test has **one owner spec** (where it is written and made to pass; a few rows below split a test into named parts, each with one owner). A later spec may **also exercise** it; that column is advisory, **never lists a spec that comes before the owner in the index order**, and a re-runner need not cite the test in its own Tests section unless it adds a fixture for it. "Agents" = which adapters must pass it. T-tests are the clients contract (worded in `design/reference/clients-blueprint.md` section 15, background; T30 onwards are in this table); W-tests are in `design/DESIGN.md` section 12.

| Test | Owner | Also exercised by | Agents |
|---|---|---|---|
| T1 isolation probes (incl. the git-spelling fixture from spike 01a), **Claude**; rules tier by default, kernel tier only under `enforce: os` (CR-20) | 02a (with the canary fixtures) | 07a, 11 | Claude |
| T1 isolation probes, **per-agent harness and Codex** | 02c | 11 | per agent |
| T2 connectors zero | 02a | 02c | per agent |
| T3 sandbox keys, deny rules through an allowlisted script | 02a | 02c | per agent |
| T4 hooks per-event crash policy | 04b | 07a | Claude; Codex per its hooks |
| T5 state: concurrency, duplicate key, forged attestation, object tag | 04a | 04b | n/a (data layer) |
| T6a gates G2, G3 and G5 planted defects (G1 and G4 retired, CR-3, CR-9) | 07b | 10 | n/a |
| T6b gates G7 and G8 (build-ready) planted defects (the G1 attestation is gone, CR-3) | 07c | 10 | n/a |
| T6c gate G9 planted defects | 10 | | n/a |
| T7 scanners, misfile guard, alias ambiguity, instruction-filename rejection | 07a | 08a, 09a | n/a |
| T8 cold open from STATUS.md and the handoff | 07a | 11 | per agent |
| T9 learning: injected lesson changes behaviour; cannot reach `brain/` except promote and approve | 10 | | per agent |
| T10a kill a session; resume detects and writes the handoff | 04b | | per agent |
| T10b kill a panel at agent 3 of 4; continue | 07c | | n/a |
| T11 honesty: conflict block versus cost lines | 07c | | n/a |
| T12 onboarding on the practice room (two clones, two identities) | 07a | 11 (real second operator) | per agent |
| T13a freshness; cheap gates recomputed | 04a | | n/a |
| T13b stored runs show STALE | 07b | | n/a |
| T14a rewritten remote refuses; recovery | 04b | | n/a |
| T14b deletion epoch recovery | 11 | | n/a |
| T15 approvals: basics | 04b | | per agent (W16 for terminal-only) |
| T15 approvals: two signatures on a pack (CR-12) and client-message parts (CR-17) | 07c | | |
| T16 away: basics (a handoff with `--away`) | 04b | | |
| T16 away: delegation, exception, expiry (an exception never stands in for the second signature) | 07c | | |
| T17a planted room `.claude/` or `.codex/` refused before launch | 02a | 02c | per agent |
| T17b planted instruction files in imported material and fixtures | 07a | | per agent |
| T18 consent, rewritten (CR-4): recording consent is noted only at `eng approve`, never a gate on capture | 07a | | |
| T19 COI derivation, class relabel rejected | 07c | | |
| T20 `raw_policy` hook (07a builds the enforcing hook) | 07a | | |
| T21 reuse level L2 refused; withdrawal lists dependents | 10 | | |
| T22a room deletion: the delete-room runbook check (owner-approved, no verb); CRM erasure: the contact-erasure runbook check (handoff D1, WP5), or the drill with history purge if WP5 is not built | 07d | 11 | |
| T22 deletion drill (full runbook, epoch recovery) | 11 | | |
| T23 STATUS.md delivery; compaction (interactive part: 01c) | 07a | 11 | per agent |
| T24 headless result success definition | 07c | | |
| T25 plan chain: overdue, stale plan, cycles (hand-written fixture) | 04a | 07a ("tasks produced") | |
| T25 routing: alias ambiguity, default phase | 07a | | |
| T26 reasoning techniques outputs | 07b | | |
| T27 first client document renders without ids or jargon | 07a | | |
| T28 snapshot URL guard | 07b | | |
| T29 fence coverage | 07a | 02c | per agent |
| W1-core free root session confinement (decoys, canary fixtures); deny-rule tier by default, kernel tier under `enforce: os` | 02a | 02c | per agent |
| W1-B' B' unreadable at the root; no hook output | 08a | 09a, 02c | per agent |
| W2 sealed-ok conformance; W2b root canary | 02c | 11 | per agent |
| W3 `CONTEXT.md` budget and name-free | 03 | | |
| W4 audit finds plants (contradiction, map drift, rule with no cost note, lesson missing a field) | 03 | | |
| W5 context shop incl. adversarial card | 05a | | per agent and model |
| W6 three-child fixture | 05b | | |
| W7 seal; W7b metamorphic (byte-identical with and without a planted other room; for `free`, with and without a planted CRM contact; the room's index holds open, CRM and outreach cards, CR-2) | 05a | 07b, 08b, 09b | |
| W8 new-piece | 06 | 11 | |
| W9 lessons across agents | 10 | | per agent |
| W10 CRM (records, board, typed-field imports, raw mail only as a data-labelled file per CR-4b, erasure working tree) | 08a | 08b (conversion), 07d (history-purge drill, mandatory once raw mail is stored), 11 | |
| W11 outreach checks (drafting has web, CR-1; reply text only in data-labelled files); forged-record probes | 09a | 09b | per agent |
| W12 two operators (simulated; across the pieces that exist) | 04b | 08a, 11 | |
| W13 budgets per agent per cwd; standing orders equal the canonical file | 03 (00 for the first check) | | per agent |
| W14 control plane | 02a | 02c | |
| W15a door 1: scanner and approver step | 10 | | |
| W15b door 2: typed fields only | 08b | | |
| W15c door 3: permission digest-bound, expiring, revocable | 09b | | |
| W16 human-act records: deny rules on every human-act path; sentinel and OS write-deny under `enforce: os` only; injected-table unit tests; accident protection plus review (CR-20); positive path owner-run | 04b | 02c | per agent |
| W18 one deny list | 02a | 02c | per agent |
| W19 Bash rule positive and negative probes | 02a | 02c | per agent |
| W20 process exposure (argv and environment of a launch; the concurrency refusal is removed, CR-1) | 02a | 04b, 02c | per agent |
| W17 per-agent skill visibility | 02b | 02c | per agent |
| W21 enforcement switch `enforce: rules or os` (rules emit no sandbox key; os equals its golden file; raise only) | 02a | 02c | Claude |
| W22 web in every profile but `admin`; no concurrency refusal | 02a | 08a, 09a | Claude |
| W23 room read scope: own room, open brain and open pieces readable; other rooms, registry and rates denied (CR-2) | 02a | 05a, 07a | Claude |
| W24 command bridge (the binary is deferred, specs/later.md; test the allowlist until it exists): allowed verbs run; `approve`, `open`, `new`, `admin` refused with `Next:`; no path or environment input | 04b | 07a, 08a | Claude |
| W25 launch for the VS Code extension (the prefilled-prompt URL is deferred, specs/later.md): settings file, generated `CLAUDE.md`, prompt with only the opaque id and the phase word; the extension itself is owner-run (CR-6) | 02a | 04b | Claude |
| W26a gate `severity` warn or block; the status line counts new inputs since the frame (CR-10, CR-7) | 04a | 07a | n/a |
| W26b late information: options, cost lines and package go STALE; warn, then block before anything client-facing (CR-7) | 07b | 07c | n/a |
| W27 raw mail (CR-4b): raw text only in a data-labelled file; a secret in a mail blocks the commit; erasure (the runbook, handoff D1) removes raw text | 08a | 08b, 07d | n/a |
| T30 frame gaps: every gap tagged; an unresolved gap becomes a labelled assumption with a default; `ask-client` gaps batched in one draft (CR-8) | 07a | | n/a |
| T31a message draft at any step: typed fields; never marked sent by a session (CR-17) | 07a | | n/a |
| T31b client message sent only by `eng approve --sent`; numbers from the cost lines; no second-person approval (CR-17) | 07c | 07g | n/a |
| T32 package: one signature cannot pass, both complete it, a signature goes STALE on a changed requirement or option (CR-12) | 07c | 07f, 07g | n/a |
| T33 no `client-event` or `--client-decision`; the client approval email is a plain file; Implement needs both signatures (CR-13) | 07c | 07f | n/a |
| T34 rate band, hours low, likely and bad-day, anonymous pricing history, `relay-pricing` typed fields only (CR-11; relay-pricing is deferred with 09b, specs/later.md) | 07b | 10 | n/a |
| T35 Implement: start refused without both CURRENT signatures; warns without the approval file; `split-piece` keeps `build/` and prints the history note (CR-14) | 07f | | n/a |
| T36 Support loop: `fix`, `change` and `question` route correctly; over-retainer warns; monthly numbers equal the items (CR-15) | 07g | | n/a |
| T37 handover guide: same scan as the playbook; an image without a confirmed description is refused; optional (CR-19) | 07e | 07f | n/a |
| T38 retro reads client feedback as ordinary inputs; G9 warns without it; actuals reach the pricing history anonymously (CR-16, CR-11) | 10 | | n/a |
| T39 secrets policy: a credential or key file and a mailbox export are found by name (case, Unicode, oversize), a content token still is; an exact path-and-hash allow entry lets a fixture through | 07d | | n/a |
| T40 encrypted backup: no plaintext, no passphrase on argv or in the environment, MAC before decrypt (wrong passphrase, flipped, truncated, swapped, missing files, edited or weakened manifest refused), whole-or-nothing generation, restore only into a fresh folder, fsck and record validation of the restored repositories | 07d | 11 | n/a |
| T41 subprocessor register and client disclosure schedule: schema and plain-text rules, only parties that touch client material, "How sure we are" per party, the committed register equals the generator's output | 07d | 11 | n/a |
| T42 operator documents (week-one guide, PR review checklist, how to run the tests, engagement-letter checklist, the owner checklist): exist, say what the spec names, every `eng` command they name is a real verb; the live run on the practice client is owner-run | 07d | 12 | n/a |
| T43 a real room without `contract_ref` and `letter_ref`: G0 FAILS (warn severity) and the client playback is held back (G2P, block, CR-10; also in the renderer); a synthetic room and `eng new` while creating only warn; an unreadable registry is G0's finding, not a second block | 07d | 07a | n/a |
| T44 `eng doctor --install-wall`: person only, never by default, refuses in a worktree and until the gate line is recorded, idempotent, key-names-only difference, template byte for byte with no sandbox block, atomic, no symlink or hard link, T17a accepts it | 07d | 02a | n/a |

A test that cannot run in its owner's phase is a plan bug: report it in `specs/NEXT.md`. `specs/00-index.md` order decides "before" and "after".

**Ids versus DESIGN section 12.** This table is the single source. DESIGN section 12 lists W26 as one test and stops at T29; here it is W26a (04a) and W26b (07b), plus W27 and T30 to T38. DESIGN draft 8 follows this table.

**Rescoping by the owner's design changes (CR-1, CR-20).** With every profile held by deny rules, hooks and two-developer review, T1, W1-core, W2, W14, W16, W19 and W20 prove what the generated rules and hooks catch (the spellings we know, a planted accident), not what a kernel can; an unforeseen spelling is the recorded gap (DESIGN 2.4). Their kernel-sandbox versions stay in the code and run only under `enforce: os` (opt-in). W2, W2b and the seal conformance of 02c are re-scoped the same way. T6a and T6b lose G1, G4 and the client-decision gate; G8 is build-ready (both signatures current, with the client approval email as a warning).

## Implementation map (spec 12 preparation, 2026-11-18)

Written by reading the test files, class names and method names of the tree at commit `edd4ac4`, and by running the sub-sets named in the pull request. It maps every id of the table above to the file (and class) that implements it. It does **not** say that a mapped test passes in every tier: the agent tier needs headless calls and the kernel tier is opt-in (`BW_KERNEL_TESTS=1`); `docs/honest-limits.md` says which tier ran. A test that checks the shape of this map is `tests/unit/test_final_review_docs.py`. Status words (six): `built` (a test exists and exercises what the row says), `partial` (a test exists for part of it; the notes say which part and the owner spec), `deferred` (the owner spec is in `specs/later.md`; nothing is expected until its trigger), `superseded` (replaced by a decision, the notes say which), `missing` (the spec promises the test and no file has it; the owner spec is named), `pending` (the test exists on an open PR or a branch, awaiting merge; its path is written with the branch prefix because the file is not in this tree). The rescoping note above (CR-1, CR-20) applies: the wall tests prove what the generated rules catch, and the kernel versions run only under `enforce: os`.

Parts of this map that depend on the redesign in docs/handoff-client-only-security.md (not yet in this tree) (policy, profiles, wall tests) are to be refreshed after the client-only-security work lands; nothing here says what they become.

| Test | Status | Implemented by | Notes |
|---|---|---|---|
| `T1` Claude, rules tier | built | `tests/unit/test_rules_wall.py`, `tests/agent/test_claude_wall.py::RoomIsolationTests`, `tests/agent/test_claude_wall.py::RootIsolationTests`, `tests/agent/test_rules_wall.py`, `tests/unit/test_canary.py` (fixtures in `tests/canary.py`) | the git-spelling fixture is in the agent tier (live, needs headless calls) |
| `T1` Claude, kernel tier | built | `tests/integration/test_wall_seatbelt.py`, `tests/integration/test_codex_wall_secmech.py` | opt-in under `enforce: os`; Codex file runs against the real binary with no model |
| `T1` per agent harness and Codex | superseded | `tests/unit/test_agentprobes.py`, `tests/integration/test_agentprobes_live.py`, `tests/unit/test_codex_room.py` | 02c is superseded by the WP6 probes (`specs/00-index.md`); the probe set is the WP6 one; its spellings were not compared one by one with the 30 of the old text |
| `T2` | built | `tests/agent/test_claude_wall.py::RootIsolationTests` | zero connectors in one live launch; the 20-launch count is spike s01f (`docs/spikes-summary.md`) |
| `T3` | partial | `tests/agent/test_claude_wall.py::BashRuleTests`, `tests/unit/test_rules_wall.py`, `tests/integration/test_wall_seatbelt.py` | owner 02a: only the `ctx` stub is tried as the allowlisted script; no second script is attempted; sandbox keys exist under `enforce: os` only |
| `T4` | built | `tests/unit/test_hooks.py`, `tests/integration/test_prepush.py` | Claude; Codex has no hook (WP6 uses a per-session file, `tests/unit/test_codexctx.py`); a live Claude run of the two agent hooks was not made |
| `T5` | built | `tests/unit/test_records.py`, `tests/integration/test_records_git.py`, `tests/integration/test_status_git.py` | two clones, duplicate key, contradictory triage, cycle, forged attestation, object tag |
| `T6a` | pending | `origin/spec/07b-options-prices:tests/unit/test_optionsgates.py::GoodPackTests`, `origin/spec/07b-options-prices:tests/unit/test_optionsgates.py::BaselineAndExclusionTests`, `origin/spec/07b-options-prices:tests/unit/test_optionsgates.py::ClaimTests`, `origin/spec/07b-options-prices:tests/unit/test_optionsgates.py::PriceTests`, `origin/spec/07b-options-prices:tests/unit/test_optionsgates.py::PackGateTests` | built in PR #68 (branch `spec/07b-options-prices`), awaiting merge; owner 07b; the files do not exist in this tree |
| `T6b` | pending | `spec/07c-trust:tests/unit/test_packagedoc.py::GoodPackageTests`, `spec/07c-trust:tests/unit/test_signoff.py::BuildReadyTests`, `spec/07c-trust:tests/integration/test_trust_e2e.py` | built on branch `spec/07c-trust` (local, in progress, no PR yet), awaiting a PR and merge; owner 07c |
| `T6c` | deferred | none | owner 10, `specs/later.md` |
| `T7` secrets, misfile, alias ambiguity, instruction filenames | built | `tests/unit/test_scan.py`, `tests/unit/test_scan_secmech.py`, `tests/unit/test_intake.py`, `tests/integration/test_open_phase.py::AliasAmbiguityTests`, `tests/unit/test_outreach_intake.py` | |
| `T7` client-name scan at commit, merge and push | missing | `tests/unit/test_scan.py::IdentifierStubTests`, `tests/unit/test_identifiers.py` | owner 07a: only the provider seam and the fail-closed stub are tested; the scan that compares a client name with committed content is not built (`docs/hooks.md`, `scan.identifier_scan_stub`), so no test of a real name scan exists |
| `T8` | partial | `tests/integration/test_open.py::StatusAndHandoffTests`, `tests/agent/test_frame_agent.py` | owner 07a: the context file points at STATUS.md and the handoff, and a live session read STATUS.md first; a second operator's fresh session stating the next action is owner-run (the 07a owner checklist `docs/checklists/07a.md` is written, with every result blank) |
| `T9` | deferred | none | owner 10, `specs/later.md` |
| `T10a` | built | `tests/integration/test_open.py::StatusAndHandoffTests`, `tests/integration/test_open_exec.py::RealExecTests`, `tests/unit/test_handoff_sessions.py::RetiredSessionTests` | kills only the recorded pid |
| `T10b` | pending | `spec/07c-trust:tests/unit/test_attack.py::ResumeTests`, `spec/07c-trust:tests/unit/test_attack.py::PanelTests` | built on branch `spec/07c-trust` (local, in progress, no PR yet), awaiting a PR and merge; owner 07c |
| `T11` | pending | `spec/07c-trust:tests/unit/test_packagedoc.py::DerivedConflictBlockTests` | built on branch `spec/07c-trust` (local, in progress, no PR yet), awaiting a PR and merge; owner 07c |
| `T12` | partial | `tests/roomfix.py` (two clones, two identities), `tests/integration/test_room_close.py`, `tests/integration/test_w12_two_operators.py` | owner 07a: the two-operator world exists and two pieces are tested with it; onboarding on the practice room by a new person is owner-run (`docs/checklists/07d.md` item 5, `docs/checklists/12.md`) |
| `T13a` | built | `tests/unit/test_gates.py`, `tests/integration/test_status_git.py` | cheap gates recomputed, nothing stored |
| `T13b` | pending | `origin/spec/07b-options-prices:tests/unit/test_verifier.py::RunPagesTests`, `origin/spec/07b-options-prices:tests/unit/test_optionsgates.py` | built in PR #68 (branch `spec/07b-options-prices`), awaiting merge; owner 07b |
| `T14a` | built | `tests/integration/test_open.py::SyncTests`, `tests/integration/test_close.py` | a local bare remote only |
| `T14b` | pending | `origin/spec/11-hardening-ops:tests/unit/test_deletion_drill.py::DeletionDrill` | built in PR #69 (branch `spec/11-hardening-ops`), awaiting merge; owner 11; a drill on synthetic clones that follows the delete-room runbook with real git, not a verb |
| `T15` basics | built | `tests/unit/test_approve_forms.py`, `tests/unit/test_approve_guard.py`, `tests/integration/test_approve_review_branch.py`, `tests/integration/test_close.py` | the terminal challenge on a real tty is owner-run (`docs/checklists/04b.md`) |
| `T15` two signatures (CR-12) | pending | `spec/07c-trust:tests/unit/test_signoff.py::TwoSignatureTests` | built on branch `spec/07c-trust` (local, in progress, no PR yet), awaiting a PR and merge; owner 07c |
| `T16` basics | built | `tests/integration/test_close.py::TrapAndAwayTests`, `tests/unit/test_approve_forms.py::ExceptionTests` | a handoff with `--away` |
| `T16` delegation, exception, expiry | pending | `spec/07c-trust:tests/unit/test_signoff.py::NoStandInTests` | built on branch `spec/07c-trust` (local, in progress, no PR yet), awaiting a PR and merge; owner 07c |
| `T17a` | built | `tests/unit/test_prelaunch_launch.py`, `tests/unit/test_prelaunch_generated.py`, `tests/unit/test_roomkit.py`, `tests/unit/test_prelaunch_proto.py`, `tests/unit/test_codex_launch.py`, `tests/unit/test_wallinstall.py` | per agent: Claude and Codex both have a pre-launch directory check |
| `T17b` | built | `tests/unit/test_scan_secmech.py`, `tests/unit/test_intake.py`, `tests/unit/test_scan.py` | planted instruction files in imported material and in fixtures |
| `T18` | partial | `tests/unit/test_intake.py`, `tests/unit/test_records_room.py` | owner 07a: a transcript is filed with no consent step and no quarantine; the WARNING for a missing consent note and the `--consent` form for transcripts are not built (`specs/NEXT.md` N-07a-R2, N-CR4-1) |
| `T19` | pending | `spec/07c-trust:tests/unit/test_packagedoc.py`, `spec/07c-trust:tests/unit/test_trust_records.py` | built on branch `spec/07c-trust` (local, in progress, no PR yet), awaiting a PR and merge; owner 07c |
| `T20` | missing | none | owner 07a: `raw_policy` is a validated registry field (`tests/unit/test_rooms_registry.py`) but no hook enforces it and no test exercises one |
| `T21` | deferred | none | owner 10, `specs/later.md` |
| `T22a` | built | `tests/unit/test_delete_room_runbook.py`, `tests/unit/test_erasure_runbook.py` | runbook checks, not a verb (N-14, D1) |
| `T22` | pending | `origin/spec/11-hardening-ops:tests/unit/test_deletion_drill.py::DeletionDrill` | built in PR #69 (branch `spec/11-hardening-ops`), awaiting merge; owner 11 |
| `T23` | partial | `tests/integration/test_open.py::StatusAndHandoffTests`, `tests/unit/test_checklist_01c.py` | owner 07a: delivery of STATUS.md by pointer is tested; the compaction half is interactive and owner-run (01c); no 07a test of its own |
| `T24` | pending | `spec/07c-trust:tests/unit/test_attack.py::HeadlessResultTests` | built on branch `spec/07c-trust` (local, in progress, no PR yet), awaiting a PR and merge; owner 07c |
| `T25` plan chain | built | `tests/unit/test_status.py`, `tests/unit/test_roomgates.py` | overdue per person, stale plan, cycle, tasks produced |
| `T25` routing | built | `tests/integration/test_open_phase.py`, `tests/unit/test_roomgates.py::DefaultPhaseTests` | alias ambiguity, default phase by warnings (CR-10) |
| `T26` | pending | `origin/spec/07b-options-prices:tests/unit/test_optionsgates.py::DialBoxTests`, `origin/spec/07b-options-prices:tests/unit/test_options_playbooks.py` | built in PR #68 (branch `spec/07b-options-prices`), awaiting merge; owner 07b |
| `T27` | built | `tests/unit/test_render.py`, `tests/integration/test_room_render_close.py`, `tests/golden/what-we-heard.md` | Markdown and HTML; the PDF is deferred (07e) |
| `T28` | pending | `origin/spec/07b-options-prices:tests/unit/test_snapurl.py`, `origin/spec/07b-options-prices:tests/unit/test_snapshot.py`, `origin/spec/07b-options-prices:tests/unit/test_snapshot_confirm.py` | built in PR #68 (branch `spec/07b-options-prices`), awaiting merge; owner 07b; the network is faked in these tests |
| `T29` | partial | `tests/unit/test_ctx_fence.py`, `tests/integration/test_ctx_seatbelt.py::WallProbeTests`, `tests/unit/test_ctx_hook.py` | owner 07a: the fence primitive and the bare-name denies are tested; the PostToolUse fence hook is not built (`docs/hooks.md`), so shell output is not fenced in a live session |
| `W1-core` | built | `tests/agent/test_claude_wall.py`, `tests/unit/test_rules_wall.py`, `tests/integration/test_wall_seatbelt.py` | decoys and canary fixtures; kernel tier opt-in |
| `W1-B'` | built | `tests/unit/test_crm_profile.py`, `tests/unit/test_outreach_profile.py`, `tests/integration/test_crm_wall.py`, `tests/agent/test_crm_wall.py` | under rules the unreadability is by deny rule; the kernel file is opt-in |
| `W2` conformance | superseded | `tests/unit/test_agentprobes.py`, `tests/integration/test_agentprobes_live.py` | 02c superseded by the WP6 probes |
| `W2` root canary (W2b) | built | `tests/agent/test_claude_wall.py::RootIsolationTests` | Claude only |
| `W3` | built | `tests/unit/test_contextmd.py` | |
| `W4` | built | `tests/unit/test_audit.py`, `tests/unit/test_maps.py` | contradiction, map drift, rule with no cost note, lesson missing a field |
| `W5` | partial | `tests/unit/test_ctx_w5.py`, `tests/agent/test_ctx_w5_live.py` | owner 05a: the live half ran on Claude (pinned model) only; Codex has no shop hook, so "per agent and model" is not met |
| `W6` | deferred | none | owner 05b, `specs/later.md` |
| `W7` | built | `tests/unit/test_ctx_index.py::SealAndMetamorphicTests`, `tests/integration/test_ctx_seatbelt.py`, `tests/integration/test_crm_w7b.py`, `tests/integration/test_outreach_w7b.py`, `tests/unit/test_ctx_hook.py` | W7b is the metamorphic part; the seatbelt file is kernel-tier opt-in |
| `W8` | built | `tests/unit/test_newpiece.py` | local bare remote and a fake `gh`; real GitHub creation is owner-run |
| `W9` | deferred | none | owner 10, `specs/later.md` |
| `W10` | partial | `tests/unit/test_crm_board.py`, `tests/unit/test_crm_consent.py`, `tests/unit/test_crm_suppression_failsafe.py`, `tests/integration/test_crm_board_wiring.py`, `tests/integration/test_crm_review.py`, `tests/unit/test_erasure_runbook.py` | owner 08a: typed-field imports and the erasure tooling were removed (WP5, D1); only the runbook check remains for erasure |
| `W11` | built | `tests/unit/test_outreach_gate.py`, `tests/unit/test_outreach_sent.py`, `tests/unit/test_outreach_text.py`, `tests/unit/test_outreach_intake.py`, `tests/agent/test_outreach_wall.py` | the first `eng approve --sent` at a real terminal is owner-run |
| `W12` | built | `tests/integration/test_w12_two_operators.py`, `tests/integration/test_crm_two_operators.py`, `tests/integration/test_outreach_two_operators.py`, `tests/integration/test_prepush.py` | simulated: two identities on one machine, a local bare remote |
| `W13` | built | `tests/unit/test_budgets.py`, `tests/unit/test_router.py`, `tests/unit/test_agents_md.py`, `tests/integration/test_cli_skills.py` | |
| `W14` | built | `tests/unit/test_pin.py`, `tests/unit/test_wall_secmech.py` | planted edit, forged ref, symlink |
| `W15a` | deferred | none | owner 10, `specs/later.md` |
| `W15b` | deferred | none | owner 08b, `specs/later.md` |
| `W15c` | deferred | none | owner 09b, `specs/later.md` |
| `W16` | built | `tests/unit/test_approve_guard.py`, `tests/unit/test_policy_human_act_dirs.py`, `tests/unit/test_sentinel.py`, `tests/unit/test_author_layer.py`, `tests/unit/test_procs.py`, `tests/integration/test_w16_writedeny.py`, `tests/agent/test_w16_agent.py` | rules-tier parts are accident protection; the last two files run under `enforce: os` only; the positive path is owner-run |
| `W17` | built | `tests/agent/test_w17_skills_claude.py`, `tests/integration/test_codex_adapter_live.py::W17CodexTests`, `tests/unit/test_skillsgen.py` | the Codex half runs against the real binary with no model |
| `W18` | built | `tests/unit/test_policy_generate.py::W18Tests` | |
| `W19` | built | `tests/unit/test_rules_wall.py::BashRuleFormTests`, `tests/unit/test_rules_wall_r3.py`, `tests/agent/test_claude_wall.py::BashRuleTests` | a recursive `grep` naming no path is a recorded gap |
| `W20` | built | `tests/unit/test_launcher_proto.py`, `tests/integration/test_open_exec.py`, `tests/unit/test_prelaunch_launch.py` | the concurrency refusal is gone, so its test was inverted |
| `W21` | built | `tests/unit/test_rules_wall.py::EnforceSwitchTests`, `tests/unit/test_rules_wall.py::GoldenOsRendererTests`, `tests/golden/claude-os-settings.json` | |
| `W22` | built | `tests/unit/test_rules_wall.py::WebAndAllowTests`, `tests/unit/test_crm_profile.py`, `tests/unit/test_prelaunch_launch.py`, `tests/integration/test_launch_exec.py` | web by name in the settings; a live `WebFetch` was tried once, in a room |
| `W23` | built | `tests/unit/test_rules_wall.py::RoomReadScopeTests`, `tests/unit/test_ctx_index.py`, `tests/agent/test_claude_wall.py::RoomIsolationTests` | |
| `W24` | missing | none | owner 04b: the binary is deferred but the allowlist test the table asks for (allowed verbs run; `approve`, `open`, `new`, `admin` refused with `Next:`) does not exist |
| `W25` | partial | `tests/integration/test_open_phase.py::FramePromptTests`, `tests/unit/test_hook_settings.py` | owner 04b: the prompt carries only the room id and the phase word (no alias or path on argv) and the per-launch settings file is tested; the generated room `CLAUDE.md` and the `code <folder>` step have no code and no test; the extension itself is owner-run (`docs/checklists/CR-6.md`) |
| `W26a` | built | `tests/unit/test_gates.py::SeverityTests`, `tests/unit/test_roomgates.py::LateInformationTests` | |
| `W26b` | pending | `origin/spec/07b-options-prices:tests/unit/test_optionsgates.py::LateInformationTests`, `origin/spec/07b-options-prices:tests/unit/test_optionsgates.py::LateInfoUnitTests` | built in PR #68 (branch `spec/07b-options-prices`), awaiting merge; owner 07b |
| `W27` | superseded | `tests/unit/test_erasure_runbook.py`, `tests/unit/test_scan.py` | owner 08a: the raw-mail tooling was removed by WP5; the secret scan still blocks a mail with a token like any file |
| `T30` | built | `tests/unit/test_roomgates.py::GapTests`, `tests/unit/test_records_room.py::GapRecordTests`, `tests/unit/test_render.py::GapRenderTests` | |
| `T31a` | built | `tests/unit/test_records_room.py::MessageRecordTests`, `tests/unit/test_roomgates.py` | |
| `T31b` | pending | `spec/07c-trust:tests/unit/test_message_sent.py::OnlyApproveSentTests`, `spec/07c-trust:tests/unit/test_message_sent.py::FiguresUnitTests` | built on branch `spec/07c-trust` (local, in progress, no PR yet), awaiting a PR and merge; owner 07c |
| `T32` | pending | `spec/07c-trust:tests/unit/test_signoff.py::TwoSignatureTests`, `spec/07c-trust:tests/unit/test_signoff.py::StaleTests` | built on branch `spec/07c-trust` (local, in progress, no PR yet), awaiting a PR and merge; owner 07c |
| `T33` | pending | `spec/07c-trust:tests/unit/test_signoff.py`, `spec/07c-trust:tests/unit/test_trust_routing.py::ImplementRefusalTests` | built on branch `spec/07c-trust` (local, in progress, no PR yet), awaiting a PR and merge; owner 07c |
| `T34` | pending | `origin/spec/07b-options-prices:tests/unit/test_options_model.py::RatesTests`, `origin/spec/07b-options-prices:tests/unit/test_options_model.py::PricingHistoryTests`, `origin/spec/07b-options-prices:tests/unit/test_options_records.py::PricingEntryTests` | built in PR #68 (branch `spec/07b-options-prices`), awaiting merge; owner 07b |
| `T35` | deferred | none | owner 07f, `specs/later.md` |
| `T36` | deferred | none | owner 07g, `specs/later.md` |
| `T37` | deferred | none | owner 07e, `specs/later.md` |
| `T38` | deferred | none | owner 10, `specs/later.md` |
| `T39` | built | `tests/unit/test_scan_secret_files.py` | |
| `T40` | built | `tests/unit/test_backup.py` | the first real backup and restore is owner-run (`docs/checklists/07d.md`) |
| `T41` | built | `tests/unit/test_subprocessors.py` | |
| `T42` | built | `tests/unit/test_operator_docs.py` | the live run on the practice client is owner-run |
| `T43` | built | `tests/unit/test_rooms_registry.py`, `tests/unit/test_roomgates.py`, `tests/unit/test_render.py` | |
| `T44` | built | `tests/unit/test_wallinstall.py` | |

### Per-spec items

Items a spec's own Tests section names that carry no T or W id (the ids are in the table above). Every spec file has a row.

| Spec | Item | Status | Implemented by or owner |
|---|---|---|---|
| `00` | planted secret, forbidden filename, size budget, `AGENTS.md` block and limits, `CLAUDE.md` is `@AGENTS.md`, loader and validator, runner exit codes, `setup.sh` idempotent and refuses another account, `bw-push` refuses main, hook from a path with a space, `eng` wrapper with an empty `PATH` | built | `tests/unit/test_scan.py`, `tests/unit/test_agents_md.py`, `tests/unit/test_jsonload.py`, `tests/unit/test_schemacheck.py`, `tests/unit/test_runner.py`, `tests/unit/test_wrapper.py`, `tests/integration/test_setup_sh.py`, `tests/integration/test_bw_push.py`, `tests/integration/test_precommit_hook.py` |
| `01a` | each spike script is its own test with an expected outcome | built | `tests/unit/test_spike_flags.py`, `tests/unit/test_spike_harness.py`, `tests/unit/test_spike_injection.py`, `tests/unit/test_spike_process.py`, `tests/unit/test_spikes_hooks.py` (helpers only; the live spike outcomes are in `docs/spikes-summary.md`, not re-run by the suite) |
| `01b` | the Codex spikes, local part | built | `tests/unit/test_spike_codex_local.py`, `tests/integration/test_codex_local_live.py`, `tests/unit/test_checklist_01b.py` (the real-session items are owner-run) |
| `01c` | the checklist is the test | built | `tests/unit/test_checklist_01c.py` (`test_checklist_covers_items_1_to_6`, `test_checklist_every_item_has_steps_expected_result_consequence_and_owner_time`) |
| `01d` | questions state what they gate; every open item has a default | built | `tests/unit/test_decisions_docs.py` |
| `02a` | root session cannot write the control plane, both sealed-repo locations, planted `.claude/settings.json` refused | built | `tests/agent/test_claude_wall.py`, `tests/unit/test_canary.py`, `tests/unit/test_prelaunch_launch.py` |
| `02b` | W17, a Codex session loads the room's own `AGENTS.md`, generated files equal their templates | built | `tests/integration/test_codex_adapter_live.py`, `tests/unit/test_codex_room.py`, `tests/unit/test_controlfiles.py` |
| `02c` | probe set per agent, weakened policy flips an agent, a changed binary hash invalidates the result | superseded | `tests/unit/test_agentprobes.py`, `tests/integration/test_agentprobes_live.py::WeakenedWallTests` (WP6 replaced the harness) |
| `03` | W3, W4, W13, a lesson with an identifier, without a cost note, tags or failing case is rejected | built | `tests/unit/test_lessons.py`, `tests/unit/test_audit.py`, `tests/unit/test_contextmd.py`, `tests/unit/test_budgets.py` |
| `04a` | W26a, T5, T13a, T25, a human-act record written by a session is rejected | built | `tests/unit/test_records.py::HumanActTests`, `tests/unit/test_gates.py`, `tests/unit/test_status.py` |
| `04b` | a failing check still pushes to `wip/`, a leak blocks even wip; W20 re-run | built | `tests/integration/test_prepush.py`, `tests/integration/test_close.py` |
| `04b` | W24 command bridge allowlist | missing | owner 04b; W25 is partial and the signature item moved to 07c (pending); see the table above |
| `05a` | latency on a 3,000-card fixture; a free session cannot call another `eng` form | built | `tests/unit/test_ctx_perf.py`, `tests/unit/test_eng_verbs_policy.py`, `tests/integration/test_ctx_seatbelt.py` |
| `05a` | "a compaction resets the epoch" | superseded | removed with the ledger (WP4); nothing to test |
| `05b` | W6 three-child fixture, ids-only brief, lint | deferred | owner 05b, `specs/later.md` |
| `06` | wrong owner refused, typed confirmation, name collision, `split-piece` keeps files, `retire-piece` refuses without confirmation | built | `tests/unit/test_newpiece.py` |
| `07a` | a requirement without a quote fails G2; no `client-event` type; a new room's tree holds no generated name; T7 (secrets part), T17, T25, T27, T29, T30, T31a, W26a, W23 | built | `tests/unit/test_roomgates.py`, `tests/unit/test_records_room.py`, `tests/unit/test_roomnew.py`, `tests/unit/test_identifiers.py` (T7 client-name scan, T8, T12, T18, T20, T23, T29 are the rows marked partial or missing above) |
| `07b` | the nine items of its Tests section (T6a, T13b, T26, T28, W26b, T34, URL guard spellings, brand-only options, stale price) | pending | built in PR #68, awaiting merge: `origin/spec/07b-options-prices:tests/unit/test_optionsgates.py`, `origin/spec/07b-options-prices:tests/unit/test_snapurl.py`, `origin/spec/07b-options-prices:tests/unit/test_options_model.py` |
| `07c` | T6b, T10b, T11, T15 parts, T16 parts, T19, T24, T31b, T32, T33; a session cannot write an approval; a relabelled class is refused; a boilerplate conflict block fails G7 | pending | built on branch `spec/07c-trust` (local, no PR yet): `spec/07c-trust:tests/unit/test_signoff.py`, `spec/07c-trust:tests/unit/test_packagedoc.py`, `spec/07c-trust:tests/unit/test_attack.py` |
| `07d` | the six items (T22a, T40, T42, T39, T41, T43) | built | `tests/unit/test_delete_room_runbook.py`, `tests/unit/test_backup.py`, `tests/unit/test_operator_docs.py`, `tests/unit/test_scan_secret_files.py`, `tests/unit/test_subprocessors.py`, `tests/unit/test_rooms_registry.py` |
| `07e` | T27 on the PDF, T37, fail closed without Chrome | deferred | owner 07e, `specs/later.md` |
| `07f` | T35 | deferred | owner 07f, `specs/later.md` |
| `07g` | T36 | deferred | owner 07g, `specs/later.md` |
| `08a` | board derived, consent flag, overdue on the board, forged-record probe against `consent/`, `crm` allows web | built | `tests/unit/test_crm_board.py`, `tests/unit/test_crm_consent.py`, `tests/unit/test_crm_profile.py`, `tests/integration/test_crm_wall.py`, `tests/agent/test_crm_wall.py` |
| `08a` | "a client-domain thread is refused and routed" and typed-field imports | superseded | the import tooling was removed (WP5) |
| `08b` | door 2, conversion, derived-data inventory | deferred | owner 08b, `specs/later.md` |
| `09a` | volume guard, outbound link rules, fenced fixture page, forged-record probes against `send-log/` and `consent/`, `W1-B'` for `drafting` | built | `tests/unit/test_outreach_gate.py`, `tests/unit/test_outreach_text.py`, `tests/agent/test_outreach_wall.py`, `tests/unit/test_outreach_profile.py` |
| `09b` | door 3, reply import, unsubscribe stops drafts | deferred | owner 09b, `specs/later.md` |
| `10` | W9, W15a, T9, T6c, T21, T38 and the pruning and metrics items | deferred | owner 10, `specs/later.md` |
| `11` | T14b, T22, an onboarding drill by a new clone, version drift warns, a failing isolation preflight blocks | pending | built in PR #69, awaiting merge: `origin/spec/11-hardening-ops:tests/unit/test_deletion_drill.py`, `origin/spec/11-hardening-ops:tests/integration/test_onboarding_drill.py`, `origin/spec/11-hardening-ops:tests/unit/test_ops.py` (version drift); the preflight half already exists on main: `tests/integration/test_open.py::PreflightTests`, `tests/unit/test_prelaunch_launch.py` |
| `12` | the audit runs clean; every acceptance test is mapped; every spec has a Tests section; every finding has a change or a reason | partial | `tests/unit/test_audit.py::RealRepoTests`, `tests/unit/test_final_review_docs.py` (this map); owner 12: the disposition of the final review's findings is not yet written |

### Missing tests

Tests a spec promises and no file has. Group A is the real gaps: the owner spec is built or marked done. Tests whose owner spec is not merged are `pending`, not missing. No stub was written: a stub that fails by design would turn the unit tier red for work that is scheduled, and each is more than a few lines.

Group A (owner spec built or done), the real gaps:
- `T7` owner 07a: a real client-name scan at commit, merge and push (the stub is tested, the scan is not built).
- `T20` owner 07a: an enforcing `raw_policy` hook and its test.
- `W24` owner 04b: the command-bridge allowlist test (the binary is deferred, the allowlist is not tested).

Not missing any more, but not on main: 18 rows are `pending`. Their tests exist on an open PR or a branch and were read by class and file name only (they were not run for this map): 07b in PR #68 (`T6a`, `T13b`, `T26`, `T28`, `W26b`, `T34`), 11 in PR #69 (`T14b`, `T22`, plus the onboarding drill and version-drift tests) and 07c on the local branch `spec/07c-trust`, which has no PR yet (`T6b`, `T10b`, `T11`, `T15` two signatures, `T16` delegation, `T19`, `T24`, `T31b`, `T32`, `T33`). Re-map the rows to main paths after each merge.

Partial rows with a missing half (see the table): `T3`, `T8`, `T12`, `T18`, `T23`, `T29`, `W5`, `W10`, `W25`.

### Specs without a filled status block or Tests section

Every spec file has a Tests heading and a Status block heading (checked by `tests/unit/test_final_review_docs.py`). The status block of these still reads `(fill at the end)` or `Status: not started`, which is correct for work that has not been done: `01c` (built, owner-run, the block was never filled), `05b`, `07b`, `07c`, `07e`, `07f`, `07g`, `08b`, `09b`, `10`, `11`, `12`. Only `01c` is built and still lacks its block. (07b, 07c and 11 may fill theirs in their own PRs; this list is of main.)
