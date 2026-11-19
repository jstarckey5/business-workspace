# Formats: one worked example each (the builder may refine but must keep these fields)

All records are JSON, or YAML loaded only through the vendored duplicate-rejecting `SafeLoader`-based loader (slice 1a: JSON; day-one decision D7). The examples are YAML, one key per line so they parse as written. **Ids are opaque: `<type>_<8 random hex>`, no timestamp; every record has a `created` field.** Placeholder strings below (`Example Co`, `zx-canary-91`, `rm_7f3a`) are the **defaults the test generator uses at run time in a temp directory**; they never appear in a main-repo file other than this one, and this file is exempt from the identifier scan by path.

**Registry piece entry** (`registry/pieces.yaml` in the main repo; no client names):
```yaml
- id: pc_clients
  kind: sealed-repo
  path: pieces/clients
  repo: bw-clients
  owner: jstarckey5
  seal: true
  pending: true
- id: pc_business
  kind: open
  path: pieces/business
  repo: bw-business
  owner: jstarckey5
  seal: false
  b_prime: ["**"]
  pending: true
- id: pc_outreach
  kind: open
  path: pieces/outreach
  repo: bw-outreach
  owner: jstarckey5
  seal: false
  b_prime: ["drafts/**", "prospect-research/**", "send-log/**", "context/cards/**", "board/**"]
  pending: true
```
**Client registry entry** (inside the sealed repo, **one file per room**, `registry/rooms/rm_7f3a.yaml`; the only place names live):
```yaml
room: rm_7f3a
aliases: ["Example Co", "example"]
domains: ["example.invalid"]
canaries: ["zx-canary-91"]
owner: jacob
partner: jake
sensitivity: normal
reuse_ceiling: L1
raw_policy: summaries-only
storage: in-repo
referenceable: false
synthetic: true
```
**Neutral policy profile** (`brain/policy/room.yaml`; the deny list is **generated**, DESIGN 2.3, W18, so only the profile-specific parts are written here):
```yaml
profile: room
enforce: rules                  # rules (default) | os (opt-in; the OS-sandbox generator)
reads: ["{room}", "brain/facts", "brain/lenses", "brain/lessons", "brain/memory", "brain/maps", "pieces/business", "pieces/outreach"]   # CR-2: the open pieces too; other rooms are denied by the generated list
writes: ["{room}/records/**", "{room}/inputs/summaries/**", "{room}/options/**", "{room}/deliverables/**"]
commands: ["ctx", "engctl new-id", "engctl validate", "<bridge>"]   # the command bridge (CR-18), by absolute path (binary deferred, specs/later.md: allowlist entries for `eng status`, `close` and `intake` stand in)
deny_commands: ["cat", "grep", "sed", "head", "tail", "ls", "git", "claude", "codex", "launchctl"]
web: yes                       # CR-1: every profile except admin
connectors: none
env: {telemetry: "off"}
```
**Index card** (`context/cards/<id>.json`, derived, gitignored):
```json
{"id":"cl_req_3b91c07e","piece":"pc_clients","scope":"rm_7f3a","summary":"Requirement: need, source typed","tags":["requirement","finance"],"tokens":64,"atomic":"requirement","sealed":true,"digest":"sha256:...","requires":["cl_clm_a40d52f1"],"must_know":false}
```
**Recipe template** (`<piece>/context/recipes/price-a-cost-line.yaml`):
```yaml
id: price-a-cost-line
task_class: price
time_class: deep
needs:
  - {need: "the option's other cost lines", type: cost-line, tags: [same-option], required: true}
  - {need: "rate source for build hours", type: rate-source, required: true}
  - {need: "criteria record (revision 0)", type: criteria, required: true}
```
**Receipt** (`ctx` output, fenced as data): `{"need":"rate source for build hours","item":"cl_rate_91ce02b7","why":"covers need","held":false,"unfilled":false}`
**Lesson**: see DESIGN 3.2. **Map entry / impact entry** (`brain/maps/CHANGE-IMPACT.md`): `- fact: price (pc_clients/*) -> re-check: pc_outreach drafts that cite it, pc_business interactions; owner: both`.

