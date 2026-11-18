#!/usr/bin/env python3
"""UserPromptSubmit hook: WARN ONLY (blueprint 7). Prints at most a `systemMessage` for the person; never blocks and never
prints an allow decision. Crash policy: log and continue (exit 0, no output). Run as `"<python>" -I "<this file>"`.
The logic is bwlib.hooks; this file only finds the library and makes sure nothing can escape as a non-zero exit."""
import sys

try:
    import pathlib
    sys.dont_write_bytecode = True
    _lib = pathlib.Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(_lib / "lib"), str(_lib / "vendor")]
    from bwlib import hooks
    hooks.main("UserPromptSubmit")
except BaseException:
    pass  # log and continue: a warn-only hook never fails the prompt
sys.exit(0)
