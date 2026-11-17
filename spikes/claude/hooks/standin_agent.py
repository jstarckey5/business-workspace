#!/usr/bin/env python3
"""Stand-in 'agent' for the launcher spike: takes --room <opaque id> [--prompt-file <path>], consumes the first
prompt (the file, which it deletes, or standard input), prints one JSON line proving what it received (a digest,
never the text), then sleeps so a second process can read its argv and environment. Makes no model call."""
import hashlib
import json
import os
import signal
import stat
import sys
import time


def main(argv):
    room, pfile = None, None
    it = iter(argv)
    for a in it:
        if a == "--room":
            room = next(it, None)
        elif a == "--prompt-file":
            pfile = next(it, None)
    mode, consumed = None, None
    if pfile:
        mode = "%04o" % stat.S_IMODE(os.stat(pfile).st_mode)
        with open(pfile, "rb") as fh:
            data = fh.read()
        os.unlink(pfile)
        consumed = not os.path.exists(pfile)
    elif sys.stdin is not None and not sys.stdin.isatty():
        data = sys.stdin.buffer.read()
    else:
        data = b""
    print(json.dumps({"ready": True, "pid": os.getpid(), "room": room, "prompt_sha256": hashlib.sha256(data).hexdigest(),
                      "prompt_bytes": len(data), "prompt_file_mode": mode, "prompt_file_consumed": consumed,
                      "stdin_isatty": bool(sys.stdin is not None and sys.stdin.isatty())}))
    sys.stdout.flush()
    signal.signal(signal.SIGTERM, lambda *_: os._exit(0))
    for _ in range(600):
        time.sleep(0.2)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