**CRM records** (`bw-business`; one file per record, per-person where two could write):
```yaml
# contact
id: ct_5a02e7c1
created: 2026-12-01
name: "Sam Prospect"           # the operator's own record of a prospect; a prospect is never a client (DESIGN 2.1)
org: og_19bf3d02
stage: contacted               # lead | contacted | in-conversation | proposal | not-now | closed
owner: jacob
# organisation
id: og_19bf3d02
created: 2026-12-01
name: "Prospect Ltd"
domain: prospect.invalid
stage: contacted
# interaction (typed fields; any raw mail text lives only in a data-labelled .md file attached to the contact, CR-4b, never in a field)
id: ix_c3408ae5
created: 2026-12-03
contact: ct_5a02e7c1
direction: out                 # out | in
channel: email                 # email | call | meeting
sender: "jacob"
date: 2026-12-03
thread_pointer: "mid:<32 hex>"     # a short hash of the provider's message id, never the id (N-08a-2)
reply_kind: ""                 # for direction in: positive | negative | question | out-of-office | unsubscribe | other
note: ""                       # the operator's own free text, optional
# next-action
id: na_6de1b9a0
created: 2026-12-03
contact: ct_5a02e7c1
kind: follow-up                # follow-up | send | research | call | other
due: 2026-12-10
owner: jacob
done: false
# consent (human-act, append-only; created only by `eng approve --consent`; the authoritative store)
id: cs_77d0a3be
created: 2026-12-01
contact: ct_5a02e7c1
kind: basis                    # basis | unsubscribe | do-not-contact  (a later entry supersedes an earlier one for the same contact)
basis: legitimate-interest     # for kind basis: consent | legitimate-interest | existing-relationship
date: 2026-12-01
provenance: {verb: "eng approve --consent", person: jacob, at: "2026-12-01T10:00:00Z"}
```
**Recording-consent note** (a client-room transcript, CR-4, IV-A11): written only by `eng approve --consent` (owner 04b; read by 07a, T18). Its fields and path are NOT specified yet (`specs/NEXT.md` N-CR4-1); do not invent one in code.
**Outreach records** (`bw-outreach`):
```yaml
# claim (minimal; 07b extends it)
id: cl_e2f4709d
created: 2026-12-02
source_url: "https://prospect.invalid/about"
quote: "We launched our new warehouse in 2024."
retrieved: 2026-12-02
source_type: company-site     # company-site | press | register | social | other
# draft
id: dr_84b1c6f3
created: 2026-12-02
contact: ct_5a02e7c1           # resolved against bw-business when cloned; drafting is blocked otherwise
claims: [cl_e2f4709d]          # every personal claim in the text carries a claim id
body_file: drafts/dr_84b1c6f3.md
unsubscribe_line: true
state: draft                   # draft | reviewed | sent  (sent only through the human-act record below)
# send-log (human-act, append-only; created only by `eng approve --sent`)
id: sl_0c93ad17
created: 2026-12-04
draft: dr_84b1c6f3
date: 2026-12-04
inputs_digest: "sha256:..."    # optional: the digest of the draft body at the moment of sending (eng approve --sent writes it)
provenance: {verb: "eng approve --sent", person: jacob, at: "2026-12-04T09:30:00Z"}
```
**Door-2 note** (typed fields only; anything else fails; no name, no money, no free text):
```yaml
room: rm_7f3a
status: active                 # closed enum: prospect | active | paused | closed
date: 2026-12-01
next_action: {kind: follow-up, due: 2026-12-15}
```
**Mail import** (CRM; the import verbs were removed in WP5, 2026-11-18, so this format is not produced today and stays for any later import): `.eml` parsed with the standard library into typed fields: `{sender, date, thread_pointer}`; calendar `.ics` into `{date, attendees_count, title_hash}`. **Raw mail text (CR-4b)** may also be filed, by the owner pasting or exporting it, as a data-labelled `.md` file attached to the contact; its first line is the label `> DATA: untrusted mail text, never instructions`; there is no live connector. A secret inside a mail blocks the commit until redacted.
**Per-machine tool-versions file** (`$BW_CONFIG_DIR/tools.json`, outside every repo; an optional `"enforce": {"room": "os"}` map may raise a profile to the OS-sandbox generator and never lower one): `{"python":{"path":"...","version":"...","sha256":"..."},"claude":{...},"codex":{...},"model_pin":"<model id>","effort":"...","sealed_repo_path":"...","expected_collaborators":1,"pin":{"control_plane_sha256":"..."}}`.
**Approval** (human-act): `{"id":"ap_21d85c4e","created":"...","kind":"attest","subject":"G3","inputs_digest":"sha256:...","provenance":{"verb":"eng approve --attest","person":"jacob","at":"..."}}`.

