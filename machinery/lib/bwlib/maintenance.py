"""The weekly maintenance reminder (spec 03; DESIGN 3.4: weekly, shown as due in `eng status`, no scheduler).

`eng audit` records the date of its last run and the counts of failing and warning findings in
`<state dir>/maintenance.json`; `eng status` reads it and says whether the next audit is due. Typed fields only (a date
and two counts). The reader never raises: a missing, corrupt, oversized, symlinked or hostile file reads as 'never run'.
The writer refuses a symlinked directory, never follows a symlink at the file, and writes the file atomically (0600) in a
private directory (0700).
"""
import datetime as dt
import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

from . import clock

FILE = "maintenance.json"
INTERVAL_DAYS = 7
MAX_BYTES = 4096
NEXT = "Next: ./machinery/bin/eng audit"


class MaintenanceError(Exception):
    pass


@dataclass
class State:
    status: str                  # never | ok | due | failing
    last: object = None          # date or None
    days: object = None          # days since the last run
    fails: int = 0
    warns: int = 0


def _count(v):
    return isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 1_000_000


def audit_state(state_dir, today=None):
    today = today or clock.today()
    try:
        f = Path(state_dir) / FILE
        lst = os.lstat(f)
        if stat.S_ISLNK(lst.st_mode) or not stat.S_ISREG(lst.st_mode) or lst.st_size > MAX_BYTES:
            return State("never")
        rec = json.loads(f.read_text(encoding="utf-8"))["audit"]
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", rec["date"]) or not _count(rec["fail"]) or not _count(rec["warn"]):
            return State("never")
        last = dt.date.fromisoformat(rec["date"])
    except (OSError, ValueError, KeyError, TypeError):
        return State("never")
    days = (today - last).days
    if rec["fail"] > 0:
        status = "failing"
    else:
        status = "due" if days >= INTERVAL_DAYS else "ok"
    return State(status, last, days, rec["fail"], rec["warn"])


def line(state_dir, today=None):
    s = audit_state(state_dir, today)
    if s.status == "never":
        return "maintenance: weekly audit never run. " + NEXT
    if s.status == "failing":
        return "maintenance: the last audit (%s) had %d failing finding(s). %s" % (s.last.isoformat(), s.fails, NEXT)
    if s.status == "due":
        return "maintenance: weekly audit due (last run %s, %d days ago). %s" % (s.last.isoformat(), s.days, NEXT)
    due = s.last + dt.timedelta(days=INTERVAL_DAYS)
    return "maintenance: weekly audit ok (last run %s; next due %s)" % (s.last.isoformat(), due.isoformat())


def record_audit(state_dir, today, *, fails, warns):
    if not (_count(fails) and _count(warns)):
        raise MaintenanceError("the counts must be small non-negative integers")
    d = Path(state_dir)
    try:
        if d.is_symlink():
            raise MaintenanceError("the state directory must be a real directory, not a symlink")
        os.makedirs(d, mode=0o700, exist_ok=True)
        if not stat.S_ISDIR(os.lstat(d).st_mode):
            raise MaintenanceError("the state directory must be a real directory")
        os.chmod(d, 0o700)
        tmp = d / ("." + FILE + ".tmp")
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"audit": {"date": today.isoformat(), "fail": fails, "warn": warns}}) + "\n")
        os.replace(tmp, d / FILE)
    except OSError as e:
        raise MaintenanceError("the state could not be written (%s)" % type(e).__name__) from None
