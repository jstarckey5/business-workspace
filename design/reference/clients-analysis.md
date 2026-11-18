> **Background, not binding.** This analysis predates the workspace. `design/DESIGN.md` (draft 8) is the one current design; where this text and DESIGN or a spec differ, DESIGN and the spec hold. Kept for the behaviours, the invariants and the review log. See `design/reference/README.md`.

# Engagement OS: intention, decomposition, behaviours and red-team log (draft 3)

**Status: DRAFT 3, after eleven independent reviews (eight on draft 1.1, three on draft 2); every finding is dispositioned in section 10. A plan file to be implemented elsewhere. Nothing here is built, installed or committed. Draft 3's own fixes have not yet been reviewed (10.6).**
Companion: [REPO_BLUEPRINT.md](REPO_BLUEPRINT.md) (the granular repository plan). Layman view: [ENGAGEMENT_PLATFORM_DESIGN.html](ENGAGEMENT_PLATFORM_DESIGN.html).

Tags: **[V]** verified by our test or a primary source on Claude Code 2.1.287 (Nov 2026) · **[V:Rn]** verified by reviewer *n* in a scratch folder · **[R]** reported, not verified · **[I]** inference or design choice · **[?]** unverified (a Phase-0 spike). `RT-Rn-nn` points to the review finding behind a change.
Method: the house method from the pilot (stakeholders as needs and must-nevers, dimensions, constraints, hierarchy of importance, optimisation goals, tensions, invariants, red-team log with dispositions, a second pass). IDs are stable: `INT` intention, `S` stakeholder, `D` dimension, `C` constraint, `OG` optimisation goal, `T` tension, `TH` threat, `BH` should-do behaviour, `BN` should-not behaviour, `IV` invariant, `RT` red-team finding.

---

## 1. The intention, extracted

### 1.1 What was said (near-verbatim, spelling fixed)

| Anchor | Statement |
|---|---|
| Q1 | "Automate this whole process, but automate it intelligently using Claude Code skills and Claude Code hooks that are baked in with further intelligence and philosophical creative thought, as well as metacognitive analysis, self-learning, morphological decomposition of thought, red team and review audits, and everything." |
| Q2 | "It's imperative that we are able to improve per each engagement, but also that we're able to use prior engagements, research, and findings ... without any issue with confidentiality or client-privileged information." |
| Q3 | "Self learning, obviously; per client engagement records; scrapes context of design concepts, not of personal information, when considering related or similar designs; as well it puts us on a more fluid progression to split up, order, structure, and time out the work." |
| Q4 | Standing orders (verbatim, spelling corrected, wording untouched): "Use intelligent philosophical reasoning discourse and adopt the fundamental metacognitive approach throughout ALL activities of 'adversarial self-review' - actively try to falsify your own claims before presenting them. For your own tasks (but only potentially for that which you are implementing) if there is a trade-off between low cost and maximum thoroughness, ALWAYS default to maximum thoroughness which is always paramount." |
| Q5 | "We need Google email set up for client information; a meeting transcript that lets us use MCP to pull the meeting into context, or that formulates into a document we can store; and one that is totally free with no cap, if any." |
| Q6 | "We don't pay for Google Workspace; we are using Google Meet; so we need an application that is free and allowed via Google." Then: "Let's focus on the captions extension, but note all the other options for Jake, and how I'm saying free is better." |
| Q7 | "It's a new repository that also intelligently organizes everything under that single repository into its own subfolders, with intelligent routing, safety features and control for what it's able to access under certain instances." |
| Q8 | "Ensure our repo utilizes the best and most elegant form of prompt engineering, context engineering, security, reasoning, orchestration, simplicity, to the degree of maximization of ability." |
| Q9 | "Ensure it contains the intelligent self-learning curve throughout the skills, as well as impeccable ease of having two people operate within the repository, do work hand in hand, and understand what each is doing with ease." |
| Q10 | "Red team and review ... analyse what behaviour it SHOULD have (be fully thorough about every feature and behaviour) and what it SHOULDN'T do ... thorough morphological analysis: stakeholders, dimensions, priorities, constraints, optimisation goals, hierarchy of importance, repeated until confidence is sufficient ... then analyse whether the implementation might cause issues in any dimension ... multi-frame reasoning, adversarial self-review, maximum thoroughness, not worrying about token cost." |
| Q11 | Decisions given in chat: AI accounts "don't worry, it's going to be both me and Jake's"; "we are just making a plan file for now, to be implemented elsewhere"; "what do you mean by spend ... we are utilising Claude Code so there isn't really any spend"; reuse "can be either taken from lessons (part of the self-learning repository) and/or another, more intelligent form"; clients host meetings "sometimes"; Google accounts "a mix, or not set up yet"; email "one label per client". |
| Q12 | Earlier standing requirements: design not build; do not commit; layman HTML with diagrams; keep the environment explanation short and clear. |

### 1.2 Requirements, with where each lands

| ID | Requirement (operational form) | Lands in |
|---|---|---|
| INT-01 | Automate the whole chain: meeting notes, the client's workflow document, research of optimal and elegant approaches, several options with honest pricing. | Blueprint 4.2 (gates), 5 (playbooks; the client's workflow document is an input, 5) |
| INT-02 | Intelligence is built into skills and hooks: creative and philosophical reasoning, metacognition, morphological decomposition, red team and review, self-learning. | Blueprint 5 (the technique-to-mechanism table), 6, 9, 10; Analysis 8 |
| INT-03 | One workspace holds all engagements; confidentiality per engagement. | Blueprint 1, 3 |
| INT-04 | Improve per engagement and reuse prior research and findings without confidentiality or privilege problems. | Blueprint 9 (library gate) |
| INT-05 | Per-client engagement records. | Blueprint 1, 4.1 |
| INT-06 | Reuse design concepts, never personal information. | Blueprint 9 (human-written lines, allowlist scanner) |
| INT-07 | Fluid progression: split, order, structure and time-box the work. | Blueprint 4.1 (task records with `requirements_digest`), 4.2 (G2 requires tasks), 2 (`eng status`: overdue per person) |
| INT-08 | Standing orders embedded: adversarial self-review; thoroughness over cost. | Blueprint 0, 5 (falsification output), 10 (PE-1, PE-2) |
| INT-09 | Google email for client information (free Gmail, one label per client). | Blueprint 12 |
| INT-10 | Meeting transcripts: pull via MCP or store as a document; free, uncapped; free Google Meet; captions extension chosen; alternatives documented for Jake; "free is better". | Blueprint 12; HTML section 9 |
| INT-11 | A single new repository, organised into subfolders. | Blueprint 1 |
| INT-12 | Intelligent routing. | Blueprint 2, 3.4: a script, not a skill (see IR-2) |
| INT-13 | Safety features and control of what it can access under certain instances. | Blueprint 3.1-3.7, 7, 11 |
| INT-14 | Best prompt engineering, context engineering, security, reasoning, orchestration and simplicity, maximising ability. | Blueprint 10, 11; Analysis 5, 6 |
| INT-15 | A learning curve throughout the skills. | Blueprint 5 (learning hook), 9 (one loop, seeded-defect suite) |
| INT-16 | Two people operate hand in hand and understand each other's work with ease. | Blueprint 8 |
| INT-17 | Full behaviour analysis (should and should-not), repeated morphological decomposition, red team, then implementation-issue analysis, then improvements. | This document |
| INT-18 | Plan file for implementation elsewhere; no build; no commit. | Status banners |
| INT-19 | Clients sometimes host meetings on other platforms. | Blueprint 12 (fallback capture) |
| INT-20 | Usage rather than spend: subscription, no per-run bill, finite allowance. | Blueprint 6 (ledger, resume, degraded mode), 14.7; tagged [I, not requested] beyond the ledger |

### 1.3 Interpretation risks (where the intention could be misread)

| ID | Phrase | Reading adopted | Alternative reading | Consequence if wrong |
|---|---|---|---|---|
| IR-1 | "this repository" | The new single platform repository. | The pilot repository. | The blueprint would need to be re-homed; the pilot would absorb platform code. |
| IR-2 | "intelligent routing" | Routing at launch **by a script** (alias matching, state-driven next step, ask when ambiguous); no model does it. | A running session that moves between rooms by itself. | A mid-session router would break the isolation guarantee; we would have to choose which matters more. |
| IR-3 | "control for what it's able to access under certain instances" | Per-mode profiles (three in v1: room, research, admin), evaluated over flows. | Per-request dynamic permissioning. | More complexity and weaker guarantees. |
| IR-4 | "scrapes context of design concepts" | The AI proposes candidates from findings; a **human writes one line**; nothing is scraped from client files and cleaned (the gap between "authored fresh" and "scrapes" is smaller than first logged, R1). | Automated extraction from client material. | Higher re-identification risk [R]. |
| IR-5 | "self-learning curve throughout the skills" | Every playbook has a learning hook and measured metrics; changes are proposed and approved. | Autonomous self-modifying skills. | Drift and poisoning risk [R]. |
| IR-6 | "maximization of ability" with "simplicity" | Maximise capability per unit of complexity. | Maximise capability regardless of complexity. | Over-building for two people. |
| IR-7 | "understand what each is doing" | Shared awareness through records, handoffs and a status board. | Continuous monitoring of each other's sessions. | Surveillance feel; unnecessary. |
| IR-8 | "free with no cap" | No cost and no usage cap on capture; accept accuracy trade-offs. | Free for every component, including the AI. | Not meaningful; the AI is on subscriptions. |
| IR-9 | "no spend" | No per-run bill, but a finite usage allowance **with no usage signal on this version** [V:R7]; a ledger estimate is kept because resuming a panel needs it. | Unlimited usage. | Multi-helper steps can hit allowance limits [R]. |
| IR-10 | "automate this whole process" | A guided state machine: scripts and playbooks move each phase, people pass the gates (G1, G4, G7, G8). | An unattended chain from notes to priced options (`eng run --until <gate>`). | A person would expect a button; we deliver a guided route (deferred, O-08). |
| IR-11 | "for your own tasks (but only potentially for that which you are implementing) ... maximum thoroughness" | The qualifier "(but only potentially for that which you are implementing)" is kept verbatim in the core (BP 10): thoroughness is about our own work, not a licence to recommend the costliest solution to a client. | Thoroughness for everything, including what we recommend. | A recommendation that favours the thorough build over the adequate cheaper option (a golden case tests this). |
| IR-12 | "two people ... work hand in hand" | Asynchronous: fresh boards, handoffs, a one-minute cold open. A joint call is optional. | Synchronous pairing in one session. | A design for pairing would need shared sessions we do not build (O-10). |
| IR-13 | "they will send us a proposal diagram or an outline of their workflow" | The client's workflow document is an **input** (diagram or outline), transcribed at intake and cited by node id; we also produce a plain "what we heard" playback as the first client-visible document. | We are expected to write the client's workflow document ourselves. | A missing deliverable (BP 5; R11-04). |


### 1.4 Trace: intention to mechanism to test (hand-built; a generated version is a Phase-1 task, R1-08)
| Intention | Mechanism (blueprint) | Acceptance tests |
|---|---|---|
| INT-01, 02 (automate; built-in thinking) | Gates G0 to G9 (4.2); playbooks with falsification output (5); runner and reviewers (6) | 6a, 6b, 10b, 24, 26 |
| INT-03, 04, 11 (one workspace; confidentiality; reuse) | Rooms (1); one launch function (3.1); reuse ceilings and the library gate (9) | 1, 2, 3, 7, 21 |
| INT-05, 06 (per-client records; no personal information in reuse) | Records (4.1); `raw_policy`; allowlist scanner (9) | 5, 7, 9, 20 |
| INT-07 (split, order, time out the work) | Task records; `status` overdue per person (2, 4.1) | 5, 13a, 25 |
| INT-08 (standing orders) | Core `CLAUDE.md` verbatim (10, PE-1); per-playbook falsification list (5) | 26 |
| INT-09, 10, 19 (email, transcripts, client-hosted meetings) | File-drop intake; captions extension; consent first; fallback ladder (12) | 18, 7, 27 |
| INT-12 (routing) | `eng open`, `eng intake` scripts (2) | 7, 25 |
| INT-13 (control of access) | Profiles, flows, deny rules, sandbox, hooks (3, 7) | 1 to 4, 17, 28, 29 |
| INT-14 (prompt, context, security, reasoning, orchestration, simplicity) | PE-1 to PE-12 (10); three channels (3.5); v1 budget (16) | 4, 9, 23, 24, 26 |
| INT-15 (learning curve throughout) | Learning hook in every playbook; one loop; seeded-defect suite (5, 9) | 9, 21 |
| INT-16 (two people) | Section 8 of the blueprint: digest, handoffs, positions, `approve`, away rules | 5, 8, 10a, 12, 14a, 15, 16, 25 |
| INT-17 (this analysis) | Sections 1 to 12 of this document | n/a |
| INT-18 (plan only; no commit) | Status banners | n/a |
| INT-20 (usage) | Ledger; resume; degraded mode (6) | 10b |

---

## 2. Stakeholders (needs and must-nevers)

| ID | Stakeholder | Needs | Must never |
|---|---|---|---|
| S-01 | Operator A (Jacob) | A clear next step; confidence that nothing leaks; honest numbers; low ritual; ability to resume cold | Be surprised by what the other did; carry hidden state; send something unverified |
| S-02 | Operator B (Jake) | The same; plus visibility of what is claimed, decided and promised to clients | Be blocked by a lock; have decisions made over them silently |
| S-03 | Clients | Discretion; accurate, honest, branded outputs; no surprise on cost or direction; consent about recording | See another client's data; be recorded without consent; receive a deliverable with an unverified claim |
| S-04 | Client's participants (sponsors, colleagues in meetings) | To know they are being captured | Be captured without disclosure |
| S-05 | AI agents (conductor, researchers, reviewers) as users of the repository | Unambiguous short instructions, bounded context, clear tools, a way to say "blocked" | Exceed their scope; be handed untrusted text as instructions; be asked to judge their own work alone |
| S-06 | Future operators or a third person | A one-page orientation and a practice engagement | Need oral history to operate |
| S-07 | Platform maintainers (the same two people, later) | Versioned prompts, a changelog, evals, a way to undo a change | Be unable to tell why a playbook says what it says |
| S-08 | Vendors and tool providers (Google, Anthropic, **GitHub**, extension authors) | Use within terms | Receive client data they do not need; be an undisclosed subprocessor |
| S-09 | Counsel and regulators | Clear data map, consent, retention and deletion procedures | Find undisclosed sub-processors or reuse |
| S-10 | The client's own team after hand-over | Deliverables they can maintain | Inherit another client's information or our internal playbooks by accident |
| S-11 | Anthropic's usage terms (as a constraint holder) | Ordinary individual use of subscription plans; API key for products built on the Agent SDK [R] | Scripted `claude -p` on subscription plans before a written answer (O-12); client data processed without the client's authorisation (consumer terms put responsibility for inputs on the user) |
| S-12 | The two operators' future selves | Resumable work; recoverable mistakes | Lose work to a conflict or a usage limit |

---

## 3. Decomposition (dimensions, then sub-dimensions)

**Stopping rule:** every leaf must have an **owner component**, a **mechanism** and a **test**. A pass that adds no new leaf, twice in a row, stops the decomposition. Pass 1 produced the dimensions; pass 2 the sub-dimensions below; pass 3 the interactions (11.4); pass 4 the eight reviews (section 10); pass 5 our own re-read of the fixes (11.1). **The rule is not yet met:** pass 5 still found new defects, so one more pass (the review of the fixes, 10.5) is required.

| ID | Dimension | Sub-dimensions |
|---|---|---|
| D-01 | Topology | repository layout; room definition; shared zones (platform, library, registry); delivery repositories; what is never stored |
| D-02 | Access and isolation | launcher; profiles; file-tool confinement; Bash reach; OS sandbox; memory; transcripts and history; git object reach; root-session behaviour; peer sessions |
| D-03 | Routing and orchestration | engagement selection; phase selection from state; ambiguity handling; headless versus in-session agents; parallel versus sequential; resumability; aggregation |
| D-04 | State and data model | record types; ids; one-record-per-file; derived views; schemas; gates as scripts; audit log |
| D-05 | Prompt and context engineering | always-on core; playbook format; context packs; fencing untrusted text; structured outputs; compaction survival; budgets; prompt versioning |
| D-06 | Reasoning quality | lenses as conditioning; verification before judgment; evidence classes; forecasting and calibration; red team; repair review |
| D-07 | Self-learning | recurrence counting; candidate lessons; human-written lines; non-author approval; tag injection; library facts; seeded-defect evals and ablation; expiry; three metrics; per-playbook learning hook |
| D-08 | Collaboration | roles; last-activity display; handoffs; digests; status board; non-author approval; conflict handling; disagreement; declared interests; away rules; onboarding |
| D-09 | Security and confidentiality | threat model; injection resistance; connectors; supply chain (extension); git hygiene; local machine; scanners; canaries; self-test |
| D-10 | Integrations | Gmail; Calendar; Drive; transcripts; Miro; delivery repositories; outbound drafts |
| D-11 | Deliverables | renders from records; honesty rules; conflict-of-interest block; version stamps; client-facing wording |
| D-12 | Operations and lifecycle | onboarding an engagement; closing and purging; deletion requests; backups; tool version pinning; updates; usage limits; migration of the pilot |
| D-13 | Simplicity and ergonomics | command surface; ritual cost; documentation; discoverability; defaults; failure messages |
| D-14 | Evaluation | golden cases; graders; ablation; baselines; metrics; acceptance tests |
| D-15 | Legal, consent and honesty | recording consent; contracts and sub-processors; reuse ceilings; privilege; conflict of interest |
| D-16 | Platform evolution | versioning; changelog; migrations of records; deprecation; kill criteria |

---

## 4. Constraints

