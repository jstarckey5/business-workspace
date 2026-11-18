# Engagement-letter checklist (template)

Copy this file into the room's handover notes for each new client; tick it with the other developer before the letter is sent. **This is a checklist of what the letter must settle, not legal advice and not a letter.** The wording of each item is for counsel (O-4, `docs/external-questions.md`); until counsel has answered, an item stays open and the real-data gate (spec 07d) stays shut for that client.

Record only **references** in the room's registry entry (a letter number or a hash of the file kept elsewhere), never the document and never a name in this repo: `contract_ref` and `letter_ref`. The setup gate (G0) needs **both** for a room that is not synthetic.

## Parties and scope
- [ ] Who signs for each side, and who the client's decision-maker is (who signs, not just who we talk to).
- [ ] What we deliver and what we do not; the phases; what a change to scope looks like and who approves it on our side (both developers sign the package).
- [ ] The client's approval is a written reply filed in the room as a plain file.
- [ ] The conflict-of-interest block derived from the registry is read and any conflict is disclosed.

## What we do with the client's material
- [ ] The **disclosure schedule** is attached: `./machinery/bin/eng subprocessors --schedule` prints the plain text; a person reviews it and sends it (nothing is sent by a session). It lists each agent vendor and the host of the repositories, with "How sure we are" for each. A party whose written terms are not confirmed says so.
- [ ] The agent vendors are named in the letter and the client agrees to their use, or the letter says no AI tool sees the client's material.
- [ ] Where the material is kept (a private repository shared only between the two operators), who can open it, and how backups are kept (encrypted, second location).
- [ ] **Meeting recording and notice**: whether meetings are recorded or transcribed, the notice and consent required by the participants' locations (counsel, Q-C1), and who notes consent (`eng approve`, never a gate on capture).
- [ ] **Reuse**: the reuse ceiling for lessons derived from this work (default L1: patterns without client-identifying facts), whether the client is told, and any opt-out (counsel, Q-C3).
- [ ] Whether the client may be named as a reference (the registry's `referenceable` flag defaults to no).

## Ending
- [ ] **Retention**: how long we keep the material after the engagement ends (default one year, counsel Q-C5).
- [ ] **Deletion and erasure on request**: what the client can ask for, what it covers (history, clones, backups) and what we cannot reach, following `docs/runbooks/delete-room.md`.
- [ ] A copy of the deliverables the client is owed, and when.

## Claims and honesty
- [ ] Every claim to the client has its class, its range and "How sure we are" (IV-N15); every number comes from the cost lines.
- [ ] No promise about security beyond the honest limits: rules and review catch accidents; they do not stop a tricked session.

## Before the first work
- [ ] Counsel has answered the items marked for counsel, or the owner records in `docs/decisions.md` that the risk is accepted.
- [ ] `contract_ref` and `letter_ref` are set in the registry entry; `eng status` shows G0 passing (without them G0 fails and the client playback is held back).
