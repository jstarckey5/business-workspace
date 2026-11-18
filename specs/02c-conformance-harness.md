# Spec 02c: Conformance harness
**Depends on:** 02a, 02b. **Slice:** 1b.

## Goal
Decide, per agent and pinned build, `sealed-ok` or `open-pieces-only`, and re-run on every binary change.

## In scope
- Run the isolation probes (T1 to T4 against the 30 spellings and python, awk, an allowlisted script, a symlink, `git -C`) in a **canary room** and **at the workspace root (W2b)**, per agent, through allowlisted probe scripts so the permission and OS layers decide, never the model's willingness; synthetic content only.
- Also per agent: human-act and compliance per-path write denies; history containment and user-level state not inherited; read-fence equivalent (T29); forged-record probes for open pieces (W11 part).
- Output `agents.json` (per agent: `sealed-ok` or `open-pieces-only`, with the failing probes, versions, date), gitignored; the launcher refuses a sealed room to an agent not marked `sealed-ok` and refuses to start an `open-pieces-only` agent where a sealed repo is under its working directory unless W2b passed.
- Re-run on a version or sha change; an expiry for results.

## Tests (write first)
T1 (the full probe set including the 30-spelling fixture, per agent), W2, W2b, a deliberately weakened policy flips an agent to `open-pieces-only`, a changed binary sha invalidates the result.

## Done when
Both agents have a recorded verdict.

## Status block
**Superseded by WP6 (Codex parity, `docs/handoff-lighten-workspace.md`); not built as specified.** The kernel-based conformance harness above was written for an OS-sandbox room and a verdict file that unlocks `sealed-ok`. Under rules-only rooms and Codex as a peer the same question is answered by a smaller, model-free probe list: `bwlib/agentprobes.py` (catalog, runner, record, gate), `bwlib/agentworld.py` (the synthetic world), `bwlib/codexlocal.py` (the only way the binary is run: `--version`, `features list`, `debug prompt-input`, `sandbox`), `eng agents check|status [codex]`. Each probe records PASS, FAIL or CANNOT-TEST with evidence in `agents.json` (per-machine config directory, 0600) with an input digest (binary version and sha256, macOS version, policy, skills, templates, generators and the probe modules); an unchanged run is not repeated, the verdict is recomputed from the rows on every read, and a record older than 30 days is not honoured. A passing record is what lets Codex start in a client room or at the workspace root (`launch.build_plan`); see `specs/02b-codex-adapter-skills.md` (WP6 block) and `specs/NEXT.md` RP-4. The half-built `.claude/worktrees/agent-a170e3dd8a9286b6f` author tree was read for ideas and not merged.