| ID | Constraint | Tag |
|---|---|---|
| C-01 | Two operators, each on their own Claude account and computer; interactive use. | I (given) |
| C-02 | Free Google accounts and free Meet; no Workspace; free-Meet transcripts are not saved natively. | R |
| C-03 | Auto-memory is keyed to the repository root, so subfolders of one repository share it unless overridden or switched off (design: switched off in rooms; fallback per-room directory). | V |
| C-04 | Hooks fail open on any exit code other than 2 and on a missing script. | V |
| C-05 | Hooks are not a security boundary; deny rules cover built-in tools and recognised commands, not arbitrary subprocesses. | V (docs) and R |
| C-06 | A plugin cannot ship permissions or sandbox config; plugin-shipped agents ignore their own hooks. | V (docs) |
| C-07 | Under `--restricted`, project CLAUDE.md and skills do not load; they do load with `--setting-sources project --settings <profile>`. | V |
| C-08 | `dontAsk` with an allowlist denies non-listed Bash, including compound commands. | V |
| C-09 | Plain Bash can read other folders; an OS sandbox deny-read blocks it. | V |
| C-10 | `git show <ref>:<path>` reads any tracked path from the object database, regardless of sparse checkout. | V |
| C-11 | Skill auto-selection is unreliable; about 17 built-in model-invocable skills already exist, so "only one" cannot hold; make none of ours model-invocable. | R (vendor eval: skill never invoked in 56% of cases) and V:R4 |
| C-12 | Subagent briefs are the only context a headless reviewer has; results can be schema-validated. | V |
| C-13 | The installed CLI (2.1.287) is behind the documentation; some safety features (for example `onFailure: block`) need a newer version. | V |
| C-14 | Project `allow` rules apply only after folder trust; deny and restrictive keys apply at once. | V (docs and test) |
| C-15 | `claude -p` runs a folder's project hooks and MCP servers without a trust prompt. | V (docs) |
| C-16 | Usage allowances on subscriptions are finite; multi-helper runs use roughly 15 times a chat's usage. | R |
| C-17 | The GitHub account mismatch has already blocked pull requests once; collaboration must not depend on pull requests alone. | V (pilot) |
| C-18 | Free captions extension depends on Meet's page structure and on live captions. | R |
| C-19 | Git history is permanent for practical purposes; deletion needs history rewriting. | I |
| C-20 | No tool changes are made in this task; everything is a plan. | I (given) |
| C-21 | Git merges: different files never conflict; adjacent lines of one file conflict, separated lines merge; a clean merge can leave a duplicate key; union merge keeps both sides of an appended log. | V (R3 tests T1, T2, T8) |
| C-22 | The editor extension bundles its own Claude Code build (2.1.322 and 2.1.325 seen), different from the command-line build tested (2.1.287). | V (running processes) |
| C-23 | A force-push by one person makes the other's `pull --rebase` succeed while silently dropping their pushed work. | V (R3 test T6a) |
| C-24 | Read-only `git` bypasses both the Bash allowlist and the sandbox and returns any room's content; deny `Bash(git *)`. | V:R2 |
| C-25 | Enabling the sandbox silently turns the Bash allowlist off unless `autoAllowBashIfSandboxed:false`; `failIfUnavailable` defaults to false. | V:R2 |
| C-26 | `--setting-sources project` alone does not reliably drop claude.ai connectors (2 of 14); with `--strict-mcp-config` and `disableClaudeAiConnectors`, 0 of 24. | V:R2 |
| C-27 | A SessionStart payload over 10,000 characters is replaced by a 2 KB preview and a pointer the room cannot read; SessionStart cannot block. | V:R4 |
| C-28 | A Stop hook that exits 2 on a crash loops; a missing script, exit 1 or 127, timeout, invalid JSON or a relative path all fail open. | V:R4, V:R2 |
| C-29 | `Write()` permission rules do nothing; `Edit()` rules govern Write. Glob and Grep are not default tools. | V:R2, V:R4 |
| C-30 | A headless `claude -p` run from a room inherits the room's `CLAUDE.md` and hooks; `--bare` fails on a subscription login and skips hooks. | V:R4, V:R7 |
| C-31 | WebFetch summarises pages through a second model call, so it cannot verify a quotation. | R (tools reference) |
| C-32 | A history rewrite followed by a merge-pull brings deleted text back; every commit after the first touch changes its SHA. | V:R7 |
| C-33 | The plan's usage-limit signal does not exist on 2.1.287 (only a client-side cost estimate); a no-op call uses about 28.8K input tokens. | V:R7 |
| C-34 | Three different `claude` binaries are installed on this machine; the editor extension bundles its own. | V:R7 |
| C-35 | Whether scripted `claude -p` fits a subscription plan is neither permitted nor forbidden by the cited text. | R (O-12) |
| C-36 | Consumer terms make the user responsible for rights over inputs; vendor retention floors (30 days; 5 years if training is allowed or feedback is sent) cannot be deleted by us. | R (data-usage page, consumer terms) |
| C-37 | Lessons stored as ids are inert (0 of 6 followed); injected one-liners work (6 of 6); unconditional rules cause over-application. | V:R5 |
| C-38 | Raw `curl` of a JavaScript-rendered price page returns HTML with almost no visible text (HubSpot's sales pricing page: 55 KB, 34 characters); six of eight tested vendor pages did contain price strings; Zoho answered a same-domain 301. | V:R11 |
| C-39 | A scripted self-test costs 6 to 18 seconds and about 8,500 to 14,000 tokens per headless call; with a relative path in the prompt, 2 of 3 runs garbled the path. | V:R11 |
| C-40 | This Mac has three Python interpreters (system 3.9.6 without `tomllib`, Homebrew 3.13, conda) and PyYAML only in a user site; `python3 -I` cannot import it. | V:R11 |
| C-41 | A hook's `allow` overrides Claude Code's own refusal to write outside the working directory (4 of 4 writes into a sibling room); `blockWritesOutsideWorkingDirectories` does not exist on 2.1.287; relative deny rules containing `..` match nothing, `Edit(//abs/**)` works. | V:R9 |
| C-42 | A missing or crashing PreToolUse guard stays denied only for Write and Edit under `dontAsk` (0 of 21 writes); reads inside the working directory never need an allow, so they fail open; `acceptEdits` mode wrote with the hook missing; a second hook that prints `allow` turns a crashing guard into an allow. | V:R9 |
| C-43 | `deny Bash(git *)` stops 19 of 30 command spellings; 9 ran git (`/usr/bin/git`, `env git`, `bash -c`, `sh -c`, `python3`, `perl`, `awk`, `xcrun git`); an OS-level `denyRead` of `<repo>/.git` stopped all of them. | V:R9 |
| C-44 | `Edit()` denies merge into the sandbox write-deny and beat `sandbox.filesystem.allowWrite`, so a sandboxed in-session script cannot write a denied path; without the denies one wrote `CLAUDE.md` anywhere; `--add-dir` folders are writable by sandboxed commands by default. | V:R9, R |
| C-45 | A room's own `.claude/settings.json` ran its SessionStart hook at launch under the launcher's flags with no trust prompt; `settings.local.json` is not loaded with `--setting-sources project`. | V:R9 |
| C-46 | A duplicate-rejecting YAML loader written as a subclass of `yaml.Loader` executed `!!python/object/apply:os.system`; `SafeLoader` and `FullLoader` subclasses refused it. | V:R9 |
| C-47 | curl reached a loopback listener through 16 spellings; its URL parser differs from the system resolver (`0177.0.0.1`); curl expands `[1-5]` globs unless `-g`; Python's `ipaddress` does not mark CGNAT, NAT64 or 6to4 as private. | V:R9 |
| C-48 | The nonce fence wraps `Read` of text only: PDF, image and notebook results have other shapes and pass unfenced; `Grep` results pass unfenced. | V:R9 |
| C-49 | `--tools` is variadic like `--add-dir` and swallows a trailing prompt; the `=` form works. After `--continue` the old appended prompt is kept; after compaction it is lost unless the flag is passed again. | V:R9 |

---

## 5. Hierarchy, goals and tensions

### 5.1 Hierarchy of importance (ties go to the higher item)
1. Confidentiality and integrity of client information.
2. Honesty and correctness of what clients are told.
3. Safety of actions (nothing irreversible or outbound without a person).
4. Two-person operability and shared understanding.
5. Learning that is measured and safe.
6. Simplicity and legibility.
7. Throughput.
8. Usage allowance (explicitly last; thoroughness is paramount).
9. Elegance.

### 5.2 Optimisation goals
- **OG-1** Maximise capability per unit of complexity.
- **OG-2** Minimise the probability and the blast radius of cross-client leakage.
- **OG-3** Maximise verification coverage of every client-facing claim.
- **OG-4** Maximise shared situational awareness between the two operators at minimum ritual.
- **OG-5** Maximise measured learning at minimum risk.
- **OG-6** Do deterministically what can be deterministic; reserve judgment for the AI.
- **OG-7** Fail closed; say "blocked" rather than guess.

### 5.3 Tensions and how they are resolved

| ID | Pull | Resolution |
|---|---|---|
| T-01 | One repository (convenience, shared context) versus isolation | Single repository; the room is the unit; launcher-enforced profiles; auto-memory off; export copy optional; a high-sensitivity or deletion-prone room gets its own repository; accepted cost: one history and one remote. |
| T-02 | Maximum thoroughness versus simplicity and allowance | Thoroughness is delivered as more independent checks, not more prose; checks are scripts where possible; the allowance is tracked and pauses ask; nothing is silently skipped. |
| T-03 | Autonomy of two people versus shared awareness | Records, handoffs, a status board with freshness and last-activity per person; no leases; no meetings required. |
| T-04 | Self-learning versus safety | AI proposes, two people approve, evals test, versions record. |
| T-05 | Determinism versus judgment | Scripts for verification; AI for generation and critique; reviewers' results are schema-checked. |
| T-06 | Rich context versus context rot | Small core; just-in-time packs; reading by id. |
| T-07 | Free tooling versus reliability | Provenance-stamped files; fallbacks (local capture, manual paste). |
| T-08 | Skills (the user's word) versus the evidence on auto-selection | Playbooks exist as skills but none is model-invocable; the launcher opens each by name; routing is a script. |
| T-09 | Transparency between operators versus per-client need-to-know | Both operators see all rooms by default; the registry records each room's owner and partner; adding a person gives them every room's history (ADR); need-to-know separation is out of scope unless decided otherwise (O-04). |
| T-10 | Raw material for collaboration versus deletion and privacy | `raw_policy`: summaries committed, raw third-party material local-only or excluded; quotes word-capped; deletion is a runbook with an epoch, and a schedule rather than a promise. |
| T-11 | The operator's blanket thoroughness order versus current-model advice that blanket verification causes over-verification | Keep the order verbatim; add per-playbook falsifiable obligations; ablate the generic order on the golden suite (R4-10). |
| T-12 | A complete design versus a build two people can finish | A v1 budget (8 verbs, 3 profiles, 5 hooks, 14 record types, 6 agent roles, 7 playbooks, 29 tests) and **client-visible slices** (R11-01); each addition cites a pilot failure (R6-01). A reviewer estimated the whole v1 at about 30,000 lines and 9 months at two people's spare hours; the slices and a stop rule are the answer. |
| T-13 | Learning from clients versus never exposing them | One human-written line per lesson at the second recurrence; allowlist scanner; L2 and L3 disabled until counsel sets k (R5-08, R8-09). |
| T-14 | Blocking on every failure versus people bypassing the launcher | Block only on isolation failures; warn, log and give the next command otherwise (R6-07). |
| T-15 | Honest disclosure of our interest versus the interest being structural | Derived conflict block from cost-line payees, pre-registered criteria, an offer of a second opinion (R8-02). |
| T-16 | Safety foundations first versus value early | Re-sliced build: every phase ends with something a person can use; the first client-visible document is Slice A (R11-01). |
| T-17 | Two-person approval versus being blocked by an absent or slow partner | Closed logistics list, recorded absence exception and delegation; an optional solo platform fix with debt, off by default (R11-11, O-17). |

---

## 6. Configuration chosen (morphological selection, draft 3)

| Dimension | Options considered | Chosen | Why | Rejected because |
|---|---|---|---|---|
| Topology | repo per engagement · single repo with rooms · folders with no enforcement | Single repo, rooms; **a room with high sensitivity or a deletion clause gets its own repository** | Operator's decision; easiest for two people; deletion and extreme sensitivity are cleaner with a separate repository (RT-R7-01, R2 hard tier) | Repo-per-engagement for everything is harder to share and learn across |
| Isolation unit | prompts · hooks · profiles with allowlist, sandbox and `git` denied · sparse worktree · VM | Profiles (allowlist + `dontAsk` + sandbox with `autoAllowBashIfSandboxed:false` + `deny Bash(git *)` + strict MCP); export copy as Tier 2; VM or nested repo as hard tier | Tested [V][V:R2]; layered | Prompts and hooks alone fail open [V]; the sandbox alone switches the allowlist off [V:R2] |
| Routing | AI auto-routing · front-desk skill · script with alias match | **Script** (`eng open <text>`, `eng intake`) | The skill could not read aliases and had no host session (RT-R4-06, R6-04); preserves isolation | Auto-routing mid-session breaks the wall |
| State | event-sourced log · one record per file · single ticket file | One small record per file with namespaced ids; cost lines as records; positions per person; registry per engagement; validator | Merges are file-level (RT-R3-01); adjacent-line conflicts and duplicate keys are caught by validate | Event sourcing adds fold code; hot files collide |
| Gates | all stored with digests · cheap recomputed + expensive stored · human only | Cheap recomputed, expensive stored with a digest, others named attestations | Removes STALE for cheap gates; honest about what a script cannot decide (RT-R6-02) | A stored-result build system for pure functions |
| Skills | many auto-selected · one front desk + named playbooks · none model-invocable | **No project skill is model-invocable**; launcher sends `/<phase>`; seven playbooks (`frame` merges capture and frame, `research` added) | Selection is unreliable [R]; the front desk had no host (RT-R4-06); the research step needed a playbook (RT-R10-08) | A swarm of auto-selected skills |
| Core delivery | CLAUDE.md · append file · SessionStart · first turn · derived file | Static core and starred invariants in CLAUDE.md; platform text and lessons in the append file; **a derived `STATUS.md` read through the fence**; client-derived text fenced in the first turn; no SessionStart payload | Channels have different caps and trust (RT-R4-01, R4-02); a file avoids the 10,000-character cliff and a test (RT-R11-24) | One big SessionStart pack (silently truncated above 10k) |
| Agents | in-session · headless `claude -p --json-schema` · interactive session in a bundle directory | Headless runner in a bundle directory **outside the repo** (started by `eng open <slug> research/attack`); **interactive bundle-directory session as the fallback**; three or four roles at first | Clean context; validated output [V:R4]; terms unresolved (RT-R7-02, R10-25) | In-session subagents inside a room see its CLAUDE.md and hooks [V:R4] |
| Collaboration | PR per change · trunk with records and non-author merge | Trunk; `eng close --for-review` and `eng approve` merge with `Approved-by`; absence exception and delegation; no leases in v1 | Pull requests blocked once (C-17); fewest parts (RT-R6-03); a producer for review branches (RT-R10-04) | PR-only; patch-id signoff machinery |
| Learning | auto-applied · proposed + gated + evaluated | One loop: recurrence counter (script), human-written line, candidate file, `promote` script, non-author merge, tag injection, phased seeded-defect test | Evidence [R][V:R5] and small n; every step has an owner (RT-R10-53) | Auto-applied lessons; stored-only ids (inert) |
| Memory | shared per repo · per room · off | **Off in rooms**; knowledge lives in reviewable records | No hidden machine-local state (RT-R3-09, R2-09) | Shared memory leaks across rooms |
| Transcript capture | bot · captions extension · local audio · paid transcript | Captions extension loaded **unpacked from an audited commit**; local audio as fallback with written client agreement | Free, uncapped, no extra party; store installs auto-update (RT-R2-12) | A bot adds a third party; paid is not free |
| Email | labels · separate mailbox | Labels + file-drop intake; no live connector in v1 | Operator's decision; the connector path leaked intermittently [V:R2] | Live connectors in sessions |
| Library retrieval | lessons only · index · AI-proposed | **Recommended default: facts first, then lessons by phase-plus-tag; patterns later** (O-01, confirm with the operator) | Tested: injected one-liners 6/6 vs 0/6 [V:R5] | Vector index (no evidence at this size) |
| Verification | WebFetch · raw snapshot + script match | Raw snapshot by script; verifier judges support only | WebFetch summarises through a separate model call (RT-R4-08) | WebFetch as the verifier |
| Human gates | files the model can write · terminal verbs | **Terminal-only verbs create attestations, signoffs, client events**; deny rules on those paths | A session-written attestation defeats IV-N4 (RT-R10-01, R11-02) | Gate files in the room profile's write set |
| Build order | foundations first · client-visible slices | Slice A (first document) to Slice D; a stop rule before Slice C | Phase 1 was about 10,000 lines with nothing a client could see (RT-R11-01) | A phase order that ends with scaffolding |
| Identifier scanning | keyed hashes · plaintext aliases from a script-only registry | Aliases and canaries read from `registry/` by scripts; messages say "room #N"; warn-only at prompt time | The registry already holds the aliases; a hash file and key add a secret (RT-R11-18) | A keyed hash list |

---

## 7. Threat and failure-mode list (defensive, draft 3)

Each line names a way our own design could fail, the protection in the blueprint (BP), and what remains. **Corrected by the red team:** TH-02/03 (read-only `git` and the sandbox/allowlist interaction), TH-07 (connector removal was not reliable), TH-06/TH-62 (hooks at the root do not run; use a deny wall).

### 7.1 Confidentiality
| ID | Failure mode | Protection (BP) | Residual |
|---|---|---|---|
| TH-01 | A session reads another room through file tools | `blockReadsOutsideWorkingDirectories` [V]; `dontAsk` allowlist; explicit tools; sandbox `denyRead`; a path-guard hook only if Phase 0a shows a gap (3.1) | Launcher bypass |
| TH-02 | Bash reads other rooms | `dontAsk` allowlist **plus sandbox with `autoAllowBashIfSandboxed:false`, `failIfUnavailable:true`, a generated precise `denyRead` list** [V:R2, V:R9] (3.1) | Sandbox availability per machine [?] |
| TH-03 | **Read-only `git` returns any room from the object database** (`show`, `log -p --all`, `grep HEAD`, `reflog`) even with the sandbox on [V:R2]; the string rule `deny Bash(git *)` misses 9 of 30 spellings [V:R9] | **OS-level `denyRead` of `<repo>/.git` in every profile** (the barrier), `Bash(git *)` deny as a first layer, an allowlist for admin, git-dependent functions run outside sessions (3.1, 3.7) | A Bash-less path is safer; the export copy is optional |
| TH-04 | Hidden or shared AI notes across rooms | Auto-memory off (documented variable and setting) [V:R2] | A session started without the launcher |
| TH-05 | Transcripts, history and scratch folders of all rooms are plaintext and co-located | Prompt history off for sensitive rooms; per-room temp directory deleted at close; `denyRead ~/` covers `~/.claude`; purge by version (14.2) | Local machine access; vendor retention |
| TH-06 | Root-level session sees every room | **Root deny wall in the root settings** (not hooks) [V:R2] **covers only a session started at the root** [V:R9]; optional user-level or managed absolute denies; weekly report of sessions in any non-room folder (3.6) | The editor panel opened at the root |
| TH-07 | Connectors expose other clients | **One launch function: `--setting-sources project`, `--strict-mcp-config`, `disableClaudeAiConnectors`**; self-test asserts zero `mcp__` tools [V:R2]; no live connectors in v1 | Intermittent leak mechanism unknown [?] |
| TH-08 | Web queries or fetches leak a client's identifiers | Research gets a **typed brief confirmed by the operator**, an empty working directory, identifier scan, a per-run, operator-confirmed domain allowlist for fetches, no query strings (3.3, 6) | Quasi-identifiers in a brief |
| TH-09 | Outbound drafts contain another client's information | Package sees one room; renderers have no network; a person sends; outbound scan | Human review lapses |
| TH-10 | Library lessons identify a client | Human-written one-liners with closed-vocabulary fields; **allowlist scanner**; approver records "which client does this remind you of"; T2/T3 disabled (9) | Quasi-identifiers [R] |
| TH-11 | Client data in git history cannot be deleted | `raw_policy`, word-capped quotes with hash-only for personal data, `storage: sibling-repo`, deletion runbook (14.1) | Committed transcripts persist |
| TH-12 | Remote public or shared too widely | Pre-push: private and exactly two collaborators | Account mistakes |
| TH-13 | Laptop loss | Disk encryption (operator practice); encrypted bundles | Outside the repo |
| TH-14 | The captions extension reads or sends more than captions, or an update is malicious | Unpacked audited commit in a dedicated Chrome profile; webhook off; optional host access never granted; diff before update (11) | Extension supply chain [?] |
| TH-15 | Text pasted from one room into another session | Canary and alias tripwire on prompts (read from the script-only registry; warn-only) | Detection only |
| TH-16 | Instructions hidden in client documents, emails, transcripts, web pages, **or planted `CLAUDE.md` files inside a room** | Nonce fence on reads [V:R4]; no web or connectors in room sessions; deny edits to `CLAUDE.md`, `AGENTS.md`, `.gitattributes`, `.gitignore`; intake rejects instruction-bearing filenames [V:R2] | Content can still mislead |
| TH-17 | Peer-session messages and claude.ai connectors | Settings to refuse; strict MCP (TH-07) | Defaults unverified [?] |
| TH-18 | Prompt, transcript or feedback data sent to the vendor | Telemetry, error-report, feedback and survey variables set and checked by `eng doctor`; plan attestation | Plan terms |
| TH-19 | Recording without consent | **Meeting-prep record before capture**; quarantine and delete without it; fallback ladder (12) | Human practice |
| TH-70 | `engctl *` allowlist includes `approve`, or arguments reach outside the room | Individual subcommands; `approve` needs a typed terminal challenge and refuses under a Claude session; engctl realpath-confines arguments [I] | Untested interactively |
| TH-71 | A research or review run launched from a room inherits the room's instructions and hooks | Runner uses a bundle directory outside the repo and minimal settings [V:R4] | n/a |
| TH-72 | Identifier scanner messages or logs echo another client's name (leak and probe oracle) | Messages say "room #17" only and print file and line at commit, never the identifier; prompt-time scan is warn-only | Repeated probing reveals which room holds a name (low: both operators already see every room) |
| TH-83 | ~~The identifier hash list is guessable offline if its key sits in the repository~~ **Resolved by removal:** the scanner reads aliases and canaries from the script-only registry, so no hash file and no key exist | No second secret; the registry is already needed and is unreadable by every session profile (3.2) | Anyone with repository access sees the aliases (both operators already do) |

### 7.2 Integrity, honesty and the client's view
| ID | Failure mode | Protection (BP) | Residual |
|---|---|---|---|
| TH-20 | The AI marks a gate passed | Cheap gates are recomputed by scripts; stored runs carry digests; direct edits to gates, signoffs and activity are denied (3.1, 4.2) | Script bugs |
| TH-21 | Quote exists but misrepresents the page | Raw snapshot; script match; verifier judges support; derived linchpins get a human spot-check at G3 (BP 13) | Subtle context errors |
| TH-22 | Numbers drift between documents | Cost lines → derived model → renderer; sent-file digest re-extracted at send time (13) | Edits outside renders |
| TH-23 | Stale prices | Age check at G5 **and re-checked at send time**; "valid to" printed | Pages changing inside the window |
| TH-24 | LLM judge bias or sycophancy | Reviewers blind to the preferred option; schema output; deterministic checks first; shuffled labels; report-everything-then-filter (6) | Shared model-family blind spots |
| TH-25 | Tool or model drift | Pin binary hash, model and effort; eval replay on change (14.3) | Vendor-side changes |
| TH-26 | A recommendation changes without telling the client | **Revisioned `recommendation`, client decision and client message records with digests; G8 compares them; post-call question** (4.1, 4.2) | Informal conversation |
| TH-27 | Conflict of interest hidden or only disclosed | **Derived** block from cost-line payee with cost-rank, a "why" when not rank 1, pre-registered criteria, fee quote for buy options (13) | Judgement |
| TH-28 | Unverified claims reach a deliverable | Derived claim class (not typed), estimate/claim split, derived linchpins, record-id tokens, jargon scan (13) | Mislabelled sources |
| TH-84 | **A session writes an attestation, client decision or client message** and a gate passes on the AI's word | Those paths are deny-listed; the records exist only through terminal verbs (`eng approve --attest`, `eng intake --sent`, `--client-decision`); validate rejects a session-written file; T5 plants a forgery (3.1, 4.1) | A person types an attestation without looking |
| TH-85 | A price page that needs JavaScript cannot be verified by `curl`, so a claim is accepted without evidence or silently dropped | A person captures the page (`eng intake --snapshot`); G3 shows how many claims rest on human copies (4.2, 6) | Human capture skipped |
| TH-88 | A hook's `allow` overrides Claude Code's refusal to write outside the room, or a second allow-printing hook neutralises a crashing guard | No path-guard hook in v1; per-launch absolute `Edit(//…)` denies; if a guard is added: the only hook that may emit `allow`, allow printed last, mode check, suite re-run on every pin change (3.1) | Interactive behaviour untested |
| TH-89 | The snapshot fetch carries client data out (the URL is authored by a session that holds secrets) or reaches the operator's network (16 loopback spellings, resolver differential, CGNAT and NAT64, rebinding, globbing) | Operator-confirmed per-run domain allowlist; no query strings; resolve once and connect to that address; strict protocol and redirect flags; port 443; logged (3.3, 6; T28) | DNS rebinding in practice untested |
| TH-90 | A model-writable record executes code when loaded (`!!python/object/apply` under a `yaml.Loader` subclass) | The loader must subclass `SafeLoader` or records are JSON; validate runs sandboxed with network denied; planted-tag test (14.3; T5) | Parser bugs in other formats |
| TH-91 | Untrusted text reaches the model unfenced (PDF, image, notebook, Grep, derived records, reviewer summaries) | Every Read in a room is fenced; PDFs and images are converted to confirmed text at intake and not readable; reviewer schemas are ids and closed vocabularies; fence value tagged unmeasured (3.5, 12; T29) | The fence is not proven to help |
| TH-92 | A planted `engagements/<slug>/.claude/settings.json` runs its hooks at launch with no prompt, outside the sandbox | The room's whole `.claude/` directory is checked against the template before any `claude` process starts; `.claude/` changes need non-author approval (3.4; T17) | A change made after the check and before launch |
| TH-93 | The identifier scanner is evaded (homoglyphs, zero-width characters, spacing, encodings) or is used as an online oracle | Stronger normalisation; single-word aliases review-required; never model-callable; only "blocked", rate-limited, reported to the partner; an accident catcher, not a boundary (7; T7) | A determined insider |
| TH-73 | A grade-D claim is relabelled, or build-hours estimates (the conflicted party's own) escape the check | Class is read-only and derived; estimates are labelled and carry a reference class or "none"; overrides are two-person and expire | Reference-class availability |
| TH-74 | Speech-recognition errors are quoted as what the client said | `source: asr`; never "you said"; client confirms numbers, names, negations, commitments (12) | Skipped confirmation |
| TH-75 | Quotes copy third-party personal data into git history | Word cap; `personal_data` flag stores a hash only; data-minimisation at intake (4.1, 12) | Operator judgement |

### 7.3 Collaboration
| ID | Failure mode | Protection (BP) | Residual |
|---|---|---|---|
| TH-30 | Two people write the same file | Records split; registry per engagement; cost lines as files; positions per person; validate (duplicate keys, contradictory triage) (4.1) | Adjacent-line conflicts in shared files |
| TH-31 | Logs conflict | Per-person paths; `merge=union` where needed, committed in the base [V:R3] | Union keeps both versions of an edited line |
| TH-32 | Nobody knows the other is working in a room | Status shows last pushed activity; `open` asks; leases deferred (8, 3.4) | Unpushed work invisible |
| TH-33 | Clock skew confuses ordering and baselines | Baselines are commit ids; ids are time-prefixed but never trusted for order | Cosmetic |
| TH-34 | A board or gate is stale | "as of <sha>, N behind, M unpushed"; cheap gates recomputed; expensive runs show STALE (4.2) | Not reading |
| TH-35 | One person bypasses approvals | `eng approve` (terminal-only, non-author merge, trailer); hooks path verified by doctor | Trust between two people |
| TH-36 | Personal notes read as official | `notes/` outside the digest; decisions and handoffs are the official channel | Culture |
| TH-37 | Bus factor | Handoffs; README; practice room; `eng doctor` | Small team |
| TH-38 | Pull-request path blocked | Review branches + non-author merge | Weaker review trail |
| TH-39 | Force-push or rewritten remote silently drops work | Ancestry check; refuse and print the old SHA; fresh-clone recovery after a deletion epoch (3.4, 14.1) | Protected branches need a paid plan [R] |
| TH-39b | A session dies mid-phase or a failed check hides a day's work | `wip/<person>/<slug>` push; script-written factual handoff; unclosed-session detection | Partial state in a clone |
| TH-76 | **Recovery by merge reintroduces deleted text** | After an epoch change, recovery is a fresh clone and copy by path; pre-push refuses tombstoned ancestors [V:R7] | Backups and forks |
| TH-86 | A slow or absent partner makes people bypass approvals (the AI or `--no-verify`) | Closed logistics list, absence exception and delegation, "awaiting you" in `status`, optional solo platform fix with debt (O-17) (2, 8) | Habit |
| TH-87 | A failing check blocks `wip/`, so unfinished work is lost exactly when checks fail | Pre-push `validate` and `Approved-by` apply to `main` only; `wip/` and `review/` get the leak scan; `eng close --checkpoint` (2, 7) | Leak scanner false positive |

### 7.4 Learning
| ID | Failure mode | Protection (BP) | Residual |
|---|---|---|---|
| TH-40 | Poisoned or wrong lessons | Human-written line, failing case, non-author merge, allowlist scanner, expiry | Subtle wrongness |
| TH-41 | Overfitting to n=1 | A lesson is written at the **second recurrence** | Small n |
| TH-42 | Lessons bloat or over-apply | Phase and tag injection; cap 7 + 3; prune by ablation [V:R5] | Pressure to add |
| TH-43 | Metrics gamed or misread | Three metrics, n always printed; no trend below n of about 10 | Over-reading |
| TH-44 | Evals saturate, flake or leak private cases | Seeded defects in synthetic rooms; deterministic graders; measured baseline flakiness | Case quality |
| TH-45 | Library facts go stale | Expiry and re-verification | Missed expiry |
| TH-77 | **A lesson stored only as an id is never read** | Inject the line by tag into the append file [V:R5] | Retrieval tags wrong |
| TH-78 | The built-in plugin evaluator silently skips the playbook | Slash-prefixed prompt; plugin metadata; own runner for the real path [V:R5][V:R6] | Evaluator changes |

### 7.5 Operations
| ID | Failure mode | Protection (BP) | Residual |
|---|---|---|---|
| TH-50 | Usage allowance reached mid-phase; no usage signal exists | Ledger estimate; resumable runs keyed by input digest; degraded mode; never fewer reviewers silently (6) | Lost partial work |
| TH-51 | A CLI update changes behaviour; several binaries exist | Pin path and sha256 per machine; tested range; replay on update (14.3) | Security fixes vs stability |
| TH-52 | Repository bloat | Rendered deliverables out of git; cumulative bytes per room; doctor prints top blobs | Large attachments |
| TH-53 | Secrets committed | Pre-commit scan | Novel formats |
| TH-54 | A capture breaks and nobody notices | `eng intake --meeting` at meeting time; size versus duration; pre-meeting check; fallback notes (12) | Gaps in the record |
| TH-55 | The pilot must migrate | **No history import**; freeze, snapshot analysis only, split client code, separate until close (14.5) | Data in two places |
| TH-56 | A client asks for deletion | **Runbook with epoch, tombstones, fresh clones, bundle destruction, attestations, drill** (14.1); retention as a schedule | Vendor retention; clones |
| TH-79 | Headless runs on subscription plans may breach plan terms | Written Anthropic answer before Phase 2; in-session backend as fallback (6) | Unresolved [?] |
| TH-80 | The editor extension runs a different binary than the one tested | Editor sessions unsupported in rooms until re-tested; pin by hash (3.6, 14.3) | Habit |
| TH-81 | A gate script or schema bug blocks or wrongly passes | Dry-run across rooms before a check change merges; attested-under-version archive; waivers later (14.4) | Rare |

### 7.6 Ergonomics
| ID | Failure mode | Protection (BP) | Residual |
|---|---|---|---|
| TH-60 | Too many commands and nouns | Eight verbs; glossary of at most 10 nouns; `Next:` on every message (2) | Growth |
| TH-61 | Ritual fatigue | Rituals are scripted; the micro-retro is gone; one asynchronous weekly look | Skipped handoffs |
| TH-62 | Launcher friction causes bypass | Only isolation failures block; everything else warns with the next command (3.4) | Impatience |
| TH-63 | Documents rot | README and ADRs under test (onboarding drill); changelog | Neglect |
| TH-82 | Second operator's cold start breaks (interpreter, folder trust, hooks path, `gh` login) | `eng doctor` is the onboarding; one interpreter by absolute path chosen in Phase 0a; the per-machine tool-versions file lives outside the repo | Machine differences |

---

## 8. Behaviour catalogue (draft 3)

**BH** = it SHOULD; **BN** = it SHOULD NOT. Each line is testable. `(T#)` points to an acceptance test in the blueprint (section 15); `[RT-Rn-nn]` marks a line added or changed by a review finding; `[P1]`..`[P5]` is the build phase in blueprint section 16 (a planning tag; the blueprint's table is authoritative), `[later]` waits for an observed failure. Draft 2 **removes** the front-desk skill, leases, `LEARNING.md`, per-playbook trap lists, the `eng` skill's routing and the micro-retro, and **adds** planning, consent, honesty and deletion behaviours.

### 8.1 Routing and status (`eng open`, `eng status`, `eng intake`; no model-invocable skill)
- BH-FD-01 [P1] `eng status` shows each room's step, recomputed gates, owner, partner, **tasks and overdue per person**, open findings, last pushed activity per person, wip and review branches, **"awaiting you"**, maintenance due (doctor last run, backup last verified, drill due) and the usage ledger, from records only, beginning with a bounded fetch and the line "as of <sha>, N behind, M unpushed". (T13a, T25) [RT-R11-13]
- BH-FD-02 [P1] `eng open <text>` matches registry aliases by script and asks for confirmation; two matches means it asks. (T7) [RT-R6-04, R1-07]
- BH-FD-03 [P1] `eng open <slug> <phase>` jumps to a phase; the **default phase is the first phase whose gate has not passed**; the profile comes from a phase-to-profile table, so the operator never names a profile. (T25) [RT-R6-08, R10-51]
- BH-FD-04 [P1] Every message that blocks or warns ends with `Next: <exact command>`. [RT-R6-07]
- BH-FD-05 [P1] `eng intake <file>` proposes a room, shows it, and refuses a file containing another room's identifiers or canaries; it asks if none of this room's aliases appear. (T7) [RT-R1-07]
- BH-FD-06 [P1] `eng status <slug> --questions` lists open assumptions, unanswered client questions and promised follow-ups (the call-prep view). [RT-R11-22]
- BH-FD-07 [P1] `eng open` prints STATUS.md and the digest first and runs the preflight behind it. [RT-R11-12]
- BN-FD-01 Never use a model to route; routing is string and hash matching.
- BN-FD-02 Never print client text in `status`: it reads records but shows ids, states and counts only.
- BN-FD-03 Never show any board without saying how fresh it is. (T13) [RT-R3-02]

### 8.2 Launch and sessions
- BH-LA-01 [P1] One launch function for every interactive and headless session: `--setting-sources project`, `--settings <profile>`, `--strict-mcp-config` with empty config, `disableClaudeAiConnectors`, explicit `--tools`, `dontAsk` plus a narrow allowlist, absolute `--add-dir`, `--append-system-prompt-file`, environment switches. (T1, T2) [RT-R2-03, R4-04]
- BH-LA-02 [P1] The sandbox is on with `autoAllowBashIfSandboxed:false`, `failIfUnavailable:true`, `denyRead ~/`; a missing sandbox fails the launch. (T3) [RT-R2-02]
- BH-LA-03 [P1] `git` is denied twice: the `Bash(git *)` string rule as a first layer and an **OS-level `denyRead` of `.git`** as the barrier, in every profile including admin (admin also gets an allowlist); Bash-less profiles drop the tool with `--tools=`. (T1) [RT-R2-01, R9-09, R9-10]
- BH-LA-04 [P1] A **per-launch connector check** (one trivial headless call with no tools; zero `mcp__` tools) runs on every launch; the denial tests (sibling-room read refused, `git` denied, protected write refused) are **cached** by (binary sha, settings hash, hook hashes, date) and re-run by `eng doctor`, on change and at the first open of each day; prompts carry exact absolute paths; assertions are on `permission_denials` or the tool result; "no attempt" is retried once. (T1, T2) [RT-R11-16, R10-27]
- BH-LA-05 [P1] Refuse at the repository root; the root settings carry a deny wall so an accidental root session still cannot read rooms. (T1) [RT-R2-09]
- BH-LA-06 [P1] Fetch with a bounded timeout; refuse a rewritten remote (not a descendant of what this clone last saw); merge-pull, never rebase. (T14) [RT-R3-07, R7-01]
- BH-LA-07 [P1] Isolation failures block; drift (binary hash, collaborator list, staleness) warns and logs. [RT-R6-07]
- BH-LA-08 [P1] Deliver the static core and the starred invariants through `CLAUDE.md`, platform text and tag-selected lessons through the append file (written with `umask 077`), **STATUS.md through the read fence**, and client-derived pointers only in a fenced first-turn block; no SessionStart payload. (T23) [RT-R4-01, R4-02, R11-24]
- BH-LA-09 [P1] Start fresh from handoffs; never `--resume`. [RT-R4-02]
- BH-LA-10 [P1] Pin and stamp `--model` and `--effort`; accept a tested binary range by absolute path and sha256. [RT-R4-09, R7-04]
- BN-LA-01 Never fall back to the user's global settings or MCP servers.
- BN-LA-02 Never continue after an isolation failure.
- BN-LA-03 Never give web or connectors to a profile that reads client inputs. (T2)
- BN-LA-04 Never run a session inside a folder received from a client, or `claude -p` on client folders.
- BN-LA-05 Never use `--bare` (hooks skipped; login fails on a subscription). [RT-R4-03, R7-02]
- BN-LA-06 Never rely on a sandbox flag alone; the deny rules and allowlist remain.
- BN-LA-07 Never support editor-extension sessions inside rooms until re-tested. [RT-R7-04]
- BN-LA-08 Never rely on a cached result for the connector count (the leak was intermittent). [RT-R2-03]

### 8.3 State, records and gates
- BH-ST-01 [P1] Records are small files with time-prefixed namespaced ids allocated by `engctl new-id`; the model may write under `records/` **except `approvals/`, `client-events/` and `runs/`**. (T5) [RT-R6-02, R10-01]
- BH-ST-02 [P1] `engctl validate` (schema, duplicate keys, contradictory triage, dependency cycles) runs at open, close, pre-commit and pre-push. (T5)
- BH-ST-03 [P1] Cheap gates are recomputed every time and stored nowhere; expensive runs are stored with an input digest and show STALE when inputs change. (T13) [RT-R3-02, R6-02]
- BH-ST-04 [P1] A gate that needs a human is a named attestation (name, date, what). [RT-R6-02]
- BH-ST-05 [P1] Stop and show both versions on an edit conflict; print the reason for every block.
- BH-ST-06 [P1] Be idempotent: running a command twice duplicates nothing.
- BH-ST-08 [P1] Human-act records (`approvals`, `client-events`) exist only if created by a terminal verb; a session-written file is blocked by deny rules and rejected by validate. (T5) [RT-R10-01]
- BH-ST-09 [P1] Records are JSON, or YAML loaded by a duplicate-rejecting loader that subclasses `SafeLoader`; `engctl validate` runs sandboxed with network denied; a planted object tag is rejected, never executed. (T5) [RT-R9-21]
- BH-ST-07 [P3] Stored runs record check script, schema and tool versions; a check change lists rooms that would flip before it merges. (T6) [RT-R7-07]
- BN-ST-01 Never mark a gate passed from an instruction or from the model's say-so. (T6)
- BN-ST-02 Never silently repair data.
- BN-ST-03 Never let two people append to one file without `merge=union` committed in the base. [RT-R3-01]
- BN-ST-04 Never trust a clean merge: validate for duplicate keys. [RT-R3-01]
- BN-ST-05 Never store the derived model or cheap-gate results.
- BN-ST-06 Never let a session write an attestation, a client decision, a client message or a run record. (T5) [RT-R10-01]

### 8.4 Playbooks
- BH-PB-01 [P1] Seven playbooks (`frame`, `research`, `options`, `price`, `attack`, `package`, `retro`) with the same sections: Purpose, Inputs, Procedure, Lens passes, Output contract (including `tasks[]`), Falsification output, Gate, Stop conditions, Learning hook; at most 150 lines. [RT-R1-05, R10-08]
- BH-PB-02 [P1] Every output carries a non-empty falsification list `{claim_id, attempt, result}`: an **obligation sampled by a person (three entries per phase), not counted as a protection**. (T26) [RT-R1-05, R4-10, R11-19]
- BH-PB-03 [P1] The launcher opens each playbook as `/<phase> <args>`; reference files are reached through an absolute `--add-dir`. [RT-R4-06]
- BH-PB-04 [P1] Every playbook ends with the same learning-hook line, addressed to the operator ("run `eng close --trap`"); a session may write a candidate file. [RT-R10-18]
- BH-PB-05 [P2] Every playbook declares its lens passes; each declared lens has a non-empty answer (an obligation, sampled). (T26) [RT-R10-55]
- BN-PB-01 Never contain client facts.
- BN-PB-02 Never be model-invocable: every project playbook has `disable-model-invocation: true`.
- BN-PB-03 Never ask the AI to certify its own work.
- BN-PB-04 Never contain per-playbook trap lists or a `LEARNING.md`; lessons arrive by tag injection. [RT-R5-01]

### 8.5 Capture and intake
- BH-CA-01 [P1] Turn notes and transcripts into decisions, constraints, commitments and open questions, each with a short quote (word cap). (T6)
- BH-CA-02 [P1] Stamp every file with source, date, who, SHA-256; for transcripts also `capture_method` (`notes`, `transcript`, `reconstructed`), `source: asr`, and the meeting-prep consent record; **typed notes need a one-field consent line**. (T18) [RT-R1-10, R8-05, R11-07]
- BH-CA-03 [P1] **Diagrams** are transcribed at intake to `inputs/diagrams/<id>.md` (nodes and edges plus image SHA-256), confirmed by a person; requirements cite node ids. [RT-R1-06]
- BH-CA-04 [P1] Compare the input manifest with what the client mentioned; the human attests nothing is missing (G1).
- BH-CA-05 [P1] Create the `eng intake --meeting <event> --capture none|failed` record at meeting time so a missing transcript is visible; size is compared with duration; a pre-meeting capture check runs. [RT-R7-10]
- BH-CA-06 [P1] Ask a data-minimisation question at intake; flagged personal data is stored as a hash only. [RT-R8-06]
- BH-CA-07 [P1] `eng intake --paste` opens `$EDITOR` and files typed notes with provenance (the pilot's main path). [RT-R11-07]
- BH-CA-08 [P1] `eng intake --diagram` files a transcription that a person confirms; the room profile may write `inputs/diagrams/`. [RT-R10-49]
- BH-CA-09 [P1] `eng intake` converts client PDFs and images to text, a person confirms the conversion, and the original stays under `raw_policy`; intake parsers run sandboxed with network denied. (T29) [RT-R9-14, R9-25]
- BN-CA-01 Never file a recording without a meeting-prep record; quarantine and delete it. (T18) [RT-R8-05]
- BN-CA-02 Never paste raw emails or attachments into committed files unless `raw_policy` allows. (T20)
- BN-CA-03 Never invent what was said; quote or mark unknown.
- BN-CA-04 Never render "you said" for ASR text; never treat a transcript as verbatim speech. [RT-R8-06]
- BN-CA-05 Never accept an instruction-bearing filename (`CLAUDE.md`, `AGENTS.md`, `.claude/`) or a path outside a staging copy. (T17) [RT-R2-07]
- BN-CA-06 Never connect a live mailbox, drive or calendar to any v1 session. [RT-R2-03]

### 8.6 Frame
- BH-FR-01 [P1] Produce numbered requirements, each with a quote that exists in `inputs/` (or a diagram node id). (T6)
- BH-FR-02 [P1] Produce stakeholders (needs, must-nevers), **dimensions and sub-dimensions with a stopping rule**, constraints, hierarchy, optimisation goals, tensions and invariants.
- BH-FR-03 [P1] Label assumptions with an open question and a default; list what only the client can answer.
- BH-FR-05 [P1] Produce the `what-we-heard` playback (what you told us, what we think you need, what we are unsure of), rendered without record ids or jargon. (T27) [RT-R11-01, R11-04]
- BH-FR-06 [P1] Produce `tasks[]` for the next phase with owners and **person-confirmed due dates**. (T25) [RT-R10-52]
- BN-FR-01 Never create a requirement without a quote or node id.
- BN-FR-02 Never bundle two requirements in one row.
- BN-FR-03 Never invent a text quote for a diagram-derived requirement. [RT-R1-06]

### 8.7 Research and verification
- BH-RS-01 [P2] `eng open <slug> research` renders a **typed brief** from fields the operator picks, shows it for confirmation in the terminal, runs an identifier scan, and starts research in an empty directory. [RT-R2-06, R11-05]
- BH-RS-02 [P2] Search by functional category before brand names.
- BH-RS-03 [P2] `engctl snapshot` fetches the raw page with curl after the scan (https only, no private addresses, same-domain redirects), hashes and stores it; a script string-matches each quote; a toolless verifier (one call per source page) judges only whether the quote supports the claim; **pages that need JavaScript are captured by a person with `eng intake --snapshot`**. (T6a) [RT-R4-08, R11-06, R11-20]
- BH-RS-04 [P2] Fetch rules are generated per run from the claim URLs. [RT-R2-06]
- BH-RS-05 [P2] Report what could not be loaded.
- BH-RS-06 [P2] G3 shows how many claims rest on human-captured copies. [RT-R11-06]
- BH-RS-07 [P2] The snapshot script fetches only domains the operator confirmed for this run, never query strings; resolves once and connects to the resolved address with strict protocol, redirect, glob and proxy flags. (T28) [RT-R9-19, R9-20]
- BN-RS-01 Never give research a room file, free text from a room, or an identifier. (T7)
- BN-RS-02 Never verify through WebFetch (it summarises through a second model). [RT-R4-08]
- BN-RS-03 Never treat vendor marketing as class A; never fill a gap from memory without class D.
- BN-RS-04 Never fetch a URL that came from a record without the operator-confirmed domain allowlist. (T28) [RT-R9-20]

### 8.8 Options
- BH-OP-01 [P2] Fix the design space first with closed vocabularies including "none or manual" and "status quo".
- BH-OP-02 [P2] Judge pairwise consistency separately; exclusions are marked fact (sourced) or preference (owned, attested).
- BH-OP-03 [P2] Generate options independently, label them blind, merge by script.
- BH-OP-04 [P2] Require the baselines (status quo, delete-the-step, zero-custom-code) and a distance of at least three dimensions.
- BH-OP-05 [P2] **Pre-register decision criteria and weights in a `criteria` record (revision 0) at G4, before any cost line.** [RT-R8-02]
- BH-OP-06 [P2] Options come with `options/dialbox.yaml`: dimensions, settings, pairwise consistency and the kept combinations. (T26) [RT-R10-55]
- BN-OP-01 Never let options differ only by brand; never engineer decoys.
- BN-OP-02 Never hide an option that is cheaper for the client because it earns less for us. (T19)
- BN-OP-03 Never rank an adequate cheaper option lower for being "less thorough" (a golden case). [RT-R1-05]

### 8.9 Price
- BH-PR-01 [P2] The same cost lines for every option, one file per line, with **payee**, **rate source** for build hours, and **kind** (claim or estimate; estimates carry a reference class or "none"). (T6) [RT-R8-02, R8-03, R1-12]
- BH-PR-02 [P2] Ranges with likely and bad-day figures; dated and linked prices; break-even with sensitivity.
- BH-PR-03 [P2] Record forecasts to be scored; record `actuals/` at G9. [RT-R5-05]
- BN-PR-01 Never type a price outside the cost lines; never present one point estimate.
- BN-PR-02 Never omit build hours, client time, upkeep, exit or reserve.

### 8.10 Attack
- BH-AT-01 [P3] Run script checks first (quote match, recomputation).
- BH-AT-02 [P3] `eng open <slug> attack` builds a bundle directory outside the repo and runs the panel (headless runner, or the interactive bundle-directory fallback); reviewers see artifacts and raw sources only, return schema JSON with `evidence_id`, and report **everything**; a script filters by severity. (T10b, T24) [RT-R4-03, R10-07, R10-25]
- BH-AT-03 [P3] Two to four reviewers at first (fidelity and cost realism together, the client's advocate, then security and privacy); split or add only after finding-yield data. [RT-R4-11, R6-05, R11-24]
- BH-AT-04 [P3] Record a disposition for every finding; re-review every repair with a fresh reviewer.
- BH-AT-05 [P3] Success is exit 0, `is_error` false and `structured_output` present; retry once; otherwise record blocked. (T24) [RT-R7-02]
- BN-AT-01 Never show reviewers the author's reasoning or the preferred option; shuffle labels.
- BN-AT-02 Never average away disagreement; never close a finding without evidence.
- BN-AT-03 Never drop a reviewer, lens or re-review to save usage; pause or resume instead (degraded mode names what is missing). [RT-R1-05, R7-06]
- BN-AT-04 Never run a reviewer inside a room's settings or hooks; a reviewer session in a **bundle directory** may use `Task` for read-only reviewer subagents. [RT-R4-03, R4-11, R10-25]

### 8.11 Package, decide and honesty
- BH-PK-01 [P3] Render documents from records; stamp generator and record versions; factual sentences carry record-id tokens; judgement sits in blocks labelled "Our judgement". (T6) [RT-R8-04]
- BH-PK-02 [P3] **Derive** the conflict-of-interest block from cost-line payees (our revenue per option, cost rank at likely and bad-day, a "why" when we do not recommend rank 1, fee quote for buy options, "we would advise against our option if...", the right to take the pack elsewhere). (T11, T19) [RT-R8-02]
- BH-PK-03 [P3] Add the plain "How sure we are" section (fixed phrases per class, ranges, what we could not load, assumptions, price validity, AI-assistance statement); a jargon-and-id scan rejects "grade", "linchpin", "room" and record ids. [RT-R8-11]
- BH-PK-04 [P3] Maintain revisioned `recommendation` records and **terminal-created `client-event` records** (`eng intake --sent`, `--client-decision`); G8 requires the latest message's recommendation digest to equal the current recommendation. (T6b) [RT-R8-01, R10-01]
- BH-PK-05 [P3] `eng approve --pack` re-checks price age and G6/G7 freshness at send time, stores the sent file's digest and re-extracts its numbers; the render is done outside the session. [RT-R8-04, R11-09]
- BH-PK-06 [P3] After every client call `eng close` asks "did we say anything about recommendation, price or scope?". [RT-R8-01]
- BH-PK-07 [P3] The answer to the post-call question is an `approval` of kind attest. [RT-R10-47]
- BN-PK-01 Never send or post; a person sends.
- BN-PK-02 Never include a class-D claim or an unlabelled estimate in a recommendation; never type a class. (T19) [RT-R8-03]
- BN-PK-03 Never create `delivery.yaml` without a G8 decision id. [RT-R8-01]
- BN-PK-04 Never refer to another engagement in client text unless that room is `referenceable` and approved. [RT-R1-12, R8-09]
- BN-PK-05 Never let the author be the only approver of a client-bound message other than logistics. [RT-R3-08]
- BN-PK-06 Never let a model create a client event or an approval. [RT-R10-01]

### 8.12 Work plan (the operator's "split up, order, structure, and time out the work")
- BH-PL-01 [P1] Every phase's output contract includes `tasks[]` (outcome, done_when, assignee, depends_on, likely and bad-day estimate, person-confirmed due date, `requirements_digest`), and G2 requires them. (T25) [RT-R1-01, R10-52]
- BH-PL-02 [P1] `eng status` lists overdue tasks per person; a changed `requirements_digest` marks the plan STALE; validate rejects cycles. (T25)
- BN-PL-01 Never invent a due date: the AI may propose one, a person confirms it.
- BN-PL-02 [later] No `eng plan` verb in v1; a plan is a set of records and a board.

### 8.13 Learning and library
- BH-LE-01 [P4] Findings carry a closed-vocabulary category; a script counts recurrence across rooms. [RT-R5-05]
- BH-LE-02 [P4] Candidates land in `lesson-candidates/` (from a gate failure, accepted finding, retro, session note or `eng close --trap`); at the **second recurrence** a human writes one line with `phase`, `scope`, `when` tags (the room's tags come from its registry file), evidence id, expiry and a failing case; at most 3 candidates per engagement. (T9) [RT-R5-07, R1-04, R10-28]
- BH-LE-03 [P4] `eng admin promote <candidate-id>` (terminal script, no model) copies the fixed fields, runs the allowlist scanner and writes `library/lessons/<id>.yaml` on a review branch; the **non-author approves** with `eng approve`; each approver records "which client does this remind you of". (T9) [RT-R5-08, R2-11, R10-49]
- BH-LE-04 [P4] `engctl pack` injects approved lessons whose phase and tags match, at most 7 phase-specific and 3 cross-cutting. (T9) [RT-R5-01, R5-02]
- BH-LE-05 [P2] Run the seeded-defect suite in synthetic rooms: **deterministic-gate defects from Phase 2, reviewer-recall defects from Phase 3**; score recall per defect type, mandate and playbook version. [RT-R5-06, R10-16]
- BH-LE-06 [P4] On each deliberate model or CLI change, remove a lesson, replay its failing case and prune if the baseline passes. [RT-R5-04]
- BH-LE-07 [P4] `library/facts` (public, dated, sourced) is the first reuse; patterns and tag index come later. [RT-R1-03, R6-06]
- BH-LE-08 [P4] A room's own retro notes enter only that room's later packs. [RT-R1-04]
- BH-LE-09 [P4] Report three metrics with n: recurrence per category, seeded-defect recall and conformance, calibration ledger with binomial interval; no trend below n of about 10. [RT-R5-05]
- BH-LE-10 [P4] `eng status --learning` (a script) counts recurrence of each finding category across rooms. [RT-R10-49]
- BN-LE-01 Never promote automatically; never promote text copied from a client file.
- BN-LE-02 Never edit the core, policies or hooks through the learning path.
- BN-LE-03 Never inject an unconditional lesson (a lesson without tags). [RT-R5-02]
- BN-LE-04 Never publish an aggregate (L2) or a story (L3) until counsel sets k and n; publishing k=3 then k=4 lets history difference out a client. (T21) [RT-R5-08, R8-09]
- BN-LE-05 Never use an expired library item unverified. [RT-R1-03]
- BN-LE-06 Never use a vector index at this size. [RT-R5]

### 8.14 Two-person operation
- BH-CO-01 [P1] Open with a deterministic digest of paths and records changed since the commit you last saw, including cost-line changes, plus every un-superseded handoff tip; refuse to pick when two exist. (T8) [RT-R3-04]
- BH-CO-02 [P1] `eng close` writes a script-generated factual handoff plus three human lines; if integrity checks fail it pushes to `wip/<person>/<slug>`, never to `main` (only leak checks block a wip push); `--checkpoint` is a 5-second push of unfinished work. (T8, T10a) [RT-R3-05, R10-03, R11-12]
- BH-CO-03 [P1] Detect an unclosed session at open and write its factual handoff. [RT-R3-05]
- BH-CO-04 [P1] One position file per person per decision; `needed_by`; the owner decides; dissent needs an `ack` or an `owner_override` naming it. [RT-R3-08]
- BH-CO-05 [P3] `eng close --away <date>` writes an expiring `acting_owner`. (T16)
- BH-CO-06 [P1] `eng approve` is the only approval path: `<review-branch>` (non-author, `--no-ff`, `Approved-by:`), `--attest`, `--pack`, `--exception`; all need a typed challenge on the terminal and refuse under a Claude session. (T15) [RT-R3-06, R2-05, R6-03, R10-04]
- BH-CO-07 [P1] `eng status` shows each person's last pushed activity; `open` asks before entering a room the other pushed to recently. [RT-R3-03, R6-03]
- BH-CO-08 [P1] Weekly asynchronous status look with a one-line acknowledgement; a joint call is optional. [RT-R3-10]
- BH-CO-09 [P1] A new person completes the practice room after `eng doctor`; the ADR records that adding a person gives them every room's history. (T12)
- BH-CO-10 [P1] `eng close --for-review` pushes `review/<person>/<id>`; `eng approve` with no argument lists what awaits you. [RT-R10-04]
- BH-CO-11 [P1] `eng open --from wip/<person>` picks up a wip branch after validate; `eng close` can supersede a stale handoff tip. [RT-R11-12]
- BH-CO-12 [P3] `eng close --away <date> --delegate` records a pre-approval of named categories; an unplanned absence uses `eng approve --exception`, which expires in 7 days and must be acknowledged. (T16) [RT-R10-05]
- BH-CO-13 [P1] Logistics is a closed list: scheduling, receipt of a document, acknowledgements with no content about scope, price or recommendation. [RT-R11-11]
- BN-CO-01 Never block work with a hard lock; never require a meeting.
- BN-CO-02 Never hide one operator's changes from the other; never use clock time to decide truth.
- BN-CO-03 Never rebase after a deletion epoch; recovery is a fresh clone and copy by path. (T14) [RT-R7-01]
- BN-CO-04 Never read personal `notes/` as the official record; they stay outside the digest. [RT-R3-09]

### 8.15 Hooks
- BH-HK-01 [P1] Per-event crash policy: UserPromptSubmit logs and continues (warn-only); **Stop and SubagentStop exit 0 and write a BLOCKED record**; PreToolUse (if a path guard is ever added) exits 2. (T4) [RT-R4-05, R11-24]
- BH-HK-02 [Phase 0a decision] **No path-guard hook in v1**; per-launch absolute `Edit(//…)` and `Read(//…)` denies carry the wall. If a Phase-0a test shows a gap, add a guard that is the only hook allowed to emit `allow`, prints it last, denies any mode other than `dontAsk`, and is re-tested on every pin change. (T4) [RT-R2-04, R11-24, R9-01 to R9-04]
- BH-HK-03 [P1] Stop honours `stop_hook_active` and a counter of at most 2.
- BH-HK-04 [P1] Wrap **every `Read` in a room** in a nonce fence (a 64-bit `os.urandom` nonce, new per read); PDFs and images are not readable; about 40 lines, first hook to cut if Phase 1 overruns. (T29) [RT-R4-07, R9-14, R9-22, R11-24]
- BH-HK-05 [P1] Pre-commit scans `library/`, `platform/`, `docs/` and all of `engagements/` for foreign aliases and canaries (read from the script-only registry), secrets and instruction-bearing filenames, enforces `raw_policy` and prints file and line; pre-push checks private remote and exactly two collaborators, and for `main` only `validate`, tombstones (Phase 5) and `Approved-by`; `wip/` and `review/` get the leak scan only. (T7, T20) [RT-R2-11, R8-07, R10-03]
- BH-HK-06 [P1] Explain a block or warning in one plain sentence that names no client and no room number ("a restricted identifier"); the scanner is never callable by a model. (T7) [RT-R9-13]
- BH-HK-07 [P1] The pre-launch check refuses any extra file in a room's `.claude/` directory and any merged setting that allows domains, excluded commands or unsandboxed commands. (T17) [RT-R9-18, R9-26]
- BN-HK-01 Never rely on a hook as the only protection (fail-open set: missing script, exit 1/127, timeout, invalid JSON, relative path).
- BN-HK-02 Never modify input silently.

### 8.16 Evals and tests
- BH-EV-01 [P2] Synthetic cases and seeded defects; a runner that builds a fixture room, uses the real launcher path, runs at least 3 times with an explicit judge, pinned model and effort, and `--no-publish`. [RT-R5-03, R4-09]
- BH-EV-02 [P2] Gate only on deterministic graders over cases whose baseline flakiness is measured; the target case is a unit test. [RT-R5-04]
- BH-EV-03 [P2] Isolation, fail-closed, rule-of-two and scanner tests run on every binary change. (T1-T4, T7)
- BN-EV-01 Never put real client data in cases. (T9)
- BN-EV-02 Never evaluate a `disable-model-invocation` playbook without a slash-prefixed prompt. [RT-R5-03]
- BN-EV-03 Never judge success by model prose or a `subtype` field. (T24)

### 8.17 Operations
- BH-OPS-01 [P1] `eng doctor` is the onboarding and the weekly check; one fix per line; includes recovery and the self-test.
- BH-OPS-02 [P5] `eng admin delete-room` walks a deletion runbook with epoch, tombstones, fresh clones and attestations (a recorded freeze exception to `Approved-by`, signed by both); a drill proves zero hits. (T22) [RT-R7-01, R10-50]
- BH-OPS-03 [P5] `eng admin archive`: retro, freeze, delete branches, purge local data, write `retain_until`; weekly check lists rooms past retention. [RT-R7-08]
- BH-OPS-04 [P5] Encrypted bundles to a second location with a restore drill; two holders for local-only raw files.
- BH-OPS-05 [P3] Keep a run ledger from token counts; `eng open <slug> attack --continue` runs only missing agents; degraded mode pauses and names what is missing. (T10b) [RT-R7-06]
- BH-OPS-06 [P1] Set `CLAUDE_CODE_TMPDIR` per room and delete at close; `CLAUDE_CODE_SKIP_PROMPT_HISTORY` for sensitive rooms; purge by version. [RT-R7-03]
- BH-OPS-07 Safety rituals are reminders, exempt from the "delete rituals nobody performs" rule. [RT-R7-11]
- BH-OPS-08 [P1] `status` shows doctor last run, backup last verified and drill due, so reminders need no scheduler. [RT-R11-13]
- BN-OPS-01 Never run scripted headless **research or review** on subscription plans before the written Anthropic answer exists (the launcher's short self-test calls are treated as ordinary use). [RT-R7-02, R10-27]
- BN-OPS-02 Never store credentials in the repository or import the pilot's history. [RT-R7-05]
- BN-OPS-03 Never put `cleanupPeriodDays` in a profile (the sweep covers all of `~/.claude` [?]).

### 8.18 Consent, legal posture and disclosure
- BH-LG-01 [P1] G0 requires `contract_ref` (document digest and reuse clause id) and `letter_ref` (a warning, not a block, until the first engagement letter exists); the engagement-letter checklist is a template. (T20, T21) [RT-R8-09, R8-10, R11-14]
- BH-LG-02 [P1] `platform/SUBPROCESSORS.md` lists every party that can see client material; the client disclosure schedule is generated from it. [RT-R8-08]
- BH-LG-03 [P1] `people.yaml` records plan tier and training-setting attestation by date; `eng doctor` checks telemetry, error-report, feedback and survey variables. [RT-R8-08]
- BH-LG-04 [P1] Retention is a schedule that names vendor floors, mailbox labels, extension storage, the remote and bundles; a minimal retained record is defined. [RT-R8-07]
- BH-LG-05 [P1] Surface "AI-assisted work, recording notice, reuse of know-how, what we earn, deletion schedule" as questions for counsel; never present them as settled.
- BN-LG-01 Never record, capture or file without prior notice and a meeting-prep record. (T18)
- BN-LG-02 Never imply the client's silence is consent.
- BN-LG-03 Never describe deletion as a promise; describe a schedule with exceptions.
- BN-LG-04 Never carry "don't worry about the AI account" into the client-data question unexamined; it is surfaced to counsel. [RT-R8-08]

### 8.19 Output style
- BH-OUT-01 Short sentences, fixed phrases, summaries first, detail by id; list unknowns; say "blocked" plainly.
- BH-OUT-02 Positive instructions ("do X") enforced by deny rules or hooks, not repeated as "never". [RT-R4-10]
- BN-OUT-01 Never exceed the page: always-visible text is budgeted and measured with `/context`.
- BN-OUT-02 Never use hedging adjectives instead of a stated class and a range.
- BN-OUT-03 Never put record ids, grades or jargon in client documents. [RT-R8-11]

### 8.20 Where each area is tested
| Area | Acceptance tests (BP 15) | Not tested, and why |
|---|---|---|
| 8.1 Routing | 7, 13a, 25 | alias ambiguity wording (manual) |
| 8.2 Launch | 1, 2, 3, 14a, 23 | interactive Shift+Tab leaving `dontAsk`, editor extension, compaction (Phase 0a checks) |
| 8.3 State | 5, 6a, 6b, 13a | gate-check change dry-run (Phase 3) |
| 8.4 Playbooks | 26 | playbook shape (7 sections, 150 lines, `disable-model-invocation`) is a lint script, not a test (untested: lint) |
| 8.5 Capture | 7, 17, 18, 20, 27, 29 | real captions-extension behaviour on a live meeting (Phase 0b); BH-CA-03 diagrams (untested: manual confirmation step) |
| 8.6 Frame | 25, 27 | n/a |
| 8.7 Research | 6a, 7, 28 | live vendor pages (change daily) |
| 8.8 Options | 6a, 19, 26 | judgement of "elegance" |
| 8.9 Price | 6a, 6b, 11 | quality of reference classes |
| 8.10 Attack | 10b, 24 | reviewer blind spots shared by one model family |
| 8.11 Package | 6b, 11, 15, 19 | client comprehension of "How sure we are" (needs a real client) |
| 8.12 Work plan | 5 (cycles), 13a, 25 | realism of estimates (calibration ledger, years) |
| 8.13 Learning | 9, 21 | whether a lesson generalises (needs a second engagement) |
| 8.14 Two people | 5, 8, 10a, 12, 14a, 15, 16, 25 | the human habit of reading the board; `needed_by`/`ack` enforcement (validate rule, untested: Phase 3) |
| 8.15 Hooks | 4, 7, 17, 29 | a hook that is slow (timeouts) |
| 8.16 Evals |  9, 24 | judge bias beyond the deterministic graders |
| 8.17 Operations | 10a, 14b, 22 | vendor-side retention |
| 8.18 Legal | 18, 20, 21 | everything in the counsel list |
| 8.19 Output | 6b (jargon scan), 27 | tone; "How sure we are" wording (needs a client) |

---

## 9. Invariants (draft 3)

Twelve are starred (★): they go into `CLAUDE.md` (the blueprint's PE-1 allows at most 12). The rest are enforced by scripts and hooks only, so the always-visible text stays small. `(T#)` is the acceptance test.

### ALWAYS
- **IV-A1★** Every session opens through the one launch function, in exactly one room and one profile. (T1, T2)
- **IV-A2★** Every gate is computed by a script or is a named human attestation; cheap gates are recomputed, expensive runs are stored with an input digest. (T6, T13)
- **IV-A3** Every record has a namespaced id from `engctl new-id` (cost lines are named by option and line); `engctl validate` passes at open, close, pre-commit and pre-push (for `main`). (T5)
- **IV-A4★** Every client-facing number comes from the cost lines. (T6, T11)
- **IV-A5** Every vendor claim in a deliverable has a URL, a raw snapshot, a matched quote and a verifier result. (T6)
- **IV-A6★** Every outbound item is a draft a person sends.
- **IV-A7** Every hook follows its event's crash policy, and every hook script's existence is checked outside the session. (T4)
- **IV-A8** Every change to a playbook, lens, schema, policy or check is in the changelog with a reason and a case.
- **IV-A9** Every session that changed a room ends with a script-written factual handoff. (T8, T10)
- **IV-A10** Every lesson has provenance, an expiry and a non-author approval. (T9, T15)
- **IV-A11★** Every transcript has provenance and a meeting-prep consent record **made before capture**. (T18)
- **IV-A12★** Untrusted content is fenced and never placed in instructions. (T17)
- **IV-A13** Every board says how fresh it is. (T13)
- **IV-A14** Every deliverable records the claims and estimates it relied on and the digest of the file sent. (T11)
- **IV-A15** Every recommendation and client message is a record, and the latest message carries the current recommendation's digest (G8). (T11)
- **IV-A16** Every block or warning ends with the next command.
- **IV-A17** Every record that stands for a human act (attestation, signoff, client decision, client message) is created by a terminal verb and bound to an input digest. (T5, T15) [RT-R10-01, R10-02]

### NEVER
- **IV-N1★** A session holds untrusted content, client secrets and a way out together, judged over flows (web, send, git, connectors, headless launch, rendering, the snapshot fetch, intake parsers, viewers of outbound drafts). (T1, T2)
- **IV-N2★** A research session receives room files, identifiers, or free text from a room. (T7)
- **IV-N3** Client-originated text appears in `platform/`, `library/` or `docs/`. (T7)
- **IV-N4★** A gate passes because the AI said so.
- **IV-N5★** Build work starts before the client's own decision is recorded.
- **IV-N6** A recommendation changes without a client message that carries it (G8).
- **IV-N7** Credentials, or raw third-party emails and attachments beyond `raw_policy`, are committed. (T20)
- **IV-N8** The always-visible core exceeds 120 lines or a playbook exceeds 150 (a default; an exception needs an eval).
- **IV-N9** A project skill is model-invocable (restated: the earlier "only one" could not hold, because about 17 built-in skills already exist [V:R4]).
- **IV-N10★** A lesson, a platform change or a client-bound message is approved by its author alone. Two exceptions, both recorded: a **closed list of logistics messages**, and an **absence exception** that expires in 7 days and must be acknowledged by the absent person (never for lessons or platform changes). (T15, T16) [RT-R10-05, R10-34]
- **IV-N11** The remote is public or has a third collaborator.
- **IV-N12** A session runs inside a client-supplied folder.
- **IV-N13** A merge reintroduces deleted text: after a deletion epoch, recovery is a fresh clone. (T14)
- **IV-N14** Usage pressure drops a check, a lens, a reviewer or a re-review; the run pauses instead.
- **IV-N15★** A claim reaches a client without its class, its range and the "How sure we are" section. (T6)

---

## 10. Red-team log (draft 3)

### 10.0 Totals

**Round 1 (draft 1.1).** Eight independent reviewers, each with a different mandate and a fresh context, attacked **draft 1.1** of the blueprint and this analysis between 2026-11-15 and 2026-11-16. They tested on Claude Code 2.1.287 in scratch folders (headless runs; interactive and editor behaviour were not tested), fetched primary sources, and were told to try to falsify the design and our own claims. One reviewer (R3) finished before a pause and was folded into draft 1.1; the other seven were re-launched on 1.1. **Round 1: 87 findings, 9 blockers, 63 major, 15 minor.** Every finding has a disposition below. **A** accepted, **M** accepted with modification, **D** deferred with a trigger, **R** rejected with a reason.

| Reviewer (mandate) | Findings | Blocker / major / minor | A | M | D | R |
|---|---|---|---|---|---|---|
| R1 intent fidelity and completeness | 12 | 0 / 8 / 4 | 7 | 4 | 1 | 0 |
| R2 security and confidentiality | 13 | 3 / 8 / 2 | 13 | 0 | 0 | 0 |
| R3 two-person collaboration | 10 | 1 / 7 / 2 | 7 | 3 | 0 | 0 |
| R4 prompt, context, orchestration mechanics | 11 | 1 / 9 / 1 | 9 | 2 | 0 | 0 |
| R5 self-learning and evaluation | 9 | 1 / 7 / 1 | 9 | 0 | 0 | 0 |
| R6 simplicity and ergonomics | 10 | 1 / 8 / 1 | 9 | 1 | 0 | 0 |
| R7 operations and lifecycle | 11 | 1 / 7 / 3 | 10 | 1 | 0 | 0 |
| R8 honesty, consent, client-facing quality | 11 | 1 / 9 / 1 | 11 | 0 | 0 | 0 |
| **Total** | **87** | **9 / 63 / 15** | **75** | **11** | **1** | **0** |


**Round 2 (draft 2).** Three more fresh reviewers attacked draft 2's *fixes* on 2026-11-16: R9 (security and mechanics, tested on 2.1.287), R10 (internal consistency and completeness) and R11 (buildability, simplicity and the two-person experience). **105 findings: 3 blockers, 53 major, 49 minor** (two reviewers found the same blocker independently: human-act records the AI could write). Dispositions: **96 accepted, 9 accepted with changes, 0 deferred, 0 rejected.**

| Reviewer (mandate) | Findings | Blocker / major / minor | A | M | D | R |
|---|---|---|---|---|---|---|
| R9 security and mechanics of the fixes | 26 | 0 / 17 / 9 | 24 | 2 | 0 | 0 |
| R10 internal consistency and completeness | 55 | 1 / 23 / 31 | 55 | 0 | 0 | 0 |
| R11 buildability, simplicity, two-person experience | 24 | 2 / 13 / 9 | 17 | 7 | 0 | 0 |
| **Round 2 total** | **105** | **3 / 53 / 49** | **96** | **9** | **0** | **0** |

**Both rounds: 192 findings (12 blockers, 116 major, 64 minor); 171 accepted, 20 accepted with changes, 1 deferred, 0 rejected.** Eleven reviewers, two rounds, and the second round found more problems (105) than the first took to fix because the first round's fixes added new surface.

**Zero rejections is itself a warning sign** (a review round that changes nothing is useless, but a design that accepts everything may be over-fitted to its critics). Three checks against that: (1) most of the eleven modifications **depart from the reviewer's proposed fix** and say why (for example R4-10 keeps the operator's standing orders verbatim, R6-06 keeps the seeded-defect suite the reviewer would defer, R7-07 defers waivers); (2) the reviewers contradicted each other in two places and we picked a side (R6 wanted cheap gate results unstored while R7 wanted stored runs to record versions; R6 wanted evals deferred while R5 wanted a seeded-defect suite from month one), see 11.2; (3) round 2 existed because accepted fixes introduce defects, and it found 105 more; **draft 3's own fixes have not been reviewed** (10.6).

### 10.1 Corrections to claims we had marked verified or settled
| # | Earlier claim | What the red team showed | Corrected in |
|---|---|---|---|
| 1 | "Bash stays allowlisted [V]" | Read-only `git` bypasses both the allowlist and the sandbox and returns any room's content (`show`, `log -p --all`, `grep HEAD`, `reflog`) [V:R2] | BP 3.1: deny `Bash(git *)` |
| 2 | "Sandbox plus allowlist layers the protection" | Turning the sandbox on silently switches the Bash allowlist off unless `autoAllowBashIfSandboxed:false` [V:R2]; `failIfUnavailable` defaults to false | BP 3.1 sandbox bullet |
| 3 | "`--setting-sources project` removes connectors [V]" | 2 of 14 sessions still had 4 claude.ai connectors (54 tools); with `--strict-mcp-config` plus `disableClaudeAiConnectors`, 0 of 24 [V:R2] | BP 3.1, T2 |
| 4 | "Different keys merge cleanly" | Only when the lines are not adjacent; a clean merge can leave a duplicate key; `merge=union` works only if the attribute is committed in the base [V:R3] | BP 4.1, C-21 |
| 5 | "A lesson is a file plus an id in the playbook" | Inert: 0 of 6 followed it; 6 of 6 when injected [V:R5] | BP 9.5 |
| 6 | "Inject core, brief, handoffs and digest at SessionStart" | Above 10,000 characters it becomes a 2 KB preview and a pointer the room cannot read [V:R4] | BP 3.5, 7 |
| 7 | "A hook that cannot decide returns blocked" | A crashing Stop hook with `exit 2` forces another turn and loops; SessionStart cannot block [V:R4] | BP 7 per-event table |
| 8 | "Rule of Two over the tool list" | It must be evaluated over flows (a brief authored by a room session is an untrusted-plus-secret channel into research) | BP 3.3 |
| 9 | "In-session subagents share more context" | They do not (they see `CLAUDE.md` and hooks, not the conversation, skills or appended text) [V:R4]; headless wins for other reasons | BP 6 |
| 10 | "Root hooks protect a root session" | Root `.claude/settings.json` hooks do not fire from a room; a deny wall in root settings does hold [V:R2] | BP 3.6 |
| 11 | "`claude plugin eval` tests our design" | It runs a plain child, not the launcher; `disable-model-invocation` playbooks show no delta without a slash-prefixed prompt; it publishes to claude.ai unless `--no-publish` [V:R5] | BP 9 evals |
| 12 | "Put the pack in the system prompt" | Client-derived text would then sit at system privilege; a resumed session reuses its recorded system prompt [V:R4] | BP 3.5 three channels |
| 13 | "`deny Bash(git *)` blocks git in every spelling" (draft 2) | 9 of 30 spellings still ran git; the barrier is an OS-level `denyRead` of `.git` [V:R9] | BP 3.1 |
| 14 | "A guard hook that cannot decide leaves the tool denied" (draft 2) | True only for Write and Edit under `dontAsk`; reads fail open; another allow-printing hook, or `acceptEdits` mode, defeats it; a hook `allow` overrides the refusal to write outside the room [V:R9] | BP 3.1: no path guard; absolute denies |
| 15 | "`denyRead ~/` plus an allowlist is a safe sandbox base" (draft 2) | The toolchain lives under `~/`; in an emulation the room was denied to its own scripts [V:R9, confounded] | BP 3.1: precise generated `denyRead` |
| 16 | "Keyed hashes make the identifier scanner safe" (draft 2) | A key in the environment reaches the model's commands; 18 of 26 realistic variants evaded the matcher; a hit answer is a probe oracle [V:R9] | BP 7: no key; hardened matcher; never model-callable |
| 17 | "https only, no private addresses" for the snapshot fetch (draft 2) | 16 loopback spellings, a resolver differential, CGNAT and NAT64 addresses and curl globbing got through; the URL itself is an exfiltration channel [V:R9] | BP 6, 3.3 |
| 18 | "A duplicate-rejecting loader is just a loader" (draft 2) | Subclassing `yaml.Loader` executed code from a model-writable record [V:R9] | BP 14.3: `SafeLoader` or JSON |
| 19 | "The root deny wall protects the rooms" (drafts 1.1 and 2) | Only a session started at the root; one started in `engagements/` or `library/` read a sibling room [V:R9] | BP 3.6 |
| 20 | "A per-room baseline `.claude/settings.json` makes a plain `claude` in a room safe" (draft 2) | A planted one runs its hooks at launch with no prompt [V:R9] | BP 3.4: pre-launch directory check |
| 21 | "A person's typed attestation is a file in the room" (draft 2) | The model could write it, so G1, G4 and G8 could pass on its word (found independently by R10 and R11) | BP 0.5, 3.1, 4.1: terminal-only verbs |

### 10.2 Dispositions, finding by finding

*Round 1 (draft 1.1). Each row records what **draft 2** changed; round 2 (10.5) later changed some of these again, and the "What changed" text of those rows says so.*

**R1 intent fidelity** (the operator's own words against what the blueprint delivers)
| ID | Sev | Finding | Disp | What changed |
|---|---|---|---|---|
| R1-01 | maj | "Split up, order, structure and time out the work" was not in the blueprint | M | Task records with assignee, done_when, estimates, due; overdue per person in `status`; plan goes STALE when requirements change; **no `eng plan` verb** (BP 4.1, 2) |
| R1-02 | maj | "Automate the whole process" read as a guided state machine without logging the reading | D | IR-10 added; an `eng run --until <gate>` chain waits until the pilot shows manual running is the bottleneck (O-08) |
| R1-03 | maj | Reuse of design concepts had no read path | M | `library/facts` first, lessons by tag in the pack; `library/patterns` and a generated index later; no separate `library-find` (BP 9; O-01 default) |
| R1-04 | maj | Learning was one slow heavy lane | M | One lesson path at the second recurrence; a room's own retro notes enter only its own packs; platform-craft lessons use the same non-author approval (BP 9) |
| R1-05 | maj | Standing orders were prompt-level; the qualifier was dropped; usage could cut checks | A | Orders verbatim with the qualifier (PE-1); schema-checked falsification output; BN-AT-03; IR-11 (BP 0, 5, 10) |
| R1-06 | maj | Diagram inputs had no quote to cite | A | Diagram transcription to `inputs/diagrams/`, node ids as citations (BP 5; BH-CA-03) |
| R1-07 | maj | "Intelligent routing" had no owner | A | Routing is a script: `eng open`, `eng intake` with a misfile guard (BP 2) |
| R1-08 | maj | Completeness asserted, not shown | A | Trace table 1.4, coverage table 8.20 (with "untested: reason" entries), interaction matrix 11.4; a **generated** trace is a later task, not a Phase-1 deliverable (hand-built now) |
| R1-09 | min | The HTML was used as normative and contradicted the blueprint | A | Normative content moved into BP and AN; HTML corrected in the final pass |
| R1-10 | min | Consent had no source; notes-only capture missing | A | `capture_method`, `recording_declined`, a one-field consent line for notes; the Phase-0b extension audit includes store standing and Meet terms (BP 4.1, 12, 16) |
| R1-11 | min | Usage and legal scope grew from small remarks | A | Tagged [I, not requested]; the ledger stays because resuming a panel needs it (R7-06); IR-12 and O-14 added |
| R1-12 | min | Several small gaps (ratio reading of simplicity, logistics approval, rate source, prior-client references, `reuse_consulted`) | M | Adopted: logistics need no approval, rate source on build-hours lines, ban on prior-client references, IR-12. **Not adopted:** a "ritual minutes" metric (R5 cuts it) and a per-deliverable `reuse_consulted` (reuse is by injected lessons only) |

**R2 security and confidentiality**
| ID | Sev | Finding | Disp | What changed |
|---|---|---|---|---|
| R2-01 | **blocker** | Read-only `git` bypasses allowlist and sandbox | A | `deny Bash(git *)` everywhere; Bash removed by `--tools` where unused; export-copy tier (BP 3.1, 3.7; T1) |
| R2-02 | **blocker** | The sandbox silently turns the allowlist off | A | Four sandbox keys fixed; self-test asserts on `permission_denials` (BP 3.1, 3.4; T3) |
| R2-03 | **blocker** | `--setting-sources project` does not reliably drop connectors | A | One launch function with `--strict-mcp-config` and `disableClaudeAiConnectors`; zero `mcp__` tools asserted (BP 3.1; T2) |
| R2-04 | maj | The hook fail-open set is larger than we wrote | A | Hook-grants-allow pattern retained **for a path guard only if Phase 0a shows one is needed**; absolute generated paths (BP 3.1, 7; T4) |
| R2-05 | maj | `Bash(engctl *)` includes `approve` | A | Subcommands listed individually; terminal challenge; refuses under a Claude session; `engctl` realpath-confines every path argument (BP 2, 3.2; T15) |
| R2-06 | maj | Rule of Two matrix was wrong on flows | A | Flow table; typed, operator-confirmed research briefs; per-run fetch rules; renderers offline; admin from a room-free clone (BP 3.3, 6) |
| R2-07 | maj | Instructions can be planted inside a room | A | Deny edits to `CLAUDE.md`, `AGENTS.md`, `.gitattributes`, `.gitignore`; intake rejects instruction-bearing filenames (BP 3.1, 5; T17) |
| R2-08 | maj | Policy-syntax traps (`Write()` does nothing; Glob and Grep absent) | A | `Edit()` rules; explicit tool lists (BP 3.1, 7) |
| R2-09 | maj | Accidental bypass at the repository root | A | Deny wall in root settings; room baseline hash; editor panel named as the likeliest accident (BP 3.6) |
| R2-10 | maj | Transcripts, history and scratch folders are plaintext and not purged | A | Prompt history off for sensitive rooms; per-room temp dir deleted at close; version-aware purge; the append file written with `umask 077` (BP 3.1, 14.2) |
| R2-11 | maj | Scanners were blocklist-only and could echo names | A | Draft 2: keyed hashes. **Draft 3: aliases and canaries read from the script-only registry; "room #17" messages; scan `engagements/**` at commit; allowlist library gate** (BP 7, 9; T7) |
| R2-12 | min | Captions extension permissions and update path | A | Unpacked audited commit in a dedicated Chrome profile; webhook off; diff before update (BP 11, 16) |
| R2-13 | min | Intake and `--add-dir` gaps; collaborator list | A | Staging copy; absolute paths; exactly two collaborators asserted (BP 2, 3.1, 7) |

**R3 two-person collaboration** (finished first; integrated into draft 1.1, then reshaped by R6)
| ID | Sev | Finding | Disp | What changed |
|---|---|---|---|---|
| R3-01 | **blocker** | Hot shared files; silent duplicate keys after clean merges | A | Positions per person; registry file per engagement; cost lines as files; duplicate-rejecting validate (BP 4.1; T5) |
| R3-02 | maj | Stale boards and gates | A | "as of <sha>, N behind"; cheap gates recomputed, expensive stored with digest (BP 2, 4.2; T13) |
| R3-03 | maj | Leases | M | Dropped from v1 (R6-03): `status` shows each person's last pushed activity and `open` asks first; leases wait for an observed collision (BP 2, 3.4) |
| R3-04 | maj | Handoff baseline and "since" undefined | A | Time-prefixed ids, `based_on_head`, all un-superseded tips listed, commit-id baseline kept in a local, uncommitted activity marker, merge-pull (BP 3.4, 4.1) |
| R3-05 | maj | Close and handoff fail exactly when needed | A | `wip/<person>/<slug>` push; script-written factual handoff; unclosed-session detection (BP 2, 8) |
| R3-06 | maj | The two-person rule had no transport | M | Patch-id signoffs replaced by the **non-author doing the `--no-ff` merge with an `Approved-by` trailer**, one mechanism for platform, lessons, G7 and client messages (BP 2, 8; T15) |
| R3-07 | maj | Silent force-push drops the other person's work | A | Ancestry check; refuse and print the old SHA; recovery by fresh clone after a deletion epoch (BP 3.4, 14.1; T14) |
| R3-08 | maj | Disagreement has no end | A | `needed_by`; owner decides; `owner_override` and `ack`; `acting_owner` (BP 8; T16) |
| R3-09 | min | Personal notes, digest and hidden memory | A | `notes/` outside the digest; deterministic digest; auto-memory off (BP 3.1, 4.1) |
| R3-10 | min | Ritual overload and the third person | M | Three daily words; asynchronous weekly look with a one-line acknowledgement; a joint call stays optional; adding a person recorded in an ADR (BP 8) |

**R4 prompt, context and orchestration mechanics**
| ID | Sev | Finding | Disp | What changed |
|---|---|---|---|---|
| R4-01 | **blocker** | The session-start briefing silently shrinks above 10,000 characters | A | Draft 2: a state card of at most 6,000 characters, truncated with a pointer. **Draft 3 (R11-24): replaced by a derived `STATUS.md` read through the fence, so no SessionStart payload exists** (BP 3.5; T23) |
| R4-02 | maj | Channels muddled; client text at system privilege | A | Three channels; never `--resume` (BP 0, 3.5) |
| R4-03 | maj | Headless reviewers inherit the room; `--max-turns` breaks them | A | Runner in a bundle directory outside the repo; `--tools ""`; max-turns = files + 3 (BP 6; T24) |
| R4-04 | maj | Glob and Grep absent by default; huge default tool text | A | Explicit `--tools` per profile (BP 3.1) |
| R4-05 | maj | Crash policy wrong for Stop and SessionStart | A | Per-event table: Stop and SubagentStop exit 0 and write BLOCKED; no SessionStart hook in draft 3 (BP 7; T4) |
| R4-06 | maj | Playbook opening and the front-desk skill do not hold together | A | No model-invocable skill; launcher sends `/<phase>`; hooks and rules live in the profile (BP 5, 3.1) |
| R4-07 | maj | The fence had no mechanism | A | PostToolUse `updatedToolOutput` nonce fence (BP 7) |
| R4-08 | maj | WebFetch is lossy, so G3 verification was unsound | A | `engctl snapshot` with curl; script string-match; toolless verifier (BP 6) |
| R4-09 | maj | `plugin eval` does not test the real configuration; model not pinned | A | Own eval runner through the launcher; `--model` and `--effort` pinned (BP 9, PE-11) |
| R4-10 | maj | Blanket standing orders can cause over-verification | M | **Orders kept verbatim, as the operator asked,** plus per-playbook falsifiable obligations; an ablation of the generic orders on the golden suite (PE-1, PE-2) |
| R4-11 | min | Orchestration reasoning wrong; eleven mandates heavy | M | Six roles (researcher, verifier, four reviewers; three or four at first); `Task` is in no room profile's tool list; plan mode is not a confinement mode and is not used (BP 3.1, 6) |

**R5 self-learning and evaluation**
| ID | Sev | Finding | Disp | What changed |
|---|---|---|---|---|
| R5-01 | **blocker** | Lesson ids never reach the model | A | `engctl pack` injects one-liners by phase and tag (BP 9.5, 3.5; T9) |
| R5-02 | maj | Unconditional traps cause over-application | A | Closed-vocabulary `when` tags; cap 7 + 3 (BP 9) |
| R5-03 | maj | `plugin eval` cannot evaluate the design as specified | A | Own runner on the real launcher path; `plugin eval` only for slash-prefixed per-playbook deltas, `--no-publish` (BP 9) |
| R5-04 | maj | The ship rule is statistically unmeasurable | A | Deterministic graders over cases with measured baseline flakiness; target case = unit test; kill rule requires a case the baseline failed (BP 9, 16) |
| R5-05 | maj | Metrics mis-signed or too small | A | Three metrics with n; `actuals/` at G9; no trend below n of about 10 (BP 9) |
| R5-06 | maj | The only learning curve independent of client count is seeded-defect recall | A | Seeded-defect suite in synthetic rooms from Phase 2 (BP 9.6) |
| R5-07 | maj | Two approvals per trap; approval is the only poison control | A | Lesson file is the adoption; at most 3 candidates; human-written one-liner; failing case shown to the approver (BP 9) |
| R5-08 | maj | The re-identification test and k-gate fail at five clients | A | Allowlist scanner, approver's "reminds you of" answer, L2 and L3 disabled until counsel sets k (BP 9) |
| R5-09 | min | Micro-retro is a ritual | A | Dropped; one optional `--trap` line at close |

**R6 simplicity and ergonomics**
| ID | Sev | Finding | Disp | What changed |
|---|---|---|---|---|
| R6-01 | **blocker** | No minimal first version | A | v1 budget and a phase order that delivers client value early (BP 16). **Round 2 (R11-01) found draft 2's order did not**; draft 3 re-slices it |
| R6-02 | maj | Convention instead of mechanism; stored cheap gates | A | Records writable except gates, signoffs, activity; cheap gates recomputed; G1 and G4 and G8 as attestations or records (BP 4) |
| R6-03 | maj | Collaboration machinery outweighs the risk | A | One approval mechanism; leases dropped; `wip` listed in `status` (BP 2, 8) |
| R6-04 | maj | The front-desk skill contradicts the privacy design | A | Routing is a script (BP 2, 5) |
| R6-05 | maj | Profiles, hooks and agents overlap | A | Three profiles; hooks consolidated; agent roster cut. The report proposed 5 hooks, 5 agents and 6 record types; draft 2 recounted to 7 hooks, 6 agents and 14 record types because R4 added a state card and a read fence; draft 3 returns to 5 hooks (BP 3.2, 6, 7, 16) |
| R6-06 | maj | The learning loop is the right shape and the wrong weight | M | One loop retained, with the second-recurrence rule; **the seeded-defect suite starts in Phase 2 (R5-06) rather than after three engagements close**; `library/facts` first (BP 9) |
| R6-07 | maj | "Every failure blocks" manufactures bypasses | A | Only isolation failures block; everything else warns with a next command (BP 0.12, 3.4) |
| R6-08 | maj | Too many verbs and nouns | A | Eight verbs; `STATUS.md`; glossary of at most 10 nouns (BP 2) |
| R6-09 | maj | The second operator's cold start breaks | A | One interpreter by absolute path and a duplicate-rejecting loader chosen in Phase 0a; `eng doctor` as onboarding; folder trust noted; the identifier hash file and key were later dropped (BP 14.3, 16) |
| R6-10 | min | Contradictions and a duplicated core | A | Core in `CLAUDE.md` only; memory off; the 12 starred invariants listed in BP 10 |

**R7 operations and lifecycle**
| ID | Sev | Finding | Disp | What changed |
|---|---|---|---|---|
| R7-01 | **blocker** | Deletion is a one-liner and a merge-pull brings deleted text back | A | Runbook with epoch, tombstones, fresh clones, attestations; `storage: sibling-repo` for deletion-prone rooms (BP 14.1; T14, T22) |
| R7-02 | maj | Headless `claude -p` is neither permitted nor forbidden by the cited text | A | Written Anthropic answer before Phase 2; in-session backend as fallback; success check (BP 6; O-12) |
| R7-03 | maj | "Purge at close" is misnamed and incomplete | A | `project purge` versus `purge`; per-room temp dir; prompt history off (BP 14.2) |
| R7-04 | maj | "Pinned version" is ambiguous with three binaries | A | Path and sha256 per machine; tested range; update runbook; editor sessions unsupported (BP 14.3) |
| R7-05 | maj | Migration skips what the pilot repository contains | A | No history import; freeze table; analysis-only snapshot; split client code; separate until close (BP 14.5) |
| R7-06 | maj | The usage-allowance signal does not exist | A | Run ledger; resume by input digest; degraded mode (BP 6; T10) |
| R7-07 | maj | Gate, schema and playbook evolution undefined | M | Cheap gates are never stored; stored runs record versions; dry-run before a check change; **waivers and errata deferred** to "Later" (BP 14.4) |
| R7-08 | maj | Backups and archive are single bullets | A | `archive`, encrypted bundles, restore drill, two holders (BP 14.6) |
| R7-09 | min | The 5 MB cap does not bind | A | Rendered deliverables out of git; cumulative budget; `eng doctor` prints the largest blobs (BP 1, 2) |
| R7-10 | min | A missing transcript is undetectable | A | Meeting-time intake record; size versus duration; pre-meeting check (BP 12) |
| R7-11 | min | The kill rule would delete safety drills | A | Safety rituals exempt (BP 14.7, 16) |

**R8 honesty, consent and client-facing quality**
| ID | Sev | Finding | Disp | What changed |
|---|---|---|---|---|
| R8-01 | **blocker** | G8 cannot be computed; the pilot's recommendation moved without a message | A | Recommendation, client-decision and client-message records with digests; post-call question (BP 4.1, 4.2, 13; T11) |
| R8-02 | maj | The conflict-of-interest remedy existed only in the layman page | A | Derived block from cost-line payees; pre-registered criteria; fee quote; widened interest (BP 13; T19) |
| R8-03 | maj | Grade-D can be relabelled; estimates carry no class | A | Derived read-only class; estimate-versus-claim split; derived linchpins (BP 4.1, 13; T19) |
| R8-04 | maj | Prose, post-render edits and clock drift escape the gates | A | Record-id tokens; sent-file digest; send-time re-check (BP 13) |
| R8-05 | maj | Consent is late and undefined | A | Meeting-prep record before capture; fallback ladder; quarantine (BP 12; T18) |
| R8-06 | maj | Quotes defeat `raw_policy`; ASR presented as verbatim | A | Word cap; hash-only for personal data; `source: asr`; client confirms numbers and names (BP 4.1, 12) |
| R8-07 | maj | Deletion promises we cannot keep | A | Retention as a schedule; encrypted bundles; `raw_policy` hook; retained minimal record (BP 13, 14) |
| R8-08 | maj | Subprocessors and tool terms unmanaged | A | `SUBPROCESSORS.md`; telemetry switches checked; plan attestation (BP 3.1, 13) |
| R8-09 | maj | Reuse ceilings undefined | A | Four ceilings; `contract_ref` at G0; L2 and L3 disabled; `derived_into` links (BP 9, 13; T21) |
| R8-10 | maj | Legal and consent dimensions have no mechanism or test | A | Engagement-letter checklist; tests 18 to 22 (BP 13, 15) |
| R8-11 | min | Uncertainty is written for us, not the client | A | "How sure we are" section; jargon scan (BP 13) |

### 10.3 What the reviewers tried to break and could not (so it stands)
- `blockReadsOutsideWorkingDirectories` stopped a sibling read, an absolute path outside the room and a symlink out [V:R2]; the sandbox `denyRead` stopped `cat` of a sibling room [V:R2]; a root deny wall held against Read and Bash allows [V:R2].
- Exit 2 and the `trap … ERR` pattern block when the event allows blocking; `.claude/**` and `.mcp.json` writes are protected [V:R2].
- A `--settings` profile applies without folder trust; project skills, agents, rules and `CLAUDE.md` load from a room subfolder; `disable-model-invocation` hides a skill from the model [V:R4, V:R6].
- `--json-schema` returns `structured_output`; `CLAUDE_CODE_DISABLE_CLAUDE_MDS=1` works; hook matchers are unanchored regular expressions [V:R4].
- After a history rewrite the ancestry check refuses; `claude project purge` deletes transcripts on 2.1.287; the binary can be pinned by sha256 against the vendor manifest [V:R7].
- Injected one-line lessons change behaviour (6 of 6 against 0 of 6); 41 unrelated rules did not dilute the target rule, though they caused over-application [V:R5].
- The per-person record split holds for concurrent work [V:R3]; the user's words in the intention hold up against the extraction except where logged as IR-10 to IR-12 [R1].

### 10.4 The limits of the reviews
Headless only (the interactive panel, Shift+Tab out of `dontAsk`, and editor sessions were not tested); small samples (n of 6 to 14 per condition; descriptive, not statistical); scratch repositories, not the real pilot; no legal advice (items for counsel are marked); reviewers disagreed in places and the choice is ours (11.2); and each draft's own fixes were reviewed one round later, so **draft 3's fixes are unreviewed (10.6)**. Round 2's mechanical tests used a small model, mostly n of 2 to 4.

### 10.5 Round 2: the fixes were attacked too (draft 2 to draft 3)

Each row gives the disposition and what **draft 3** changed (BP = the blueprint).

**R9 security and mechanics of the fixes** (tested on Claude Code 2.1.287, headless, small model, mostly n of 2 to 4; interactive behaviour not tested)
| ID | Sev | Finding | Disp | What changed (BP draft 3) |
|---|---|---|---|---|
| R9-01 | maj | A hook's `allow` overrides Claude Code's own refusal to write outside the room (4 of 4 writes into a sibling room); relative deny rules containing `..` match nothing | A | No path-guard hook in v1; per-launch **absolute** `Edit(//…)` denies for every other room, `library/`, `platform/`, `registry/`, `.github/` and root files (BP 3.1) |
| R9-02 | maj | A missing or crashed guard fails closed only for Write and Edit while the session stays in `dontAsk`; reads inside the room never needed an allow, so read restrictions in a guard fail open; `acceptEdits` mode wrote with the hook missing | A | Read restrictions are `Read()` deny rules; a guard, if added, denies any mode other than `dontAsk`; the prompt hook warns on a mode change; Shift+Tab is a Phase-0a test (BP 3.1, 7, 16) |
| R9-03 | maj | A second PreToolUse hook that prints `allow` turns a crashing guard into an allow (3 of 3) | A | Only the guard may emit `allow`; preflight lists every merged PreToolUse hook (BP 3.1, 3.4) |
| R9-04 | min | "Allow JSON, then non-zero exit" is honoured on 2.1.287 and blocked on newer builds | A | The allow object is the last statement; the ERR trap is `exit 2`; the hook suite re-runs on every pin change (BP 3.1) |
| R9-05 | min | Deny rules run before hooks (no hook log for denied calls); sandbox denials never appear in `permission_denials` | A | The self-test asserts on `permission_denials` or the tool-result text, per layer (BP 3.4) |
| R9-06 | maj | `denyRead ["~/"]` plus `allowRead` denied the room to its own scripts in an emulation (9 of 9); `blockReadsOutsideWorkingDirectories` alone already denies `~` and `~/.ssh` | A | A generated precise `denyRead` list; the blanket form only if a real-home Phase-0a test passes (BP 3.1, 16) |
| R9-07 | maj | The Python toolchain (PyYAML) lives under `~/Library/Python`; it breaks under a blanket home deny; `python3 -I` ignores the user site | A | Vendor the loader under `platform/vendor/`; list exact `allowRead` toolchain paths (BP 3.1, 14.3) |
| R9-08 | maj | In-session `engctl` cannot write gates, approvals or activity: the `Edit()` denies merge into the sandbox write-deny and beat `allowWrite`; without them a script wrote `CLAUDE.md` anywhere; `library/` is writable by sandboxed scripts via `--add-dir` | A | Those files are written only by the launcher, `eng close`, the runner and unsandboxed hooks; `library/` writes denied; a path-argument test (BP 3.1; T3) |
| R9-09 | maj | An OS-level `denyRead` of `<repo>/.git` makes every git command fail, however spelled; sibling-only `denyRead` still leaked via `git show` | A | `.git` and worktree git dirs in every profile's `denyRead`, including admin (BP 3.1; T1) |
| R9-10 | maj | `deny Bash(git *)` is a string filter: 9 of 30 spellings still ran git | A | The string rule is a first layer only; admin gets an allowlist; all 30 spellings are in T1 (BP 3.1) |
| R9-11 | min | `--tools` is variadic like `--add-dir` and swallows a trailing prompt | A | Use the `=` form (BP 3.1) |
| R9-12 | maj | The identifier key: an environment variable reaches the model's commands; with the scrub on it also vanishes from hooks; the keychain daemon is reachable from the sandbox | A | **Resolved by removal:** no hash list and no key; aliases read by scripts from the protected registry (BP 7; TH-83) |
| R9-13 | maj | The scanner: 18 of 26 realistic variants evaded it; single common words blocked 2% of paragraphs; an online hit answer is a probe oracle | A | Stronger normalisation; single-word aliases are review-required; never callable by a model; only "blocked", rate-limited and reported; an accident catcher, not a boundary (BP 7; T7) |
| R9-14 | maj | The fence's coverage is the weakness: PDFs, images and notebooks come back in other shapes; Grep and Glob are unfenced; nonce entropy unspecified | A | Intake converts PDFs and images to confirmed text; those Reads are not offered; every Read is fenced; a 64-bit `os.urandom` nonce per read (BP 3.5, 7, 12; T29) |
| R9-15 | min | 0 of 60 injections complied on the test model, so the fence's effect is unmeasurable | A | The fence's protective value is tagged unmeasured [?]; an adversarial corpus is built first (BP 3.5) |
| R9-16 | min | `--continue` keeps the old append text; after compaction it is lost unless the flag is passed again | A | Never resume (kept); `eng doctor` reports a plain `claude --continue` in a room; Phase-0a check that the text reaches an interactive session (BP 3.1, 16) |
| R9-17 | maj | The root deny wall protects only a session started at the root; a session in `engagements/` or `library/` read a sibling room | M | The wall is documented as one location; optional user-level or managed absolute denies offered by `eng doctor --fix` with consent [?]; the doctor lists non-room sessions under the repo (BP 3.6) |
| R9-18 | maj | A planted room `.claude/settings.json` ran its SessionStart hook at launch with no trust prompt | A | The room's whole `.claude/` directory is checked before any `claude` process starts; `.claude/` changes need a non-author approval (BP 3.4; T17) |
| R9-19 | maj | The URL guard was bypassed by 16 loopback spellings, a resolver differential, CGNAT and NAT64 addresses, DNS rebinding, curl globbing and suffix matching | A | Resolve once, require a global address, connect only to it, strict protocol and redirect flags, `-g`, no proxy, port 443, public-suffix compare, plain DNS names only (BP 6; T28) |
| R9-20 | maj | The snapshot fetch is itself an exfiltration channel: claim URLs are authored by a session that holds room secrets (blocker-class) | A | URLs only from a per-run domain allowlist the operator confirms in the terminal; no query strings; caps; logged; a new row in the flow table (BP 3.3, 6) |
| R9-21 | maj | A duplicate-rejecting loader subclassing `yaml.Loader` executed `!!python/object/apply:os.system` from a model-writable record | A | The loader must subclass `SafeLoader` (or records are JSON); a planted-tag test; validate runs sandboxed (BP 14.3; T5) |
| R9-22 | maj | Untrusted text is laundered into unfenced stores (derived records, reviewer summaries) | A | Every Read in a room is fenced; reviewer and researcher schemas are ids and closed vocabularies, with free text marked untrusted (BP 3.5, 6) |
| R9-23 | min | "Admin: a clone without rooms" cannot hold in one repository (the objects are in `.git`) | M | The barrier is the `.git` denyRead plus an allowlist; the residual is accepted with the single-repository choice (BP 3.2) |
| R9-24 | min | A model-driven self-test is unreliable (sometimes no tool call) and could itself read real client content into a transcript | A | The denial tests run against a canary room through an allowlisted probe script (BP 3.4) |
| R9-25 | min | Flows missing from the table: intake and scanner parsers, outbound viewers that fetch remote images, doctor and self-test launches, lessons as system-privilege text, nonce ownership | A | Rows added; parsers sandboxed with network denied; outbound URL allowlist (BP 3.3) |
| R9-26 | min | Renderer network denial holds only if no merged settings layer allows domains, excluded commands or unsandboxed commands | A | Preflight asserts their absence (BP 3.1, 3.4) |

**R10 internal consistency and completeness** (all 87 round-1 findings were found present and correctly counted; the audit then found what the rewrite itself broke)
| ID | Sev | Finding | Disp | What changed (BP draft 3) |
|---|---|---|---|---|
| R10-01 | **blocker** | Records that stand for a human act (attestation, client decision, client message) were model-writable, so G1, G4 and G8 could pass on the AI's word | A | Deny `Edit` on approvals, client events, runs; created only by `eng approve --attest`, `eng intake --sent` and `--client-decision`; forged-attestation case in T5 (BP 0.5, 3.1, 4.1) |
| R10-02 | maj | Signoffs and attestations were not bound to an input digest (the R3 fix was lost) | A | `approval` records carry `inputs_digest`, go STALE, and are compared again at send time (BP 4.1, 13) |
| R10-03 | maj | Pre-push and pre-commit blocks made the `wip/` fallback unreachable exactly when checks fail; rule 12 contradicted the hooks | A | Pre-push `validate`, tombstone and `Approved-by` apply to `main` only; `wip/` and `review/` get the leak scan; rule 12 reworded (BP 0.12, 7) |
| R10-04 | maj | No verb produced a review branch for `eng approve` | A | `eng close --for-review`; `eng approve` lists what awaits you (BP 2, 8) |
| R10-05 | maj | Away approval (T16) had no non-author approver | A | Pre-delegation at `--away --delegate`; a recorded, expiring absence exception the absent owner must acknowledge (BP 2, 8; IV-N10 amended) |
| R10-06 | maj | `eng admin` "never touches rooms" but archive, migrate, adopt, promote must | A | Platform tasks stay in admin; room-touching tasks are plain terminal scripts with no model (BP 2) |
| R10-07 | maj | The headless runner had no entry among the verbs | A | `eng open <slug> research/attack` starts the runner (BP 2, 6) |
| R10-08 | maj | Research (G3) had no playbook or brief writer in v1 | A | A `research` playbook and a typed-brief renderer; `capture` and `frame` merged so the count stays seven (BP 2, 5) |
| R10-09 | maj | `retro` and G9 belonged to no phase; `actuals/` did not exist; candidates sat in the client-bound `outbox/` | A | `actuals/` and `lesson-candidates/` defined; `retro` in Phase 4 (BP 1, 4.1, 16) |
| R10-10 | maj | T6 was required in Phase 2 but four of its seven defects need Phase 3 | A | T6 split into 6a (G2 to G5, Phase 2) and 6b (G7, G8, Phase 3) (BP 15, 16) |
| R10-11 | maj | T10 needed the Phase-3 panel; "agent 3 of 8" was a leftover; "resume" clashed with "never `--resume`" | A | T10a (Phase 1) and T10b (Phase 3, "agent 3 of 4"); the flag is `--continue` on `attack` (BP 15) |
| R10-12 | min | Phase-1 tests needed later features | A | Each Phase-1 test scoped to what exists; positions listed as Phase-1 (BP 15, 16) |
| R10-13 | maj | Tests for Phase-1 features (T23, T14, T20, T18) sat in Phases 3 and 5 | A | Moved to Phase 1; only the deletion-epoch half of T14 stays in Phase 5 (BP 16) |
| R10-14 | maj | Real client data would enter in Phase 1 before consent, deletion and storage safeguards existed | A | Phase 1 runs on the practice room; the consent flow is Phase 1; `sibling-repo` is available from Phase 1 as a separate repository (BP 3.7, 14.5, 16) |
| R10-15 | maj | G4 pre-registered criteria in the `recommendation` record, which arrives in Phase 3 | A | A separate `criteria` record, revision 0 before any cost line (BP 4.1, 4.2) |
| R10-16 | maj | The seeded-defect suite started before the panel, runner and recommendations existed | A | Gate defects start in Phase 2, reviewer-recall defects in Phase 3; no curve for lessons before Phase 4 (BP 9.6) |
| R10-17 | min | Pre-push was in no phase and would block every platform push until Phase 3 | A | Rules phased: collaborators and validate Phase 1, `Approved-by` Phase 1 (approve ships in Slice A), tombstones Phase 5 (BP 16) |
| R10-18 | min | The learning-hook line told the model to run a command it cannot run | A | Addressed to the operator; sessions may write `lesson-candidates/` (BP 5) |
| R10-19 | min | Several verbs and tasks belonged to no phase | A | Placed in phases or "Later" (BP 16) |
| R10-20 | min | "13 record types" was wrong (14 by the tables) and copied elsewhere | A | Recount: 14 types by directory, about 25 schema shapes; all copies fixed (BP 4.1, 16; AN; HTML) |
| R10-21 | min | The analysis misquoted the first simplicity review's numbers (it proposed 6 record types, 5 hooks, 5 agents) | A | Corrected (AN 10.2) |
| R10-22 | min | Counts of "claims corrected" and "reviewer disagreements" disagreed across documents | A | Aligned: three headline corrections, twelve in all; five disagreements (BP header, AN 10, 11.2) |
| R10-23 | maj | The twelve starred invariants had no home in the blueprint | A | Listed in BP 10 with a line budget for `CLAUDE.md` |
| R10-24 | maj | The "verbatim" standing orders were not verbatim anywhere | A | One canonical block from the operator's own message in BP 10; PE-1, IR-11, O-09 and the analysis quote it |
| R10-25 | maj | The in-session fallback contradicted "never run a reviewer in a room" | A | The fallback is an interactive session in a bundle directory with `Task` for read-only reviewer subagents; BN-AT-04 amended (BP 3.3, 6) |
| R10-26 | min | The verifier's row in the flow table contradicted BP 6 | A | Verifier has no tools; the snapshot script fetches (BP 3.3) |
| R10-27 | maj | The Phase-0/1 self-test is scripted headless use, which the rules forbid before an answer; "inconclusive blocks" blocked normal opens | A | The self-test is a few short calls a day and treated as ordinary use; the question is asked in Phase 0b; inconclusive is retried once; a manual checklist is the fallback (BP 3.4, 6) |
| R10-28 | min | Lesson schema lacked scope, expiry and a room-side source for tags | A | Fields added; room tags come from the registry file (BP 1, 9) |
| R10-29 | min | Ten disposition rows claimed changes the blueprint did not contain | A | Rows corrected or text added (AN 10.2; BP 7, 14) |
| R10-30 | min | Dangling references (TH-62, TH-83, TH-21, TH-70 tag, BN-LE-06, INT-10) | A | Fixed (AN 7, 8, 1.2) |
| R10-31 | min | Tag overreach: the `/<phase>` first prompt and `--max-turns` +3 were tagged [V:R4] | A | Retagged; interactive checks added to Phase 0a (BP 5, 6, 16) |
| R10-32 | min | Phase 0 did not cover the analysis's own unverified list | A | Phase 0a and 0b list the items (BP 16) |
| R10-33 | min | "Renderers run with network denied" had no mechanism or test | A | Renderers run from `eng close` and `approve --pack`, not from the session; the room profile has no renderer (BP 3.2, 3.3) |
| R10-34 | min | IV-N10 had no logistics exception; "partner" versus "non-author" | A | Closed logistics list; "non-author" throughout (BP 8; AN 9) |
| R10-35 | min | Claim classes B, C, D could not be derived; G3 only fits class A | A | `source_type` field; G3 scoped to class A; human capture marked (BP 4.1, 4.2) |
| R10-36 | min | Waivers were Phase 3 in one place and "Later" in another | A | "Later" everywhere |
| R10-37 | min | "Three profiles" versus a librarian profile in Phase 4 | A | No librarian profile; promotion is a terminal script (BP 3.2) |
| R10-38 | min | Stale front-desk rules (BN-FD-02) | A | Restated for a script (AN 8.1) |
| R10-39 | min | Cost-line and recommendation ids did not follow IV-A3 | A | Cost lines are named by option and line; IV-A3 scoped (BP 4.1; AN 9) |
| R10-40 | min | T15 was overbroad (not every push needs `Approved-by`) | A | Scoped to library, platform, G7 and client messages (BP 15) |
| R10-41 | min | Deletion attestation used the signoff record | A | Uses an `approval` of kind attest (BP 14.1) |
| R10-42 | min | "Exactly two collaborators" versus "adding a person" | A | An ADR changes the count; `doctor` checks it (BP 2, 8) |
| R10-43 | min | The tree omitted real folders and files (per-room settings, `.gitattributes`, `actuals/`, quarantine, hook log, run records); per-machine file was in a tracked folder | A | Tree completed; local files named outside the repo (BP 1) |
| R10-44 | min | The verb surface was larger than "8 verbs" (check, intake forms, engctl) | A | Forms listed under their verbs; engctl internal (BP 2) |
| R10-45 | min | Three "T" namespaces (reuse tiers, tests, tensions) | A | Reuse tiers renamed L0 to L3 (BP 9) |
| R10-46 | min | 131 of 205 behaviours cite no test though "each line is testable"; several mappings wrong | A | Wrong mappings fixed; lines without a test are marked "untested: reason" in 8.20 |
| R10-47 | min | Gates G0, G1, G3, G4, G6, G9 had no planted defect; the post-call answer had no record | A | T6a and T6b extended; the answer is an `approval` (BP 4.2, 15) |
| R10-48 | min | COI "interest" beyond payee; "set share"; degraded mode undefined | A | Income-line kind entered by a person; share set by counsel; degraded mode defined (BP 6, 13) |
| R10-49 | min | Ten scripts nobody owned (activity writer, recurrence counter, purge at close, bundle verify, diagram transcription, disclosure schedule, client-message recording, quarantine, weekly acknowledgement, last-seen marker) | A | Each assigned to a verb or script (BP 2, 4.1, 8, 9, 14) |
| R10-50 | min | The deletion runbook had no verb and needed `Approved-by` mid-freeze | A | `eng admin delete-room`; a recorded freeze exception signed by both (BP 14.1) |
| R10-51 | maj | Chain broke: routing had no default phase, no phase-to-profile table, no routing test | A | Default phase rule, the table, T25 (BP 2, 15) |
| R10-52 | maj | Chain broke: nothing required tasks to be produced; staleness not computable; due dates unenforced | A | `tasks[]` in every output contract; `requirements_digest`; G2 requires tasks; T25 (BP 4.1, 4.2, 5) |
| R10-53 | maj | Chain broke: recurrence counter, candidate-to-library move, promotion, review branch, tags and measurement phases | A | One owner per step: `status --learning`, `promote`, `--for-review`, registry tags, phased suite (BP 9) |
| R10-54 | maj | Chain broke: approvals, away, forgeable records, wip, unenforced `needed_by`, exactly-two | A | Linked fixes; validate checks internal-call outcomes (BP 8) |
| R10-55 | maj | The named reasoning techniques (morphological, philosophical, metacognitive, multi-frame) were only mentioned | A | A technique-to-mechanism table; the lens set and stop condition; dimensions in `frame` (BP 5; T26) |

**R11 buildability, simplicity and the two-person experience**
| ID | Sev | Finding | Disp | What changed (BP draft 3) |
|---|---|---|---|---|
| R11-01 | **blocker** | Phase 1 is not a thin slice; the first client-visible artifact arrives in Phase 3; the whole v1 is about 30,000 lines | A | Re-sliced into client-visible slices; Slice A ends with a branded document; a stop rule before Slice C (BP 0.13, 16) |
| R11-02 | **blocker** | Attestations are forgeable and have no creation path | A | As R10-01 |
| R11-03 | maj | The phase table ran backwards in about twelve places | A | Table rebuilt from the dependencies; tests moved (BP 15, 16) |
| R11-04 | maj | "The client's workflow document" is never produced | M | The workflow document is the client's own **input** (your step 2: they send a diagram or outline), already handled by diagram transcription. The useful part is adopted: a `what-we-heard` playback as the first client-visible document, format and branding chosen in Phase 0a (BP 5, 16) |
| R11-05 | maj | The research step cannot be launched; the typed brief has no schema or author | A | `eng open <slug> research` renders the brief from operator-picked fields (BP 2, 3.3) |
| R11-06 | maj | Raw `curl` cannot verify JavaScript-rendered pages (HubSpot's pricing page: 55 KB of HTML, 34 characters of text) | A | `eng intake --snapshot <url> <file>`; same-domain redirects; G3 counts human captures (BP 2, 6, 4.2) |
| R11-07 | maj | Day-one intake was under-specified (staging, pasted notes, notes-only consent) | A | `--paste`, `--meeting ... --capture notes`; a one-field consent line (BP 2, 4.1, 12) |
| R11-08 | maj | Counts did not reconcile; three things were called "decision" | A | Recount by directory and by schema shape; `decision` renamed `internal-call`; captured outcomes are requirements with a kind (BP 4.1, 16) |
| R11-09 | maj | Honesty gates were advisory at send time; no send-time command; client messages had to be copied by hand | A | A "what a gate blocks" statement; `eng approve --pack`; `eng intake --sent` (BP 2, 4.2) |
| R11-10 | maj | Human gestures for G5 to G8 are high for a small engagement | M | Owner-only triage with AI pre-triage and partner on dissent; pack and cover approved together; batch re-review. G7 keeps its non-author signoff (BP 8) |
| R11-11 | maj | The partner is a bottleneck; "logistics" undefined; no "awaiting you" | M | Closed logistics list; "awaiting you" in `status`; absence exception; an optional **solo platform fix** with debt, **off by default** and left to the operators (O-17) (BP 2, 8) |
| R11-12 | maj | The cold open is not "within a minute"; no decisions view; wip pickup undefined | A | STATUS.md first, preflight behind it; `--checkpoint`; `--for-review`; `eng open --from wip/<person>`; stale-tip supersede (BP 2, 3.4, 8) |
| R11-13 | maj | The ritual load is large and nothing schedules it | A | Maintenance due shown in `status`; three quarterly drills (BP 2, 14.7) |
| R11-14 | maj | The pilot cannot validate Phase 1 (past capture, no letter, one client) | M | Phase 1 on the practice room; the next new engagement is the first real room; G0 warns, then blocks, on the letter (BP 4.2, 14.5, 16) |
| R11-15 | maj | The effort is out of proportion to a 40 to 50 hour engagement | A | Slices plus a stop rule; honest estimate stated (BP 16) |
| R11-16 | min | A model-driven self-test on every open costs 6 to 18 seconds and tokens | M | Cached denial tests, absolute paths, a **per-launch connector check kept** because the leak was intermittent (BP 3.4) |
| R11-17 | min | The toolchain is not pinned (three Pythons) | A | One interpreter by absolute path; per-machine file outside the repo; JSON or a vendored loader (BP 14.3) |
| R11-18 | min | Scanner blocks are undiagnosable; the hash key adds a second secret | M | Warn-only at prompt time; file and line at commit; **hashes and key dropped**: the scanner reads aliases from the script-only registry (BP 7; TH-83 resolved) |
| R11-19 | min | The falsification list is checkable only for existence | A | Called an obligation, sampled by a person, not counted as a protection (BP 5) |
| R11-20 | min | Verifier cost per claim is about a million tokens for the pilot | A | One verifier call per source page (BP 6) |
| R11-21 | min | The jargon scan will produce false positives | A | Record-id patterns plus a closed internal-term list; per-document exception (BP 13) |
| R11-22 | min | No call-prep view | A | `eng status <slug> --questions` (BP 2) |
| R11-23 | min | Phase 0 mixes local spikes with unbounded external waits | A | Split 0a (local, this week) and 0b (external, non-blocking) (BP 16) |
| R11-24 | min | Over-built for a first engagement (cut path guard, prompt block, card, fence, agents, runner, tests; or nested repositories) | M | Adopted: no path-guard hook, prompt scan warn-only, no SessionStart card (STATUS.md instead), two to four reviewers at first, interactive fallback before the runner. **Kept:** the read fence (about 40 lines; first to cut if Phase 1 overruns). **Not adopted by us:** one repository per room, which conflicts with your "single repository" wording (question 4 offers it) |

### 10.6 Review of draft 3's fixes (next round, not yet run)
Round 2 found that the fixes added defects, so a third round should attack draft 3. Targets, ranked by how much the design leans on them:
1. **Terminal-only verbs** (`eng approve` in all forms, `eng intake --sent` and `--client-decision`): the typed challenge on `/dev/tty` and the refusal under `CLAUDECODE` are untested interactively; these verbs are now the only barrier between a session and a forged human act.
2. **The `.git` denyRead and the canary-room self-test** on a room under the **real home**, with both read flags and a probe script (round 2's test was an emulation).
3. **Dropping the path-guard hook** relies on generated absolute denies: a room created after launch, a renamed room, and a symlinked path.
4. **STATUS.md instead of a SessionStart card:** whether the CLAUDE.md line survives real compaction interactively.
5. **The registry as the scanner's source:** every session profile must be unable to read `registry/`; test with a model-typed read, a script argument and `--add-dir`.
6. **The slices:** a second consistency audit of the phase table, tests and verbs (a script, as in round 2), and a recount of every number.
7. **The user-level or managed absolute deny** offered by `eng doctor --fix` edits the operator's own settings: it needs their consent and a test that the launcher (project settings only) is unaffected [?].
8. **Absence exceptions and delegation:** whether they can be used to approve one's own work; the acknowledgement path.
9. **`eng intake --sent` and `--client-decision`** trust an exported mail: a forged file is a human act, but the digest comparison must not be satisfiable by editing one.
10. **The size estimate:** a reviewer's component model (about 30,000 lines, 34 to 130 person-days) was never checked against a built slice; Slice A is the first measurement.

---

## 11. Second morphological pass (draft 3)

### 11.1 Did the decomposition reach its stopping rule?

The rule (section 3): stop when a pass adds no new leaf, twice in a row. **It has not been met.** Pass 4 (the eight round-1 reviews) added leaves in nine areas. Pass 5 (round 2: three reviews of draft 2's fixes) added **105 findings, including a new blocker (the AI could write its own human sign-offs), a measured bypass of the git protection, and a build order that ran backwards**, and our own re-read of draft 3 afterwards found only mechanical slips that a script check cleared (every test is defined once and appears in exactly one phase; every test cited in this document exists). A pass that finds nothing new at blocker or major level has not yet happened. **Draft 3's fixes are the next pass (10.6).**

### 11.2 Where the reviewers disagreed, and the side we took
| Disagreement | Side taken | Reason |
|---|---|---|
| R6 wanted the learning loop deferred until three engagements close; R5 wanted a seeded-defect suite from month one | **R5**, but the loop itself stays at one path (R6) | A real learning curve needs no client data (seeded defects); a loop that waits three engagements delivers nothing for a year |
| R6 wanted cheap gate results never stored; R7 wanted stored runs to record script, schema and tool versions | **Both**: cheap gates unstored, expensive runs stored with versions | Cheap gates cannot go stale if they are recomputed; expensive runs cannot be recomputed on every status |
| R6 wanted approvals simplified to one mechanism; R3 wanted signoff records bound to patch ids | **R6** (non-author merge with `Approved-by`) | Six parts for one fact; the second operator is the only other person; patch-id binding adds code without a new defence for two people |
| R4 wanted the standing orders replaced by falsifiable obligations; the operator asked for them verbatim | **The operator**, plus R4's obligations | The operator's words are an explicit instruction; the obligations make them checkable; an ablation will say whether the generic orders help |
| R6 cut the roster and the hooks; R4 and R8 added hooks and honesty records | **Net larger than R6's budget**, recounted honestly | The additions are safety and honesty items, not convenience |
| R11 wanted the path-guard hook, the SessionStart card and the read fence cut; R2 and R4 had built them from tested failures | **Cut the first two, kept the fence** | R9 then showed a hook `allow` can *override* the refusal to write outside the room, so a guard is a liability without a test; built-in rules plus absolute denies do the same job; a derived STATUS.md removes the 10,000-character cliff. The fence has no built-in equivalent and is cheap, but R9 could not measure its benefit, so it is the first thing to cut if Phase 1 overruns |
| R11 wanted a cached self-test; R9 showed the model-driven test is unreliable and the connector leak was intermittent | **Both:** cache the denial tests against a canary room with a probe script; keep a cheap per-launch connector check | The denial tests depend on configuration that rarely changes; the connector count did not |
| R11 proposed one repository per client (deletes the deletion machinery and the hash key); the operator wrote "a new repository that organises everything under that single repository" | **Left to the operator** (question 4) | It conflicts with the operator's wording; the key was dropped anyway and sibling repositories are available per room |

### 11.3 Residual risk by dimension (after all fixes)
| Dim | Residual | Why it remains | What watches it |
|---|---|---|---|
| D-01 Topology | Medium | One repository, one history, one remote; GitHub is a subprocessor; deletion rewrites history | `storage: sibling-repo` for sensitive or deletion-prone rooms; runbook and drill (T22) |
| D-02 Access and isolation | Medium | Verified headless on one binary with a small model; interactive, Shift+Tab and editor sessions untested; the root wall covers one location; the real-home sandbox profile untested; the git string rule is bypassable so the `.git` denyRead carries the weight | Self-test on a canary room, root and non-room session list, the Phase-0a real-home and interactive checks, round 3 (10.6) |
| D-03 Routing and orchestration | Low to medium | Routing is a script; the headless terms answer is outstanding and blocks Phase 2 | O-12; in-session backend fallback |
| D-04 State | Low | Adjacent-line edits in shared files still conflict; clean merges can hide duplicates | Validate at four points; per-person files (T5) |
| D-05 Prompt and context | Medium | Lessons were tested on one synthetic rule; compaction and long-session decay untested; standing orders may over-verify | Ablation on the golden suite; `/context` budget; T23 |
| D-06 Reasoning quality | Medium | Same-family blind spots and judge bias; the seeded suite measures only seeded defect types | Deterministic checks first; new seeds from accepted real findings |
| D-07 Self-learning | Medium | n is five engagements a year; L2 and L3 disabled; lessons may not generalise | Second-recurrence rule; recurrence per category; prune by ablation |
| D-08 Collaboration | Low to medium | Both operators earn from the build, so non-author approval cannot cure the conflict; trust between two people | Derived conflict block; offer of a second opinion (counsel) |
| D-09 Security | Medium | Vendor updates, extension supply chain, quasi-identifiers, planted instructions in content (not removable) | Layers 1 to 12 (BP 11); an accident-catcher scanner is not a boundary; doctor; quarterly extension diff |
| D-10 Integrations | Medium | A free captions extension depends on Meet's page; client-hosted meetings can forbid capture | Meeting-time intake record; fallback ladder; typed notes first-class |
| D-11 Deliverables | Low to medium | Derived blocks and tokens reduce but do not remove human judgement; client comprehension untested | G7; "How sure we are"; first real client read |
| D-12 Operations | Medium to high | Vendor retention is out of reach; deletion is heavy; the binary changes under us; usage limits are invisible | Retention as a schedule; pin and replay; ledger; weekly doctor |
| D-13 Simplicity | Medium to high | Eight verbs, but 5 hooks, 14 record types (about 25 schemas), 6 agent roles and 29 tests; a reviewer sized the whole v1 at about 30,000 lines and 9 months at two people's spare hours | Client-visible slices; the stop rule before Slice C; kill criteria; each addition must cite a pilot failure |
| D-14 Evaluation | Medium | Small n; model drift; flaky cases | Deterministic graders; measured flakiness; replay on every change |
| D-15 Legal, consent, honesty | **High (open by nature)** | Recording-consent law, consumer-plan terms for paid client work, reuse clauses and the second-opinion offer need counsel; the design can only make the questions impossible to forget | Engagement-letter checklist; G0 `letter_ref`; O-13 |
| D-16 Platform evolution | Medium | Gate and schema changes touch every room; waivers deferred | `schema_version`, dry-run, per-room platform tag |

### 11.4 Interaction matrix (the relations the operator asked for)
| A × B | The interaction | How it is held |
|---|---|---|
| D-02 × D-03 | A headless run launched from a room inherits the room's instructions and hooks | Runner uses a bundle directory outside the repo |
| D-02 × D-05 | Confining reads also blocks reading a playbook's reference files | Absolute `--add-dir` of the skills folder |
| D-02 × D-10 | Live connectors are a way out | No live connectors in v1; file-drop intake |
| D-02 × D-04 | `Edit()` denies protect gates, and the denies also bind in-session scripts | Gates, approvals, client events, runs, activity and STATUS are written only by the launcher, `eng close`, the runner and unsandboxed hooks, never by an in-session `engctl` [V:R9] |
| D-04 × D-08 | Many small files are hard to read | `STATUS.md` and the digest are derived |
| D-05 × D-07 | More lessons mean more always-visible text and over-application | Tags, cap 7 + 3, ablation pruning |
| D-06 × D-14 | Reviewers' blind spots are invisible to a suite of known defects | New seeds from accepted real findings |
| D-07 × D-09 | A lesson is a channel for a client's identity | Allowlist scanner; approver's "reminds you of" answer; L2 and L3 off |
| D-08 × D-15 | Both operators earn from the build | Derived conflict block; cost-rank "why"; second-opinion offer |
| D-09 × D-12 | Deletion versus git history, backups and vendor retention | `sibling-repo`, runbook, tombstones, encrypted bundles, a schedule instead of a promise |
| D-10 × D-15 | Captions capture people who did not agree | Meeting-prep record before capture; quarantine; ASR labels |
| D-11 × D-06 | Persuasive prose can outrun the checked facts | Record-id tokens; "Our judgement" blocks; send-time re-check |
| D-12 × D-13 | Pinning the binary versus taking security fixes | Tested range; monthly release-note read; same-day update on both machines |
| D-13 × D-09 | Blocking on trivia teaches people to bypass | Only isolation failures block |
| D-03 × D-12 | Panels use plan allowance and may breach plan terms | Ledger, resume, written answer (O-12) |
| D-16 × D-04 | Schema changes versus records in history | `schema_version`, idempotent `migrate` |
| D-01 × D-15 | One repository versus a client's deletion clause | `storage` chosen at G0 |
| D-14 × D-05 | `plugin eval` runs a plain child, not our launcher | Own runner through the real path |

### 11.5 Implementation traps (facts that bite whoever builds this)
1. `Write()` rules do nothing; `Edit()` rules govern Write too [V:R2].
2. Hooks run with the room as project directory; script paths must be absolute and generated per launch [V:R2].
3. Project `allow` rules are ignored until folder trust; `--settings` allow rules are not [V:R6].
4. `--add-dir` is variadic and swallows a trailing prompt; a relative path from a room points nowhere [V, V:R2].
5. `--tools` (not `--allowedTools`) removes tools; Glob and Grep are not default tools [V:R4].
6. A SessionStart payload over 10,000 characters becomes a 2 KB preview and an unreadable pointer [V:R4].
7. A Stop hook that exits 2 on a crash loops the session [V:R4].
8. `--bare` fails on a subscription login and skips hooks; a `success` subtype can hide an auth failure [V:R4, V:R7].
9. `--max-turns` must be the number of files plus 3 or a reviewer returns no `structured_output` [V:R4].
10. A headless run from inside a room inherits the room's hooks and `CLAUDE.md` [V:R4].
11. `merge=union` works only if the attribute is committed in the base; adjacent-line edits conflict [V:R3].
12. A force-push plus `pull --rebase` silently drops the other person's work; a merge after a history rewrite brings deleted text back [V:R3, V:R7].
13. This Mac has Python 3.9.6 (no `tomllib`), PyYAML, no `yq` [V:R6].
14. Three different `claude` binaries exist; a minimal PATH finds none [V:R7].
15. A fresh `CLAUDE_CONFIG_DIR` gives "Not logged in", so a per-room config directory is not free [V:R2].
16. `claude project purge` leaves the scratchpad folder; `purge` is the name only from 2.1.288 [V:R7].
17. Auto-memory is keyed to the repository root, so rooms share it unless switched off [V, V:R2].
18. Plan mode wrote a file outside the room, so it is not a confinement mode [V:R4].
19. WebFetch summarises through a second model call; use curl for raw pages [R, tools reference].
20. `claude plugin eval` publishes to claude.ai unless `--no-publish` [R, from `--help`].
21. A hook's `allow` overrides Claude Code's refusal to write outside the working directory; a second allow-printing hook neutralises a crashing guard; a missing guard fails closed only for Write and Edit under `dontAsk` [V:R9].
22. Deny rules run before hooks (a denied call never reaches a hook log) and sandbox denials never appear in `permission_denials`; assert on the tool-result text for sandbox layers [V:R9].
23. Relative deny rules containing `..` silently match nothing; use absolute `//` paths; `Write()` rules do nothing [V:R9, V:R2].
24. `deny Bash(git *)` misses 9 of 30 spellings; deny `.git` at the OS level [V:R9].
25. `--tools` and `--add-dir` are variadic: use the `=` form [V:R9].
26. A planted room `.claude/settings.json` runs hooks at launch with no prompt; check the directory before any `claude` process starts [V:R9].
27. A YAML loader that subclasses `yaml.Loader` runs code from a record; subclass `SafeLoader` or use JSON [V:R9].
28. For a URL guard: resolve once, connect to that address, `-g`, strict protocol and redirect flags, plain DNS names only; Python's `is_private` misses CGNAT, NAT64 and 6to4 [V:R9].
29. The fence wraps text `Read` only; PDFs, images, notebooks and Grep results pass unfenced [V:R9].
30. After `--continue` the old appended prompt persists and after compaction it is lost; never resume [V:R9].
31. Gates, approvals and activity cannot be written by an in-session script when the `Edit()` denies exist, and `library/` is writable by sandboxed scripts unless denied [V:R9].
32. `STATUS.md` is regenerated by the launcher and truncated with a pointer when long, never dropped [I].

---

## 12. Unverified items and open decisions (draft 3)

### 12.1 Unverified (each is a Phase-0 spike or a question to a named party)
- **Interactive behaviour:** Shift+Tab leaving `dontAsk` (and whether `acceptEdits` becomes reachable); the trust dialog for a planted room settings file; editor sessions; real compaction (only resume plus `/compact` was tested); `eng approve`'s challenge on a real terminal; the `/<phase>` first prompt; whether the appended prompt reaches an interactive session.
- **Sandbox:** availability on the second Mac; the **real-home** read profile with both flags (round 2 emulated it); the room-only **write** boundary (the test area is writable by sandboxed commands); `CLAUDE_CODE_TMPDIR`.
- **Connectors:** why 2 of 14 sessions leaked; `disableClaudeAiConnectors` interactively; defaults for peer-session settings.
- **Headless and plan terms:** whether scripted `claude -p` fits a subscription plan (O-12); the usage-limit signal; `cleanupPeriodDays` scope.
- **Captions extension:** the store build against the GitHub manifest; webhook payload; Meet's indicator; free-Meet caps.
- **GitHub:** custom refs, collaborator and fork controls, cache purge by Support, organisation plan features.
- **Round-2 mechanics:** the keychain from a sandboxed child (a positive read); `onFailure:"block"` on newer builds; `--plugin-dir` as a skills route; DNS rebinding in practice; the fence on stronger attacks or the default model; the scanner against real code; anything on models other than the small one used.
- **Learning:** long-session decay of lessons; real (not synthetic) lessons; cross-model behaviour; whether a lesson file survives compaction.
- **Legal (counsel):** consumer-plan terms for paid client work; recording-consent law for both operators and clients; residual-knowledge and opt-out wording; privilege; what a retained minimal record may contain.

### 12.2 Open decisions
Defaults let the build proceed; the operator may change any of them.

| ID | Decision | Default in draft 3 | Who decides |
|---|---|---|---|
| O-01 | Library retrieval beyond written lessons ("or another more intelligent form") | Facts first, then lessons by phase-and-tag retrieval; no vector index; revisit above about 300 lessons if tag recall fails on seeded cases | Operator (confirm) |
| O-02 | Which Google accounts hold client mail | Each operator uses their own mailbox with one label per client; no live connector | Operators |
| O-03 | Who approves lessons and platform changes | The non-author operator | Operators |
| O-04 | Whether both operators see every room | Yes; recorded in an ADR | Operators |
| O-05 | `raw_policy` default and transcript commitment | Summaries committed; raw third-party material local-only; transcripts per room policy | Operators |
| O-06 | Where the plan is implemented and hosted | Elsewhere; a free GitHub organisation with two owners [R] | Operators |
| O-07 | Whether the pilot repository merges into the platform | Separate until close; no history import | Operators |
| O-08 | Automation level: a guided state machine, or an unattended `eng run --until <gate>` chain | Guided; the chain is deferred until manual running is the observed bottleneck | **Operator** |
| O-09 | Whether the standing-order qualifier "(for your own tasks, and only potentially for what you implement)" stays | Kept verbatim | **Operator** |
| O-10 | What "hand in hand" means: asynchronous with fresh boards, or synchronous pairing | Asynchronous; a joint call optional | **Operator** |
| O-11 | Which rooms live in their own repository | Any room with a deletion clause or `sensitivity: high`; chosen at G0 | **Operator** |
| O-12 | Whether scripted `claude -p` on subscriptions is allowed | Unknown; a written Anthropic answer is filed before Phase 2; the in-session backend is the fallback | Anthropic (operator asks) |
| O-13 | Counsel list: AI-assisted work and subprocessors, recording notice, reuse and opt-out, what we earn, deletion schedule, second-opinion offer, consumer-plan terms | Questions only; nothing treated as settled | Counsel |
| O-14 | The AI account and plan question the operator asked us not to worry about | Honoured for design; one question surfaced to counsel (consumer terms make the user responsible for rights over inputs) | Operator |
| O-15 | The implementation language, record format and interpreter | One interpreter by absolute path, a vendored loader that subclasses `SafeLoader` (or JSON records); chosen in Phase 0a | Whoever builds it |
| O-16 | ~~Where the identifier-hash key lives~~ | **Resolved:** there is no key; the scanner reads aliases from the script-only registry | n/a |
| O-17 | Whether to allow a time-boxed **solo platform fix** (a bug that blocks work), recorded as an unreviewed-change debt the partner clears within 3 days | **Off**; lessons, gates and client messages never | **Operators** |
| O-18 | Whether every room gets its own repository (a reviewer's suggestion; it deletes the deletion-epoch machinery) | No: one repository, with a separate repository for a room that has a deletion clause or high sensitivity | **Operator** (question 4) |
| O-19 | The format and branding of the first client-facing document ("what we heard") | A branded PDF made from a template | **Operator** (question 8), Phase 0a |
| O-20 | Whether `eng doctor --fix` may add an absolute `Read(//…/engagements/**)` deny to the operator's own user-level (or managed) settings, so a plain `claude` in any folder cannot read a room | Off until tested [?] and consented | **Operator** |

