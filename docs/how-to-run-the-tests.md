# How to run the tests (for someone who did not build this)

Run everything from the workspace folder with the `eng` wrapper. A **pass** looks like `unit: N test(s), 0 failure(s), 0 error(s) -> ok` for each tier you ran; a failure prints the test id and the line, and the run exits non-zero. The tests use synthetic data only and never touch your real configuration, your home or the network.

```
./machinery/bin/eng test --unit             # the fast tier: run it before every commit
./machinery/bin/eng test --integration      # real git, real files, a real terminal where needed
./machinery/bin/eng test --slow             # only the tests listed in tests/slow-tests.json
./machinery/bin/eng test --all              # unit + integration, slow tests included
./machinery/bin/eng test --unit -k roomgates   # only tests whose id contains the text
./machinery/bin/eng test --integration --durations 20   # print the 20 slowest tests
./machinery/bin/eng test --agent            # launches a real agent: costs the owner's usage
```

## The tiers
- **unit** (about 2,600 tests) and **integration** (about 500) are the normal two. `--unit` and `--integration` **skip the slow tests by default** and say how many they skipped; the slow tier is the roughly 60 tests of 2.5 seconds or more (real kernel sandbox probes, a real terminal, long git work) listed in `tests/slow-tests.json`. Run `--slow` (or `--all`) before a pull request merges. A listed id that no longer exists fails the run: edit the list in the same change that removes the test.
- **agent** launches a real agent with the owner's subscription: it is **not** part of `--all`, it is counted against a budget, and you run it only when asked.
- **Kernel tests** (the OS-sandbox generator) are opt-in under the default rules-only walls: set `BW_KERNEL_TESTS=1` to run them.

## The CPU limit
The owner's Mac must stay under 60% CPU. Every **full** tier goes through the limiter, one tier at a time and one after the other, never two full tiers at once:
```
/private/tmp/bw-limiter/limit-run.sh /opt/homebrew/bin/python3.13 -I "<your tree>/machinery/lib/eng.py" test --unit
```
(`docs/build/limit-run.sh` is the source; while the build runs, one shared copy with two slots lives at the path above, and nobody copies it or changes its slot folder.) It runs the tests at the lowest priority and waits for a free slot. A `-k` subset is short and skips the queue.

## In a worktree
In a git worktree, `machinery/bin/eng` points at the **main checkout** and would test the wrong tree. Call the interpreter on your own tree's file instead, as in the limiter line above.

## When a test fails
1. Read the id and the assertion. Run only that test with `-k <part of the id>`.
2. Fix the cause. Never edit or skip a test to make a run pass, and never lower a check.
3. If a failure only happens in the full run, run the same tier again on a clean tree (delete `__pycache__` under `tests/` and `machinery/`; the owner's `eng admin repin` is needed after control-plane changes).
Next: `./machinery/bin/eng doctor` if the whole suite cannot start.
