"""STATUS.md and the board (spec 04a; DESIGN 4.1, blueprint 2 and 4.2).

- DETERMINISTIC: the same records, clock date, freshness and digest give the same text; no environment, no random.
- At most LIMIT (200) lines: a longer board is cut and its LAST line is a truncation pointer.
- Cheap gates are RECOMPUTED on every call and stored nowhere (`gates.py`); nothing here writes except `write`.
- TYPED FIELDS ONLY: ids, enums, dates, counts and registered person ids. Free prose (an outcome, a statement, a
  name, evidence) is never printed, because STATUS.md is delivered to a session as a file it reads. An assignee that
  is not in the registry is shown as "(unregistered)", never by its text.
- Only validated records count: a record with an error-level problem is left out (and the count of errors is shown).
"""
import datetime as dt
import hashlib
import json
import os
import re
import signal
import stat
import subprocess
from pathlib import Path

from . import approvals, clock, container, crm, gates, index, maintenance, records, roomgates, rooms

GIT_FALLBACK = "/usr/bin/git"
LIMIT = 200
MAX_ITEMS = 20
UNREGISTERED = "(unregistered)"
PERSON_SHAPE = re.compile(r"[a-z][a-z0-9-]{1,31}")
SHA = re.compile(r"[0-9a-f]{40,64}")
REVIEW_BRANCH = re.compile(r"review/([a-z][a-z0-9-]{1,31})/[A-Za-z0-9._-]{1,60}")
SAFE_DIR = re.compile(r"[A-Za-z0-9._-]{1,40}")
SEVERITY_RANK = {"blocker": 0, "major": 1, "minor": 2, "nit": 3}


# ---------------------------------------------------------------------------------------------------- git helpers

def _git_env(env=None):
    e = dict(os.environ if env is None else env)
    for var in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_CEILING_DIRECTORIES"):
        e.pop(var, None)
    e["GIT_TERMINAL_PROMPT"] = "0"
    return e


def _run(cmd, cwd, env, timeout):
    """Run a command with a hard time limit; the whole process group is killed on timeout."""
    p = subprocess.Popen([str(c) for c in cmd], cwd=str(cwd), env=env, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True, start_new_session=True)
    try:
        out, _ = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        p.communicate()
        raise TimeoutError("command timed out") from None
    return p.returncode, out


def bounded_fetch(repo, *, git=GIT_FALLBACK, timeout=10, env=None):
    """`git fetch origin` with a time limit. True = fetched, False = failed or timed out, None = not attempted (no
    origin remote). Changes remote-tracking refs only; never HEAD, the index or the working tree."""
    e = _git_env(env)
    try:
        rc, _ = _run([git, "config", "--get", "remote.origin.url"], repo, e, min(timeout, 5))
        if rc != 0:
            return None
        rc, _ = _run([git, "-c", "gc.auto=0", "-c", "maintenance.auto=false", "fetch", "--quiet", "--no-tags",
                      "origin"], repo, e, timeout)
        return rc == 0
    except (OSError, TimeoutError):
        return False


