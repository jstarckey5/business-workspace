"""`eng admin erase-contact <ct id> [--to <crm folder>] [--with-org]` (spec 08a; DESIGN 8.2; W10).

WORKING-TREE ERASURE, and the verb says in so many words that this is NOT erasure: git history, other clones, GitHub,
derived cards and ledgers, outreach drafts and research, interaction summaries and backups keep the data. The history
purge is spec 07d (a drill on a fixture; real contacts are forbidden until it passes), the derived-data inventory and the
reference sweep across pieces are specs 08b and 11.

What it does, in this order, each step after the typed confirmation:
1. the TOMBSTONE first (so a failure part-way loses nothing): salted HMAC digests of the contact's name and of every
   email address among its interactions, in `brain/tombstones/` of the main repo, together with what the contact WAS
   (none, unsubscribe or do-not-contact) so a re-added contact comes back suppressed; the salt is per machine, outside
   every repo (`tombstone.py`); a run that finds its own tombstone (a re-run) writes no second one;
2. removes from the CRM working tree the contact's interactions, its next actions and its `basis` consent entries
   (the entries `unsubscribe` and `do-not-contact` are KEPT: they must survive erasure, DESIGN 8.2), the organisation
   only with `--with-org` and only when no other contact uses it, and the CONTACT FILE LAST: it is the handle a re-run
   finds, so after a partial failure "run it again" works (cold review minor 8). If the contact file is already gone and
   dependents remain (what the old order left behind), naming the id finishes that orphan set;
3. rebuilds the derived views (index and board) and drops STATUS.md (rebuilt at the next open or close);
4. scans the whole CRM working tree for the contact's id and name and reports every file that still mentions it (by
   path, never a value): a free-text note of another record can hold a name, and that is for a person to edit.
Terminal-only: the sentinel and the ancestry check of every human-act verb, then a typed challenge that shows the name on
the terminal only. Nothing is printed to stdout that could identify the person.
"""
import json
import os
import re
import stat
import unicodedata
from pathlib import Path

from . import approvals, approve, crm, index, people, records, tombstone
from .approve import Refusal, UsageError

CONTACT = re.compile(r"ct_[0-9a-f]{8}")
ADDR = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
SUPPRESS = ("unsubscribe", "do-not-contact")
STATEMENT = ("This is NOT erasure. It removed the contact from this working tree only. Git history, other clones, "
             "GitHub, derived cards and ledgers, any copy of the static board, outreach drafts and research, interaction "
             "summaries and backups still hold the data. The history purge is spec 07d (a drill on a fixture first), the "
             "derived-data inventory and the reference sweep across pieces are specs 08b and 11.")


def _parse(argv):
    contact, to, with_org, i = None, None, False, 0
    argv = list(argv)
    while i < len(argv):
        a = argv[i]
        if a == "--to":
            if to is not None or i + 1 >= len(argv):
                raise UsageError("--to needs one folder")
            to = argv[i + 1]
            i += 2
        elif a == "--with-org":
            with_org = True
            i += 1
        elif a.startswith("-"):
            raise UsageError("unknown option")
        elif contact is None:
            contact = a
            i += 1
        else:
            raise UsageError("one contact at a time")
    if contact is None or not CONTACT.fullmatch(contact):
        raise UsageError("give the contact id (it looks like ct_0123abcd). Next: eng admin erase-contact <ct id> "
                         "[--to <crm folder>] [--with-org]")
    return contact, to, with_org


def _plain_file(path):
    st = os.lstat(path)
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
        raise OSError("not a plain file")


def _text(path):
    """What a person would read in the file, so a name stored as a JSON \\u escape is still found."""
    raw = Path(path).read_bytes()
    text = raw.decode("utf-8", "replace")
    if path.suffix == ".json":
        try:
            text += "\n" + json.dumps(json.loads(raw), ensure_ascii=False)
        except ValueError:
            pass
    return unicodedata.normalize("NFKC", text).casefold()


def residue(root, contact_id, name, allowed=()):
    """Relative paths of files under `root` (not `.git`) that still mention the id or the name, apart from `allowed`."""
    root = Path(root)
    needle = unicodedata.normalize("NFKC", name).casefold().strip() if name else ""
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d != ".git")
        for fn in sorted(filenames):
            p = Path(dirpath) / fn
            rel = os.path.relpath(p, root)
            if rel in allowed:
                continue
            try:
                if p.is_symlink() or not p.is_file():
                    continue
                text = _text(p)
            except OSError:
                continue
            if contact_id in text or (len(needle) >= 3 and needle in text):
                out.append(rel)
    return out


