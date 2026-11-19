"""Send-time checks of a client pack (spec 07b, cold review major 4; spec 04b's `PACK_CHECKS` seam).

A room session may write `deliverables/**`, and the renderer leaves files it did not write alone, so a pack folder can hold a hand-edited
number or an extra file that no gate ever saw. `eng approve --pack <slug>` therefore asks this module, in the PERSON's unsandboxed process,
whether the folder is exactly what the renderer would write from the room's records TODAY: it re-renders in memory and compares bytes,
refuses any extra file, and the re-render carries the gates' own reasons (a late input, a changed requirement, a price older than 30 days
on the day of sending). The `Prepared on` date is the one the render wrote, so the check does not fail merely because days have passed;
the PRICE AGE is what is re-checked against today.

The registry is keyed by pack kind (the folder name under `deliverables/`). `options-pack` is built here; the package of spec 07c adds its
own by putting a function in `EXTRA` (or by editing `kinds()`): a callable `(room root, slug) -> [problem strings]`, empty when the pack
is exactly what its renderer produces now. A folder of an unknown kind has no checker here and passes this check (the other checks and
the person's own reading stand).
"""
import os
import re
import stat
from pathlib import Path

EXTRA = {}          # later specs register here: {pack kind: callable(root, slug) -> [problems]}
DATE_LINE = re.compile(r"Prepared on (\d{4}-\d{2}-\d{2})\.\n?\Z")


def _read(path):
    lst = os.lstat(path)
    if not stat.S_ISREG(lst.st_mode) or lst.st_nlink > 1:
        raise OSError("not a plain file")
    return Path(path).read_bytes()


def _options_pack(root, slug):
    from . import optionspack
    d = Path(root) / "deliverables" / slug
    try:
        names = sorted(os.listdir(d))
    except OSError:
        return ["the pack folder cannot be read"]
    if names != sorted(optionspack.NAMES):
        return ["the pack folder must hold exactly the two files the renderer writes (%s), nothing else" % ", ".join(optionspack.NAMES)]
    try:
        md, html = _read(d / optionspack.NAMES[0]), _read(d / optionspack.NAMES[1])
        m = DATE_LINE.search(md.decode("utf-8"))
        if not m:
            return ["the pack has no 'Prepared on <date>' line, so it was not written by the renderer"]
        doc = optionspack.build(root, m.group(1))
        if doc.held_back:
            return ["the options pack would be held back now: " + "; ".join(doc.held_back[:6])]
        scan = optionspack.scan(doc)
        if scan:
            return ["the options pack would fail the plain-language scan now: " + "; ".join(scan[:4])]
        if md != optionspack.to_markdown(doc).encode("utf-8") or html != optionspack.to_html(doc).encode("utf-8"):
            return ["the pack differs from what the records produce now (a file was edited, or the records changed since it was "
                    "rendered): render it again with eng close"]
    except Exception as e:   # noqa: BLE001 (a check that cannot run is a refusal, never a pass)
        return ["the pack could not be checked (%s)" % type(e).__name__]
    return []


def kinds():
    from . import packagedoc      # the package of spec 07c: G7 (source and rendered bytes), G6 (the panel) and the price age
    out = {"options-pack": _options_pack, packagedoc.SLUG: packagedoc.send_time_problems}
    out.update(EXTRA)
    return out


def check(root, slug):
    """The problems with the pack folder `deliverables/<slug>` (empty: it is exactly what its renderer produces now)."""
    fn = kinds().get(slug)
    return fn(root, slug) if fn else []
