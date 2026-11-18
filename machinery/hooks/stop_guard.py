#!/usr/bin/env python3
"""Stop hook (blueprint 7): block "done" while the records here do not validate, at most twice per session, never when the
harness says the stop hook is already active. Crash policy: EXIT 0 and write a BLOCKED record (exit 2 here made a session
loop, V:R4; an uncaught Python exception is exit 1). Never prints an allow decision. Run as `"<python>" -I "<this file>"`.
The logic is bwlib.hooks; if even importing it fails, this file writes the BLOCKED record itself and exits 0."""
import sys

try:
    import pathlib
    sys.dont_write_bytecode = True
    _lib = pathlib.Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(_lib / "lib"), str(_lib / "vendor")]
    from bwlib import hooks
    hooks.main("Stop")
except BaseException as _e:
    try:  # the library could not even be imported: leave the BLOCKED record by hand, still exit 0
        import json
        import os
        import time
        _d = os.path.join(os.environ.get("BW_STATE_DIR") or os.path.expanduser("~/.local/state/business-workspace"), "hooks")
        os.makedirs(_d, mode=0o700, exist_ok=True)
        with open(os.path.join(_d, "blocked.jsonl"), "a") as _fh:
            _fh.write(json.dumps({"event": "Stop", "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                  "code": "import-error", "error": type(_e).__name__}) + "\n")
    except BaseException:
        pass
sys.exit(0)
