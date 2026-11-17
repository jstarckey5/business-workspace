# Formats: one worked example each (the builder may refine but must keep these fields)

All records are JSON, or YAML loaded only through the vendored duplicate-rejecting `SafeLoader`-based loader. Examples below are YAML for readability.

**Registry piece entry** (`registry/pieces.yaml` in the main repo; no client names):
```yaml
- id: pc_clients   kind: sealed-repo   path: pieces/clients   repo: bw-clients   owner: jstarckey5   seal: true
- id: pc_business  kind: open          path: pieces/business  repo: bw-business  owner: jstarckey5   seal: false   holds: [personal-data]
- id: pc_outreach  kind: open          path: pieces/outreach  repo: bw-outreach  owner: jstarckey5   seal: false
```
**Client registry entry** (inside `bw-clients/registry/rooms.yaml`; the only place names live):
```yaml
- room: rm_7f3a   aliases: ["Example Co", "example"]   canaries: ["zx-canary-91"]   owner: jacob   partner: jake
  sensitivity: normal   reuse_ceiling: L1   raw_policy: summaries-only   storage: in-repo   referenceable: false
```
**Neutral policy profile** (`brain/policy/room.yaml`):
```yaml
profile: room
reads:  [ "{room}", "brain/facts", "brain/lenses", "brain/lessons", "brain/memory", "brain/maps" ]
writes: [ "{room}/records/**", "{room}/inputs/summaries/**", "{room}/options/**", "{room}/deliverables/**" ]
deny_write: [ "{room}/records/approvals/**", "{room}/records/client-events/**", "{room}/records/runs/**", "AGENTS.md", "CLAUDE.md", "brain/policy/**", "machinery/**", ".claude/**", ".codex/**", ".agents/**" ]
deny_read:  [ "{repo}/.git", "{other_rooms}", "~/.claude", "~/.codex", "~/.config/gh", "~/.ssh" ]
web: none   connectors: none   commands: [ "ctx", "engctl new-id", "engctl validate" ]   env: { telemetry: off }
```
**Index card** (`context/cards/<id>.json`, derived, gitignored):
```json
{"id":"cl_req_0142","piece":"pc_clients","scope":"rm_7f3a","summary":"Requirement: monthly invoice export (need)","tags":["requirement","finance"],"tokens":64,"atomic":"requirement","sealed":true,"digest":"sha256:...","requires":["cl_clm_0031"],"must_know":false}
```
**Recipe template** (`<piece>/context/recipes/price-a-cost-line.yaml`):
```yaml
id: price-a-cost-line   task_class: price   time_class: deep
needs:
  - {need: the option's other cost lines,  type: cost-line,  tags: [same-option], required: true}
  - {need: rate source for build hours,    type: rate-source, required: true}
  - {need: criteria record (revision 0),   type: criteria,    required: true}
```
**Receipt** (`ctx` output, fenced as data):
```json
{"need":"rate source for build hours","item":"cl_rate_0004","why":"covers need","held":false,"unfilled":false}
```
**Lesson**: see DESIGN 3.2. **Map entry / impact entry** (`brain/maps/CHANGE-IMPACT.md`): `- fact: price (pc_clients/*) -> re-check: pc_outreach drafts that cite it, pc_business interactions; owner: both`.
**Door-2 note** (typed fields only; anything else fails):
```yaml
room: rm_7f3a   status: active        # closed enum: prospect | active | paused | closed
date: 2026-12-01   invoice: {number: "INV-0007", total: 1200.00}   next_action: {kind: follow-up, due: 2026-12-15}
```
**Permission record** (human-act, append-only, in `bw-business`): `{contact: ct_0042, basis: consent, date: ..., source: intake-id, unsubscribed: false}`.
**Mail import** (CRM): `.eml` parsed with the standard library into typed fields: `{sender, date, thread_pointer}`; calendar `.ics` into `{date, attendees_count, title_hash}`.