def freshness_line(repo, *, git=GIT_FALLBACK, fetch=bounded_fetch, env=None):
    """"as of <sha>, N behind, M unpushed". `fetch` is the seam: the real bounded fetch by default, None or a fake in
    tests (never an environment flag). The line says so when it did not look or the fetch failed."""
    e = _git_env(env)
    state = None
    if fetch is not None:
        try:
            state = fetch(repo)
        except Exception:
            state = False

    def g(*args):
        try:
            return _run([git, *args], repo, e, 15)
        except (OSError, TimeoutError):
            return 1, ""

    rc, out = g("rev-parse", "--is-inside-work-tree")
    if rc != 0 or out.strip() != "true":
        return "freshness unknown: not a git repository"
    rc, head = g("rev-parse", "--short=7", "HEAD")
    head = head.strip() if rc == 0 else None
    rc, branch = g("rev-parse", "--abbrev-ref", "HEAD")
    branch = branch.strip() if rc == 0 else ""
    upstream = None
    rc, up = g("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}")
    if rc == 0 and up.strip():
        upstream = up.strip()
    elif branch and branch != "HEAD":
        cand = "origin/" + branch
        if g("rev-parse", "--verify", "--quiet", "refs/remotes/" + cand)[0] == 0:
            upstream = cand
    if head is None:
        return "as of (no commits yet), no upstream" if upstream is None else "as of (no commits yet), upstream exists"
    if upstream is None:
        return "as of %s, no upstream to compare (unpushed unknown)" % head
    rc, counts = g("rev-list", "--left-right", "--count", "%s...HEAD" % upstream)
    try:
        behind, ahead = (int(x) for x in counts.split())
    except ValueError:
        return "as of %s, comparison with upstream failed" % head
    line = "as of %s, %d behind, %d unpushed" % (head, behind, ahead)
    if state is False:
        line += " (fetch failed: last known state)"
    elif state is None:
        line += " (not fetched)"
    return line


def review_branches(repo, *, git=GIT_FALLBACK, env=None):
    """Names like `review/<person>/<slug>` among local and remote-tracking branches (sorted, unique)."""
    try:
        rc, out = _run([git, "for-each-ref", "--format=%(refname)", "refs/heads/review", "refs/remotes/origin/review"],
                       repo, _git_env(env), 15)
    except (OSError, TimeoutError):
        return []
    names = set()
    for ref in out.splitlines():
        name = ref.replace("refs/remotes/origin/", "", 1).replace("refs/heads/", "", 1)
        if REVIEW_BRANCH.fullmatch(name):
            names.add(name)
    return sorted(names) if rc == 0 else []


_RECORD_DIRS = {spec["dir"]: (name, spec["prefix"]) for name, spec in records.TYPES.items()}


def _classify(path):
    parent, _, leaf = path.rpartition("/")
    hit = _RECORD_DIRS.get(parent)
    if hit and leaf.endswith(".json") and re.fullmatch(r"%s_[0-9a-f]{8}" % hit[1], leaf[:-5]):
        return hit[0], leaf[:-5]
    return None


def digest_lines(repo, since, *, git=GIT_FALLBACK, env=None, cap=20):
    """What changed since the last commit this person saw, by record id and by directory: paths and ids only,
    never file contents and never file names outside the record folders."""
    if since is None:
        return ["first look: no earlier commit recorded"]
    unknown = ["the last-seen commit is not in this clone (history rewritten, or not fetched yet)"]
    if not isinstance(since, str) or not re.fullmatch(r"[0-9a-f]{7,64}", since):
        return unknown  # never hand anything that is not a plain hex id to git (no option injection)
    e = _git_env(env)
    try:
        if _run([git, "cat-file", "-e", since + "^{commit}"], repo, e, 15)[0] != 0:
            return unknown
        rc, out = _run([git, "diff", "--name-status", "-z", "--no-renames", "--no-ext-diff", "--relative", since,
                        "HEAD", "--", "."], repo, e, 30)
    except (OSError, TimeoutError):
        return ["the change list could not be read"]
    if rc != 0:
        return ["the change list could not be read"]
    toks = out.split("\0")
    marks = {"A": "+", "M": "~", "D": "-", "T": "~"}
    recs, dirs = [], {}
    for i in range(0, len(toks) - 1, 2):
        st, path = toks[i], toks[i + 1]
        mark = marks.get(st[:1], "~")
        hit = _classify(path)
        if hit:
            recs.append((hit[0], hit[1], mark))
        else:
            top = path.split("/", 1)[0] if "/" in path else ""
            label = (top + "/") if SAFE_DIR.fullmatch(top or "") else "(top level or other)"
            dirs[label] = dirs.get(label, 0) + 1
    if not recs and not dirs:
        return ["nothing changed since then"]
    lines = ["%s %s %s" % (m, t, rid) for t, rid, m in sorted(recs)]
    lines += ["%s: %d changed" % (d, n) for d, n in sorted(dirs.items())]
    if len(lines) > cap:
        lines = lines[:cap] + ["... and %d more" % (len(lines) - cap)]
    return lines


