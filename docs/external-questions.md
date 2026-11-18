# External questions (DRAFTS)

**These are drafts only. They are never sent by the builder.** No mail, chat or messaging connector is called by this project. The owner decides whether, when and by whom each is sent; until then each question is `drafted (not sent)` and the stated default applies. Update the Status line by hand when the owner sends one.

Related decisions: O-3 (scripted use on subscription plans) and O-4 (the counsel list) in `docs/decisions.md`.

## Vendor questions (O-3)

### Q-A1 Anthropic: scripted headless use of Claude Code on a subscription plan
- **Question:** On a consumer subscription plan (Pro or Max), may we run Claude Code non-interactively (`claude -p`) from scripts, a small, counted number of times per spec, to run automated agent tests and spikes that exercise our own safety controls? Are there per-day or per-week limits, or terms, that such scripted use can breach? Does it matter whether the account is used for paid client work (see Q-C2)?
- **Gates:** spike 01a (agent-run spikes), the agent tier of every spec's tests, the conformance harness (02c). Not the interactive builds.
- **Default if unanswered:** proceed within the 150-call budget (D4), minimum calls per test, count every call in `docs/progress.md`, and replace scripted runs with the manual checklist the moment the owner objects.
- **Status:** drafted (not sent)

### Q-A2 OpenAI: scripted use of the Codex CLI on a subscription plan
- **Question:** Same as Q-A1 for `codex exec` and a ChatGPT-plan login: allowed, limited, or against the terms? Is the CLI's history and session storage under `~/.codex` retained or used for training on that plan, and can it be disabled?
- **Gates:** spike 01b (Codex spikes) and Codex conformance (02c). Until answered no Codex agent session is scripted.
- **Default if unanswered:** Codex agent-driven tests are not run by script; spec 01b becomes a manual owner checklist and Codex stays `open-pieces-only` (no sealed rooms).
- **Status:** drafted (not sent)

## Counsel list (O-4)

### Q-C1 Counsel: recording and notice
- **Question:** When client meetings are recorded or transcribed (the owner's meeting tool, notes fed to an agent), what notice and consent are required by the clients' and participants' locations, and what must the engagement letter say?
- **Gates:** the real-data gate (07d) for any recorded or transcribed material; the engagement-letter checklist.
- **Default if unanswered:** no recordings or transcripts enter a client room; only the operator's typed notes do.
- **Status:** drafted (not sent)

### Q-C2 Counsel: consumer-plan terms for paid client work
- **Question:** Are paid client engagements permitted on consumer subscription plans of the agent vendors, or is a commercial or enterprise plan required (confidentiality, data use, retention)? What do the vendors' current terms say about client data processed in a session?
- **Gates:** the real-data gate (07d); `docs/SUBPROCESSORS.md`; opening any sealed room with real data.
- **Default if unanswered:** no real client data in any agent session; synthetic data only.
- **Status:** drafted (not sent)

### Q-C3 Counsel: reuse and opt-out of client-derived lessons
- **Question:** May one-line lessons derived from one client's work (door 1) be reused across other clients' work, and must clients be told or given an opt-out? What reuse ceiling (L0 to L3) should the engagement letter promise?
- **Gates:** door 1 (spec 10), reuse levels in the clients piece (07b, 10).
- **Default if unanswered:** reuse ceiling L1 (patterns without client-identifying facts), lessons are human-approved and scanned; no L2 reuse.
- **Status:** drafted (not sent)

### Q-C4 Counsel: outreach law by recipient location
- **Question:** For cold email to business contacts, what is required by recipient location (CAN-SPAM in the US, GDPR and PECR in the EU and UK, CASL in Canada, others): lawful basis, consent versus legitimate interest, the unsubscribe line, sender identification, record keeping?
- **Gates:** the first real outreach send (09a owner step), the CRM consent model (08a, 08b), marketing (09b).
- **Default if unanswered:** no real outreach is sent; drafts are produced on synthetic prospects only and the unsubscribe line and consent checks stay mandatory in the tooling.
- **Status:** drafted (not sent)

### Q-C5 Counsel: retention and erasure
- **Question:** What retention periods apply to client data, contacts and interaction records, and what must an erasure cover (git history, clones, GitHub, backups, cards, ledgers)? Is a history purge on the hosting platform sufficient?
- **Gates:** the erasure runbook `docs/runbooks/contact-erasure.md` (07d: it exists and counsel has seen it; 11), the CRM (08a, 08b).
- **Default if unanswered:** retention is one year after the engagement or contact ends, erasure follows the runbook of spec 11, and no real personal data enters the CRM before the owner confirms.
- **Status:** drafted (not sent)

### Q-C6 Counsel: suppression by salted hash
- **Question:** May a do-not-contact or erased person be kept only as a salted hash (salt held outside every repo) so we do not contact them again, and is that itself personal data?
- **Gates:** tombstones and `consent/` survival rules (07d, 08b, 09a).
- **Default if unanswered:** keep suppression entries as salted hashes only, with the salt per machine outside every repo, and treat them as personal data in the retention policy.
- **Status:** drafted (not sent)

### Q-C7 Counsel: an unaffiliated second opinion
- **Question:** Should an adviser not affiliated with the business review the engagement letter, the data-handling claims and the subprocessor list before the first paid client?
- **Gates:** the real-data gate (07d) and the final review (12).
- **Default if unanswered:** the final review (12) lists this as an open item; the build does not claim legal sufficiency anywhere.
- **Status:** drafted (not sent)

### Q-C8 Counsel: agent vendors as subprocessors
- **Question:** Are Anthropic and OpenAI (and any later vendor) subprocessors of client data when a client's material is processed in a session, and what must clients be told or sign?
- **Gates:** `docs/SUBPROCESSORS.md` and the engagement-letter checklist (07d), the Codex sealed-room decision (02c).
- **Default if unanswered:** both are listed as subprocessors in `docs/SUBPROCESSORS.md`; Codex stays `open-pieces-only`; no real client data is processed by either.
- **Status:** drafted (not sent)
