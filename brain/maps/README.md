# brain/maps

**Holds:** `PIECES.md` (the piece map), `FLOWS.md` (one line per profile) and `CHANGE-IMPACT.md` (if a fact changes, re-check what depends on it); opaque ids only (spec 03). `eng audit` checks them against `registry/pieces.yaml`, `brain/policy` and what is cloned (drift). A new piece is added by the new-piece script (spec 06) using `bwlib/maps.py`'s line writer.

**Must never contain:** client names.
