# Spec 01c: Owner-assisted interactive checklist
**Depends on:** 00. **Slice:** 1a. A building session cannot do these alone: it prepares a script and a recording form, the **owner** performs them in a real terminal, and the session records the results.

## Goal
Settle the checks only a person at a real terminal can make, with a script and recording form the building session prepares.

## In scope (each ends in an ADR)
1. Shift+Tab: can the cycle leave the strict mode (`dontAsk`)? If yes, what protects the allowlist (managed settings tier, or accept and document)?
2. The `/<phase>` first prompt in an interactive session; the model-invocable root skill list; playbooks not offered.
3. Compaction: does the `AGENTS.md` instruction make a session re-read `STATUS.md`; does the appended prompt survive (per the headless finding it does not after a resumed compaction).
4. Folder trust prompts; editor-extension sessions (documented as unsupported in sealed rooms).
5. The terminal challenge of `eng approve` in a real terminal; a deliberate attempt to defeat it from an agent session holding a pty (Claude and, if installed, Codex).
6. Whether the per-launch and per-machine absolute denies protect a plain agent started in `pieces/outreach`; and the optional user-level deny (the owner consents before anything in their own settings is touched; use a throwaway config home first).
7. The first client document: ask the owner for format and branding inputs (name, logo, colours) and record them; default HTML or Markdown now, branded PDF from a template in slice 1b.

## Deliverables
`docs/checklists/01c.md` with a recording form; ADRs for each item; consequences for dependent specs.

## Tests (write first)
The checklist itself is the test: each item has an explicit expected outcome on the form before the owner runs it.

## Done when
Every item has a recorded pass, fail or `deferred` with a reason and owner.

## Status block
(fill at the end)
