"""Spec 11 (trimmed): the operating rituals as reminders, and version pinning with a drift warning.

There is no scheduler (DESIGN 3.4): `eng status` shows three lines (weekly doctor, backup last verified, the quarterly drills)
and `eng doctor` warns when a pinned tool changed or left its tested range. Dates only; the dates live in the per-machine state
folder (`backup.json`, written by `eng backup`, and `ops.json`, written by `eng doctor` and `eng drills record`). Every file read
here is hostile input: a missing, corrupt, oversized, symlinked or future-dated file reads as 'never', so a clumsy or hostile file
cannot make a reminder look current by a far-future date (a file that names today's date can: the state folder is protected by the
OS write-deny like every state file, DESIGN 2.6). Nothing here is a gate; a reminder that is ignored blocks nothing.

Version pinning (DESIGN 2.5): the per-machine tools file already holds an absolute path, the real path, the sha256 and the version
of each tool, written by `./setup.sh`. The tested range of each agent and of Python is in `registry/tool-versions.yaml` (reviewed
by the other operator like any control-plane file). A changed file or a version outside the range warns; the launcher keeps
refusing a changed agent binary.
"""
import datetime as dt
import json
import os
import re
import stat
import sys
from pathlib import Path

from . import clock, jsonio, terminal, tools

OPS_FILE = "ops.json"
BACKUP_FILE = "backup.json"
RANGES_FILE = "registry/tool-versions.yaml"
MAX_BYTES = 4096
DOCTOR_DUE_DAYS = 7
BACKUP_DUE_DAYS = 7
DRILL_DUE_DAYS = 92
DRILLS = ("restore", "deletion", "review")
RECORDABLE = ("deletion", "review")           # the restore drill is proven only by a real `eng backup restore`
RUNBOOK_UPDATE = "docs/runbooks/update-tools.md"
RUNBOOK_DRILLS = "docs/runbooks/quarterly-drills.md"
DRILLS_USAGE = "usage: eng drills | eng drills record <deletion|review>"


class OpsError(Exception):
    pass


# ---- reading hostile state files ----

def _read(state_dir, name):
    try:
        f = Path(state_dir) / name
        st = os.lstat(f)
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode) or st.st_size > MAX_BYTES:
            return {}
        obj = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return obj if isinstance(obj, dict) else {}


def _date(value, today):
    """A plain YYYY-MM-DD that is not in the future, else None (a future date must never make a reminder look current)."""
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return None
    try:
        d = dt.date.fromisoformat(value)
    except ValueError:
        return None
    return d if d <= today else None


def backup_dates(state_dir, today=None):
    today = today or clock.today()
    have = _read(state_dir, BACKUP_FILE)
    verified = have.get("last_verified", have.get("verified"))     # `verified` is the older single key
    return {"last_backup": _date(have.get("last_backup"), today), "last_verified": _date(verified, today),
            "last_restore_check": _date(have.get("last_restore_check"), today)}


def doctor_state(state_dir, today=None):
    today = today or clock.today()
    rec = _read(state_dir, OPS_FILE).get("doctor")
    if not isinstance(rec, dict):
        return None
    d, fails = _date(rec.get("date"), today), rec.get("fail")
    if d is None or not _count(fails):
        return None
    return d, fails


def drill_dates(state_dir, today=None):
    today = today or clock.today()
    have = _read(state_dir, OPS_FILE).get("drills")
    have = have if isinstance(have, dict) else {}
    return {"restore": backup_dates(state_dir, today)["last_restore_check"],
            "deletion": _date(have.get("deletion"), today), "review": _date(have.get("review"), today)}


def _count(v):
    return isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 1_000_000


# ---- the three status lines ----

def lines(state_dir, today=None):
    today = today or clock.today()
    return [_doctor_line(state_dir, today), _backup_line(state_dir, today), _drill_line(state_dir, today)]


def _doctor_line(state_dir, today):
    nxt = "Next: ./machinery/bin/eng doctor"
    s = doctor_state(state_dir, today)
    if s is None:
        return "doctor: never run (due weekly). " + nxt
    last, fails = s
    days = (today - last).days
    if fails:
        return "doctor: the last run (%s) failed, %d failing check(s). %s" % (last.isoformat(), fails, nxt)
    if days >= DOCTOR_DUE_DAYS:
        return "doctor: weekly check due (last run %s, %d days ago). %s" % (last.isoformat(), days, nxt)
    return "doctor: weekly check ok (last run %s; next due %s)" % (
        last.isoformat(), (last + dt.timedelta(days=DOCTOR_DUE_DAYS)).isoformat())


