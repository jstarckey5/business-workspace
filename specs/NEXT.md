# NEXT: questions and proposed additions

The building session writes here any question, proposed addition or plan bug (for example a test that cannot run in its owner's phase). The owner answers in the session; resolved items move to `docs/decisions.md`.

**Day-one questions D1 to D10 (with defaults) are in `specs/01d-external-and-decisions.md`: ask them in one message before any code.**

## Proposals and observations
- **N-1 (spec 01d, 2026-11-17): expected collaborators per repo.** The main repo already has a second collaborator (`JakePilly`), so `expected_collaborators` in `tools.json` should be a map per repo (`business-workspace`: 2; `bw-clients`, `bw-business`, `bw-outreach`: 1 until the owner shares them), checked by `eng doctor --online` and by the sub-repo creation recipe ("zero collaborators"). Proposed for spec 04b (doctor) and 06; default meanwhile: keep the single value (1) and have doctor report the observed collaborator list without failing for the main repo. Not blocking.
- **N-2 (spec 01a results, 2026-11-17): design changes proposed after the spikes** (full list in `docs/spikes-summary.md`): (a) the 07a fence must be shape-preserving with a Bash matcher, and room profiles deny `Read` of PDF, image and notebook files because their results cannot be fenced; (b) hooks are never a boundary and never print `allow`; guards exit 2 on any failure; (c) `CLAUDE_CODE_TMPDIR` does not move the shell's `TMPDIR`, so the room profile must treat `/tmp/claude-501` as a writable path; (d) bare-name command denies are not a read control: rely on `denyRead` and the fence (DESIGN 6.4 wording to be corrected in spec 05a); (e) the prompt hook does not reach subagents (already designed around). Not blocking 02a; (a) to (d) are owned by 07a/05a/02a PR3.

