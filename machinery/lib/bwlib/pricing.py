"""The anonymous pricing history as a reference class (spec 07b; CR-11): what the price playbook reads.

Entries live in `bw-business/pricing/` (a CRM container; record type `pricing`, formats.md): a task class from a closed list, hours as
low, likely and bad-day, optional actual hours from the retro, a quarter. They carry NO client identity: the schema has no field that
could hold a room id, free text or an exact date. Until the relay verb is built (`specs/later.md`: `eng admin relay-pricing` is
deferred with 09b) a person fills them in by hand from the retro; this module only validates and summarises.

`reference` is the summary the price playbook shows next to an estimate: how many comparable entries there are and their medians. With
fewer than `THIN` entries it quotes NO figure (a median of two is one engagement's numbers) and gives only a size band; a cost line's
`reference_class` may still name the class while the note records that the history is thin.
"""
import os
import statistics
from pathlib import Path

from . import container, optionsmodel, records

THIN = 5
BUCKETS = ((8, "under 8 hours"), (24, "8 to 24 hours"), (80, "24 to 80 hours"), (None, "over 80 hours"))   # a size band, never a number


def bucket(hours):
    for limit, label in BUCKETS:
        if limit is None or hours < limit:
            return label


class PricingError(ValueError):
    pass


def business_dir(root=None, cfg=None):
    """The CRM folder that holds the pricing history, from the pieces registry and the per-machine tools file (cold review, minor 14:
    not a guessed layout beside the sealed repo). Raises PricingError when the registry cannot say."""
    from . import paths, pieces, tools
    try:
        root = Path(root) if root is not None else paths.tool_root()
        if cfg is None:
            try:
                cfg = tools.read_config(paths.config_dir() / "tools.json")
            except (ValueError, OSError):
                cfg = {}
        for pid, _repo, dest in pieces.destinations(root, cfg):
            if pid == "pc_business":
                return Path(dest)
    except (ValueError, OSError):
        pass
    raise PricingError("the CRM folder with the pricing history is not registered here")


def load(business_dir):
    """The VALIDATED pricing entries of a CRM container, `{id: entry}`. Raises PricingError when the folder is not a CRM container."""
    try:
        info = container.read(business_dir, "crm")
    except (container.ContainerError, OSError, ValueError):
        raise PricingError("the CRM folder with the pricing history is not available here") from None
    if info.kind != "crm":
        raise PricingError("the pricing history lives in the CRM folder")
    loaded = records.load_all(business_dir, "crm")
    problems = records.validate(business_dir, "crm", loaded=loaded)
    bad = {p.path for p in problems if p.level == "error" and p.blocks}
    return {i: e for i, e in loaded[0]["pricing"].items()
            if os.path.join(records.TYPES["pricing"]["dir"], i + ".json") not in bad}


def reference(entries, task_class):
    """`{n, thin, low, likely, bad_day, actual}` medians for one task class, or None when there is no entry for it."""
    if task_class not in optionsmodel.TASK_CLASSES:
        raise PricingError("the task class is not one of: %s" % ", ".join(optionsmodel.TASK_CLASSES))
    rows = [e for e in entries.values() if e["task_class"] == task_class]
    if not rows:
        return None
    med = lambda vals: statistics.median(vals)    # noqa: E731
    actuals = [e["actual_hours"] for e in rows if "actual_hours" in e]
    likely = med([e["hours"]["likely"] for e in rows])
    if len(rows) < THIN:
        # with one to four entries a median IS one engagement's numbers, and a room would be shown another client's work (minor 14):
        # only a size band is given until the history is big enough to hide any one entry
        return {"n": len(rows), "thin": True, "low": None, "likely": None, "bad_day": None, "actual": None, "actuals_n": len(actuals),
                "bucket": bucket(likely)}
    return {"n": len(rows), "thin": False, "low": med([e["hours"]["low"] for e in rows]), "likely": likely,
            "bad_day": med([e["hours"]["bad_day"] for e in rows]), "actual": med(actuals) if actuals else None,
            "actuals_n": len(actuals), "bucket": bucket(likely)}
