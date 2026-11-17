"""The identifier provider seam: where the scanners get client names (DESIGN 2.2).

`provider(root, cfg)` returns a callable that yields every client name, alias, domain and canary known to the sealed
registry, read as the human from an unsandboxed terminal. It fails closed: a sealed repo that is expected (registered
and not pending) but is not cloned or not readable raises IdentifiersUnavailable, so a check never reports "clean"
because it could not look. While every sealed piece is pending there are no names to find and the answer is empty.
Nothing here is ever called from a model session; tests pass their own callable instead.
"""
import os
from pathlib import Path

from . import intake, pieces


class IdentifiersUnavailable(Exception):
    pass


NEXT = "Next: run ./setup.sh to clone the sealed repo, then ./machinery/bin/eng doctor"


def provider(root, cfg=None):
    cfg = cfg or {}

    def read():
        try:
            registry = {p["id"]: p for p in pieces.load(root)}
            names = []
            for pid, _repo, dest in pieces.destinations(root, cfg):
                p = registry[pid]
                if not p["seal"] or p.get("pending", True):
                    continue
                if not os.path.lexists(os.path.join(dest, ".git")):
                    raise IdentifiersUnavailable("the sealed repo is expected but is not cloned here, so client names "
                                                 "cannot be checked. " + NEXT)
                for vals in intake.registry_aliases(Path(dest)).values():
                    names += vals
            return names
        except IdentifiersUnavailable:
            raise
        except Exception:
            raise IdentifiersUnavailable("the client registry could not be read, so client names cannot be checked. "
                                         + NEXT) from None

    return read
