"""`eng admin erase-contact <ct id> [--to <crm folder>] [--with-org]` (spec 08a; DESIGN 8.2; W10).

WORKING-TREE ERASURE, and the verb says in so many words that this is NOT erasure: git history, other clones, GitHub,
derived cards and ledgers, outreach drafts and research, interaction summaries and backups keep the data. The history
purge is spec 07d (a drill on a fixture; real contacts are forbidden until it passes), the derived-data inventory and the
reference sweep across pieces are specs 08b and 11.

What it does, in this order, each step after the typed confirmation:
1. the TOMBSTONE first (so a failure part-way loses nothing): salted HMAC digests of the contact's name and of every
   email address among its interactions, in `brain/tombstones/` of the main repo; the salt is per machine, outside every
   repo (`tombstone.py`);
2. removes from the CRM working tree the contact, its interactions, its next actions and its `basis` consent entries
   (the entries `unsubscribe` and `do-not-contact` are KEPT: they must survive erasure, DESIGN 8.2), and the organisation
   only with `--with-org` and only when no other contact uses it;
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


def erase(argv, deps):
    contact, to, with_org = _parse(argv)
    target = Path(to) if to else Path(os.getcwd())
    approve._container(target, "crm")
    person = approve._person(deps, target)
    try:
        recs = records.load_all(target, "crm")[0]
    except (OSError, ValueError):
        raise Refusal("the CRM records could not be read. Next: run engctl validate in the CRM folder") from None
    rec = recs["contact"].get(contact)
    if rec is None:
        raise UsageError("no such contact in this CRM (it may already be erased). Next: check the contact id")
    ix = {i: r for i, r in recs["interaction"].items() if r["contact"] == contact}
    na = {i: r for i, r in recs["next-action"].items() if r["contact"] == contact}
    cs = {i: r for i, r in recs["consent"].items() if r["contact"] == contact}
    drop_cs = sorted(i for i, r in cs.items() if r["kind"] not in SUPPRESS)
    keep_cs = sorted(i for i, r in cs.items() if r["kind"] in SUPPRESS)
    org = rec["org"]
    org_users = [c for c, r in recs["contact"].items() if r["org"] == org and c != contact]
    drop_org = bool(with_org and org in recs["organisation"] and not org_users)
    plan = [("contacts", contact)] + [("interactions", i) for i in sorted(ix)] + [("next-actions", i) for i in sorted(na)] \
        + [("consent", i) for i in drop_cs] + ([("organisations", org)] if drop_org else [])
    addresses = sorted({r["sender"].strip().lower() for r in ix.values() if ADDR.fullmatch(r["sender"].strip())})
    digest = approvals.text_digest("erase-contact", contact, *["%s/%s" % p for p in plan], *keep_cs)

    lines = ["Erase contact %s from this CRM's working tree as %s" % (contact, person),
             "Name on the record: %s" % rec["name"],
             "Removes: 1 contact, %d interaction(s), %d next action(s), %d consent basis entr%s%s"
             % (len(ix), len(na), len(drop_cs), "y" if len(drop_cs) == 1 else "ies",
                ", and its organisation" if drop_org else ""),
             "Keeps: %d unsubscribe or do-not-contact entr%s (they must survive erasure)"
             % (len(keep_cs), "y" if len(keep_cs) == 1 else "ies"),
             "Writes: a tombstone of salted hashes (the name and %d address%s) in brain/tombstones of the main repo"
             % (len(addresses), "" if len(addresses) == 1 else "es"),
             STATEMENT]
    approve._confirm(deps, lines, digest, "erase this contact from the working tree")

    # 1. the tombstone first
    try:
        salt = tombstone.ensure_salt(deps.cfg_dir())
        digests = [tombstone.digest(salt, "name", rec["name"])] + [tombstone.digest(salt, "address", a) for a in addresses]
        tomb = tombstone.write(deps.root, "contact", contact, digests, salt, person)
    except tombstone.TombstoneError as e:
        raise Refusal("nothing was removed: %s" % e) from None
    # 2. the removal
    removed = 0
    try:
        for folder, rid in plan:
            path = target / folder / (rid + ".json")
            _plain_file(path)
            os.unlink(path)
            removed += 1
    except OSError as e:
        raise Refusal("the tombstone %s was written, but a file could not be removed after %d removal(s) (%s). Next: check "
                      "the folder and run the verb again" % (tomb.stem, removed, e.strerror or "error")) from None
    # 3. the derived views
    ids = None
    try:
        ids = people.ids(deps.root)
    except people.PeopleError:
        pass
    note = ""
    try:
        status_md = target / ".derived" / "STATUS.md"
        if os.path.lexists(status_md):
            _plain_file(status_md)
            os.unlink(status_md)
        index.write(target, people=ids)
        crm.write_board(target, people=ids)
    except (OSError, ValueError, records.RecordError, index.IndexWriteError):
        note = "note: the derived views could not be rebuilt here; they hold the contact until the next eng open or eng close.\n"
    # 4. the residue scan
    allowed = {os.path.join("consent", i + ".json") for i in keep_cs} | {os.path.join(".derived", "index.json")}
    left = residue(target, contact, rec["name"], allowed)
    print("recorded the erasure of %s from the working tree: %d file(s) removed (1 contact, %d interaction(s), %d next "
          "action(s), %d consent basis entr%s%s); %d suppression entr%s kept." % (
              contact, removed, len(ix), len(na), len(drop_cs), "y" if len(drop_cs) == 1 else "ies",
              ", 1 organisation" if drop_org else "", len(keep_cs), "y" if len(keep_cs) == 1 else "ies"), file=deps.out)
    if org_users and with_org:
        print("organisation %s is still used by %d other contact(s), so it was kept." % (org, len(org_users)), file=deps.out)
    print("tombstone %s written in brain/tombstones (salted hashes only; the salt is in the per-machine config directory, "
          "outside every repository)." % tomb.stem, file=deps.out)
    print("residue: %s" % ("none" if not left else "%d file(s) still mention it (see below)" % len(left)), file=deps.out)
    print(STATEMENT, file=deps.out)
    print("Next: commit brain/tombstones/%s in the main repo, and run eng close in the CRM folder to commit and push the "
          "removal." % tomb.name, file=deps.out)
    if note:
        deps.err.write(note)
    if left:
        raise Refusal("the removal was done, but %d file(s) still mention the contact: %s. Next: edit those files by hand, "
                      "then eng close" % (len(left), ", ".join(left[:20])))