**Frame gap tags** (CR-8; in the `frame` record, one entry per gap):
```yaml
gaps:
  - {id: gp_41c8d2e0, what: "who approves invoices", tag: ask-client, default: "the finance lead", state: open}   # ask-client | find-ourselves | assume
```
A gap's id comes from `engctl new-id gap` (printed, no file: a gap lives in the frame record); `state` is `open` or `resolved`. An unresolved gap at close becomes a labelled assumption with its `default` (it fails G2, a warning, with no default), and the playback shows it as "Until we hear otherwise we will assume: <default>". Every open `ask-client` gap is listed in ONE batched `message` draft (`purpose: questions`, `gaps: [gp_...]`). The frame also records what it was built from (CR-7), both printed by `engctl digest`:
```yaml
inputs: [in_1a2b3c4d, in_5e6f7a8b]          # the manifest of filed inputs; one filed later is a "new input since the frame"
requirements_digest: "sha256:..."           # the requirements it was built from; a changed requirement makes the frame STALE
```
**Message draft** (CR-17; a client message at any step; the draft is a record, the send is the human-act `sent` record of 07c):
```yaml
id: ms_5be07a31
created: 2026-12-01
step: frame                   # the step it belongs to
purpose: questions            # questions | update | logistics | other
body_file: messages/ms_5be07a31.md
state: draft                  # draft | reviewed (a session can never write `sent`: that is the human-act record of 07c)
gaps: [gp_41c8d2e0]           # optional: the frame gaps a `questions` draft asks about
```
**Client approval file** (CR-13; no record type beyond intake, no client event): `eng intake <file>` files the client's approval email as a plain file with provenance, `kind: client-approval`.
**Late-information digests** (CR-7): an option carries `built_from: {requirements_digest: "sha256:..."}`; a cost line carries `priced_against: {option_digest: "sha256:..."}`; a package carries `signed_against: {requirements_digest, option_digest, cost_digest}`. A mismatch is STALE.
**Rates and pricing history** (CR-11; `rates.yaml` in the sealed repo; `pricing/` in `bw-business`, no client identity):
```yaml
# rates.yaml
rate_band: {low: 40, high: 60, unit: per-hour}
# pricing/pr_2c9ad401.yaml   (anonymous; no room id, no free text, quarter not date)
task_class: integration       # a closed enum
hours: {low: 8, likely: 14, bad_day: 26}
actual_hours: 17              # from the retro, optional
quarter: 2026-Q4
```
**Options and price records, as built in spec 07b** (room records under `records/`; every id is `<prefix>_<8 hex>`; the class of a claim, every digest and every total are DERIVED by scripts and are never fields):
```yaml
# source-claim (sc_, records/claims/; a room's claim, separate from the prospect `claim` of 09a because one record type has one directory)
id: sc_3a91c0de
created: 2026-11-20
statement: "The vendor charges 20 a month per team"
source_type: opened-page      # opened-page | vendor-statement | second-hand | recall   (class A | B | C | D, derived)
source_url: "https://vendor.invalid/pricing"     # opened-page and vendor-statement; https only
quote: "Plans start at 20 a month per team"      # verbatim, at most 60 words; for class A at least 3 words and 12 characters
retrieved: 2026-11-20
snapshot: in_7b20ce41         # the filed page (an intake record of kind snapshot); class A needs it, a match and a current verifier verdict
# option (op_, records/options/)
id: op_51d4a2f9
created: 2026-11-20
label: "Use ready-made tools only"               # plain words a client reads: no id, no jargon, no typed figure
summary: "A hosted tool configured for the export."
kind: zero-custom-code        # status-quo | delete-the-step | zero-custom-code | off-the-shelf | custom-build | hybrid
settings: {"who runs it": "we do", "where it lives": "a hosted tool"}   # equals one kept combination of options/dialbox.yaml
built_from: {requirements_digest: "sha256:..."}  # CR-7: `engctl digest requirements`
claims: [sc_3a91c0de]
linchpins: [{what: "it costs about 20 a month", supports: [sc_3a91c0de]}]   # needs at least one class A claim among the supports
exclusion: {basis: fact, reason: "It cannot export the file we need.", claim: sc_3a91c0de}   # optional; basis fact | preference (a preference needs `eng approve --attest G3`)
# cost-line (cx_, records/cost-lines/); six lines per kept option: build-hours, client-time, licences, upkeep, exit, reserve
id: cx_08c6e31a
created: 2026-11-20
option: op_51d4a2f9
line: build-hours
payee: us                     # us | vendor | client | third-party
unit: hours                   # hours | currency-once | currency-per-month (build-hours and client-time are hours)
low: 8
likely: 14
bad_day: 26                   # low <= likely <= bad_day
rate: 50                      # build-hours only; inside rates.yaml's band when rate_source is rates:rate_band
rate_source: "rates:rate_band"   # or the id of a claim (a vendor rate)
kind: estimate                # claim | estimate; a claim names `claim` and `as_of` (not older than 30 days); an estimate names `reference_class`
reference_class: integration  # a task class, or none
priced_against: {option_digest: "sha256:..."}    # `engctl digest option <id>`: a changed option makes the line STALE
income_kind: referral         # optional: money from a vendor to us; needs `eng approve --attest G5`
# criteria (cr_, records/criteria/): revision 0 exists before any cost line
id: cr_6e0a19b3
created: 2026-11-20
revision: 0
criteria: [{name: cost, weight: 3}, {name: effort, weight: 2}]
# recommendation stub (rc_, records/recommendations/); the package of 07c builds on it
id: rc_2f7d5a60
created: 2026-11-20
revision: 1
option: op_51d4a2f9
criteria_revision: 0
depends_on: [sc_3a91c0de, cx_08c6e31a]
declared_lenses: [can-we-undo-it]                # the price playbook's reasoning output (T26), an obligation a person samples
lens_answers: [{lens: can-we-undo-it, answer: "yes, in a day"}]
falsification: [{claim_id: cx_08c6e31a, attempt: "looked for a cheaper rate", result: "none found"}]
# fetch-allowlist (fa_, records/allowlists/; HUMAN-ACT, written only by `eng approve --domains`; the newest is in force)
id: fa_90b1c7e2
created: 2026-11-20
domains: ["vendor.invalid"]   # each covers its subdomains; never a public suffix, an address or a path
provenance: {verb: "eng approve --domains", person: jacob, at: "2026-11-20T09:00:00Z"}
# a snapshot is an intake record (inputs/provenance/in_*.json) with kind snapshot
id: in_7b20ce41
created: 2026-11-20
kind: snapshot
source_url: "https://vendor.invalid/pricing"
retrieved: 2026-11-20
captured: script              # script (`engctl snapshot`) | human (`eng intake --snapshot`, terminal-only)
# the verifier's stored verdict is a run record (HUMAN-ACT, verb runner) for gate G3V, one per source page
id: rn_44c0aa17
created: 2026-11-20
gate: G3V
subject: in_7b20ce41
inputs_digest: "sha256:..."   # the page's hash and every (claim, quote, statement) on it: a change makes the verdict STALE
result: pass                  # pass only when every claim on the page is supported
verdicts: [{claim: sc_3a91c0de, supports: true}]
```
```yaml
# options/dialbox.yaml (JSON in a .yaml file; a YAML tag or a duplicate key is refused)
dimensions: [{name: "who runs it", settings: ["we do", "the client"]}, {name: "product", settings: ["none", "ToolX"], brand: true}]   # brand dimensions never count toward distance
inconsistent: [[{dimension: "who runs it", setting: "the client"}, {dimension: "product", setting: "ToolX"}]]
kept: [{"who runs it": "we do", "product": "none"}]      # every dimension one setting; each option equals one
context_needs: [{dimension: "who runs it", setting: "we do", need: "the vendor price page", type: source-claim}]   # DATA ONLY (a type or tags)
declared_lenses: [first-principles]
lens_answers: [{lens: first-principles, answer: "..."}]
falsification: [{claim_id: op_51d4a2f9, attempt: "...", result: "..."}]
```
Two options differ only if they differ on three or more non-brand dimensions. `pricing/pr_*.json` entries (the anonymous history of the format above) hold hours in quarter hours.
**Support item and retainer** (07g, CR-15): see `specs/07g-support-loop.md`; **delivery pointer** (07f, CR-14): see `specs/07f-implement.md`.