def _seen_file(state_dir, container_path):
    key = hashlib.sha256(os.path.realpath(container_path).encode("utf-8", "surrogateescape")).hexdigest()[:16]
    return Path(state_dir) / "seen" / (key + ".json")


def seen_get(state_dir, container_path):
    """The last commit this machine's person saw for this container, or None. Never raises."""
    try:
        f = _seen_file(state_dir, container_path)
        lst = os.lstat(f)
        if stat.S_ISLNK(lst.st_mode) or not stat.S_ISREG(lst.st_mode) or lst.st_size > 4096:
            return None
        data = json.loads(f.read_text())
        sha = data.get("sha") if isinstance(data, dict) else None
        return sha if isinstance(sha, str) and SHA.fullmatch(sha) else None
    except (OSError, ValueError):
        return None


def seen_set(state_dir, container_path, sha):
    """Record the commit just looked at (called by `eng open` and `eng close`, never by `eng status`)."""
    if not isinstance(sha, str) or not SHA.fullmatch(sha):
        raise ValueError("not a commit id")
    f = _seen_file(state_dir, container_path)
    d = f.parent
    os.makedirs(d, mode=0o700, exist_ok=True)
    st = os.lstat(d)
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
        raise ValueError("the seen-store directory must be a real directory")
    os.chmod(d, 0o700)
    tmp = d / ("." + f.name + ".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write('{"sha": "%s"}\n' % sha)
    os.replace(tmp, f)


def remote_seen_get(state_dir, container_path):
    """The remote `main` tip this clone last saw for the container (the ancestry anchor of `eng open`, T14a): kept apart
    from `seen_get` because the commit a person last looked at (their own HEAD) need not be on the remote."""
    return seen_get(state_dir, Path(str(container_path) + "#remote-main"))


def remote_seen_set(state_dir, container_path, sha):
    seen_set(state_dir, Path(str(container_path) + "#remote-main"), sha)


# ------------------------------------------------------------------------------------------------------- facts

def _label(name, people):
    if not isinstance(name, str):
        return UNREGISTERED
    if people is not None:
        return name if name in people else UNREGISTERED
    return name if PERSON_SHAPE.fullmatch(name) else UNREGISTERED


def _date(s):
    try:
        return dt.date.fromisoformat(s) if isinstance(s, str) else None
    except ValueError:
        return None


def _bucket(work, who):
    return work.setdefault(who, {"open": 0, "blocked": 0, "done": 0, "items": [], "overdue": []})


def collect(root, kind=None, *, today=None, people=None, author_check=None, gate_set=None):
    """The facts for one container, recomputed from its validated records. Writes nothing. `author_check` is the optional
    `(author_of, session_emails)` of `checks.author_check` (spec 04b): the verbs a person runs pass it so a human-act record
    added by a model session's git identity is a blocking error; callers that do not pass it are unchanged. `gate_set` is
    the room's gate list (default: the real G0 to G2 of `roomgates`); tests of the board machinery pass `gates.example_gates()`."""
    info = container.read(root, kind)
    today = today or clock.today()
    loaded = records.load_all(root, info.kind)
    if author_check:
        author_of, emails = author_check
    elif info.kind == "crm":
        author_of, emails = crm.authorship(root, people)
    else:
        author_of, emails = None, None
    problems = records.validate(root, info.kind, people=people, loaded=loaded, author_of=author_of, session_emails=emails)
    bad = {p.path for p in problems if p.level == "error" and p.blocks}
    valid = {t: {rid: r for rid, r in recs.items() if os.path.join(records.TYPES[t]["dir"], rid + ".json") not in bad}
             for t, recs in loaded[0].items()}
    facts = {"info": info, "kind": info.kind, "today": today.isoformat(), "work": {}, "unconfirmed": [],
             "stale_plan": [], "cycles": [], "findings": [], "open_questions": [], "stages": {}, "drafts": {},
             "send_log": 0, "gates": [], "late": {"frame": None, "new_inputs": 0, "frame_stale": False, "stale": []},
             "triaged": {}, "approvals": [], "consent": None, "followups": [],
             "record_counts": {t: len(recs) for t, recs in sorted(valid.items()) if recs},
             "validation": {lvl: sum(1 for p in problems if p.level == lvl) for lvl in ("error", "warn", "stale")}}

    def confirmed(rec):
        by = rec.get("due_confirmed_by")
        return bool(by) and (people is None or by in people)

    if info.kind == "room":
        for tid, t in sorted(valid["task"].items()):
            b = _bucket(facts["work"], _label(t["assignee"], people))
            st = t["status"]
            b[st] += 1
            due = _date(t.get("due"))
            ok = bool(due) and confirmed(t)
            if st != "done":
                b["items"].append({"id": tid, "status": st, "due": t.get("due") if due else None, "confirmed": ok})
                if t.get("due") and not ok:
                    facts["unconfirmed"].append({"id": tid, "who": _label(t["assignee"], people), "due": t["due"]})
                if ok and due < today:
                    b["overdue"].append({"id": tid, "due": t["due"], "late": (today - due).days})
        digest = records.digest_requirements(loaded[0]["requirement"])  # the same set `validate` and planners digest
        facts["stale_plan"] = sorted(tid for tid, t in valid["task"].items()
                                     if t.get("requirements_digest") and t["requirements_digest"] != digest)
        facts["cycles"] = records._cycles(valid["task"])
        for tr in valid["triage"].values():
            facts["triaged"].setdefault(tr["finding"], {})[tr["person"]] = tr["disposition"]
        for fid, f in sorted(valid["finding"].items()):
            disp = set(facts["triaged"].get(fid, {}).values())
            if disp & {"rejected", "duplicate"}:
                continue
            state = "untriaged" if not disp else ("accepted" if "accepted" in disp else "deferred")
            facts["findings"].append({"id": fid, "severity": f["severity"], "state": state})
        facts["open_questions"] = sorted(r for r, q in valid["requirement"].items() if q["kind"] == "open-question")
        facts["approvals"] = approvals.evaluate(root, valid["approval"])  # recomputed now, never stored
        try:
            registry, registry_error = rooms.entry_for_room(root), None
            if registry is None:
                registry_error = "no registry entry is readable beside this room (the sealed repo's registry/rooms)"
        except rooms.RoomError as e:
            registry, registry_error = None, str(e)
        facts["late"] = roomgates.late_info(valid["frame"], valid["intake"], digest,       # CR-7: what arrived after the frame
                                            built=bool(valid["option"] or valid["cost-line"]),
                                            packaged=bool(valid["package"]))
        ctx = {"stale_plan": facts["stale_plan"], "cycles": facts["cycles"], "requirements_digest": digest,
               "root": root, "records": valid, "people": people, "approvals": facts["approvals"],
               "registry": registry, "registry_error": registry_error}
        facts["gates"] = gates.evaluate(valid["run"], ctx, gate_set if gate_set is not None else roomgates.room_gates())
    elif info.kind == "crm":
        for na_id, na in sorted(valid["next-action"].items()):
            b = _bucket(facts["work"], _label(na["owner"], people))
            due = _date(na["due"])
            if na["done"]:
                b["done"] += 1
                continue
            b["open"] += 1
            b["items"].append({"id": na_id, "status": "open", "due": na["due"] if due else None, "confirmed": bool(due)})
            if due and due < today:
                b["overdue"].append({"id": na_id, "due": na["due"], "late": (today - due).days})
        for c in valid["contact"].values():
            facts["stages"][c["stage"]] = facts["stages"].get(c["stage"], 0) + 1
        facts["followups"] = crm.followups_due(valid["next-action"], today)
        for f in facts["followups"]:
            f["owner"] = _label(f["owner"], people)
        # every schema-valid consent entry takes part; one whose stamp failed cannot grant a basis; a damaged suppression
        # still suppresses; an unreadable consent file makes nobody ok; unrecorded unsubscribes are flagged
        facts["consent"] = crm.consent_report(root, loaded[0], valid["contact"], valid["interaction"], problems)["overview"]
    else:
        from . import outreach    # the draft gate: ready, blocked or sent by the checks, never by the record's own state (09a)
        gate = outreach.assess(root, valid, people=people, today=today)
        facts["drafts"] = gate.counts() if gate.drafts else {}
        facts["send_log"] = len(valid["send-log"])
        facts["blocked_rules"] = gate.blocked_rules()
        facts["ready"] = sorted((i, d.owner) for i, d in gate.drafts.items() if d.status == "ready")
        facts["volume"], facts["volume_limit"], facts["crm_error"] = gate.volume, gate.limit, gate.crm_error
    for b in facts["work"].values():
        b["items"].sort(key=lambda i: (i["due"] or "9999-99-99", i["id"]))
        b["overdue"].sort(key=lambda i: (i["due"], i["id"]))
    return facts


def counts(facts):
    """Derived counts only: what `eng status` may print for a piece it may read (even a sealed room)."""
    work = facts["work"]
    by_person = {p: len(b["overdue"]) for p, b in sorted(work.items()) if b["overdue"]}
    return {
        "records": sum(facts["record_counts"].values()),
        "open": sum(b["open"] for b in work.values()),
        "blocked": sum(b["blocked"] for b in work.values()),
        "done": sum(b["done"] for b in work.values()),
        "overdue": sum(by_person.values()),
        "overdue_by_person": by_person,
        "findings_open": len(facts["findings"]),
        "stale_plan": len(facts["stale_plan"]),
        "cycles": len(facts["cycles"]),
        "unconfirmed_due": len(facts["unconfirmed"]),
        "open_questions": len(facts["open_questions"]),
        "validation_errors": facts["validation"]["error"],
        "stages": dict(sorted(facts["stages"].items())),
        "drafts": dict(facts["drafts"]),
        "gates": {g["id"]: g["state"] for g in facts["gates"]},
        "new_inputs": facts["late"]["new_inputs"],
        "approvals_stale": sum(1 for a in facts["approvals"] if a["state"] in ("STALE", "EXPIRED")),
        "followups_due": len(facts["followups"]),
        "consent_flags": sum(len(facts["consent"][k]) for k in ("missing", "suppressed", "relisted", "unknown",
                                                                 "unsubscribe_seen")) if facts["consent"] else 0,
    }


# ------------------------------------------------------------------------------------------------------ render

def limit_lines(lines, limit=LIMIT):
    """At most `limit` lines; a longer list keeps limit-1 lines and ends with a pointer saying how many were cut."""
    if len(lines) <= limit:
        return list(lines)
    kept = list(lines[:limit - 1])
    kept.append("[truncated at %d lines: %d more line(s) not shown. Next: read the record folders for the full "
                "list; engctl validate checks them]" % (limit, len(lines) - len(kept)))
    return kept


def _capped(items, fmt, indent):
    out = ["%s%s" % (indent, fmt(i)) for i in items[:MAX_ITEMS]]
    if len(items) > MAX_ITEMS:
        out.append("%s... and %d more" % (indent, len(items) - MAX_ITEMS))
    return out


def _late(n):
    return "%d day%s late" % (n, "" if n == 1 else "s")


def _approval_subject(a):
    """The subject of an approval as a typed token only: a gate id, a pack name, a review branch or a person id.
    Anything of another shape is never printed (the subject field is free text in the schema)."""
    s, k = a["subject"], a["kind"]
    ok = ((k == "attest" and gates.GATE_ID.fullmatch(s)) or (k == "pack" and approvals.SLUG.fullmatch(s))
          or (k == "sign" and (REVIEW_BRANCH.fullmatch(s) or approvals.SLUG.fullmatch(s))) or (k == "exception" and PERSON_SHAPE.fullmatch(s)))
    return s if ok else "(unshaped)"


def render(facts, *, person=None, freshness=None, digest=None, review=(), limit=LIMIT):
    info, kind, work = facts["info"], facts["kind"], facts["work"]
    L = ["# STATUS %s %s (%s)" % (info.piece, info.scope, kind),
         "Freshness: %s" % (freshness or "freshness unknown (not computed here)"),
         "Date: %s" % facts["today"],
         "## SINCE YOUR LAST LOOK"]
    L += ["  " + d for d in (digest or [])[:MAX_ITEMS + 5]] or ["  (no earlier look recorded)"]
    if kind == "room":
        L.append("## GATES (recomputed now, never stored)")
        for g in facts["gates"]:
            # CR-10: a failing gate says whether it only warns or blocks what the client will see
            L.append("  %s %s%s %s: %s" % (g["id"], g["state"], "" if g["state"] == "PASS" else " (%s)" % g["severity"],
                                          g["title"], g["note"]))
        late = facts["late"]
        if late["new_inputs"]:
            L.append("  %d new input%s since the frame. Next: eng open <alias> frame"
                     % (late["new_inputs"], "" if late["new_inputs"] == 1 else "s"))
        if late["frame_stale"]:
            L.append("  The frame is STALE: the requirements changed since it was written. Next: eng open <alias> frame")
        if late["stale"]:
            L.append("  STALE until framed again: %s. Next: eng open <alias> frame" % ", ".join(late["stale"]))
    L.append("## OVERDUE")
    over = [(p, b["overdue"]) for p, b in sorted(work.items()) if b["overdue"]]
    if not over:
        L.append("  none")
    for p, items in over:
        L.append("  %s: %d overdue" % (p, len(items)))
        L += _capped(items, lambda i: "%s due %s (%s)" % (i["id"], i["due"], _late(i["late"])), "    ")
    if kind == "room":
        L.append("## TASKS")
    elif kind == "crm":
        L.append("## NEXT ACTIONS")
    else:
        L.append("## DRAFTS")
    if kind == "outreach":
        d = facts["drafts"]
        L.append("  " + (", ".join("%s %d" % kv for kv in d.items()) or "no drafts") + "; send-log entries %d" % facts["send_log"])
        if facts["crm_error"]:
            L.append("  %s" % facts["crm_error"])
        for did, rules in sorted(facts["blocked_rules"].items())[:MAX_ITEMS]:
            L.append("  blocked %s: %s" % (did, ", ".join(rules)))
        if facts["volume"]:
            L.append("  drafts created today (limit %d per owner): %s" % (facts["volume_limit"], ", ".join(
                "%s %d/%d" % (o, n, facts["volume_limit"]) for o, n in sorted(facts["volume"].items()))))
    elif not work:
        L.append("  none")
    for p, b in sorted(work.items()):
        if kind == "room":
            L.append("  %s: %d open, %d blocked, %d done" % (p, b["open"], b["blocked"], b["done"]))
        else:
            L.append("  %s: %d open, %d done" % (p, b["open"], b["done"]))

        def item(i):
            if i["due"] is None:
                return "%s %s no due date" % (i["id"], i["status"])
            return "%s %s due %s %s" % (i["id"], i["status"], i["due"], "confirmed" if i["confirmed"] else "UNCONFIRMED")
        L += _capped(b["items"], item, "    ")
    if kind == "crm" and facts["stages"]:
        L.append("## CONTACTS BY STAGE")
        L.append("  " + ", ".join("%s %d" % (k, v) for k, v in sorted(facts["stages"].items())))
    if kind == "crm":
        L.append("## FOLLOW-UPS DUE (today through %d days out)" % crm.FOLLOW_UP_DAYS)
        L += _capped(facts["followups"], lambda f: "%s due %s (%s)" % (
            f["id"], f["due"], "today" if f["in_days"] == 0 else "in %d days" % f["in_days"]), "  ") or ["  none"]
        c = facts["consent"]
        L.append("## CONSENT")
        L.append("  %d contact(s) with a basis" % c["ok"])
        for label, key in (("no basis", "missing"), ("unsubscribed or do-not-contact", "suppressed"),
                           ("basis recorded again after a suppression", "relisted")):
            if c[key]:
                L.append("  %s: %s" % (label, " ".join(c[key][:MAX_ITEMS]) + (" ..." if len(c[key]) > MAX_ITEMS else "")))
        if c["erased_suppressed"]:
            L.append("  %d suppression entr%s kept for erased contacts"
                     % (c["erased_suppressed"], "y" if c["erased_suppressed"] == 1 else "ies"))
        if c["unreadable"]:
            L.append("  %d unreadable consent file(s): nobody is known to be ok to contact until they are fixed (unknown: %s). "
                     "Next: engctl validate in the CRM folder" % (c["unreadable"], " ".join(c["unknown"][:MAX_ITEMS]) or "none"))
        if c["unsubscribe_seen"]:
            L.append("  unsubscribe seen, nobody has recorded it: %s. Next: eng approve --consent %s unsubscribe"
                     % (" ".join(c["unsubscribe_seen"][:MAX_ITEMS]), c["unsubscribe_seen"][0]))
    if kind == "room":
        L.append("## PLAN")
        if not facts["stale_plan"] and not facts["cycles"]:
            L.append("  ok: no stale tasks and no dependency cycles")
        if facts["stale_plan"]:
            L.append("  STALE: %d task(s) were planned against older requirements: %s"
                     % (len(facts["stale_plan"]), " ".join(facts["stale_plan"][:MAX_ITEMS])
                        + (" ..." if len(facts["stale_plan"]) > MAX_ITEMS else "")))
        for comp in facts["cycles"][:MAX_ITEMS]:
            L.append("  CYCLE: %s" % " ".join(comp))
        L.append("## UNCONFIRMED DUE DATES")
        if not facts["unconfirmed"]:
            L.append("  none")
        L += _capped(facts["unconfirmed"], lambda u: "%s due %s (%s)" % (u["id"], u["due"], u["who"]), "  ")
        L.append("## FINDINGS")
        fs = sorted(facts["findings"], key=lambda f: (SEVERITY_RANK.get(f["severity"], 9), f["id"]))
        n = {s: sum(1 for f in fs if f["severity"] == s) for s in SEVERITY_RANK}
        L.append("  %d open: %d blocker, %d major, %d minor, %d nit" % (len(fs), n["blocker"], n["major"], n["minor"],
                                                                     n["nit"]))
        L += _capped(fs, lambda f: "%s %s %s" % (f["id"], f["severity"], f["state"]), "  ")
        L.append("## APPROVALS")
        L += _capped(facts["approvals"], lambda a: "%s %s %s %s" % (a["id"], a["kind"], _approval_subject(a), a["state"]),
                     "  ") or ["  none"]
    if person is not None:
        L.append("## AWAITING YOU (%s)" % person)
        mine = work.get(person, {"items": []})["items"]
        wait = []
        if mine:
            wait.append("%s: %s" % ("tasks" if kind == "room" else "next actions",
                                    " ".join(i["id"] for i in mine[:MAX_ITEMS]) + (" ..." if len(mine) > MAX_ITEMS else "")))
        if kind == "room":
            todo = [f["id"] for f in sorted(facts["findings"], key=lambda f: f["id"])
                    if person not in facts["triaged"].get(f["id"], {})]
            if todo:
                wait.append("findings to triage: " + " ".join(todo[:MAX_ITEMS]) + (" ..." if len(todo) > MAX_ITEMS else ""))
            if facts["open_questions"]:
                wait.append("%d open client question(s): %s" % (len(facts["open_questions"]),
                                                                " ".join(facts["open_questions"][:MAX_ITEMS])))
        if kind == "outreach":
            mine_ready = [i for i, owner in facts["ready"] if owner in ("", person)]
            if mine_ready:
                wait.append("drafts ready to read and send: " + " ".join(mine_ready[:MAX_ITEMS])
                            + (" ..." if len(mine_ready) > MAX_ITEMS else ""))
        theirs = []
        for name in review:
            m = REVIEW_BRANCH.fullmatch(name)
            if m and m.group(1) != person:
                theirs.append(name)
        if theirs:
            wait.append("review branches: " + " ".join(sorted(theirs)[:MAX_ITEMS]))
        L += ["  " + w for w in wait] or ["  nothing"]
    L.append("## RECORDS")
    L.append("  " + (", ".join("%s %d" % (t, n) for t, n in facts["record_counts"].items()) or "none"))
    v = facts["validation"]
    L.append("## VALIDATION")
    L.append("  %d error(s), %d warning(s), %d stale%s" % (v["error"], v["warn"], v["stale"],
                                                          ". Next: run engctl validate" if v["error"] else ""))
    return "\n".join(limit_lines(L, limit)) + "\n"


def maintenance_line(state_dir, today=None):
    """The weekly-audit reminder the board prints (spec 03). It belongs to the board only: a container's STATUS.md is
    delivered to a session as a file, and maintenance is for the person."""
    return maintenance.line(state_dir, today)


def board_line(label, kind, c):
    """One derived-counts line for the cross-piece board (safe for a sealed room: counts and person ids only)."""
    if kind == "room":
        head = "tasks %d open, %d blocked, %d done" % (c["open"], c["blocked"], c["done"])
    elif kind == "crm":
        head = "next actions %d open, %d done" % (c["open"], c["done"])
    else:
        head = "drafts " + (", ".join("%s %d" % (k, v) for k, v in c["drafts"].items()) or "none")
    parts = [head, "overdue %d%s" % (c["overdue"], (" (%s)" % ", ".join("%s %d" % kv for kv in
                                                                       c["overdue_by_person"].items()))
                                    if c["overdue"] else "")]
    if kind == "room":
        parts += ["findings %d open" % c["findings_open"], "stale plan %d" % c["stale_plan"],
                  "cycles %d" % c["cycles"], "unconfirmed due %d" % c["unconfirmed_due"]]
        if c["gates"]:
            parts.append("gates " + ", ".join("%s %s" % kv for kv in sorted(c["gates"].items())))
        if c.get("new_inputs"):
            parts.append("new inputs since the frame %d" % c["new_inputs"])
        if c["approvals_stale"]:
            parts.append("approvals stale %d" % c["approvals_stale"])
    if kind == "crm" and c["stages"]:
        parts.append("contacts " + ", ".join("%s %d" % kv for kv in c["stages"].items()))
    if kind == "crm":
        parts.append("follow-ups due %d" % c["followups_due"])
        if c["consent_flags"]:
            parts.append("consent flags %d" % c["consent_flags"])
    parts.append("validation %d error(s)" % c["validation_errors"])
    return "  %s  %s" % (label, "; ".join(parts))


def write(root, text):
    """Write `<container>/.derived/STATUS.md` atomically (a derived, gitignored view)."""
    container.read(root)  # must be a real container
    return index.write_atomic(root, "STATUS.md", text.encode("utf-8"))
