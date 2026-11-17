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
reads: ["{room}", "brain/facts", "brain/lenses", "brain/lessons", "brain/memory", "brain/maps"]
writes: ["{room}/records/**", "{room}/inputs/summaries/**", "{room}/options/**", "{room}/deliverables/**"]
commands: ["ctx", "engctl new-id", "engctl validate"]
deny_commands: ["cat", "grep", "sed", "head", "tail", "ls", "git", "claude", "codex", "launchctl"]
web: none
connectors: none
env: {telemetry: "off"}
```
**Index card** (`context/cards/<id>.json`, derived, gitignored):
```json
{"id":"cl_req_3b91c07e","piece":"pc_clients","scope":"rm_7f3a","summary":"Requirement: monthly invoice export (need)","tags":["requirement","finance"],"tokens":64,"atomic":"requirement","sealed":true,"digest":"sha256:...","requires":["cl_clm_a40d52f1"],"must_know":false}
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
# interaction (typed fields only; no body, no raw mail anywhere)
id: ix_c3408ae5
created: 2026-12-03
contact: ct_5a02e7c1
direction: out                 # out | in
channel: email                 # email | call | meeting
sender: "jacob"
date: 2026-12-03
thread_pointer: "<provider message id>"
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
**Mail import** (CRM): `.eml` parsed with the standard library into typed fields only: `{sender, date, thread_pointer}`; calendar `.ics` into `{date, attendees_count, title_hash}`. No body is stored.
**Per-machine tool-versions file** (`$BW_CONFIG_DIR/tools.json`, outside every repo): `{"python":{"path":"...","version":"...","sha256":"..."},"claude":{...},"codex":{...},"model_pin":"<model id>","effort":"...","sealed_repo_path":"...","expected_collaborators":1,"pin":{"control_plane_sha256":"..."}}`.
**Approval** (human-act): `{"id":"ap_21d85c4e","created":"...","kind":"attest","subject":"G1","inputs_digest":"sha256:...","provenance":{"verb":"eng approve --attest","person":"jacob","at":"..."}}`.
