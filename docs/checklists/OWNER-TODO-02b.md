# Owner TODO entries from spec 02b (to be merged into OWNER-TODO.md by the lead)

Spec 02b is **built; the parts that need a real session are awaiting owner verification**. Codex stays `open-pieces-only`. Nothing below was run by the builder: no Codex agent session (O-3 is unanswered) and no headless Claude call (the allowance for this build was 0).

- [ ] **02b-1** Run the Claude half of W17 (the model-visible skill list of a real Claude session). About 6 headless calls, counted against the D4 budget; ask before running if the budget is spent.
  Run: `./machinery/bin/eng test --agent` (only `tests/agent/test_w17_skills_claude.py` is new; the wall tests from 02a are in the same tier, use `-k test_w17` to run only these).
  Expected (prediction): the project skills of a piece launch are exactly the generated ones (the main repo's root skills may also appear: either is accepted and the failure message says which held); the root launch lists `index`, `new-piece` and `router` beside the harness's own; a request to invoke `new-piece` never returns its body and a request to invoke `router` does.
  Unverified until then: the init event's field for skills, whether it lists a `disable-model-invocation` skill, how the Skill tool words a refusal, and whether Claude lists the main repo's `.claude/skills` from inside a nested piece. A first-run failure may be the test's assumption, not the product.

- [ ] **02b-2** Confirm the Codex half of W17 and the zero-tool assertion in a real session (part of `docs/checklists/01b.md` items 8 and 9, no new work): after step 8.2 and 9.4 paste the session's own tool list and skill list through `bwlib.codex_adapter.tool_list_problems` (it prints one problem per spawn, messaging or unexpected tool; an empty list is a failure) and compare the skill list with `bwlib.skillsgen.model_visible`. The local twin (`debug prompt-input`) already passes in `tests/integration/test_codex_adapter_live.py`; the question is whether a real session shows the same.
  Unblocks: the "real session" reasons in `codex_adapter.OPEN_PIECES_ONLY_REASONS`; Codex stays `open-pieces-only` while item 1 (the read fence) is unrecorded.

- [ ] **02b-3** Confirm the Codex first prompt for a playbook, `$<skill>` (checklist step 9.3), and that the adapter's config keys are accepted by `--strict-config` in a real session (the launch passes it; steps 8.2 and 9.4). If a key is rejected, the launch fails closed with Codex's own message and `codex_adapter.build_config` is corrected.

- [ ] **02b-4** After merging: run `./machinery/bin/eng brain skills --write` in the owner's checkout, review the diff in each cloned piece (`AGENTS.md`, `CLAUDE.md`, skills), commit it in each piece repo, then `./machinery/bin/eng repin` at a terminal (the generated files are pinned). Run again after any change to `AGENTS.md`, `brain/policy`, `brain/skills`, `registry/pieces.yaml`, `design/standing-orders.txt` or `machinery/templates`, and after `eng admin new-piece`.
