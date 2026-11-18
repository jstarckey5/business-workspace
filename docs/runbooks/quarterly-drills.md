# Runbook: the quarterly drills and the weekly rituals

Status: written for spec 11 (trimmed), 2026-11-18. There is no scheduler: `eng status` shows three reminder lines and `eng drills` says what is due and how. A reminder blocks nothing. Safety rituals are exempt from "delete rituals nobody performs": they become reminders.

## Weekly (about 15 minutes, while real client work exists)
1. `./machinery/bin/eng doctor` on each machine (it records its own run; `eng status` says when the next is due). A FAIL is fixed, not skipped.
2. `./machinery/bin/eng backup create --to "<second location>"`, then `eng backup verify "<generation folder>"` (`docs/runbooks/backup-and-restore.md`). `eng status` shows "backup: last verified".
3. `./machinery/bin/eng audit` (the maintenance reminder).
4. `git fsck` in the main repo and each piece, and a look at the launcher refusals `eng doctor` lists.

## Quarterly: three drills (`./machinery/bin/eng drills` shows the dates)
1. **Restore.** `eng backup restore "<generation folder>" --into "<new empty folder>"` (backup runbook). The command itself records the date; delete the restored folder afterwards, it holds client material in clear.
2. **Deletion rehearsal.** `./machinery/bin/eng test -k deletion_drill` runs the whole procedure of `docs/runbooks/delete-room.md` on a throwaway pair of synthetic clones (zero hits in every ref, both fresh clones and a bundle; a clone from before the purge recognised by the epoch). Read the runbook while it runs. Then record it: `eng drills record deletion` (at a terminal; you type the word `deletion`). The same drill on the real clones is not part of the quarterly rhythm; it is the first real deletion.
3. **Review.** List the collaborators on each of the four repositories (`gh api repos/<owner>/<repo>/collaborators --jq '.[].login'` with `GH_CONFIG_DIR` set), compare with `expected_collaborators` in the tools file, rotate the GitHub token if it is old, and look at the editor extension's permissions. Then `eng drills record review`.

## When a drill fails
A failed drill is a finding: write it in `specs/NEXT.md`, fix the cause, run the drill again. Do not record a drill that did not pass. `eng drills record` only records what you typed; it proves nothing, which is why the restore drill is proven by the restore command and not by a record.

Next: `./machinery/bin/eng drills`
