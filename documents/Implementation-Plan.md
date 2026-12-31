# Hushcrew implementation plan

**Web first · A complete · B through E implemented locally · F through H have local controls and rehearsals · Independent and deployment checks open**

[Printable plan including controls and tests](Hushcrew-Implementation-Plan.pdf) · [Current system](README.md) · [Trust boundaries](Prompt-Injection-Defense.md) · [Release checks](Verification-Plan.md)

## 1. Decisions and delivery order

The first useful outcome is an evidence-backed case draft that an analyst can check quickly. The system should collect authorized records, show what is missing and preserve a clear decision for a person. A missing record is never proof that everything is fine.

**Automatic firing is disabled in the Phase A source.** New grades change scores without retiring anyone. Historical counters remain frozen. Older packaged clients still implement the three-error policy. Use a single updated build for the workspace.

| Order | Deliverable | Release condition |
| --- | --- | --- |
| A · Complete | Preserve agents and record the synthetic baseline | A1 and A2 passed in local tests. |
| B · Implemented locally | Separate vaults, case levels, revocable sharing and signed identities | Test the real issuer, service boundaries and revocation. |
| C · Implemented locally | Fixed workflows, provenance, confirmation and controlled output | Verify live staging routes and obtain independent review. |
| D · Local team reviews | Run a bounded review with independent checks | Correct citations, no duplicate effects and an owner decision. |
| E · Local memory | Track derived context and isolate recovered notes | Test corrections and model accuracy on representative records. |
| F · P1 · Local controls | Improve skills, staffing and learning | Changes earn promotion on unseen cases. |
| G · P1 · Local controls | Route models and control spend | Comparable results and enforceable limits. |
| H · P2 · Rehearsal only | Replay, measure and pilot | Independent review of results before expanding scope. |

Start the evaluation harness in A. Each later stage adds tests and depends on earlier gates. Keep monitoring and new connections off during migration. The dates for a live pilot depend on measured results and local approvals.

## 2. Preserve appointments and measure the baseline

**A · Implemented in source.** The web branch, shared review engine and desktop source preserve appointments when a grade is recorded. The owner can still make an explicit staffing change. The static demo describes the new policy. Existing installers are unchanged.

### Data and behavior

Grades still update scores and record the reason. The historical `strikes` field remains readable for compatibility. No new strikes accrue. Open cases, lessons, active identities and remaining role budgets stay in place. Former agents remain retired. A failed worker job still pauses after three attempts.

### Verification record

| Check | Result on disposable local data |
| --- | --- |
| A1 · Identity and replay | Tested chief and specialist grades, all four output types, stale or repeated submissions and recovery. Reopening and restoring preserved IDs, assignments and memory. |
| A1 · Earlier build | Created a workspace with two strikes in the prior source. Four additional errors on the new engine changed the score from −4 to −12. The count remained two across process restart and restore. |
| A2 · Retry limit | Three unsuccessful worker attempts held the job. The roster stayed unchanged. Manual resume completed the handoff. |
| Rehearsal | Both versions processed 60 synthetic events and suppressed 10 repeats. Both restored the cases. Guided mode used no model calls. |
| Recall | The 56 expected sets matched before and after. Offline embedding failures now fall back to related terms. |

**Rust follow-up.** The engine now uses pydantic-core for checkpoint writes. The optional local scorer passed three Rust tests. Python checks passed with and without the extension. [Reproduction steps and measurements](Agent-Engine.md).

**Limits.** The old run had 83 passes, grading changes raised this to 85 and the Rust follow-up to 89. Each run skipped one Windows check. This exercise cannot establish live accuracy, claim support, staff minutes saved or actual provider cost. Collect those measures on an approved comparison set before any pilot. Never restore a live workspace to a client that still fires on grades.

## 3. Scope the data before expanding automation

**B · Local isolation implemented.** The web source now selects one branch and department per local server. Each uses a separate vault, owner credential, memory, alert inbox, worker state, recovery directory and budget. [Setup and migration instructions](Workspace-Access.md).

### Current controls

