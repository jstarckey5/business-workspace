# Spec 01c: Owner-assisted interactive checklist
**Depends on:** 00. **Slice:** 1a. **`blocked: owner`** until the owner books time (D10). A building session cannot do these alone: it prepares a **throwaway prototype** and a recording form for each item, the **owner** performs them in a real terminal, and the session records the results. Items use **prototypes, not the later real verbs** (a throwaway `STATUS.md`, a stub skill, a prototype challenge script under `spikes/`, a hand-made settings profile in a throwaway config home), so this spec depends on nothing built after spec 00. Each owner-run result that concerns a later verb is **re-confirmed by the owner when that verb exists** (04b's and 07a's checklists).

## Goal
Settle the checks only a person at a real terminal can make.

## In scope (each ends in an ADR; the owner's time per item is estimated on the form)
1. Shift+Tab: can the cycle leave the strict mode (`dontAsk`)? If yes, what protects the allowlist (managed settings tier, or accept and document)?
2. The `/<phase>` first prompt in an interactive session with a stub skill; the model-invocable root skill list; playbooks not offered.
3. Compaction: with a throwaway `STATUS.md` and the `AGENTS.md` instruction, does a session re-read it; does the appended prompt survive (per the headless finding it does not after a resumed compaction).
4. Folder trust prompts; **whether project sandbox settings apply before folder trust** (decides whether plain starts get any protection; the design assumes none); editor-extension sessions (a supported front end for rooms since CR-6; the extension test itself is owner-run at the end of the build, `docs/checklists/CR-6.md`).
5. The **prototype** terminal challenge in a real terminal, and a deliberate attempt to defeat it from an agent session holding a pty (Claude and, if installed, Codex); optionally a Touch ID prototype for the human-presence factor (O-12). The owner confirms the finding of 01a item 10: the ancestry check alone is defeated; only the OS write-deny holds.
6. A hand-made settings profile with the per-launch and per-machine absolute denies: does it protect a plain agent started in a throwaway copy of `pieces/outreach`; and the optional user-level deny (the owner consents before anything in their own settings is touched; use a throwaway config home first). A separate-macOS-user experiment for sealed sessions (O-11) if the owner wants it.

(The first-document format and branding question, O-2, is asked once in 01d.)

## Deliverables
`docs/checklists/01c.md` with a recording form; the prototype scripts; ADRs for each item; consequences for dependent specs.

## Tests (write first)
The checklist itself is the test: `test_checklist_every_item_has_steps_expected_result_consequence_and_owner_time`; `test_checklist_covers_items_1_to_6`; each item has an explicit expected outcome on the form before the owner runs it.

## Done when
Every item has a recorded pass, fail or `deferred` with a reason and owner. **`deferred` is acceptable for items 1 to 4 and 6 only; item 5 must have a result before 04b is built.**

## Status block
(fill at the end)
