"""The anonymous pricing history as a reference class (spec 07b; CR-11): what the price playbook reads.

Entries live in `bw-business/pricing/` (a CRM container; record type `pricing`, formats.md): a task class from a closed list, hours as
low, likely and bad-day, optional actual hours from the retro, a quarter. They carry NO client identity: the schema has no field that
could hold a room id, free text or an exact date. Until the relay verb is built (`specs/later.md`: `eng admin relay-pricing` is
deferred with 09b) a person fills them in by hand from the retro; this module only validates and summarises.

`reference` is the summary the price playbook shows next to an estimate: how many comparable entries there are and their medians. With
fewer than `THIN` entries it says so plainly (a median of two is not a reference class) and a cost line's `reference_class` may still
name the class while the note records that the history is thin.
"""
import os
import statistics
from pathlib import Path

from . import container, optionsmodel, records

THIN = 5


class PricingError(ValueError):
    pass


def business_dir_for_room(room):
    """`<workspace>/pieces/business` beside the sealed repo that holds the room (`<workspace>/pieces/clients/<room>`)."""
    return Path(os.path.realpath(room)).parent.parent / "business"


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
    return {"n": len(rows), "thin": len(rows) < THIN, "low": med([e["hours"]["low"] for e in rows]),
            "likely": med([e["hours"]["likely"] for e in rows]), "bad_day": med([e["hours"]["bad_day"] for e in rows]),
            "actual": med(actuals) if actuals else None, "actuals_n": len(actuals)}