1. The server selects the workspace at startup. Forms and model output cannot choose another branch. A private legacy vault stays private. Upgrades require owner confirmation and idle workers.
2. The vault binds each write to its authenticated workspace and revision. Cases, agents, runs, notes, procedures and queued jobs carry a workspace ID. Follow-ups and case-derived notes link to their source case. Ambiguous legacy notes are set aside.
3. The owner can issue expiring, revocable read-only access to a selected case’s evidence. The code carries no owner credentials or tool permissions. It can be shared by its holder, so a label does not establish identity.
4. Recovery preserves recorded decisions and removes accounts, invitations, old worker grants and review codes. Previously queued records need explicit approval after reconnecting matching sources. No real branches were migrated during development.
5. The owner can invite, reassign and revoke employees within one vault. A case reviewer submits one private assessment. A learning approver decides on one pending proposal. A notification operator can disconnect one Slack destination. Only an owner can delegate work or authorize jobs.

### Evidence and next steps

Two simultaneous local servers kept identical alert IDs separate. A real Phase A source upgrade and isolated restore preserved case and agent IDs, four runs and a linked note. Recovery failures and an occupied worker lock left the old vault unchanged. Tests used synthetic data.

[Employee tests](../tests/test_members.py) cover one-time invitations, expired sessions, stale decisions and role restrictions. Identical logins on two local servers remained separate after revoking one. Recovery omitted all accounts and retained decision history.

The [directory test](../tests/check_directory.py) verified linked revocation, destination-specific checklist sharing and protected evidence. [Control tests](../tests/test_controls.py) cover signed test identities, rotated grants and case restrictions. The [operator guide](Access-Controls.md) lists deployment checks.

**Exit B.** Verify revocation throughout the lifetime of an individual user and of every queued action. A second group must see no foreign title, related match, memory, cost or count. Missing scope must block access. Local isolation alone does not establish this for a shared hosted service.

## 4. Protect every route to a model or tool

**C · Local controls implemented.** Assignment and permitted reads use application rules. The [runtime](Agent-Engine.md) binds case steps to evidence and policy. [Model access](Model-Access.md) limits setup, chat, reviews and lessons. Changes to case permissions hold queued work for reauthorization.

[Case controls](Access-Controls.md) follow dependencies after a note is deleted. MCP previews are single-use and expire. The server checks exports, rejects unknown passage numbers and requires action-specific confirmations. Slack holds uncertain deliveries for reconciliation.

### Checks to repeat in the deployment environment

| Change | Files to inspect first | Demonstration |
| --- | --- | --- |
| Trusted task records and fixed operations | app.py, domain.py, watch.py | Only an authorized owner action or enrolled job can create work. |
| Isolated evidence reader | runtime.py, bridge.py, academy.py | Text can supply observations, never new permissions. |
| Data labels and provider checks | memory.py, providers.py, intelligence.py | An unapproved destination receives zero bytes. |
| MCP and handbook boundary | connectors.py, handbook.py, runtime.py | Only listed resources and allowed local checks are reachable. |
| Controlled outputs | notifications.py, static views, recovery.py | Drafts remain inert. Logs use IDs and reason codes. |
| Independent checks | tests and synthetic fixtures | Both denied and permitted paths are observed at the receiving end. |

Keep present read-only limits. Use fixed application workflows first. A model may suggest a review question or a draft. It cannot generate an executable plan, grant itself a new connector, choose a recipient or authorize a purchase.

**Exit C.** Every path in the inventory has an allow test and a deny test, including onboarding, fixed tool reads, manual prompts, background retries, lesson reflection, imports and offline recovery. A missing decision blocks execution.

## 5. Make the review resumable and independent

**D · Owner — SOC lead and workflow maintainer.** Extend `planning.py`, `runtime.py`, `app.team_review` and `watch.py`. Preserve existing checkpoints and single-writer protection. Start with one active case owner.

