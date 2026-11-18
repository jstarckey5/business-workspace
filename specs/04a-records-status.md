# Spec 04a: Records, ids, validate, status, intake basics, people
**Depends on:** 00, 02a. **Slice:** 1a. PRs: (1) ids, schemas, validate; (2) status, index, intake, people, pieces.

## Goal
The shared record system and the derived board, working across pieces.

## Design references
DESIGN 4.2, 4.3; blueprint 4.1 (records), 4.2 (gates), 8 (two-person); analysis 8.3, 8.12.

## In scope
- Record schemas (the five needed first: requirement, task, handoff, meeting-prep, approval; plus **full field lists for the 1a CRM and outreach types** (contact, organisation with the one `stage` enum, interaction, next-action, consent, claim, draft, send-log) taken from `specs/formats.md`; the same schema validator checks them), **opaque** ids `<type>_<8 random hex>` from `engctl new-id` (exclusive-create, retry on collision, no timestamp; records carry `created`), per-person files, the vendored loader (SafeLoader) or JSON, `engctl validate` (schema, duplicate keys, contradictory triage (an item marked both accepted and rejected, or two dispositions for one finding), dependency cycles, stale plan via `requirements_digest`), validate at open, close, pre-commit, pre-push (main only).
- **Compiled JSON index** built at `eng open` and `eng close`.
- `STATUS.md` generator (deterministic, within a size limit with truncate-with-pointer), the digest, freshness line, tasks and overdue per person, cheap gates recomputed and never stored, expensive runs stored with a digest and STALE.
- `eng status` (model-uncallable as built; CR-18 makes it reachable through an allowlist or the command bridge, see below), `eng intake` basics (`<file>`, `--paste`), `registry/people.yaml` (identities; `eng` maps the invoking person from the repo-local git email), **`registry/pieces.yaml`** (owner of its schema and validation, including each piece's `b_prime` path set and a `pending` flag), and a clock seam for overdue tests. `STATUS.md` is truncated at 200 lines with a pointer. A record whose path is a human-act path is **rejected by `validate` if it lacks the provenance stamp** the terminal verbs write (verb name, person, time) **and** is rejected if the file was created by a session (checked by git author of a model session branch and by path); the stamp is not a security boundary (the OS write-deny is, DESIGN 2.6).

## Owner design changes (2026-11-17): to rework under CR-1, CR-4, CR-7, CR-10, CR-18
- **Gate severity (CR-10).** Every gate carries `severity: warn | block`. The default is `warn`: the board and STATUS.md say what is missing with a `Next:` line and nothing stops. A gate is `block` only where the next step is something the client will see (the render of a client document, `eng approve --pack`, the start of Implement); the gate sets in 07a to 07c declare which. The status wording shows the two differently.
- **Late information (CR-7), the machinery part.** `eng status` gains a line "N new inputs since the frame" computed from the filed inputs against the digest the frame recorded; STATUS.md and `eng open` use it. The option and cost-line digests are 07b.
- **`meeting-prep` (CR-4)** loses its consent-before-capture role. Whether it survives as an ordinary note record is an open question (`specs/NEXT.md` RP-2); until answered it is an ordinary, non-human-act record.
- **`eng status` and the bridge (CR-18).** `eng status` is no longer "model-uncallable": a session reaches it through the command bridge (04b); a sealed room still shows as an opaque id with derived counts.
- **Light intake (CR-4, CR-4b).** `eng intake <file>` and `--paste` file material with provenance and nothing more; the CRM-takes-no-raw-intake rule goes (raw mail may be filed as a data-labelled file, 08a).
- **Text only:** where this spec says the provenance stamp is not a boundary because the OS write-deny is, read "deny rules and review are the protection" (DESIGN 2.6).

## Out of scope
Approvals, close, launcher (04b).

## Tests (write first)
**Added (CR-10, CR-7):** **W26a** (a gate's `severity`: warn prints `Next:` and blocks nothing, block stops only the named client-facing steps; and the status line counts new inputs since the frame against a frame digest in a fixture; the staleness of options, cost lines and package is W26b, owned by 07b). T5 (two clones concurrent; duplicate key; contradictory triage; cycle; forged attestation written by a session; a record with an object tag, never executed), T13a, T25 plan chain (overdue per person, stale plan, cycle, with a fixture of hand-written tasks; "tasks produced" re-runs in 07a), a record written under a human-act path by a session is rejected.

## Done when
Two clones work concurrently with no conflicts and the board is correct.

## Status block
(fill at the end)

### PR 2 status
Branch `spec/04a-records-2` (status, index, intake, people, pieces). PR 1 is merged; the overall block is written by the integrator.

**Done**
- `bwlib/clock.py` (seam: `set_clock`, `frozen`, `now`, `today`; no environment read), `bwlib/container.py` (the `.bw-container.json` marker reader, no symlinks or hardlinks), `registry/people.yaml` + `schemas/people.schema.json` + `bwlib/people.py` (repo-local email to person, unknown email refused with `Next:`, duplicate ids and emails refused case-insensitively, only the owner's no-reply address committed), `schemas/pieces.schema.json` + `pieces.validate`/strict `pieces.load` (id, kind, path, repo, owner, seal, pending, `b_prime` limited to `**`, `dir/**`, plain path; duplicates, nested paths, kind/seal/b_prime consistency; a test proves anything it accepts is accepted by `policy._bprime_paths` and stays inside the piece).
- `bwlib/index.py`: one card per validated record (formats.md fields), `.derived/index.json` plus a self-ignoring `.derived/.gitignore`, deterministic bytes, atomic write relative to a directory fd, symlink and hardlink refusal, only records with no blocking problem; `eng index build [<folder>]`; `.derived/` added to the main `.gitignore`.
- `bwlib/gates.py` + `bwlib/status.py`: STATUS.md (200-line cap with a pointer as the last line, digest of changes by record id, freshness line with a bounded fetch seam, tasks and OVERDUE per person, open findings, stale plan, cycles, unconfirmed dues, awaiting you, validation count); cheap example gate `X1` recomputed every call and never stored; expensive example gate `X2` stored as a `run` record with an inputs digest and shown `STALE`; `eng status [piece]` (read-only; counts only for sealed rooms; ids, enums and dates for a named open piece).
- `bwlib/intake.py`: `eng intake <file> [--to <folder>]` and `--paste` (staging confinement walked from a directory fd, symlink/hardlink/FIFO/size/empty/binary refusals, instruction filenames via `scan.FORBIDDEN_NAMES`, misfile guard fed by a provider function, provenance as a plain `intake` record, nothing written before every guard passes).
- Record layer additions: `run` (human-act) and `intake` (internal, plain) types and schemas; hardlink, FIFO, linked-record-directory and real-calendar-date checks; one-read snapshots (`load_all(raw=)`, `validate(loaded=)`); `Problem.blocks` so a cycle or contradictory triage stays visible instead of being hidden by exclusion.

**Tests passed** (`python3.13 -I machinery/lib/bwlib/runner.py --all`): unit 521 (306 before this PR), integration 126 (74 before). Written first and watched fail against the PR 1 tree (38 import or attribute errors, 5 failures, including a PR 1 hang on a FIFO in a record directory). T5 additions (two clones converge to byte-identical indexes and equal boards; FIFO, hardlink, linked directory, impossible date), T13a (freshness line against a real bare remote including behind/ahead, failed and hanging fetch; change a record, status changes, nothing stored, tree hash identical), T25 plan chain (overdue per person under the clock seam including the day boundary, stale plan, cycles, unconfirmed dues, awaiting you; hand-written fixture), people mapping, pieces validation, index determinism/atomicity/symlink refusal, status size limit, intake guards, no value echo, `eng status` and `eng intake` on no profile's allowlist.

**Not verified**
- No real network fetch (only a local bare remote and a fake `git` that hangs); no real GitHub, no real Touch ID or sandbox. `eng status` is model-uncallable (as built; CR-18 changes this) only because no profile allowlists `eng`; there is no run-time sentinel (04b builds the sentinel for human-act verbs).
- `eng open` and `eng close` do not exist yet: the index and STATUS.md writers (`index.write`, `status.write`, `status.seen_set`) are provided and tested but nothing calls them at open or close (04b wires them).
- Misfile guard: case, width, space and invisible-character folding only; look-alike letters from other scripts are not folded; plurals of an alias do not match (word boundaries). Alias quality (short or common aliases) is the registry's job (07a, T7).
- PDFs and images are refused (not text); conversion to confirmed text is 07a. The CRM takes no raw intake (typed imports are 08a).
- Assumptions made, not given by the spec: `must_know` is true for a `constraint` requirement and an `unsubscribe` or `do-not-contact` consent; an open finding is one with no `rejected`/`duplicate` triage (no "fixed" state exists yet); a due date counts toward OVERDUE only when `due_confirmed_by` is a registered person (the stamp is not a security boundary, a session can write any name); a stored run is "latest" by its second-precision stamp, and among runs in the same second the one on current inputs wins and a failure beats a pass.

**Surprises**
- PR 1 `load_all` blocked forever on a FIFO in a record directory and followed a symlinked record directory; both fixed here.
- The vendored `schemacheck` pattern check is `re.search`, so `$` accepts a trailing newline (`"2026-12-01\n"` passes a date pattern) and it echoes an unexpected property's name in its message. Mitigated in code (real-date check, `fullmatch` re-checks, name stripping); the vendored file is unchanged.
- Gate evaluation had to keep graph-level errors (cycles) visible: excluding the record that `validate` names would have hidden the cycle from the board.

**Proposed design changes**
- `specs/formats.md` index card example puts the free-text statement into `summary`; this PR builds summaries from enums, dates, ids and counts only (DESIGN 6.9: an instruction-like line in a card is obeyed unless fenced). Change the example to `"Requirement: need, source typed"`.
- DESIGN 4.1 `eng status`: state that the cross-piece board shows a sealed room as an opaque id with derived counts only, and that the per-room listing exists only as STATUS.md inside the room.
- Fix `schemacheck` to use `fullmatch` semantics for `pattern` (vendored change, needs an ADR and `eng vendor --write`).
- `.bw-container.json` gains optional `piece` and `scope`; a room's scope defaults to its folder name when that is an `rm_` id.

### Owner design changes (2026-11-17)
Built and merged parts stay as recorded. **To rework under CR-10 (gate `severity` in `gates.py` and the status wording), CR-7 (the new-inputs line), CR-4 (`meeting-prep` schema), CR-18 (`eng status` through the bridge).** Nothing here has been changed yet.