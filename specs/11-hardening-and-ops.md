# Spec 11: Hardening and operations
**Depends on:** slices 1 to 4 (07a to 10). **Slice:** 5.

## Goal
Make it safe to rely on: deletion, restore, version pinning, onboarding, the hard tier, and sharing. **Trimmed on 2026-11-18** (handoff WP0, DESIGN 0.9 and 11: nothing is built until a real need or an in-scope test cites it): the genuine delta over 07d is built; the rest is in `specs/later.md` with triggers (see the status block).

## Design references
Blueprint 3.7, 14 (all), 15 (T14b, T22); analysis 11.3, 11.5.

## In scope
(Trimmed 2026-11-18: the status block says which items were already built, which were built now and which are deferred to `specs/later.md`.)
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
**Status:** built (trimmed), awaiting the owner (`blocked: owner` for the owner-run part: `docs/checklists/11.md`). Branch `spec/11-hardening-ops`, one PR. Synthetic data only; nothing real was touched; no repository was shared; no collaborator was added.

**Diff of the In-scope list against what 07d and earlier already built:**
- Deletion runbooks: written in 07d and WP5 (no verb). Delta built: the drill (T22) and epoch recognition (T14b) as one test on a throwaway clone pair, `tests/unit/test_deletion_drill.py`, plus the one recognition command added to the runbook.
- Encrypted bundles and the restore drill: built in 07d (`eng backup`, T40 restore into a fresh directory passes validate; not re-built). Delta built: `eng status` shows "backup: last verified" (it did not; only doctor did, and it read a key `eng backup` never writes: `verified` against `last_verified`, so the backup line could never turn green after a real backup: fixed, with a test using the real writer).
- Version pinning: `setup.sh` already records absolute path, real path, sha256 and version; the launcher already refuses a changed agent binary (and Codex's exact build); doctor warned only for Python. Delta built: `registry/tool-versions.yaml` (tested ranges: Claude Code 2.1.287, Codex 0.169.0, Python 3.13), doctor warns when git, gh, jq, claude or codex changed since setup or a recorded version is outside its range (`bwlib/ops.py`), the update runbook `docs/runbooks/update-tools.md`.
- Weekly doctor and quarterly drills as reminders: built (`ops.lines` in `eng status`, three lines; `eng doctor` records its run; `eng drills [record deletion|review]` at a terminal; the restore drill is proven only by `eng backup restore`), `docs/runbooks/quarterly-drills.md`.
- Onboarding drill by a new clone: built as `tests/integration/test_onboarding_drill.py` (setup.sh clones three local remotes, doctor has no FAIL, status shows the practice room by opaque id, `eng open` on a pty starts the fake agent with the opaque id and no name). The week-one guide has a short VS Code extension note (the extension test is still owner-run, CR-6) and a weekly and quarterly note.
- A failing isolation preflight blocks: already built and tested (`test_open.py`: unpinned or changed control plane, planted `.claude`; `test_prelaunch_launch.py`: one-byte template edit, binary hash mismatch; the real-data gate). Nothing added; the per-launch behavioural self-test is deferred.

**Deferred (written in `specs/later.md`, each with a trigger):** `eng admin archive`, `migrate`, `adopt`; export copy and the VM or devcontainer tier (`storage: sibling-repo`); local-data purge per agent; the history-purge script, `registry/EPOCH`, tombstones and the pre-push refusal of purged SHAs (T14b as code: the test shows the runbook recognises a stale clone with one `git cat-file`); the per-launch behavioural isolation self-test.

**Owner-run (never faked):** sharing the repositories with the second operator (OWNER ONLY), his clone, `setup.sh`, doctor and first `eng open` on the practice client, recording the editor and agent versions, the first real quarterly drills, the deletion drill on a copy of the real clones with `git filter-repo`.

**Not verified:** the restore drill and backup on a real second location; a real second operator; the VS Code extension (CR-6); the deletion drill used `git filter-branch` because `git filter-repo` is not installed (the runbook names `filter-repo`, so its exact flags were not run); the version ranges are claims about the builds the facts were tested on, not re-tested here; the pty `eng open` step skips where a pty is unavailable.

**Adversarial self-review:** the reminder files were attacked with corrupt, oversized, symlinked, non-regular and future-dated content (a forged future date never silences a reminder); a symlinked state folder or file is never written through; `eng drills record` needs a terminal and a typed word and cannot record the restore drill; a malformed or missing range file warns and never passes silently; a tool whose file changed is reported once (Python by the older check, the rest by the new one); boundaries of every range are inclusive and tested; the deletion drill has a negative control (a rewrite that touches another room changes its tree id) and a control that the data is present before the purge.
