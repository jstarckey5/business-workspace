# Spec 07f: Clients piece, Implement (CR-14)
**Depends on:** 07c (the signed package and gate G8), 07a, 06 (`split-piece`). **Slice:** 3.

## Goal
Build what the signed package describes, tests first, **inside the client room** first; move the code to its own repository later. No build work starts before both developers have approved the package (IV-N5).

## Design references
DESIGN 2.1, 4.2, 8.1; `design/reference/clients-blueprint.md` (`delivery.yaml`, line 68 of the room tree in section 1); spec 06 (`split-piece`); spec 07c (G8).

## In scope
- **Start precondition.** `eng open <room> implement` and any build task refuse unless gate **G8 (build-ready)** holds: both developers' `sign` approvals on the package are CURRENT (this blocks, IV-N5); the client's approval email filed as a plain file (kind `client-approval`) only **warns** (CR-10, CR-13). A package signature that went STALE after a late input (CR-7) blocks until the package is re-signed.
- **`implement` playbook** (explicit-only): tasks derived from the signed package (each cites the requirement ids it satisfies, an owner and a person-confirmed due date), tests written first, the work kept in `<room>/build/` (code and tests). Hours are recorded as `actuals` for the retro (10).
- **Where the code lives (CR-14).** Inside the room (`build/`) first. Later, `eng admin split-piece` (spec 06, built) moves it to its own sealed repository with an opaque name; `storage: sibling-repo` at G0 is a later option, **not built here**. A `delivery` record points to the place: `{place: in-room | sibling-repo, path_or_remote: "<opaque>"}`.
- **A session in the Implement step** runs the room's rules (deny rules, hooks, review) and may run project commands such as a test runner. Which commands are allowed is an open question (`specs/NEXT.md` RP-2); the default is that the `implement` phase of the room profile auto-allows shell commands while every deny rule stays (other clients' rooms, credential stores, the control plane, human-act records).
- **History note.** `eng new` (G0) and `split-piece` print, and the room README states: the code lives in git history; **deleting a room or a repository does not erase that history** (erasure is spec 07d's runbook).
- **Handover.** Giving the code or a handover guide (07e, CR-19, optional) to the client is a person's act; no session pushes or sends it (IV-A6). The secrets scan stays on for `build/`.

## Out of scope
The support loop after delivery (07g); `storage: sibling-repo`; any deployment to the client's systems.

## Deliverables
The playbook, the G8 start check, the `delivery` record, the history notes, tests.

## Tests (write first)
**T35**: Implement is refused with only one signature, with a STALE signature (a requirement changed after signing) and with none; it opens with both CURRENT and warns, without blocking, when the client approval file is missing; a build task cites requirement ids that exist; a task of kind build without a recorded test path warns; a planted token in `build/` blocks the commit; `split-piece` of a room with `build/` preserves every file and prints the history note; a session cannot write an approval or send anything; **T33** and **T32** re-run for the start check.

## Done when
On the practice client, a signed package leads to a `build/` folder with tests first and a `delivery` record, and the same project moves to its own repository with `split-piece`.

## Unknowns and risks
Whether an Implement session needs more than the room profile allows (RP-2); the extension's behaviour with project deny rules (CR-6 test) matters here most, because a build session runs many commands.

## Status block
**Status: not started.** Added by the owner's design change CR-14 (2026-11-17).
