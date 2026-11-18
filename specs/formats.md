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
**Support item and retainer** (07g, CR-15): see `specs/07g-support-loop.md`; **delivery pointer** (07f, CR-14): see `specs/07f-implement.md`.