def _lenient(path):
    """The JSON object in a record file, read the way an unsandboxed processor must (no link, one link, small), or None."""
    import jsonload
    try:
        st = os.lstat(path)
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode) or st.st_nlink > 1 or st.st_size > records.MAX_RECORD_BYTES:
            return None
        data = jsonload.loads(records._read_snapshot(path, st))
    except (OSError, ValueError, RecursionError):
        return None
    return data if isinstance(data, dict) else None


def _dependents(target, contact):
    """{folder: {id: record}} of what is keyed to `contact`, found with a LENIENT read: a record with a stray field still
    names its contact and must go with it (a schema-valid test would leave it behind, address and all)."""
    out = {"interactions": {}, "next-actions": {}, "consent": {}}
    for folder in out:
        d = target / folder
        try:
            names = sorted(os.listdir(d))
        except OSError:
            continue
        for name in names:
            stem, ext = os.path.splitext(name)
            if ext != ".json" or name.startswith("."):
                continue
            rec = _lenient(d / name)
            if rec is not None and rec.get("contact") == contact:
                out[folder][stem] = rec
    return out


def _suppression_of(state):
    """What goes into the tombstone: the erased contact's consent state as a suppression word; None when it is unknown."""
    return {"do-not-contact": "do-not-contact", "unsubscribed": "unsubscribe", "unknown": None}.get(state, "none")


