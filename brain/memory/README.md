# brain/memory

**Holds:** symptom notes shared by both operators (spec 03): `Symptom`, `Cause`, `Fix`, `Tags`, `Source` (a path in this repo that shows the evidence) and `Cost note`. Look one up with `eng brain lookup <words>`; checked by `bwlib/memory.py`. A note is added after a failure was met, never speculatively.

**Must never contain:** client information, credentials.
