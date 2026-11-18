# Runbook: erase one contact (manual, until a script is worth building)

Status: written 2026-11-18 under owner decision D1 (WP5 of `docs/handoff-lighten-workspace.md`). It **replaces** the former `eng admin erase-contact` verb, the tombstone store and the mail-import verbs, which were removed because no real contact exists yet and a script could never do the two hard steps (the history purge and the sweep of other pieces). Counsel (O-4) has not yet seen this runbook: the real-data gate (spec 07d) needs that before the first real contact enters the CRM. Nothing here was run against real data; it has not been drilled.

Who: two people, one of whom does the work at a terminal outside any agent session. Names and addresses of the person are typed only at that terminal; never paste them into an agent session, a commit message, a ticket or a chat (the main repo and the brain hold opaque ids only).

**Removing files is not erasure.** Git history, other clones, GitHub (including pull-request refs and forks), derived cards and boards, status files, handoffs, raw mail text, outreach drafts and research, interaction summaries, backups and the transcripts agents keep all hold the data after a file is deleted. Every step below exists because one of those places keeps it.

## 0. Before you start
1. Write down the contact id (`ct_xxxxxxxx`) and, at the terminal only, the name, every address and every domain that is unique to the person. These are your **search strings**. Keep them in a scratch file outside every repository and delete it at step 8.
2. Decide with the other person what is being asked: erase everything, or erase and keep a minimal suppression (the person asked not to be contacted again). Whether a suppression may be kept after an erasure request is a question for counsel (O-4); until answered, keeping the **opaque-id** suppression entry in `consent/` is the default (step 2), and keeping an address is not.
3. Freeze: both operators stop work in the CRM and outreach pieces and close their sessions (`eng close`). Nothing may be pushed while the purge runs.

## 1. Suppression first
The consent verb needs the contact to exist, so record before you delete.
1. If the person asked not to be contacted and `consent/` holds no `unsubscribe` or `do-not-contact` entry for the id, record one now: `./machinery/bin/eng approve --to <crm folder> --consent <contact id> do-not-contact`.
2. List the existing entries for the id (`consent/cs_*.json`). The unsubscribe and do-not-contact entries **must survive** the erasure: they hold the id and a date, no name, and outreach drafts are checked against them (DESIGN 2.6; a damaged or unreadable entry still suppresses, so never "tidy" these files).

## 2. Remove from the working tree (every piece)
In the CRM folder, remove for the contact id: the contact file, its interactions, its next actions, any raw mail text and any `.md` notes attached to the contact (CR-4b), and the `basis` consent entries (keep every other kind). If the person's organisation holds no other contact and the request covers it, remove it too.
Then in the outreach piece: drafts, research briefs, claim records and send-log lines that name the person (search by the strings from step 0, see step 3). A send-log or claim line is history of what was sent: ask counsel before deleting a record that may be a legal record of a send.

## 3. Reference sweep (find what you did not know about)
Search every working tree and every derived view for each search string, at a terminal, with a tool that does not echo the match into an agent session: `git grep -n -I -e "<string>"` in the main repo and in each piece, plus `grep -rIl` over the working folders. Cover at least:
- the CRM (contacts, interactions, next actions, notes, raw mail), outreach (drafts, research, claims, send log), the main repo (`brain/` lessons, memory, maps, facts; `docs/`; `specs/`), and the sealed clients repo (a person may appear in a client thread there: that repo is the owner's decision, not this runbook's);
- derived files, which are gitignored and therefore easy to forget: `.derived/` (board page, board data, card index), `STATUS.md`, handoff files, and the context index. Rebuild them after the removal (`./machinery/bin/eng index build <crm folder>`, then `./machinery/bin/eng close`) and search again;
- anything found that holds the string is either removed, redacted or written down as residue in step 7.

## 4. History purge (the step a script could not do)
Do this on a **fresh mirror clone**, never in a working clone.
1. `git clone --mirror <remote> <scratch folder>` for each affected repo (the CRM, and outreach if step 3 found hits).
2. Rewrite history with `git filter-repo` (not part of this workspace: install it first, and read its manual): remove the paths found in steps 2 and 3 (`--invert-paths --path <file>`), and replace any string left inside other files (`--replace-text <expressions file>` kept outside the repository). Run it on every branch and tag.
3. Prove it: `git log --all --oneline -S"<string>"` and `git grep -I -e "<string>" $(git rev-list --all)` find nothing for every search string.
4. Force-push the rewritten history. This is outward and hard to reverse: the two people agree first, and it is done by a person, not a session. (`machinery/bin/bw-push` has no force option and never pushes `main`, by design, so this step is done by hand by the person who holds the GitHub login, as a planned exception recorded in step 7.)
5. GitHub keeps the old commits reachable by their hash and through pull-request refs until it collects them: close or delete pull requests that touched the files, delete forks, and ask GitHub support to purge cached views and unreachable objects. Say in the request that it is a data-erasure request.

## 5. Every other copy
- **Clones.** The second operator deletes their clone of each purged repo and clones again. A `pull` is not enough: their old objects still hold the data. Same for any scratch clone and any worktree under `.claude/worktrees/`.
- **Local objects.** In each remaining clone: `git reflog expire --expire=now --all`, then `git gc --prune=now`.
- **Backups.** The encrypted backup bundle (spec 07d) and any other backup that holds the old history: delete the affected generations, or write down the date each ages out and treat that date as the residue date. Make a new backup from the purged repos.
- **Agent transcripts.** Each operator's agent tools keep session transcripts and caches on their own machine. Search them for the strings; remove the sessions that hold the person, or record them as residue. Do this by hand: no session edits them.
- **Mail and calendar.** The mailbox, the sent folder and calendar entries are outside the workspace and are the operator's to handle; note that you did or did not.

## 6. Check
1. Re-run the step 3 search over every clone, derived file and (if you can) backup: zero hits for each string. A hit is either fixed or becomes residue.
2. `./machinery/bin/eng doctor` and `./machinery/bin/eng status` pass, and the CRM board lists the id's suppression (it may show as "suppression kept for an erased contact": that is the intended state).
3. Confirm outreach still refuses the id: the consent report must not list it as contactable.

## 7. Record
Write one line in `docs/decisions.md` of the main repo (opaque id, date, who did it, which of steps 1 to 6 were done, the residue and its end date, whether a force-push happened). No name, no address. Tell the person, in a draft a human sends, that the request is done and what remains (for example a backup that ages out on a date).

## 8. Clean up
Delete the scratch file of search strings, the mirror clones and the expressions file. Lift the freeze.

## What this runbook cannot do
- **Recognise a re-added person.** The tombstone store that matched a re-added name or address against an erased contact was removed. After an erasure the only memory is the opaque-id entry in `consent/`, and a person added again gets a new id with no suppression. If the person must never be contacted again, counsel decides whether a minimal suppression keyed by something that can be matched (for example an address) may be kept (O-4).
- **Reach copies outside the workspace** that you do not control (a client's mailbox, a vendor's logs, a forwarded mail).

Next: have counsel (O-4) read this runbook, then record that in `docs/decisions.md` (the real-data gate, spec 07d).
