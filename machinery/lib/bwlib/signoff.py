"""The package is signed by BOTH developers; gate G8 is build-ready (spec 07c; CR-12, CR-13; IV-N5, IV-N10; DESIGN 4.2, 8.1).

`eng approve --pack package` records ONE `sign` approval per person, bound to the BIND DIGEST: the digest of the sent files
(`deliverables/package/`) together with what the package stands on, the requirements, the options, the cost lines, the claims with
the class each is DERIVED to have (a page that stops being checked downgrades its claims) and the manifest of client inputs filed so far. So a signature goes STALE (computed on every read, never stored) when the sent file changes, when a
requirement, an option or a cost line changes, and when a client input arrives after the frame (CR-7): the package must be built
again and signed again. Both signatures must be CURRENT; each is bound to the same current digest, because both are compared with it.

Who signs: the room's OWNER and PARTNER (the registry entry's two different registered people). An author may sign (there is no
"not the author" rule, CR-12); both must. A signature by anyone else, a review-branch `sign` (its subject is a branch, not the pack
name), the same person twice, an absence exception and the outcome of an internal call (`owner_override`) never stand in for the
second signature (IV-N5): nothing here reads any of them.

G8 (severity BLOCK, it guards the start of Implement): passes only when both signatures are CURRENT and no internal call that blocks
the build is still without an outcome. The client's approval email, filed with `eng intake --client-approval <file>` (a plain file,
CR-13: there is no client-event record and no recorded client decision), is a WARNING in the gate's note, never a block.

Notes are counts, rule names and registered person ids, never a record's free text (STATUS.md is a file a session reads).
"""
from . import approvals, gates, optionsmodel, records, roomgates

PACKAGE_SLUG = "package"
NOT_CLIENT_INPUT = roomgates.NOT_CLIENT_INPUT      # what a late-input check, the frame manifest and the bind digest leave out
APPROVAL_KIND = "client-approval"


def client_inputs(intake):
    return sorted(i for i, r in intake.items() if "stored_as" in r and r["kind"] not in NOT_CLIENT_INPUT)


def bind_digest(root, slug, recs=None):
    """What a signature is bound to. For the package: the sent files plus the requirements, options, cost lines and client-input
    manifest it stands on. For any other pack name: the files alone (a playback is not built on the options). Raises
    `approvals.ApprovalError` when there is no such pack folder (the caller treats the signature as STALE)."""
    pd = approvals.pack_digest(root, slug)
    if slug != PACKAGE_SLUG:
        return pd
    if recs is None:
        recs = records.load_all(root, "room")[0]
    facts = optionsmodel.ClaimFacts(root, recs)
    claims = optionsmodel._sha(sorted([c["id"], c["statement"], c.get("quote"), c.get("source_url"), c.get("retrieved"),
                                       facts.by_id[c["id"]]["class"]] for c in recs["source-claim"].values()))
    return approvals.text_digest("package-sign-v1", pd, records.digest_requirements(recs["requirement"]),
                                 optionsmodel.options_digest(recs["option"]), optionsmodel.cost_digest(recs["cost-line"]),
                                 claims, ",".join(client_inputs(recs["intake"])))


def required_signers(registry, people=None):
    """(sorted [owner, partner], None), or (None, why) when who must sign cannot be told (no registry entry, an owner and a
    partner that are the same person, or someone who is not registered)."""
    if not isinstance(registry, dict):
        return None, "who must sign is not known (the room has no readable registry entry with an owner and a partner)"
    owner, partner = registry.get("owner"), registry.get("partner")
    if not (isinstance(owner, str) and isinstance(partner, str) and owner and partner):
        return None, "who must sign is not known (the room's registry entry has no owner and partner)"
    if owner == partner:
        return None, "the owner and the partner are the same person, so two different people cannot sign"
    if people is not None and not {owner, partner} <= set(people):
        return None, "the owner or the partner is not a registered person"
    return sorted((owner, partner)), None


def package_signers(root, rows, slug=PACKAGE_SLUG):
    """{current: {person: approval id}, stale: {person: approval id}} from the evaluated approvals `rows`. Only `sign` approvals
    whose subject is this pack name count (a review-branch sign has a branch for its subject)."""
    current, stale = {}, {}
    for r in rows:
        if r["kind"] != "sign" or r["subject"] != slug or not r.get("person"):
            continue
        (current if r["state"] == "CURRENT" else stale if r["state"] == "STALE" else {}).setdefault(r["person"], r["id"])
    return {"current": current, "stale": {p: i for p, i in stale.items() if p not in current}}


def g8(ctx):
    """(ok, note) of the build-ready gate."""
    required, why = required_signers(ctx.get("registry"), ctx.get("people"))
    if required is None:
        return False, why
    recs = ctx["records"]
    sg = package_signers(ctx["root"], ctx.get("approvals", []))
    problems = []
    missing = [p for p in required if p not in sg["current"]]
    if missing:
        stale = [p for p in missing if p in sg["stale"]]
        gone = [p for p in missing if p not in sg["stale"]]
        if gone:
            problems.append("no current signature from %s" % " and ".join(gone))
        if stale:
            problems.append("the signature of %s is STALE (the package, a requirement, an option, a cost line or the client's "
                            "inputs changed since it was signed)" % " and ".join(stale))
    open_calls = [c for c in recs.get("internal-call", {}).values() if c.get("blocks_build") and not c.get("outcome")]
    if open_calls:
        problems.append("%d internal call(s) that block the build have no outcome" % len(open_calls))
    if problems:
        return False, "both developers must sign the same package (%s); %s" % (" and ".join(required), "; ".join(problems))
    note = "both developers' signatures are current (%s)" % " and ".join(required)
    if not any(r.get("kind") == APPROVAL_KIND and "stored_as" in r for r in recs.get("intake", {}).values()):
        note += "; warning: the client's approval email is not filed (eng intake --client-approval <file>)"
    return True, note


def gate():
    return gates.Gate("G8", "build-ready", gates.CHEAP, check=_safe_g8, severity="block")


def _safe_g8(ctx):
    try:
        return g8(ctx)
    except Exception as e:   # noqa: BLE001 (a gate that cannot be computed is a FAIL that says so, never a traceback)
        return False, "this gate could not be computed (%s); run engctl validate" % type(e).__name__
