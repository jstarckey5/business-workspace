# Handoff: lighten the workspace (DRAFT 1, 2026-11-18)

Status: **owner decisions D1 to D4 approved 2026-11-18 (all defaults); D5 (Jake's approval of the `AGENTS.md` invariant edits) is still pending.** Nothing in this file has been implemented. The dependency findings in section 2 come from reading the import graph and call sites (`ast` walk plus grep); no test was run and no code was changed to produce them.

## 1. What we are trying to build (read this first)

Business Workspace has two layers.

| Layer | What it is for | State today |
|---|---|---|
| **Behavior** | Makes the agents work and pull context better: standing orders in `AGENTS.md`, lenses, one-line lessons, playbooks for the client process, the context shop (`ctx` plus the prompt hook). | Thin. Spec 03 is a skeleton, 05a is in progress, 05b and 10 are not started. |
| **Enforcement** | Keeps client A's information away from client B's session, keeps human-only records human, protects the rules themselves. | Most of the 16.5k lines of `machinery/` and most of the specs. |

The owner's judgment (2026-11-18): the build put too much machinery into enforcement for what is mostly a behavioral construct. The behavior layer is the point of the product, and it only works when it is *delivered* (a lesson stored as an id was followed 0 of 6 times, the same lesson injected into the prompt 6 of 6: DESIGN 3.2). So the goal of this work is:

1. Keep the delivery machinery small and good: `ctx`, the prompt hook, lesson injection, playbooks.
2. Keep enforcement at what it honestly is (DESIGN 2.4, 2.6): a folder per client, deny rules on other clients' folders, the commit scan, draft-only outbound items, Jake's review. It catches accidents. It does not stop a session that a web page has tricked, and the design already says so.
3. Stop building and stop carrying anything whose only purpose is to resist a tricked session, unless it is still earning its keep (section 2 corrects an earlier over-broad cut list).
4. **Codex must work the same way Claude does** (owner decision, 2026-11-18). An earlier draft proposed cutting Codex; that is withdrawn. See WP6.

Principle from DESIGN 0.9 and 11: nothing is added back until a real failure cites it.

Read first: `PLAN.md`, `design/DESIGN.md` (all of it), `specs/00-index.md`, `specs/NEXT.md` (RP-1), `docs/decisions.md` section 8, `docs/checklists/01b.md`.

## 2. Corrections from the dependency check (these change the plan)

An earlier cut list was written before anyone traced the wiring. Several items were wrong. Do not work from the earlier list.

| Earlier claim | What the code shows | Consequence |
|---|---|---|
| "The OS sandbox switch (`enforce: os`) is already off by default; delete its code." | The switch **does not exist in code**. `claude_adapter.build_settings` emits `sandbox.enabled = True` with `denyRead` / `denyWrite`; that **is** the only Claude wall today. CR-1, CR-2 and CR-20 are "to rework" in `specs/00-index.md` and the rules-only generator has not been written. | This is a **rework** (WP1), not a deletion. Do not delete the sandbox renderer. |
| "Cut Codex." | Withdrawn by the owner. Also: Codex has no deny-rule syntax; its only wall is its own filesystem permission profile (`codex_adapter.build_permissions`), which is OS-enforced. | The neutral `Wall` in `policy.py` and both renderers stay. WP6 makes Codex a peer. |
| "Replace the pin file with a git-clean check." | `pin.py` is used by `approve.py` (`repin`) and `launch.py` (`verify`), and `repin` is a **test fixture helper in 8 test files** (`tests/openfix.py`, `tests/agent/helpers.py`, others). Under rules-only enforcement the pin is the control-plane protection that still holds (DESIGN 2.5). | **Keep `pin.py`.** |
| "`tmpguard.py` is dead (imported by nothing)." | Wrong. `launch.py` imports it and calls `purge_if_dirty` / `mark_dirty` in `exec_plan` (lines 283 to 287). My first grep missed the multi-line import. | Not dead. Re-evaluate inside WP1; default **keep**. |
| "Delete `sessions.py`." | The file does two jobs: (a) the concurrency refusal (`ConflictError`, `check_conflict`, `locked`), which CR-1 removed, and (b) the **unclosed-session registry** (`register`, `live`, `unclosed`, `clear_unclosed`, `start_of`, `ps_table`) used by `close.py`, `launcher.py`, `doctor.py` and `ctxhook.py`. | Remove only (a) (WP2). |
| "Cut sentinel, procs, tty checks." | `sentinel.py` is called from `approve.py`, `roomnew.py`, `cli.py`; `procs.py` from `approve.py`, `ctxhook.py`, `doctor.py`, `roomnew.py`; `terminal.py` from six modules (it provides the typed confirmation, which stays). 1,497 lines of tests touch the wall, sentinel, procs and terminal group. | **Not cut now.** They are meaningful only while the OS path exists. Decide after WP1 and WP6 (section 5, decision D3). |
| "This removes a quarter to a third of the code." | The safe deletions (WP3 to WP5) are about 1,800 lines of code and about 3,000 lines of tests (roughly 11% and 10%). The larger saving is **not building** the deferred specs (section 4), not deleting what exists. | Expect a modest deletion and a large avoided cost. |

## 3. Work packages

Order: WP0, then WP1 and WP2 (same branch is fine), WP3, WP4, WP5 (blocked on D1), WP6 (partly blocked on the owner), WP7 (optional), WP8 throughout.

Every WP follows the repo rules: tests first, run `./machinery/bin/eng test` before every commit, one branch and PR per WP into `main`, push only through `machinery/bin/bw-push`, synthetic data only, control-plane changes on an admin branch that Jake approves (PLAN section 3, AGENTS.md "Working rules").

### WP0. Freeze and baseline
- Do not resume the five stopped authors' worktrees (04b review fixes, 07a, wall-and-scan fixes, 09a, 02c) until their scope is re-read against this document. Merge or close the open PRs #35 to #39 on their own merits first.
- Record the baseline: run `./machinery/bin/eng test` and `eng audit`, write the pass counts into the PR description. (Not run when this draft was written.)
- Add `specs/later.md` listing the deferred items (section 4). Mark them in `specs/00-index.md` as `deferred`, not `not started`.
- Acceptance: baseline recorded; deferred list committed.

### WP1. Rules-only Claude generator (CR-1, CR-2, CR-20): the one real rework
This is already specified in `specs/NEXT.md` RP-1 and DESIGN draft 7 (2.3, 2.4, 14). Do it as specified; this section only fixes the shape.
- Add a rules renderer beside the sandbox renderer in `claude_adapter.py`: under `enforce: rules` (the default) emit `permissions.deny` (`Read`, `Edit`, `Bash` rules, absolute and quoted paths, the `Bash("<abs path>":*)` form) and hooks, with **no** `sandbox` key. Under `enforce: os` keep today's output byte for byte (golden file).
- `policy.py` keeps one `Wall` and one deny list (W18). Add the `enforce` field to `policy.schema.json` and the per-profile YAML; a per-machine setting may raise a profile to `os` and may not lower one.
- Policy changes: `brain/policy/*.yaml` set `web: "yes"` for every profile but `admin` (room, crm, drafting currently say `none`); a room's reads become its own room, the open brain and the open pieces, with other rooms, the registry and rates files denied (CR-2). Rewrite the `description` strings that say "unreadable at the OS layer".
- Remove the sealed-versus-web refusal (see WP2).
- Update the doctor checks and `ctxindex.py` (the room index also holds open, CRM and outreach cards; other rooms absent; W7b/W23).
- Tests to add or rescope: W21, W22, W23 (DESIGN 12). Rescope W1, W2, W7b, W16, W19, W20 to what deny rules and hooks catch. The kernel versions run only under `enforce: os`.
- Acceptance: with default settings a generated room settings file has no `sandbox` key and its deny list blocks another room by every known spelling; with `enforce: os` the output equals the golden file; full suite green.
- Owner-run: the VS Code extension test (`docs/checklists/CR-6.md`) decides whether the extension honours project deny rules. If it does not, **stop and report** (DESIGN 2.3).

### WP2. Remove the concurrency refusal, keep the unclosed registry
- Delete `ConflictError`, `check_conflict` and `locked` (if nothing else needs the lock) from `sessions.py`; remove the two call sites in `launch.py` (`build_plan` line about 235, `exec_plan` lines about 299 to 302) and the `ConflictError` handling in `close.py` and `launcher.py`.
- Keep `register`, `live`, `unclosed`, `clear_unclosed`, `start_of`, `ps_table`.
- Tests: update `test_prelaunch_launch.py`, `test_codex_launch.py`, `test_handoff_sessions.py`, `test_launch_exec.py`; delete only the conflict cases.
- Decide about `tmpguard` here: it purges Claude's temp directory when a sealed or B' session was followed by a web-capable one. Because every profile is now web-capable, check whether the rule still protects against leftover data between sessions. Default: keep. Write the decision in the PR.
- Acceptance: no reference to the conflict refusal remains in code, specs or `AGENTS.md`; unclosed-session handoff still works.

### WP3. Remove the paperwork self-audit
- Delete `delta.py`, `specs_check.py`, `coldreview.py`, `machinery/audit/delta-checks.json`, and their tests (`test_delta_table.py`, `test_specs_check.py`, `test_coldreview_git.py`, about 480 lines).
- Edit `audit.py`: remove `"specs"` and `"delta-table"` from `CHECKS` (line 18) and the two calls (lines 139 to 140). Keep `budgets`, `lessons`, `contradictions`, `names`, `generated-files`.
- Edit `cli.py`: remove the cold-review command (around line 486) and the `coldreview` import.
- Docs: fold `design/DESIGN.md` section 14 and the `design/reference/` override layer into one current design (DESIGN draft 8). Delete W4 from section 12 and `specs/TESTS.md`.
- Keep `budgets.py`: the `AGENTS.md` size limit (120 lines, 9,000 characters) is the part of this group that earns its keep.
- Acceptance: `eng audit` passes with the reduced check list; no dangling reference to the delta table.

### WP4. Remove the context-shop ledger and epoch dedupe
- Delete `ctxledger.py` and `tests/unit/test_ctx_ledger.py`. Edit `ctxhook.py` (lines about 128 to 184): the hook adds a capped basket on every prompt; no per-epoch dedupe and no metric file. Keep `must_know` and lessons behavior as is (they were never deduped).
- Delete `machinery/hooks/session_start.py` and the `SessionStart` entry in `claude_adapter.HOOK_EVENTS`; update `hooks_problems`, `tests/unit/test_hook_settings.py`, `docs/hooks.md`.
- Edit `test_ctx_hook.py` and `test_ctx_perf.py` (remove ledger cases).
- Cost accepted: a long session may see the same basket text more than once. The cap per prompt (DESIGN 6.1) bounds it. Spec 05b (subagents and metrics) is deferred, so nothing else needs the ledger.
- Acceptance: the hook output for a first prompt is unchanged; W5 still passes; suite green.

### WP5. CRM erasure and mail import (blocked on D1)
Remove: `tombstone.py`, `crmerase.py`, `crmimport.py` and their tests (`test_tombstone.py`, `test_tombstone_policy.py`, `test_crm_erase.py`, `test_crm_erase_rerun.py`, `test_crm_import.py`, `test_crm_import_hardening.py`, `test_crm_tombstone_match.py`, `test_crm_intake_cli.py`; about 2,200 lines with `test_crm_review.py` and `test_checklist_08a.py` edited).
Rewire (these are the hidden dependencies):
- `approve.py` (line about 617): drop `eng admin erase-contact` and the `crmerase` import.
- `cli.py` (lines about 322 to 324): drop the CRM intake forms (`--eml`, `--ics`, `--mark-client`) that call `crmimport.run`. Raw mail now enters as a data-labelled file (CR-4b); that path stays.
- `crm.py`: remove the tombstone consult (`_tombstone_entries`, the `tomb` argument, the `tombstones` totals in the board and `consent_report`, lines about 165 to 232) and every caller passing `tomb=` (`cli.py` lines about 277 and 310, `crm.default_tomb`).
- `policy.py`: `brain/tombstones` in `EXTRA_WRITE_DENY` and the `brain/tombstones` folder; `status`, `doctor` and board text that mention foreign tombstones.
- **Keep** the `consent/` store and its unsubscribe and do-not-contact entries (a legal duty for outreach, DESIGN 2.6).
- Replace with `docs/runbooks/contact-erasure.md`: manual steps, including the history-purge step and the reference sweep. Change the 07d real-data gate from "run the erasure drill" to "the runbook exists and counsel has seen it (O-4)".
- Acceptance: no contact exists that the removed code would have been needed for; `eng doctor` and `eng status` no longer report tombstones; consent tests still pass.

### WP6. Codex parity (replaces the withdrawn cut)
Definition of parity: for every profile Claude supports, Codex gets the same standing orders, the same skills and playbooks, the same context-shop basket and lessons at prompt time, the same launcher (`eng open --agent codex`), the same status and close flow, and the same two-developer review. Differences that remain must be listed, not hidden.
1. **Make the Codex adapter follow the design changes.** `codex_adapter.py` still assumes the old policy: `OPEN_PROFILES` includes `research` (WP7), `build_config` sets `web_search = "disabled"` when `wall.web == "none"` (lines about 233 and 256), and `check_profile` refuses `room` outright (lines 124 to 126). After WP1 every profile except `admin` has web, so Codex must stop disabling it.
2. **Re-scope the sealed-room conditions to what rules and hooks can show.** DESIGN section 5 already says spec 02c does this. Replace `OPEN_PIECES_ONLY_REASONS` with a list of probes that can pass: the filesystem deny blocks another room by every spelling, the human-act paths are not writable, the hooks fire, the skill list is the expected one, zero connectors. The read fence (T29) is the only item with no evidence of a Codex mechanism; if a Codex `PostToolUse` hook cannot rewrite a tool result, record that as a **named, accepted gap** (as the design does for the Claude fence outside the room) rather than as a permanent block, and let the owner decide (D2).
3. **Hooks and lesson injection.** The Claude path is a `UserPromptSubmit` hook that adds the basket and injects lessons. Codex has the same event in the binary (`docs/spikes-summary-codex.md` cx12), but it has not been seen firing in a real session. If it passes checklist item 1, wire `ctxhook` to it. If not, fall back to the generated per-session instruction file (DESIGN 3.2). Either way the basket and lessons reach the model, and a test proves it per agent (W5, W9).
4. **Generated control files.** `skillsgen.py` already writes per-agent skills and `controlfiles.py` writes the per-piece `AGENTS.md`. Keep. Extend the W17 test so the Codex-visible skill list equals the expected one after WP1 to WP5.
5. **Lift the room refusal** in `check_profile` only when step 2's probes pass on the pinned build (`codex-cli 0.169.0` or its successor, recorded with a sha256).
- **Owner-run blocker:** `docs/checklists/01b.md` (about 20 items; item 1 is the hook and fence check). It needs a real Codex session on the owner's login and is the only way to turn the `[V-local]` facts into real-session facts. Until it is run, WP6 can finish steps 1, 2 (design), 4, and the code for 3, but not step 5.
- Known differences to document, not fix: Codex cannot remove its subagent spawn tools (DESIGN 5), so no sealed-room fan-out on Codex. Codex's room wall is the OS-enforced filesystem profile, which is **stronger** than Claude's rules-only room after WP1. Decide whether to keep that asymmetry (D4).
- Acceptance: a Codex room launch produces a config that denies another room, no `web_search` disabling, hooks or the fallback file in place; `tests/unit/test_codex_adapter.py`, `test_codex_launch.py` and `test_codex_exec.py` updated; the conformance report lists the remaining gaps in plain words.

### WP7. Optional: fewer profiles
After WP1 the profiles `free`, `crm`, `drafting` differ only in folder and B' paths. Drop `research` (its own YAML says it is hygiene only; 16 code references) and, if the tests allow, collapse the rest to `open`, `room`, `admin`. Skip this WP if it causes test churn out of proportion to the saving; the saving is small.

### WP8. Documents and invariants (continuous)
- `design/DESIGN.md` to draft 8: one current text, no override table, no stale sandbox claims, Codex as a peer, deferred items moved out.
- `specs/00-index.md`: statuses; `specs/NEXT.md`: close or move resolved items to `docs/decisions.md`.
- `AGENTS.md` invariants IV-A1, IV-A11, IV-N1, IV-N2, IV-N5, IV-N10 are changed by the owner's CR items. **These edits wait for Jake's approval; the implementer does not edit `AGENTS.md` alone** (AGENTS.md control-plane rule). After any change to `AGENTS.md`, `brain/policy`, `brain/skills`, or `registry/pieces.yaml`, run `eng brain skills --write` and commit the regenerated `machinery/templates/forbidden-allow.json` (NEXT N-6d), then `eng repin`.

## 4. Deferred: not building (take out of the plan)
Specs 07f (Implement), 07g (Support loop), 10 (learning metrics, ablation, `tested_on` expiry), 05b (subagent shop and metrics), 08b (door 2, prospect conversion), 09b (door 3, pricing relay), 07e (branded PDF; HTML or Markdown first), the VS Code prefilled-prompt URL (CR-6; keep `code <folder>` and the generated per-room settings and `CLAUDE.md`), the command-bridge binary (CR-18; a permission allowlist for `eng status`, `close` and `intake` by absolute path does the job), the handover guide (CR-19), O-11 and O-12. Implement and Support loop become markdown playbooks only after one real client has gone through the process.

## 5. Decisions (D1 to D4 APPROVED by the owner on 2026-11-18; D5 pending Jake)
- **D1 Erasure.** May WP5 replace the tombstone and erasure tooling with a runbook until the first real contact? (Counsel, O-4, still needs to see the runbook.) Default: yes.
- **D2 Codex read fence.** If no Codex hook can rewrite tool output, is "no fence, named gap" acceptable for Codex rooms? Default: yes, since the Claude room's own fence is a data label and not a boundary (DESIGN 2.4).
- **D3 Sandbox path.** After WP1 and WP6, delete `enforce: os` for Claude (and with it sentinel, procs, seatbelt tests) or keep it opt-in? Default: keep until a measured reason to remove it, because Codex still uses an OS-enforced profile and the tests share fixtures.
- **D4 Room strength asymmetry.** Keep Codex's OS-enforced room wall stronger than Claude's rules-only one, or equalize? Default: keep.
- **D5** Jake's approval of the `AGENTS.md` invariant edits (WP8).

## 6. What is not changing
`pin.py` and `eng admin repin`; the typed-confirmation prompt (`terminal.py`); `sentinel.py`, `procs.py` and the seatbelt and wall tests (until D3); `scan.py` and the commit scan; `consent/`; `ctx`, its index, fence and hook; the router, index and `new-piece` skills and the client playbooks; the lenses, lessons skeleton, memory and maps; `bw-push`; `AGENTS.md` and its two standing orders; two-developer sign-off on the package.

## 7. Verified and not verified
- **Done:** an `ast` import graph over `machinery/` and `tests/` for 18 candidate modules; call-site reads of `launch.py`, `ctxhook.py`, `audit.py`, `cli.py`, `crm.py`, `approve.py`, `claude_adapter.py`, `codex_adapter.py` (header, constants, `check_profile`), `sessions.py` (definitions only); a full read of `DESIGN.md` and `specs/00-index.md`; a read of the head of `docs/checklists/01b.md`.
- **Not done:** no test run, no code change; line counts for savings are estimates; the full bodies of `policy.py`, `launch.py`, `crm.py`, `ctxhook.py` and the other modules were not read; the individual specs 01 to 12 were not read; the Codex `web_search` setting for a non-disabled web was not checked against Codex's documentation; no `tests/` file other than by name and import was inspected, so there may be test fixtures that depend on the removed code in ways the graph misses (grep each deleted name across `tests/`, `docs/` and `specs/` before deleting).

Next: `./machinery/bin/eng test`
