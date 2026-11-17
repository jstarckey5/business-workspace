# Reference: the clients-piece blueprint and analysis

These two documents were written for a single repository called "engagement-os" before the workspace layer existed. In this project they specify the **`bw-clients` sub repo** (a sealed room per client) and its acceptance tests T1 to T29. They are binding for that piece **except where `design/DESIGN.md` says otherwise**. Read them with this mapping:

| In the reference | In Business Workspace |
|---|---|
| "the repository" | the `bw-clients` sub repo (and, for shared parts, the main repo) |
| `platform/` (bin, schemas, templates, lenses, evals, policies, audit) | main repo `machinery/` (bin, schemas, templates, evals, audit) and `brain/lenses`, `brain/policy` |
| `library/facts`, `library/lessons`, `library/patterns` | main repo `brain/facts`, `brain/lessons`, (patterns later) |
| `registry/` (script-only) | main repo `registry/` (script-only; no hash file, no key) |
| `engagements/<slug>/` (a room) | `<room>/` at the root of the `bw-clients` repo |
| `docs/adr/` | main repo `docs/adr/` (and one in each piece if needed) |
| `eng` verbs, `engctl` | main repo `machinery/bin`, shared across pieces |
| "refuse at the repository root" | refuse to open *sealed work* at the `bw-clients` root; the workspace root is free work |
| the root deny wall | a silent deny of `pieces/clients/` from a session started at the workspace root (DESIGN 2.3) |
| `TOOL_VERSIONS.template` | per-machine tool-versions file outside every repo |
| Phases 0a to 5 and Slices A to E | specs 01, 07a, 07b, 07c, 10, 11 (see `specs/00-index.md`) |
| the HTML page and the review PDF | not part of this repo |

The analysis' sections 8 (behaviours BH and BN), 9 (invariants), 10 (review log) and 11.5 (implementation traps) are the checklists for specs 07a to 07c and for the final review. Every `[V]`, `[V:Rn]`, `[R]`, `[I]`, `[?]` tag keeps its meaning (`design/DESIGN.md` header).