| Step | What to store | Condition for moving forward |
| --- | --- | --- |
| Accept | Source ID, scope, evidence revision, owner and due date | Deduplicated event and authorized workflow. |
| Plan | Task IDs, prerequisites, allowed reads, deadline, attempt and cost limits | Acyclic plan with measurable completion criteria. |
| Draft | Facts, supporting passages, gaps and proposed next owner | Valid structure and matching evidence version. |
| Verify | Separate reviewer’s findings and discrepancies | Each material claim is supported or marked uncertain. |
| Handoff | Differences, source links, open questions and named owner | Sensitive or disputed cases stay open. |
| Decide | Human actor, time, decision, rationale and version | Explicit owner action. |

The [web review flow](Agent-Engine.md#independent-team-review) now saves each stage against the current evidence. The reviewer reads the source in a fresh context. The chief compares both saved reviews. The owner checks all model findings against linked passages before team verification. A second role using the same model can still make a correlated error.

Check that each reference exists, belongs to this case and supports the claim. Keep the distinction between a valid label and a supported statement. Withhold unsupported claims from verified summaries. Never infer safety from an empty lookup.

**Remaining validation.** Exercise provider outages with a live staging account, compare reviewer accuracy on representative cases and measure recovery under sustained load. Local tests cover simulated providers and controlled interruptions.

**Exit D.** Retry from each checkpoint without a duplicated task, grade or notification. A newer evidence version, policy change, revocation or expired budget holds work for reauthorization. An uncompleted verification cannot become an owner sign-off.

## 6. Make memory correctable

**E · Owner — memory maintainer and data steward.** Keep the current encrypted backing store for the local pilot. Use six logical views. A separate vector database is optional and needs measured justification.

| View | Proposed content | Control |
| --- | --- | --- |
| Working | Current step, gaps and evidence references | Clear on completion or scope change. |
| Recent | Bounded case history and excerpts | Inherit source access and deletion rules. |
| Episodic | Confirmed past cases and their outcomes | Preserve date, owner and original source. |
| Semantic | Reviewed facts and known exceptions | Expiry, correction and explicit uncertainty. |
| Procedural | Versioned checklists and skills | Release only approved, tested versions. |
| Organizational | Reviewed shared policy | Separate publication grant and audience. |

### Delivered in the web app

[Owner corrections and private keyword indexing](Agent-Engine.md#saved-notes-and-corrections) now cover evidence versions, access checks at retrieval and send time, note expiry and replacement, and index invalidation. The [tests](../tests/test_note_index.py) include reopening a vault and withholding outdated guidance. [Source tracking](Agent-Engine.md#which-replies-can-be-reused) now removes affected replies and excerpts from future prompts. A correction preserves the original case history.

[Recovery](Agent-Engine.md#after-restoring-a-backup) pauses saved notes for owner review, archives active procedures and disables custom skills. The recovery copy cannot identify revocations made after its creation. The owner must reconcile current case permissions before reusing evidence or enabling connections.

**Local evaluation.** The 56 original retrieval checks and 140 lifecycle checks passed on synthetic data. Ten integration tests cover cross-session recall, corrections, expiry, stale task suggestions, procedure withdrawal, source permissions, owner decisions and recovery. These checks use simulated provider responses and scores.

**Remaining validation.** Compare actual local embeddings with direct retrieval on representative cases. Measure supported answers, timeline accuracy and willingness to say “unknown” with approved providers. Test reconciliation against the branch’s real permissions and retention process. Hosted workspace isolation remains unverified.

### Read and repair

Filter identity, branch, workflow, expiry and permissions before retrieval, scoring or sending text to an embedding model. Rank permitted passages only. Compare direct passage retrieval with optional embeddings using the same language model. Return “unknown” when evidence is missing. Show conflicting approved sources to the owner.

Keep each source ID, revision, audience, author, approval date, expiry and derived-record links. Corrections invalidate dependent summaries, related links, caches and embeddings. Retain only permitted audit references. When restoring old backups, reapply later revocations or keep the restore isolated until the owner reconciles them.

**Exit E.** Demonstrate finding a fact, joining sessions, interpreting dates, applying corrections and declining to guess. Include a negative test for every path that can reveal another branch. The previous 56 synthetic cases are regression checks only.

## 7. Skills, feedback and staffing

**F · Owner — evaluation lead and knowledge steward.** Keep the ten current executable roles. The proposed 45 titles across eight departments form an organizational catalogue. A title does not create an executable capability. Keep offensive and Red Team entries organizational only. Start the pilot with the chief, a defensive analyst and a separate reviewer.

### Staffing and focused skills

The [local skill workflow](Agent-Engine.md#local-skill-versions) now stages scoped revisions for human approval, keeps the previous version available and excludes withdrawn guidance from later prompts. [Staffing tests](../tests/test_skill_versions.py) check role limits, independent selection and owner dismissals. Instruction quality on unseen cases remains open.

Choose from eligible roles by approved workflow, scope, availability and remaining budget. Record each reason. Add a specialist only when it has distinct work. Run independent items in parallel only after leases, cancellation, budget reservations and safe writes pass recovery tests. Keep dependent decisions ordered.

Separate name, voice and preferences from role permissions. Give a skill a maintainer, purpose, version, checksum, permitted workflow, input and output fields, fixtures and rollback target. Stage marketplace updates privately. Changes in permissions require separate owner review. No arbitrary plugin execution.

### Improve without firing

Use owner feedback and source evidence to draft a short lesson. A Reflexion-style suggestion remains pending. For instruction changes, compare a small set of GEPA-inspired alternative prompts offline with the current version, on unseen cases. Reject regressions in evidence quality, scope or severe misses. Publish with human approval, retain the previous version and allow rollback.

Measure supported outcomes, justified escalation, unresolved issues, delays and external failures separately. Do not optimize for cases closed or let an AI reviewer award its own production privileges. There is no personnel threshold.

**Exit F.** Unreviewed lessons never affect another case. A failed skill or prompt version can be withdrawn, and replay confirms its removal. No grade or learning outcome triggers a dismissal.

## 8. Spend, evaluation and pilot

**G · Owner — application and finance maintainers.** Choose among owner-approved local and cloud models by data class first. Compare models on the same cases. Use the lowest-cost option that meets the quality floor. Do not silently send local work to the cloud after a failure.

The [budget workflow](Phase-G-Budget-Validation.md) now reserves remaining review steps, retains interrupted charges against internal limits and requires owner reconciliation after restore. The offline evaluation can compare authorized candidates. Provider selection remains an owner action. Billing integration and representative costs remain open.

Keep monthly role and workspace request caps. Reserve a per-job maximum before calling a provider. Record estimated, reserved and actual cost separately, including embeddings, retries and reviewer calls. Record unknown charges as unknown. Reconcile provider usage where available. The current fixed-cent allowance cannot guarantee a provider invoice ceiling.

**Exit G.** Concurrent attempts cannot overspend the internal allowance. An interrupted request keeps its reservation until reconciled. Model fallback never changes the authorized audience. Account for staff time as well as inference.

### H · Evaluation and pilot

The [recovery rehearsal and offline comparison](Verification-Plan.md#local-rehearsal-and-comparison) run on fictional fixtures. A restored case register needs an owner permission check before work resumes. The [synthetic record](Verification-Plan.md#reproduce-the-development-record) checks the candidate package and 21 local verification rows. The [paired evaluation](Verification-Plan.md#adjudicated-comparisons) checks temporal separation, label disagreements, uncertainty, staffing effort and cost. No independent reviewer or pilot decision has been recorded.

The evaluation lead runs the [verification plan](Verification-Plan.md). Begin with sanitized cases, then shadow the existing process in one approved branch without changing real outcomes. Compare human-only work, one draft agent and targeted independent review. Keep the original alert source and human on-call process active.

Review exceptions with the branch owner. Expand one scope at a time only after documented sign-off, an independent review and a successful rollback drill. Avoid customer-facing reliability claims until measured on representative deployments.

**Exit H.** Retain a versioned evaluation report, migration and recovery record, permission matrix, audit sample, cost report, known limits, operator guide and named owner. No production approval, external assessment, billing hookup or background deployment is implied by this plan.