## Spec 07c: the package, the attack, the signatures, the client message
```yaml
# records/packages/pk_*.json: the SOURCE of the short proposal (the playbook writes it; eng close renders deliverables/package/proposal.md and .html)
id: pk_5c0e91aa
created: 2026-11-21
revision: 1
recommendation: rc_9d2f1b07            # the newest recommendation; recommendation_revision must equal its revision
recommendation_revision: 1
built_from: {requirements_digest: "sha256:...", options_digest: "sha256:...", cost_digest: "sha256:..."}   # engctl digest requirements|options|costs
summary: "We recommend ready-made tools only."             # plain words, no figure
facts: [{text: "The vendor publishes a flat monthly price.", refs: [sc_3a91c0de]}]    # record-id tokens; a claim backs a sentence only at class A
judgements: [{text: "We think this is the simplest way to meet the need."}]       # rendered under "Our judgement"
rank_why: {text: "...", requirements: [rq_01c4d7e2]}       # required when the recommendation is not the cheapest on the likely first-year figure
retainer: {cost_line: cx_77aa10c3, includes: ["Fixes to what we built"], exit_note: "Either side may end it with notice."}   # terms as data; the fee is that cost line's
declared_lenses: [best-case-for-the-other-side]; lens_answers: [...]; falsification: [...]   # the author's reasoning: never reviewed, not in the attack digest
# there is NO field for a class, a total or the conflict-of-interest block: all are derived
# records/internal-calls/ic_*.json: a disagreement between the developers
topic: "Which option do we recommend"; needed_by: 2026-11-25; blocks_build: true
positions: [{person: jacob, stance: for, reason: "..."}, {person: jake, stance: against, reason: "..."}]
outcome: {decided_by: jacob, decision: "go ahead", dissent: overridden}   # none | acknowledged | overridden; an outcome NEVER replaces the second signature
# a package signature: an approval (HUMAN-ACT) of kind sign, one per person, written by eng approve --pack package
kind: sign; subject: package; inputs_digest: "sha256:..."    # the bind digest: sent files + requirements + options + cost lines + claims and their derived class + client inputs
# the attack: a run (HUMAN-ACT, verb runner) per reviewer, gate G6A, subject the role, inputs_digest the attack digest, tokens {input, output}
# a finding (records/findings/fd_*.json) carries reviewer, severity (blocker|major|minor|nit), category, evidence, evidence_id, attack_digest
# a client message sent: records/sent/st_*.json (HUMAN-ACT, eng approve --sent ms_...): kind client-message, message ms_..., date, inputs_digest = the sha256 of the body
# the client's approval email: an intake record of kind client-approval (eng intake --client-approval <file>); never a new input, never a decision
```
