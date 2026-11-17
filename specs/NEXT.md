# NEXT: questions and proposed additions

The building session writes here any question, proposed addition or plan bug (for example a test that cannot run in its owner's phase). The owner answers in the session; resolved items move to `docs/decisions.md`.

**Day-one questions D1 to D10 (with defaults) are in `specs/01d-external-and-decisions.md`: ask them in one message before any code.**

## Proposals and observations
- **N-1 (spec 01d, 2026-11-17): expected collaborators per repo.** The main repo already has a second collaborator (`JakePilly`), so `expected_collaborators` in `tools.json` should be a map per repo (`business-workspace`: 2; `bw-clients`, `bw-business`, `bw-outreach`: 1 until the owner shares them), checked by `eng doctor --online` and by the sub-repo creation recipe ("zero collaborators"). Proposed for spec 04b (doctor) and 06; default meanwhile: keep the single value (1) and have doctor report the observed collaborator list without failing for the main repo. Not blocking.
