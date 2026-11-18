# ADR 0009: Outreach rules, the numbers and what the draft gate does and does not do (spec 09a)

Status: recorded 2026-11-17 with spec 09a. The numbers live in `machinery/outreach/rules.json` (control plane: pinned, write-denied to every session); this page says why. Changing one is an admin-branch change the other operator approves (DESIGN 2.5).

## The numbers (defaults; DESIGN 8.3 and spec 09a leave them to this record)
| Rule | Value | Where read |
|---|---|---|
| Volume guard | at most **20** drafts created per day per owner, and a cap of 20 x (registered people) over every owner (an owner name that is not registered shares one bucket, so a made-up name cannot escape); at the send, at most 20 send records per person per date | `outreach.assess`, `outreachsend.gate` |
| Body size | 20,000 bytes | `rules.max_body_bytes` |
| Link path | at most 80 characters of `[A-Za-z0-9._~/-]` (a path can carry data) | `rules.max_path_chars` |
| Link host allowlist | the contact's **organisation domain** (read from the CRM) and `own_domains` in the rules file. **`own_domains` ships empty:** the owner adds the business's own domain or domains in a reviewed change; until then a draft may link only to the prospect's own domain | `rules.own_domains` |
| Unsubscribe line | exactly one accepted wording, alone on its own line: "If you would rather not hear from me again, reply with the word unsubscribe and I will not write to you again." Case and spacing are folded; a longer sentence that contains it does not count. Final wording is counsel's (O-4) | `rules.unsubscribe_lines` |
| Claim quote | 3 to 60 words, found in the VISIBLE text of a FILED page | `outreach.verify_claim` |

## What a draft must pass before it may be recorded as sent (`bwlib/outreach.py`)
Contact resolves to a valid CRM record (and the CRM is cloned: **drafting is blocked otherwise**); the CRM's consent store has a basis for it and no later unsubscribe or do-not-contact (a later `basis` entry written at a terminal re-lists it, and the board flags that); the text has the unsubscribe line (the record's own `unsubscribe_line` flag is not trusted); links are https only, no query string or fragment, on an allowed host; no image of any kind, no HTML, no invisible characters; every sentence that looks personal carries a claim marker `[cl_xxxxxxxx]`, a marked sentence asserts only numbers and proper nouns its quote contains, the marker and the record's `claims` list agree; every claim cites a filed page (`source_input`) whose bytes still match the digest in its provenance record and whose visible text holds the quote; the volume guard. Failures are WARNINGS for validation (saving work is never blocked, DESIGN 4.2) and a refusal at `eng approve --sent`.

## Decisions that are not in the spec text
1. **No basis blocks the send** (`consent-none`), not only do-not-contact. The CRM board warns about a contact without a basis; sending to one is what a consent record exists to prevent. Reversible: relax one condition in `outreach.assess`.
2. **`state` in the draft record is advisory.** No gate reads it (IV-N4: a gate never passes because the AI said so); "sent" is derived from a send record.
3. **A claim lives under `prospect-research/claims/`** (the spec said `records/`): it is a fact about a prospect, so it must sit inside the outreach B' set (`prospect-research/**`) and be unreadable at the root. The registry's B' set gains `inputs/**` and `.derived/**` (filed pages, derived views); `inputs/` is write-denied to every session (only `eng intake` files a page and its provenance record), so a session cannot invent the page a claim quotes.
4. **The CRM is a read-only `--add-dir` for `drafting`** (`read_only_pieces` in the profile; the wall denies every write under it). The interaction after a send is written by the verb, never by a session.
5. **`eng approve --sent` writes the CRM interaction first, then the send record,** and takes the interaction back if the second write fails (all or nothing). It never writes anything when the draft gate fails, and it runs the gate again at the moment of recording.

## What this does not do (stated so nobody relies on it)
- A script cannot know what a personal claim is. The detector catches digits, the recipient's names and domain, proper nouns and "I saw that" forms; a fact stated without any of those passes. The control is the person who reads the draft before sending (the draft is "C via a human", DESIGN 2.4).
- The fence on a page is `engctl page`; a session can still `Read` the raw file. The controls that do not depend on the fence are the gates above and the person.
- The volume guard on drafts trusts the `created` date and the `owner` a session typed; the send-side count (per person, from terminal-created records) cannot be forged by a session.
- Link checks are structural. They do not know whether an allowed domain serves something harmful. They do not follow redirects (nothing is fetched).
- Lawful use (CAN-SPAM, GDPR, PECR, the lawful basis itself) is for counsel (O-4).