def _backup_line(state_dir, today):
    d = backup_dates(state_dir, today)
    create = 'Next: ./machinery/bin/eng backup create --to "<second location>", then verify it'
    if d["last_verified"] is None:
        if d["last_backup"] is not None:
            return 'backup: made %s but never verified. Next: ./machinery/bin/eng backup verify "<generation folder>"' % (
                d["last_backup"].isoformat())
        return "backup: none verified yet (required before real data). " + create
    days = (today - d["last_verified"]).days
    if days >= BACKUP_DUE_DAYS:
        return "backup: last verified %s (%d days ago), due weekly. %s" % (d["last_verified"].isoformat(), days, create)
    return "backup: last verified %s (%d days ago)" % (d["last_verified"].isoformat(), days)


def drills_due(state_dir, today=None):
    today = today or clock.today()
    dates = drill_dates(state_dir, today)
    return [n for n in DRILLS if dates[n] is None or (today - dates[n]).days >= DRILL_DUE_DAYS]


def _drill_line(state_dir, today):
    due = drills_due(state_dir, today)
    if not due:
        dates = drill_dates(state_dir, today)
        return "drills: all three current (%s)" % ", ".join("%s %s" % (n, dates[n].isoformat()) for n in DRILLS)
    return "drills: due quarterly: %s. Next: ./machinery/bin/eng drills" % ", ".join(due)


# ---- writing (atomic, private, never through a symlink) ----

def _write(state_dir, mutate):
    d = Path(state_dir)
    try:
        if d.is_symlink():
            raise OpsError("the state directory must be a real directory, not a symlink")
        os.makedirs(d, mode=0o700, exist_ok=True)
        if not stat.S_ISDIR(os.lstat(d).st_mode):
            raise OpsError("the state directory must be a real directory")
        os.chmod(d, 0o700)
        data = _read(d, OPS_FILE)
        mutate(data)
        tmp = d / ("." + OPS_FILE + ".tmp")
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(data, sort_keys=True) + "\n")
        os.replace(tmp, d / OPS_FILE)
    except OSError as e:
        raise OpsError("the state could not be written (%s)" % type(e).__name__) from None


def record_doctor(state_dir, today, *, fails):
    if not _count(fails):
        raise OpsError("the count must be a small non-negative integer")
    _write(state_dir, lambda data: data.__setitem__("doctor", {"date": today.isoformat(), "fail": fails}))


def record_drill(state_dir, name, today):
    if name not in RECORDABLE:
        raise OpsError("only %s can be recorded by hand; the restore drill is proven by `eng backup restore`" % " and ".join(RECORDABLE))

    def mutate(data):
        drills = data.get("drills") if isinstance(data.get("drills"), dict) else {}
        drills[name] = today.isoformat()
        data["drills"] = drills
    _write(state_dir, mutate)


def drills_main(argv, *, state_dir, open_tty=terminal.open_tty, out=sys.stdout, err=sys.stderr, today=None):
    """`eng drills` prints each drill, when it was last done and how; `eng drills record <deletion|review>` records a drill
    the person did, at a terminal, after typing its name (a session cannot silence a reminder)."""
    today = today or clock.today()
    if not argv:
        dates = drill_dates(state_dir, today)
        how = {"restore": "eng backup restore \"<generation folder>\" --into \"<new empty folder>\" (it records itself)",
               "deletion": "rehearse docs/runbooks/delete-room.md on throwaway clones (eng test -k deletion_drill), then eng drills record deletion",
               "review": "collaborator, token and extension-permission review (%s), then eng drills record review" % RUNBOOK_DRILLS}
        for n in DRILLS:
            d = dates[n]
            state = "never" if d is None else "%s (%d days ago)" % (d.isoformat(), (today - d).days)
            due = " DUE" if n in drills_due(state_dir, today) else ""
            print("%s: %s%s\n  how: %s" % (n, state, due, how[n]), file=out)
        print("Details: %s" % RUNBOOK_DRILLS, file=out)
        return 0
    if len(argv) != 2 or argv[0] != "record" or argv[1] not in RECORDABLE:
        print(DRILLS_USAGE, file=err)
        return 2
    name = argv[1]
    try:
        tty = open_tty()
    except terminal.TerminalError as e:
        print("%s" % e, file=err)
        return 1
    try:
        answer = tty.ask("Type %s to record that you did the %s drill today: " % (name, name))
    except terminal.TerminalError as e:
        print("%s" % e, file=err)
        return 1
    finally:
        tty.close()
    if answer != name:
        print("not recorded. Next: ./machinery/bin/eng drills record %s" % name, file=err)
        return 1
    try:
        record_drill(state_dir, name, today)
    except OpsError as e:
        print("%s. Next: ./machinery/bin/eng doctor" % e, file=err)
        return 1
    print("recorded: the %s drill, %s" % (name, today.isoformat()), file=out)
    return 0