def erase(argv, deps):
    contact, to, with_org = _parse(argv)
    target = Path(to) if to else Path(os.getcwd())
    approve._container(target, "crm")
    person = approve._person(deps, target)
    try:
        recs = records.load_all(target, "crm")[0]
    except (OSError, ValueError):
        raise Refusal("the CRM records could not be read. Next: run engctl validate in the CRM folder") from None
    dep = _dependents(target, contact)
    rec = _lenient(target / "contacts" / (contact + ".json"))
    has_file = os.path.lexists(target / "contacts" / (contact + ".json"))
    orphan = rec is None and not has_file
    name = rec.get("name") if rec and isinstance(rec.get("name"), str) and rec.get("name").strip() else None
    ix, na, cs = dep["interactions"], dep["next-actions"], dep["consent"]
    # only an entry that SAYS it is a basis is removed: one of an unknown kind may be a mangled suppression, so it stays
    drop_cs = sorted(i for i, r in cs.items() if r.get("kind") == "basis")
    keep_cs = sorted(i for i, r in cs.items() if r.get("kind") != "basis")
    org = rec.get("org") if rec else None
    org_users = [c for c, r in recs["contact"].items() if r["org"] == org and c != contact] if org else []
    drop_org = bool(with_org and org and org in recs["organisation"] and not org_users)
    # dependents first, the organisation next, the CONTACT LAST (the handle a re-run finds)
    plan = [("interactions", i) for i in sorted(ix)] + [("next-actions", i) for i in sorted(na)] \
        + [("consent", i) for i in drop_cs] + ([("organisations", org)] if drop_org else []) \
        + ([("contacts", contact)] if has_file else [])
    if not plan:   # nothing to remove: the contact file is gone and only the suppression entries that must stay remain
        raise UsageError("no such contact in this CRM (it may already be erased). Next: check the contact id")
    addresses = sorted({r["sender"].strip().lower() for r in ix.values()
                        if isinstance(r.get("sender"), str) and ADDR.fullmatch(r["sender"].strip())})
    digest = approvals.text_digest("erase-contact", contact, *["%s/%s" % p for p in plan], *keep_cs)
    ids = None
    try:
        ids = people.ids(deps.root)
    except people.PeopleError:
        pass
    # what the contact IS, before anything is removed (it goes into the tombstone)
    state = crm.report_for(target, people=ids, tomb=crm.default_tomb(deps.root, deps.cfg_dir()))["states"].get(contact)
    suppression = _suppression_of(state["state"] if state else "none")

    lines = ["%s contact %s from this CRM's working tree as %s"
             % ("Finish an interrupted erasure of" if orphan else "Erase", contact, person),
             ("Name on the record: %s" % name) if name else "The contact's own record is gone or cannot be read: the name is "
                                                            "unknown.",
             "Removes: %s%d interaction(s), %d next action(s), %d consent basis entr%s%s"
             % ("" if orphan else "1 contact, ", len(ix), len(na), len(drop_cs), "y" if len(drop_cs) == 1 else "ies",
                ", and its organisation" if drop_org else ""),
             "Keeps: %d unsubscribe or do-not-contact entr%s (they must survive erasure)"
             % (len(keep_cs), "y" if len(keep_cs) == 1 else "ies"),
             "Writes: a tombstone of salted hashes (%d address%s%s) in brain/tombstones of the main repo, recording that it was "
             "%s (a tombstone from an earlier run of this verb is reused)"
             % (len(addresses), "" if len(addresses) == 1 else "es", "" if orphan or not name else " and the name",
                suppression or "of unknown status"),
             STATEMENT]
    approve._confirm(deps, lines, digest, "erase this contact from the working tree")

    # 1. the tombstone first (a re-run reuses its own)
    notes = []
    try:
        salt, salt_note = tombstone.ensure_salt_noting(deps.cfg_dir(), deps.root)
        if salt_note:
            notes.append(salt_note)
        earlier = tombstone.existing(deps.root, salt, contact)
        digests = ([tombstone.digest(salt, "name", name)] if name else []) + [tombstone.digest(salt, "address", a)
                                                                               for a in addresses]
        if earlier:
            tomb_id, tomb_name = earlier[0], earlier[0] + ".json"
        elif digests:
            tomb = tombstone.write(deps.root, "contact", contact, digests, salt, person, suppression=suppression)
            tomb_id, tomb_name = tomb.stem, tomb.name
        else:
            tomb_id = tomb_name = None
    except tombstone.TombstoneError as e:
        raise Refusal("nothing was removed: %s" % e) from None
    # 2. the removal: dependents, the organisation, the contact file last; a file that is already gone is fine (a re-run)
    removed = 0
    try:
        for folder, rid in plan:
            path = target / folder / (rid + ".json")
            try:
                _plain_file(path)
            except FileNotFoundError:
                continue
            os.unlink(path)
            removed += 1
    except OSError as e:
        raise Refusal("the tombstone %s was written, but a file could not be removed after %d removal(s) (%s). Next: check "
                      "the folder, then run it again: the contact is removed last, so a re-run finishes the set"
                      % (tomb_id or "(none)", removed, e.strerror or "error")) from None
    # 3. the derived views
    note = ""
    try:
        status_md = target / ".derived" / "STATUS.md"
        if os.path.lexists(status_md):
            _plain_file(status_md)
            os.unlink(status_md)
        index.write(target, people=ids)
        crm.write_board(target, people=ids, tomb=crm.default_tomb(deps.root, deps.cfg_dir()))
    except (OSError, ValueError, records.RecordError, index.IndexWriteError):
        note = "note: the derived views could not be rebuilt here; they hold the contact until the next eng open or eng close.\n"
    # 4. the residue scan
    allowed = {os.path.join("consent", i + ".json") for i in keep_cs} | {os.path.join(".derived", "index.json")}
    left = residue(target, contact, name, allowed)
    print("recorded the erasure of %s from the working tree: %d file(s) removed (%s%d interaction(s), %d next "
          "action(s), %d consent basis entr%s%s); %d suppression entr%s kept." % (
              contact, removed, "" if orphan else "1 contact, ", len(ix), len(na), len(drop_cs),
              "y" if len(drop_cs) == 1 else "ies", ", 1 organisation" if drop_org else "", len(keep_cs),
              "y" if len(keep_cs) == 1 else "ies"), file=deps.out)
    if orphan:
        print("the contact's own record was already gone (an earlier run was interrupted): its name is unknown, so the "
              "tombstone can only hold the addresses of what was left.", file=deps.out)
    if org_users and with_org:
        print("organisation %s is still used by %d other contact(s), so it was kept." % (org, len(org_users)), file=deps.out)
    if tomb_id:
        print("tombstone %s %s in brain/tombstones (salted hashes only; the salt is in the per-machine config directory, "
              "outside every repository)." % (tomb_id, "was already there and is reused" if earlier else "written"), file=deps.out)
    else:
        print("no tombstone was written: there was no name and no address to hash.", file=deps.out)
    print("residue: %s" % ("none" if not left else "%d file(s) still mention it (see below)" % len(left)), file=deps.out)
    print(STATEMENT, file=deps.out)
    print("Next: %s, and run eng close in the CRM folder to commit and push the removal."
          % (("commit brain/tombstones/%s in the main repo" % tomb_name) if tomb_name else "check the removal"), file=deps.out)
    for n in notes:
        deps.err.write(n + "\n")
    if note:
        deps.err.write(note)
    if left:
        raise Refusal("the removal was done, but %d file(s) still mention the contact: %s. Next: edit those files by hand, "
                      "then eng close" % (len(left), ", ".join(left[:20])))
