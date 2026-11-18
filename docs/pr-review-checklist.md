# PR review checklist

For the second developer reviewing a pull request. Written for the real-data gate (spec 07d). The author never approves their own change: IV-N10 and the `Approved-by` rule need a second person. A review checks the claim, not the summary: reproduce it, try to break it.

## Before you read the diff
- [ ] The PR body says what it changes, what was tested on which tier with the counts, and what was **not verified** or not run. A PR that says "verified" for something it did not run is sent back.
- [ ] The branch is based on a recent `origin/main` and the author re-ran the tests after merging it.
- [ ] Synthetic data only: no real client, contact, address, name or credential anywhere in the diff, the tests or the fixtures. No client name outside the sealed repo.
- [ ] It was pushed through `machinery/bin/bw-push`, from the repository owner's GitHub account.

## The change
- [ ] Tests came first and fail on the old code (ask for the red run, or run the new tests against the base). Happy path, edge cases, error paths and no-regression are all covered.
- [ ] Adversarial pass: try to falsify the claim: wrong spellings, forged inputs, a path with a space, a symlink, an empty file, a second operator, a stale clone. A real find gets a test.
- [ ] Dead code is removed in the same PR; nothing is left behind a flag nobody sets.
- [ ] No check was weakened or skipped to pass. A removed check names the failure that justified removing it.
- [ ] Messages name files, fields and rules, never a value (a value may be a name or a secret).
- [ ] Every block and warning ends with `Next: <exact command>`.
- [ ] Specs, `specs/TESTS.md`, `specs/00-index.md` and the design are updated where the change touches them, and a deferred item (`specs/later.md`) is not built.

## Control plane (a stricter pass)
The control plane is `AGENTS.md`, `CLAUDE.md`, `brain/policy`, `brain/skills`, `machinery/**`, `registry/**`, templates, `tests/`, `docs/`, `design/`, `specs/` and the generated control files.
- [ ] It is on an admin branch and you, not the author, will approve it with `Approved-by` at the merge.
- [ ] Generated files match their sources: `./machinery/bin/eng brain skills --check` (never `--write` with a config that points at the real sealed repo) and the template-hash list.
- [ ] A change under `machinery/` means the owner runs `eng admin repin` after the merge before the next sealed launch (and deletes `__pycache__` under `tests/` and `machinery/`): the PR says so.
- [ ] No new way for a session to write a human-act record, read another client's folder or run `eng approve`.

## Tests
- [ ] Unit, then integration, then `--slow` all passed on the merged tree, run one tier after the other through the CPU limiter (`docs/how-to-run-the-tests.md`). The agent tier is run only when the change needs it and costs the owner's usage.
- [ ] `tests/slow-tests.json` has no id that no longer exists (the runner fails the run on one).
- [ ] `./machinery/bin/eng audit` has no new fail.

## Decide
- [ ] Approve, or write down each finding with the file and line and the test that would catch it. Say what you did **not** read or run.
