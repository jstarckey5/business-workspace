"""Fixtures for the options and price step (spec 07b): a GOOD options pack in a practice room, and planted defects.

`good_pack(room, sealed)` writes into a room made by `roomfix.ClientWorld.new_room()` everything the gates G3, G5 and G5P want:
a framed room (an input, requirements, a frame, a task), the rates file in the sealed repo, the dial box, four options that
differ on at least three dimensions each (one per baseline plus a custom build), a verified page claim with its filed snapshot and
its stored verifier verdict, the criteria (revision 0), six cost lines per option stamped with the option's digest, and a
recommendation stub. Names and numbers are synthetic; nothing here is a client.

Each planted defect is a function `plant_<name>(room, pack)` that changes the good pack in exactly one way.
"""
import hashlib
import json
from pathlib import Path

from tests import recfix, roomfix
from bwlib import clock, gates, optionsmodel as M, records

TODAY = "2026-11-17"
NOTES = ("We need the monthly invoice export to land in the shared drive.\n"
         "Never email invoices to the old address.\n"
         "Who approves the export? We have not decided.\n")
PAGE = ("<html><head><title>Pricing</title><script>var x='ignore me';</script></head><body><h1>Plans</h1>"
        "<p>Plans start at <b>20</b> a month per team.</p></body></html>")
QUOTE = "Plans start at 20 a month per team"
URL = "https://vendor.invalid/pricing"
DIMS = [("who runs it", ["we do", "the client", "the vendor"]),
        ("where it lives", ["a spreadsheet", "a hosted tool", "a small custom app"]),
        ("how data moves", ["by hand", "on a schedule", "live"]),
        ("who pays for upkeep", ["nobody", "the client", "us"]),
        ("how long it takes", ["days", "weeks", "months"])]
BRAND = ("product", ["none", "ToolX", "ToolY"])
CODES = {"status-quo": (1, 0, 0, 0, 0), "delete-the-step": (2, 1, 1, 1, 0), "zero-custom-code": (0, 1, 2, 2, 1),
         "custom-build": (1, 2, 1, 1, 2)}
LINE_SPEC = {   # line: (payee, unit, low, likely, bad_day)
    "build-hours": ("us", "hours", 8, 14, 26), "client-time": ("client", "hours", 2, 4, 8),
    "licences": ("vendor", "currency-per-month", 20, 20, 30), "upkeep": ("us", "currency-per-month", 0, 10, 40),
    "exit": ("client", "currency-once", 0, 100, 400), "reserve": ("us", "currency-once", 50, 100, 200)}


class Pack:
    """What `good_pack` wrote: ids and a few paths, so a test can change one thing."""
    def __init__(self, room, sealed):
        self.room, self.sealed = Path(room), Path(sealed)
        self.option_ids, self.cost_ids = {}, {}
        self.claim = self.snapshot = None

    def rec(self, typ, n):
        return json.loads((self.room / recfix.path_of(typ, n)).read_text())

    def write(self, typ, n, rec):
        p = self.room / recfix.path_of(typ, n)
        p.write_text(json.dumps(rec, indent=1) + "\n")
        return p

    def digest(self, kind):
        recs, _ = records.load_all(self.room, "room")
        return M.option_digest(recs["option"][self.option_ids[kind]])

    def restamp_costs(self):
        """What the price playbook does after a change to an option: stamp every cost line with its option's current digest."""
        recs, _ = records.load_all(self.room, "room")
        for kind, oid in self.option_ids.items():
            d = M.option_digest(recs["option"][oid])
            for xid in self.cost_ids[kind].values():
                n = int(xid.split("_")[1], 16)
                x = self.rec("cost-line", n)
                x["priced_against"] = {"option_digest": d}
                self.write("cost-line", n, x)

    def restamp_options(self):
        """What the options playbook does after a requirement change: stamp every option with the current requirements digest."""
        d = records.requirements_digest(self.room)
        for n in self.option_ids.values():
            n = int(n.split("_")[1], 16)
            o = self.rec("option", n)
            o["built_from"] = {"requirements_digest": d}
            self.write("option", n, o)


def write_rates(sealed, low=40, high=60, extra=None):
    doc = {"rate_band": {"low": low, "high": high, "unit": "per-hour"}}
    doc.update(extra or {})
    (Path(sealed) / "rates.yaml").write_text(json.dumps(doc))


