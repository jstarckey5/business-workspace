# Spec 11: Hardening and operations
**Depends on:** slices 1 to 4 (07a to 10). **Slice:** 5.

## Goal
Make it safe to rely on: deletion, restore, version pinning, onboarding, the hard tier, and sharing.

## Design references
Blueprint 3.7, 14 (all), 15 (T14b, T22); analysis 11.3, 11.5.

## In scope
- Deletion runbooks `docs/runbooks/delete-room.md` and `docs/runbooks/contact-erasure.md` (written in 07d; no `eng admin delete-room` verb, owner-approved 2026-11-18): the drill on a throwaway clone pair must show zero hits in all refs, both clones and the bundle; a script (epoch, tombstones, a pre-push check for purged SHAs, the freeze exception to `Approved-by`) is built only when a real failure cites it.
- Encrypted bundles to a second location with a restore drill; `status` shows last verified.
- Version pinning (absolute paths and sha256 per machine; tested range; the update runbook); a short note in the week-one guide on running rooms in the VS Code extension (a supported front end since CR-6; the extension test is owner-run, `docs/checklists/CR-6.md`).
- Export copy and the VM or devcontainer tier for sensitive rooms; local-data purge per agent.
- Onboarding drill for a new person; quarterly drills reminded in `status`; weekly doctor.
- `eng admin archive`, `migrate`, `adopt`; `EPOCH` and tombstone checks; history purge for CRM erasure (an epoch, a fresh clone and the cross-piece sweep); the weekly and quarterly reminders in `status`.
- Share the repositories with the second operator's account (only on the owner's instruction) and verify his clone, `setup.sh`, doctor and a first `eng open` on the practice client.

## Tests (write first)
T14b, T22, a restore into a fresh directory passes validate, an onboarding drill by a new clone completes, version drift warns, a failing isolation preflight blocks.

## Done when
The drills pass on a spare clone; both operators have used the system; the editor and agent versions are pinned and recorded.

## Status block
(fill at the end)
