# Runbook: encrypted backup and the restore test

Status: written for the real-data gate (spec 07d), 2026-11-18. The commands are built and tested on synthetic repositories (`tests/unit/test_backup.py`); the first real backup to a real second location and the restore test on the owner's machine are **owner-run** (`docs/checklists/07d.md`). Spec 11 re-runs the drill on a schedule.

## What it does
`eng backup create --to <folder>` makes one **generation**: a new folder `bw-backup-<UTC time>` in your **second location** (an external drive, another machine's share, a cloud-synced folder: somewhere that is not this computer and not inside any repository) holding one encrypted file per repository (the main repo and every cloned piece, the sealed clients repo included) and a `manifest.json`. A generation holds every branch and tag of every repository and is never overwritten.

## The passphrase
You type it at the terminal, twice, every time you create, verify or restore. It is **never stored, never kept in a file, never on a command line and never in the environment**: there is no way to give it any other way, so a session cannot run a backup (no terminal) and it cannot appear in a shell history. Use a long phrase of several words (12 characters is the enforced minimum, not the advice). Keep it in your password manager and give it to the second operator in person. **A lost or forgotten passphrase means the backups cannot be opened: there is no way to recover them.**

## Make a backup
```
./machinery/bin/eng backup create --to "/Volumes/Backups/business-workspace"
./machinery/bin/eng backup verify "/Volumes/Backups/business-workspace/bw-backup-20261118T101500Z"
```
`create` refuses a folder inside any repository, a missing or unwritable folder, a repository with no commit, and a weak passphrase, and it removes a half-written generation. Run `verify` straight after: it checks the HMAC of every file and of the manifest **before** decrypting anything (a wrong passphrase, a changed byte, a missing, truncated or swapped file and an edited manifest are all refused), then decrypts each file and checks it is a valid git bundle. A copy nobody has restored is only a hope: do the restore test too.

## The restore test
```
./machinery/bin/eng backup restore "<generation folder>" --into "$HOME/restore-test"
```
`--into` must be a new or empty folder, not inside the generation or any live repository. Each repository is rebuilt with all its branches and tags (no remote is set). The restore test then runs `git fsck --full` on every restored repository and validates the records of every container inside it (the same integrity check the launcher uses). A problem is printed by repository and the command exits non-zero. The plain bundle exists only in a private hidden folder for the moment one repository is rebuilt and is deleted at once. Delete the restore folder when you are done: it holds client material in clear.

`eng backup` keeps dates only in `~/.local/state/business-workspace/backup.json` (last backup, last verify, last restore test), so that `status` can show how old your last proof is (spec 11).

## When
Before the first real client, then weekly while real client work exists, and always after a deletion or erasure (below). Keep at least two generations in two different places; the second operator holds the passphrase too.

## After a deletion or an erasure
A backup keeps what was deleted. After `docs/runbooks/delete-room.md` or `docs/runbooks/contact-erasure.md`: delete the affected generations, or write down the date each ages out and treat that as the residue date; then make a new generation from the purged repositories and run `verify` and the restore test.

## What this does not protect against
- A weak or shared-by-chat passphrase, or someone who holds both a copy and the passphrase.
- Deleted data that lives on in an old generation (above).
- A second location that fails: encryption protects what a reader sees, not that the place keeps the files. Two places, and a restore test.
- Files outside the repositories: the per-machine configuration, the agents' own histories and your mailbox are not in a generation.
- Tampering that also knows the passphrase: the checks prove the files are what the passphrase holder made, nothing more.

## Owner-run first time
`docs/checklists/07d.md` lists the first real backup, the verify and the restore test with the exact commands and what to write down.
