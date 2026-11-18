#!/usr/bin/env python3
"""SessionStart hook (spec 05a): after a compaction or a clear the context shop begins a new epoch, so what the prompt hook
delivered earlier is delivered again. Prints nothing and never blocks; crash policy: log and continue (exit 0, no output).
Run as `"<python>" -I "<this file>"`. The logic is bwlib.hooks and bwlib.ctxhook; this file only finds the library and
makes sure nothing can escape as a non-zero exit."""
import sys

try:
    import pathlib
    sys.dont_write_bytecode = True
    _lib = pathlib.Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(_lib / "lib"), str(_lib / "vendor")]
    from bwlib import hooks
    hooks.main("SessionStart")
except BaseException:
    pass  # log and continue: this hook never fails the session
sys.exit(0)