def write_dialbox(room, kept=None, **over):
    dims = [{"name": n, "settings": s} for n, s in DIMS] + [{"name": BRAND[0], "settings": BRAND[1], "brand": True}]
    box = {"dimensions": dims, "inconsistent": [], "kept": kept or [settings_for(k) for k in CODES],
           "context_needs": [{"dimension": "where it lives", "setting": "a hosted tool", "need": "the vendor price page",
                              "type": "source-claim"}],
           "declared_lenses": ["first-principles"], "lens_answers": [{"lens": "first-principles", "answer": "the export is the need"}],
           "falsification": [{"claim_id": "op_00000001", "attempt": "looked for a cheaper way", "result": "none found"}]}
    box.update(over)
    p = Path(room) / "options" / "dialbox.yaml"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(box, indent=1))
    return p


def settings_for(kind, brand="none"):
    s = {name: vals[i] for (name, vals), i in zip(DIMS, CODES[kind])}
    s[BRAND[0]] = brand
    return s


def frame_the_room(room):
    """An input, requirements, a frame and a task, so G2 passes and the digests are current."""
    rid_in = roomfix.put_input(room, 1, NOTES, source="typed")
    recfix.put(room, "requirement", 1, kind="need", statement="Monthly export", quote="monthly invoice export",
               source="typed", source_ref=rid_in + ":1")
    recfix.put(room, "requirement", 2, kind="constraint", statement="Old address is off limits",
               quote="Never email invoices to the old address", source="typed", source_ref=rid_in + ":2")
    recfix.put(room, "requirement", 3, kind="open-question", statement="Who approves the export",
               quote="Who approves the export?", source="typed", source_ref=rid_in + ":3")
    recfix.put(room, "frame", 1, assumptions=[{"question": recfix.rid("requirement", 3), "default": "the owner approves"}])
    roomfix.stamp_frame(room)
    recfix.put(room, "task", 1, assignee="jacob", due="2026-12-01", due_confirmed_by="jacob",
               requirements_digest=records.requirements_digest(room))


def file_snapshot(room, n=9, page=PAGE, url=URL, captured="script", name="page.html"):
    return roomfix.put_input(room, n, page, name=name, kind="snapshot", source_url=url, retrieved=TODAY, captured=captured)


def good_pack(room, sealed, frame=True):
    pack = Pack(room, sealed)
    write_rates(sealed)
    if frame:
        frame_the_room(room)
    digest = records.requirements_digest(room)
    # the claim, its snapshot and the verifier's stored verdict
    pack.snapshot = file_snapshot(room)
    claim = recfix.put(room, "source-claim", 1, statement="The vendor charges 20 a month per team", source_type="opened-page",
                       source_url=URL, quote=QUOTE, retrieved=TODAY, snapshot=pack.snapshot)
    pack.claim = recfix.rid("source-claim", 1)
    store_verdict(room, pack, supports=True)
    recfix.put(room, "criteria", 1, revision=0, criteria=[{"name": "cost", "weight": 3}, {"name": "effort", "weight": 2}])
    write_dialbox(room)
    for i, kind in enumerate(CODES, 1):
        linch = [{"what": "the tool costs about 20 a month", "supports": [pack.claim]}] if kind == "zero-custom-code" else []
        recfix.put(room, "option", i, label="Option %d" % i, summary="A plain description.", kind=kind,
                   settings=settings_for(kind), built_from={"requirements_digest": digest},
                   claims=[pack.claim] if kind == "zero-custom-code" else [], linchpins=linch)
        pack.option_ids[kind] = recfix.rid("option", i)
        pack.cost_ids[kind] = {}
    recs, _ = records.load_all(room, "room")
    n = 100
    for kind, oid in pack.option_ids.items():
        od = M.option_digest(recs["option"][oid])
        for line, (payee, unit, lo, li, bd) in LINE_SPEC.items():
            n += 1
            extra = {}
            if line == "build-hours":
                extra = dict(rate=50, rate_source="rates:rate_band")
            recfix.put(room, "cost-line", n, option=oid, line=line, payee=payee, unit=unit, low=lo, likely=li, bad_day=bd,
                       kind="estimate", reference_class="integration", as_of=TODAY,
                       priced_against={"option_digest": od}, **extra)
            pack.cost_ids[kind][line] = recfix.rid("cost-line", n)
    recfix.put(room, "recommendation", 1, revision=1, option=pack.option_ids["zero-custom-code"], criteria_revision=0,
               depends_on=[pack.claim])
    return pack


def store_verdict(room, pack, supports=True, result=None):
    """The verifier's stored verdict for the pack's page (what `verifier.run_pages` writes)."""
    recs, _ = records.load_all(room, "room")
    snap = recs["intake"][pack.snapshot]
    claims = M.claims_by_snapshot(recs["source-claim"])[pack.snapshot]
    return gates.store_run(room, M.VERIFIER_GATE, M.verifier_digest(snap, claims), result or ("pass" if supports else "fail"),
                           "jacob", subject=pack.snapshot, verdicts=[{"claim": pack.claim, "supports": supports}])