# ---- version pinning ----

def parse_version(text):
    """The first dotted number group of a version line as a tuple of ints, else None."""
    if not isinstance(text, str):
        return None
    m = re.search(r"\d+(?:\.\d+)+", text)
    if not m:
        return None
    parts = tuple(int(p) for p in m.group(0).split("."))
    return parts if all(p < 1_000_000 for p in parts) else None


def _dotted(version):
    return ".".join(str(p) for p in version)


def load_ranges(root):
    nxt = "Next: restore %s from version control (an admin change the other operator approves)" % RANGES_FILE
    f = Path(root) / RANGES_FILE
    try:
        st = os.lstat(f)
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode) or st.st_size > 16384:
            raise OpsError("%s is not a plain file of reasonable size. %s" % (RANGES_FILE, nxt))
        obj = jsonio.load_json(f)
    except FileNotFoundError:
        raise OpsError("%s is missing. %s" % (RANGES_FILE, nxt)) from None
    except (OSError, ValueError):
        raise OpsError("%s is not valid JSON (or has a duplicate key). %s" % (RANGES_FILE, nxt)) from None
    block = obj.get("tools") if isinstance(obj, dict) else None
    if not isinstance(block, dict) or not block:
        raise OpsError("%s has no tools block. %s" % (RANGES_FILE, nxt))
    out = {}
    for name, entry in block.items():
        lo = parse_version(entry.get("min")) if isinstance(entry, dict) else None
        hi = parse_version(entry.get("max")) if isinstance(entry, dict) else None
        if name not in tools.TOOL_KEYS or lo is None or hi is None or lo > hi:
            raise OpsError("%s: the entry for %r needs a tool name and min and max versions (min not above max). %s" % (
                RANGES_FILE, name, nxt))
        out[name] = {"min": entry["min"], "max": entry["max"]}
    return out


def check_versions(rep, cfg, root):
    """Doctor lines for the pinned tools: a changed file or a version outside the tested range warns (never fails: the launcher
    already refuses a changed agent binary). The interpreter's own change is reported by the older doctor check."""
    try:
        ranges = load_ranges(root)
    except OpsError as e:
        text, _, nxt = str(e).partition(". Next: ")
        rep.warn("the tested version ranges cannot be read (%s)" % text, nxt or None)
        ranges = None
    inside, problems = [], 0
    for key in tools.TOOL_KEYS:
        entry = (cfg or {}).get(key)
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str) or not entry["path"]:
            continue
        recorded = parse_version(entry.get("version"))
        if key != "python":
            try:
                same = tools.sha256_file(os.path.realpath(entry["path"])) == entry.get("sha256")
            except OSError:
                rep.warn("%s cannot be read at its recorded path" % key, "./setup.sh")
                problems += 1
                same = True
            if not same:
                rep.warn("%s changed since setup (sha256 differs; recorded %s version %s)" % (
                    key, key, _dotted(recorded) if recorded else "unknown"), "./setup.sh, then ./machinery/bin/eng doctor")
                problems += 1
        if ranges is None or key not in ranges:
            continue
        if recorded is None:
            rep.warn("%s has no readable recorded version, so the tested range cannot be checked" % key, "./setup.sh")
            problems += 1
        elif not parse_version(ranges[key]["min"]) <= recorded <= parse_version(ranges[key]["max"]):
            rep.warn("%s %s is outside the tested range %s to %s" % (key, _dotted(recorded), ranges[key]["min"], ranges[key]["max"]),
                     "read %s, then run the checks it lists" % RUNBOOK_UPDATE)
            problems += 1
        else:
            inside.append(key)
    if ranges is not None and inside and not problems:
        rep.ok("tested versions: %s are inside their tested ranges" % ", ".join(inside))
