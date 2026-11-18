# Reference (background): the clients-piece blueprint and analysis

These two documents were written for a single repository called "engagement-os" before the workspace layer existed. In this project they are **background** for the **`bw-clients` sub repo** (a sealed room per client): the wording of the acceptance tests T1 to T29 (blueprint section 15), the record formats, the invariants and the review log. They are **not binding**, and nothing in them overrides `design/DESIGN.md`, which is the one current design (draft 8): a rule that appears only here is not a rule of this project until a spec or DESIGN adopts it, and when a rule here differs from DESIGN or a spec, DESIGN and the spec hold. Dead links inside them (the HTML page, each other) are expected: the page is not part of this repo.

## Path mapping
| In the reference | In Business Workspace |
|---|---|
| "the repository" | the `bw-clients` sub repo (shared parts: the main repo) |
| `platform/bin`, `schemas`, `templates`, `evals`, `audit` | main repo `machinery/` |
| `platform/policies`, `lenses` | main repo `brain/policy`, `brain/lenses` |
| `platform/SUBPROCESSORS.md`, `CHANGELOG.md` | main repo `docs/` |
| `platform/TOOL_VERSIONS.template`; per-machine `~/.config/engagement-os/tool_versions`, `~/.local/state/engagement-os/` | per-machine `~/.config/business-workspace/` and `~/.local/state/business-workspace/` (outside every repo) |
| `library/facts`, `lessons`, `patterns`, `tombstones` | main repo `brain/facts`, `brain/lessons`, (patterns later), `brain/tombstones` |
| `registry/engagements/<slug>.yaml` (client aliases, canaries, owners) | **inside `bw-clients`** (names live only there); room ids are opaque |
| `registry/people.yaml`, `rates.yaml` | main `registry/people.yaml`; `rates.yaml` in `bw-clients` |
| `registry/EPOCH` | one per repo that can be rewritten (`bw-clients`, `bw-business`, `bw-outreach`) |
| `engagements/<slug>/` (a room) | `<room-id>/` at the root of `bw-clients` |
| `.claude/skills/<phase>` (playbooks), `.claude/rules/` | per piece, generated per agent (`.claude/skills`, `.agents/skills`); explicit-only |
| `delivery.yaml`, per-room `.claude/settings.json` | in the room; the room baseline is committed and checked against the template |
| `docs/adr/` | main repo `docs/adr/` (and per piece if needed) |
| `README.md`, root `CLAUDE.md` | main `README.md`, `AGENTS.md`/`CLAUDE.md`; each piece has its own generated copies |

## Crosswalk: blueprint phase or slice to specs
| Blueprint | Specs |
|---|---|
| Phase 0a (local spikes) | 01a, 01c |
| Phase 0b (external) | 01d |
| Phase 1 / Slice A | 00, 02a, 04a, 04b, 07a (and the real-data gate 07d) |
| Phase 2 / Slice B | 07b |
| Phase 3 / Slice C | 07c |
| Phase 4 / Slice D (lessons, retro, G9, actuals, forecasts, evals runner) | 10 |
| Phase 5 / Slice E | 11 |
There are no slices 7d or 7e; the old "7a..7e" wording is retired.

## Where to look
Analysis section 8 (behaviours BH and BN), 9 (invariants), 10 (review log), 11.5 (implementation traps) are background checklists for specs 07a to 07c and the final review. Tags `[V]`, `[V:Rn]`, `[R]`, `[I]`, `[?]` keep their meaning (see `design/DESIGN.md`). Pointers: consent is blueprint section 12; claims and derived classes are 4.1 and 13; item 9.6 is a list item in section 9.
