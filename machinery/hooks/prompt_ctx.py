#!/usr/bin/env python3
"""UserPromptSubmit hook of the PROJECT settings file (a plain tab, no launcher): adds the context shop's fenced first-guess
basket for a request about the workspace and nothing else. Never blocks, never prints a decision, never warns. Crash policy: log
and continue (exit 0, no output). Run as `"<python>" -I "<this file>" || exit 0`.
The logic is bwlib.hooks.run_plain; this file only finds the library and makes sure nothing can escape as a non-zero exit."""
import sys

try:
    import pathlib
    sys.dont_write_bytecode = True
    _lib = pathlib.Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(_lib / "lib"), str(_lib / "vendor")]
    from bwlib import hooks
    hooks.main_plain()
except BaseException:
    pass  # log and continue: a context aid never fails the prompt
sys.exit(0)
