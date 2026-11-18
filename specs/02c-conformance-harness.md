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
Not started. **To be rescoped under WP6** (Codex parity, `docs/handoff-lighten-workspace.md`; CR-20): the probes above were written for an OS-sandbox room; under rules-only rooms they show what deny rules and hooks catch (DESIGN 5), not what a kernel can. Do not build from the In scope text until the rescoping is written here.
