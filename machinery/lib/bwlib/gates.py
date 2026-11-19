"""Gates: the framework (spec 04a; blueprint 4.2). One tiny example gate of each kind; the real G-gates belong to
later specs.

- A CHEAP gate is a pure function of the records and is RECOMPUTED every time `status` runs. Its result is stored
  nowhere: there is no cache in this module, so it cannot go stale.
- An EXPENSIVE gate is a run stored as a `run` record (`records/runs/`, written by the runner) with the digest of
  its inputs. It shows STALE when that digest no longer equals the digest of the gate's current inputs; "stale" is
  computed on every read, never stored.

Example ids are `X1` and `X2` so they can never be mistaken for a real G-gate.

SEVERITY (CR-10, DESIGN 4.2): every gate is `warn` or `block`. A failing gate WARNS (says what is missing and what to run) at
every step of the work and never stops saving work or opening the next step. Only a gate whose severity is `block` can stop
something, and only the thing it guards: what a client will see (the render of a client document, `eng approve --pack`, the
start of Implement). `blocking()` is the one place that reads it.
"""
import json
import os
import re
from dataclasses import dataclass

from . import clock, records

CHEAP, EXPENSIVE = "cheap", "expensive"
GATE_ID = re.compile(r"[A-Z][A-Za-z0-9-]{0,15}")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
PERSON = re.compile(r"[a-z][a-z0-9-]{1,31}")
RUNNER_VERB = "runner"
SEVERITIES = ("warn", "block")
NOT_PASSING = ("FAIL", "STALE", "NOT RUN")


@dataclass(frozen=True)
class Gate:
    id: str
    title: str
    kind: str
    check: object = None    # cheap: ctx -> (ok, note)
    inputs: object = None   # expensive: ctx -> digest of the gate's current inputs
    severity: str = "warn"  # warn: says what is missing, never stops anything; block: stops what a client will see

    def __post_init__(self):
        if self.severity not in SEVERITIES:
            raise ValueError("a gate's severity is warn or block")


def _plan_current(ctx):
    stale, cycles = len(ctx["stale_plan"]), len(ctx["cycles"])
    if not stale and not cycles:
        return True, "tasks match the requirements and have no dependency cycle"
    return False, "%d stale task(s), %d dependency cycle(s)" % (stale, cycles)


def example_gates():
    return [
        Gate("X1", "plan-current (example cheap gate)", CHEAP, check=_plan_current),
        Gate("X2", "requirements-reviewed (example expensive gate)", EXPENSIVE,
             inputs=lambda ctx: ctx["requirements_digest"]),
    ]


def _latest(runs, gate_id, current):
    """The newest run of this gate by its stamp (second precision). Several runs in the same second cannot be told
    apart by time, so among them: a run on the CURRENT inputs beats one on older inputs, and a failure beats a pass
    (never the optimistic reading), then the id breaks any remaining tie deterministically."""
    mine = [r for r in runs.values() if r["gate"] == gate_id]
    if not mine:
        return None
    newest = max(r["provenance"]["at"] for r in mine)
    tied = [r for r in mine if r["provenance"]["at"] == newest]
    return max(tied, key=lambda r: (r["inputs_digest"] == current, r["result"] == "fail", r["id"]))


def evaluate(runs, ctx, gates=None):
    """[{id, title, kind, state, note}] for every gate. `runs` is {id: run record} of VALIDATED runs only."""
    out = []
    for g in sorted(gates or example_gates(), key=lambda g: g.id):
        if g.kind == CHEAP:
            ok, note = g.check(ctx)
            state = "PASS" if ok else "FAIL"
        else:
            current = g.inputs(ctx)
            run = _latest(runs, g.id, current)
            if run is None:
                state, note = "NOT RUN", "no stored run"
            elif run["inputs_digest"] != current:
                state, note = "STALE", "the stored run of %s no longer matches its inputs; run it again" % run["created"]
            else:
                state = "PASS" if run["result"] == "pass" else "FAIL"
                note = "stored run of %s" % run["created"]
        out.append({"id": g.id, "title": g.title, "kind": g.kind, "state": state, "note": note, "severity": g.severity})
    return out


def blocking(results):
    """The evaluated gates that BLOCK: severity block and not passing (a failure, a stale run or a run never made). A warn gate
    never appears here, whatever its state."""
    return [g for g in results if g.get("severity") == "block" and g["state"] in NOT_PASSING]


def store_run(root, gate_id, inputs_digest, result, person, subject=None, verdicts=None, tokens=None):
    """Store an expensive-gate run as a `run` record (the runner's act; the stamp is not a security boundary). A verifier run
    (spec 07b) also names the filed snapshot it judged (`subject`) and a verdict per claim (`verdicts`: [{claim, supports}])."""
    if not (isinstance(gate_id, str) and GATE_ID.fullmatch(gate_id)):
        raise ValueError("bad gate id")
    if not (isinstance(inputs_digest, str) and DIGEST.fullmatch(inputs_digest)):
        raise ValueError("bad inputs digest")
    if result not in ("pass", "fail"):
        raise ValueError("result must be pass or fail")
    if not (isinstance(person, str) and PERSON.fullmatch(person)):
        raise ValueError("bad person id")
    spec = records.TYPES["run"]
    directory = records.ensure_plain_dir(root, spec["dir"])
    rid = records.new_id(directory, spec["prefix"])
    final = directory / (rid + ".json")
    tmp = directory / ("." + rid + ".tmp")
    rec = {"id": rid, "created": clock.today_iso(), "gate": gate_id, "inputs_digest": inputs_digest,
           "result": result, "provenance": {"verb": RUNNER_VERB, "person": person, "at": clock.now_iso()}}
    if subject is not None:
        rec["subject"] = subject
    if verdicts is not None:
        rec["verdicts"] = verdicts
    if tokens:          # an attack-panel agent's token counts (the run ledger, spec 07c)
        rec["tokens"] = {k: int(v) for k, v in tokens.items() if k in ("input", "output") and isinstance(v, int)}
    try:
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
        with os.fdopen(fd, "w") as fh:
            fh.write(json.dumps(rec, indent=1) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, final)
    except BaseException:
        for p in (tmp, final):
            try:
                os.unlink(p)
            except OSError:
                pass
        raise
    return final
