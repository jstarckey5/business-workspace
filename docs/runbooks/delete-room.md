# Runbook: delete one client room (manual, until a script is worth building)

Status: written 2026-11-18 under the owner-approved scope decision for spec 07d (the same treatment as contact erasure, handoff decision D1: nothing is built until a real failure cites it). It **replaces** the planned `eng admin delete-room` verb with its epoch and tombstone checks. `eng admin delete-room` now refuses and points here. Counsel (O-4) has not read this yet.

Who: two people, one of whom does the work at a terminal **outside any agent session**. The client's name and every address or domain that is unique to the client are typed only at that terminal: never paste them into an agent session, a commit message, a ticket or a chat. The sealed repo is the only place a name may live; nothing in the main repo, the CRM or the outreach piece should hold one, and this runbook checks that.

**Removing files is not deletion.** Git history, the other operator's clone, GitHub (including pull-request refs and forks), derived cards, boards and status files, handoffs, indexes, agent transcripts, caches and backups keep the data. A `git rm` and a commit change none of that. Everything below exists because of that.

## 0. Before you start
1. Write down the room id (`rm_xxxx`, from the sealed repo's `registry/rooms/`). At the terminal only, write down the client's name, every alias, every domain and every person's name that is unique to the engagement. These are your **search strings**. Keep them in a scratch file outside every repository and delete it at step 9.
2. Decide with the other person what is being asked: delete everything, or delete and keep a minimal record that a room existed (the opaque id, the date, who did it). Whether any record may be kept is a question for counsel (O-4); until it is answered keep only the line in step 8.
3. **Freeze.** Both operators close their sessions (`eng close`) and stop work in the sealed repo. Nothing may be pushed to `bw-clients` while the purge runs. Say it in writing to the other person.
4. Check the account: `gh api user --jq .login` must print the repository owner. Every push below goes through a person at a terminal, never through a session.

## 1. Export first, if the client is owed a copy
If the engagement letter promises a copy of the deliverables, make it now from the room's `deliverables/` folder, by hand, and send it in a draft a person sends. Nothing else leaves the room.

## 2. Remove the room from the working tree (sealed repo)
In the sealed repo (`pieces/clients`), remove the room folder `<room id>/` and the registry file `registry/rooms/<room id>.yaml` (the registry entry holds the name, the domains and the contract and letter references: it is the one place a name lives). Remove the room's line from any index file that lists rooms. Commit on a branch named `wip/<person>/delete-<room id>`; do not push yet.

## 3. Reference sweep (find what you did not know about)
Search every working tree and every derived view for each search string and for the room id, at a terminal, with a tool that does not echo the match into an agent session: `git grep -n -I -e "<string>"` in the main repo and in each piece, plus `grep -rIl` over the working folders (git does not search gitignored files).
- the main repo: `brain/` (lessons, memory, maps, facts, the change-impact matrix), `docs/` (`decisions.md`, handoffs, reviews), `specs/`, `registry/`, `CONTEXT.md`;
- the CRM and the outreach piece (a client may appear in a contact note, a draft or a research brief), and any other open piece;
- derived files, which are gitignored and easy to forget: `.derived/` in every piece and room (board pages, card indexes, the context index), `STATUS.md`, handoff files. Rebuild the ones you keep after the removal (`./machinery/bin/eng index build <folder>`, then `./machinery/bin/eng status`);
- anything found that holds a string is either removed, redacted or written down as residue in step 8. The **room id** may stay in the main repo (it is opaque by design, DESIGN 2.1) unless counsel says otherwise.

## 4. History purge (the step a script could not do)
Do this on a **fresh mirror clone**, never in a working clone.
1. `git clone --mirror <remote> <scratch folder>` for the sealed repo, and for any other repo where step 3 found a hit.
2. Rewrite history with `git filter-repo` (not part of this workspace: install it first and read its manual): remove the room path and the registry file (`--invert-paths --path <room id>/ --path registry/rooms/<room id>.yaml`), and replace any string left inside other files (`--replace-text <expressions file>`, kept outside every repository). Remove the room's `wip/` and `review/` branches by name.
3. Record the **epoch**: write down the date and the list of purged commit SHAs (the old tips of every rewritten branch). These are what a clone made before the purge still holds; step 8 records them.
4. Prove it: `git log --all --oneline -S"<string>"` and `git grep -I -e "<string>" $(git rev-list --all)` find nothing for every search string and for the room path.
5. Force-push the rewritten history. This is outward and hard to reverse: the two people agree first, and it is done by a person at a terminal, not by a session. (`machinery/bin/bw-push` has no force option and never pushes `main`, by design, so this step is done by hand.) Delete the `wip/` and `review/` refs on the remote.
6. GitHub keeps old commits reachable by hash and through pull-request refs until it collects them: close or delete pull requests that touched the room, delete forks, and ask GitHub support to purge cached views and unreachable objects. Say in the record (step 8) which of these you did.

## 5. Every other copy
- **The other operator: a fresh clone, never a merge.** The second operator deletes their clone of each purged repo and clones again, then copies back only files that are still wanted, by path. A `pull` or a merge is not enough: their old objects still hold the data and a merge can bring the deleted text back. Same for any scratch clone and any worktree under `.claude/worktrees/`.
- **Local objects.** In each remaining clone: `git reflog expire --expire=now --all`, then `git gc --prune=now`.
- **Local agent data.** Each operator's agent tools keep session transcripts, history and caches on their own machine, keyed by the exact folder path: the Claude project history for the room folder (`claude --help` names the purge command of the installed build; blueprint 14.2 names `claude project purge <path>`), and any Codex history under a per-launch config home in the state directory. Delete the sessions that held the room, or record them as residue. Do this by hand: no session edits them.
- **Backups.** The encrypted backup bundles (`docs/runbooks/backup-and-restore.md`) hold the old history: delete the affected generations, or write down the date each ages out and treat that date as the residue date. Make a new bundle from the purged repos and run the restore check.
- **Mail, calendar, the meeting tool and files outside the workspace** (the mailbox, the sent folder, recordings, transcripts held by a meeting vendor) are the operator's to handle; note that you did or did not.

## 6. What must survive
- **Every other client's room, byte for byte.** Before the push, list the other rooms' folder hashes (`git rev-parse HEAD:<other room id>`); after the purge each must be unchanged. A rewrite that touches another room is wrong: stop and restore from the mirror.
- **The opaque room id in the main repo's maps and lessons**, unless counsel says otherwise (it names no one).
- **`consent/` entries in the CRM** (unsubscribe, do-not-contact): they hold an id and a date, not a name, and outreach drafts are checked against them (DESIGN 2.6). A client's staff may also be CRM contacts: that is the contact-erasure runbook, not this one.
- The control plane, the other pieces' history and the decision record in step 8.

## 7. Check
1. Re-run the step 3 search over every clone (both operators), every derived file and, if you can, every backup: zero hits for each string. A hit is fixed or becomes residue.
2. `./machinery/bin/eng doctor` and `./machinery/bin/eng status` pass in both clones; the other rooms open.
3. The drill that proves the whole procedure on a throwaway pair of clones with a synthetic room (zero hits in all refs, both fresh clones and the bundle; a clone from before the purge recognised by the epoch) is `eng test -k deletion_drill` (`tests/unit/test_deletion_drill.py`, spec 11 T22 and T14b; it uses `git filter-branch` where this runbook names `git filter-repo`, which is not installed here). Run it every quarter (`eng drills`) and once before the first real room is deleted; the same drill by hand on the real clones is owner-run (`docs/checklists/11.md`).

## 8. Record
Write one line in `docs/decisions.md` of the main repo: the opaque room id, the date, who did it, which of steps 1 to 7 were done, the **epoch** (the purged SHAs of step 4.3, so a clone made before the purge can be recognised and discarded), the residue and its end date, and whether a force-push happened. No name, no address.

## 9. Clean up
Delete the scratch file of search strings, the mirror clones and the expressions file. Lift the freeze and tell the other operator in writing.

## What this runbook cannot do
- **Stop a stale clone from pushing old history back.** The planned pre-push check that refused any commit descending from a purged SHA was not built. The other operator re-cloning (step 5) is the protection; a clone made before the purge must be deleted, and the SHAs in step 8 are how you recognise it: in a clone, `git cat-file -e <purged sha>^{commit}` succeeds (exit 0) only if that clone still holds the old history, and fails in a fresh one (`tests/unit/test_deletion_drill.py` runs this on synthetic clones).
- **Reach copies outside the workspace** that you do not control (a vendor's logs, a client's own copy, a forwarded mail, an agent vendor's retention).
- **Prove deletion on GitHub's side.** Support can purge cached views and unreachable objects; the platform's retention is outside the workspace.

Next: have counsel (O-4) read this runbook and the contact-erasure runbook, then record that in `docs/decisions.md` (the real-data gate, spec 07d).
