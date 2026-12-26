# Hushcrew agent engine

**Web source · 21 December 2026**

[Current technical guide](README.md) · [Next implementation stages](Implementation-Plan.md) · [Proposed defenses](Prompt-Injection-Defense.md) · [Proposed tests](Verification-Plan.md)

### Current behavior and planned changes

| Area | Current web branch | Planned change |
| --- | --- | --- |
| Roles | Ten defined roles and seven workflows per local vault | Verify hosted identity and end-to-end access boundaries. |
| Grading | Grades affect points. Automatic firing is disabled. Earlier counts stay frozen. | Evaluate performance separately from staffing decisions. |
| Verification | The peer reviews the current source independently. Owners check cited findings before verifying a team case. | Evaluate agreement, missed contradictions and unsupported claims on real pilot cases. |
| Tool use | Fixed role and step reads, manual access to selected MCP text resources | Enforce a separate application decision for each authorized data flow. |
| Feedback | The owner or an assigned learning approver can approve pending procedures | Compare proposed changes on held-out cases before approval. |

Grading preserves agents in the current web source. Older desktop packages still apply the previous rule. A failed review job is held after three attempts. This retry policy is separate from agent grades.

## Local workspace boundaries

The server selects one private vault or one branch and department at launch. The owner session is bound to that workspace. Case actions, agent runs, memories, queued work and follow-ups are checked against the vault or their source case. The new review code opens an encrypted copy with only five fields. It cannot invoke an agent. [See setup, upgrade, recovery and access limits](Workspace-Access.md).

Local employees receive a separate view of one task. Reviewers return private notes without changing agent memory. Learning approvers can approve or reject the unchanged proposal selected by the owner. Notification operators may disconnect one assigned Slack connection. [Employee permissions](../hushcrew/access/members.py) never dispatch an owner command or start a model run.

The [branch directory](Workspace-Access.md#link-an-employee-across-branches) links logins for shared revocation on a single computer. Branches keep their own assignments. Restricting a case invalidates employee access to it and its pending rule proposals, along with evidence codes. This switch leaves model processing, automation and notifications unchanged.

## Case read permissions

The application chooses the assignment locally. It records workflow eligibility, skips dismissed roles and prefers a reviewer with requests left. If a workflow lacks an independent reviewer, the review waits for the owner to appoint one or adjust limits. Changing a display name or voice leaves permissions unchanged. The owner can override the assignment with an eligible role. The model drafts an answer after the application has chosen the permitted reads. The table sets the maximum for each step. A read runs only if the role is eligible and the owner enabled it. The checklist also requires the installed handbook.

### Local skill versions

In Marketplace, save a draft and review its guidance, workflow and checksum before approving installation. Older local skills without a publication record wait for a new approval. **Revise** stages text for the same workflow while the installed version remains active. **Reject** removes a draft. Approval replaces that skill’s installed version. **Restore version** returns to a previously approved version with fresh owner confirmation. Uninstalling withdraws the guidance. Recheck pending jobs and prepare new drafts after a change.

The workspace owner maintains each local skill. Its purpose is the named check. The workflow selects text for the review guidance field. No executable code or tool grants can be added. [F1 and F2 fixtures](../tests/test_skill_versions.py) exercise this contract and rollback with a recording adapter. They cannot establish whether a particular instruction improves answers on unseen cases. Keep that decision with an independent reviewer and the owner.

| Step | Possible tool reads, in order |
| --- | --- |
| Assignment | None. No provider call. |
| Brief | Record summary, dates, sign-off history, open tasks, checklist |
| Second opinion | Record summary and dates from the current source only |
| Chief handoff | Record summary, sign-off history, open tasks, team capacity |
| Case question | Record summary, dates, sign-off history, open tasks, checklist, team capacity |
| Plan to-dos | Record summary, open tasks |

[The case runtime](../hushcrew/agents/runtime.py) validates the step, agent, workflow and expected input keys before retrieval. A frozen step holds the workspace, case, evidence revision, appointment, role, operation, policy version, provider, model and read list. It checks that decision again after embedding retrieval and around tool reads and model generation. A changed decision stops the step. New run records include `readPolicy` set to `fixed-v1` and `evidenceVersion`. Historical runs retain the policy that ran at the time.

For example, a message in evidence cannot add a capacity read to a brief or switch the assigned reviewer. The model can still misinterpret it. [Case protection](Access-Controls.md) limits providers and reuse. A step records the actor, deadline, case, evidence version, model and source case IDs. Unknown citations and malformed task lists fail the run. Owner-only releases require separate application actions.

## Provider and memory permissions

[Model access](Model-Access.md) controls which provider can generate text for each task. The server supplies the task purpose. [Model policy](../hushcrew/access/model_policy.py) checks the permitted fields before reserving a request. The adapter receives only the selected provider settings and relevant credential. On case runs the step also includes the current identity version and case access settings. The application checks the step again after generation.

When private notes are disabled the runtime skips long-term note retrieval and embedding calls. A separate setting can disable vector ranking alone. Short-term history, procedures and existing draft text remain available to the case. Chat excludes delegated cases, Guided messages and earlier connections from recent exchanges.

Changed model access can interrupt automatic reviews. Reconcile held records and reauthorize the queue using [the recovery checklist](Model-Access.md#resume-work-safely). Existing MCP connections without identity metadata require reconnection. A matching declared identity cannot establish the truth or provenance of resource content.

## What runs the team?

Hushcrew uses its own Python 3.12 orchestration code. An agent is a saved role, instructions, model preference, permitted capabilities, memory and review history. Several agents can use the same model. Replacing an agent changes its workspace identity. It does not train a new model.

| Component | Responsibility |
|---|---|
| FastAPI and Uvicorn | Serve the local workspace and receive actions from the browser |
| JavaScript and TypeScript | Display cases, review controls and the current shift |
| planning.py and runtime.py | Choose work, enforce prerequisites, assemble instructions, request a review and record results |
| providers.py and signin.py | Handle model connections including Ollama, API access and eligible ChatGPT sign-in through direct HTTP requests using HTTPX |
| memory.py and intelligence.py | Select guidance, compact older context, flag potential conflicts and check evidence labels |
| Python MCP SDK 1.29.0 | Connect tools through Model Context Protocol and expose handbook capabilities |
| watch.py | Process monitored work, scheduled reviews and reminders |
| vault.py and recovery.py | Use the Rust encoder in pydantic-core for JSON before encryption. Retain the existing reader for old workspaces. |
| [rust/recall](../rust/recall/README.md) | Keyword similarity, review deadlines, local vector scoring, MCP event framing and bounded text previews |

The engine does not require LangGraph, CrewAI, AutoGen or the OpenAI Agents SDK. A skill supplies reusable instructions. MCP supplies an interface for tool calls. Installing a tool does not give it control over the workflow.

## Follow a case

```mermaid
flowchart TD
  A[Manual case] --> B[Assigned specialist]
  C[Monitored intake] --> B
  B --> D{Ready to review?}
  D -->|No| E[Wait or request owner input]
  D -->|Yes| F[Select scoped memory]
  F --> G[Prepare brief]
  G --> H[Check references]
  H --> I[Save specialist brief]
  I --> M[Assess source separately]
  M --> N[Freeze independent review]
  N --> O[Chief compares reviews]
  O --> P{Owner checks complete?}
  P -->|No| Q[Keep verification open]
  P -->|Yes| J[Owner decision]
  J --> K[Follow-up tasks]
  J --> L[Owner-approved lessons]
  L --> F
```

This is a typical review path. The owner can request individual steps. The worker starts one eligible review at a time and up to ten in a background cycle. It does not grant permission to close an incident, accept risk or change external systems.

## Independent team review

A team review uses three stages. Guided mode uses local checklists. With a connected model the normal path uses up to three generation requests. A retry can incur a new charge for an interrupted request. An agent never signs a human decision.

| Stage | Information available | Saved result |
| --- | --- | --- |
| Specialist | Current source, permitted memory, plan and enabled reads | Brief linked to the evidence revision and run |
| Independent reviewer | Numbered source passages, case metadata, a one-step assessment plan and permitted record or date reads | Separate opinion linked to the brief ID after generation |
| Chief | The saved brief and independent opinion, source and usual permitted chief context | Comparison linked to both record IDs |

The [peer request](../hushcrew/agents/verification.py) omits the draft, past chat, working context, profile, custom Markdown preferences, saved guidance, tools that expose history, and embeddings. The application validates the exact peer payload before reserving a request. The role instructions and configured voice still apply. Two roles can share the same underlying model and make similar errors. A reviewer cannot unsee text already present in the supplied evidence.

The server saves the brief before requesting the second opinion, and both records before requesting the chief’s comparison. A content digest binds each output to its case, evidence, author, run and stage links. Grading leaves that digest unchanged. The server rechecks the saved pair before sending it for comparison. A digest detects changed records inside the application. It is not an external audit signature. A previous release’s peer review cannot serve as a new independent assessment. Grade any pending old draft and start a fresh brief.

### Verification and decisions

1. Grade the current brief, independent review and chief handoff. All three must be correct. Finish open follow-ups. A missing or changed stage blocks verification.
2. For connected stages, the model is asked for up to eight findings, one per line. Each nonblank line must reference one to four valid passages. Unknown labels reject the output. Missing citations leave a visible draft for correction and prevent team verification.
3. Choose **Record decision → Verified**. Read each finding beside its actual source text. Confirm each one individually. A valid label only identifies a passage. The owner decides whether it supports the statement. If a finding is wrong, choose **Needs work** or **Inconclusive**, then review a fresh brief.
4. The server reconstructs the checklist using the latest workspace revision. It records the owner, signer, timestamp, evidence version, source digest, review IDs and confirmed finding IDs. **Risk accepted** remains a separate human decision with a future expiry. It does not certify the evidence.

The three-stage gate applies to team cases. An owner may still handle a manual case without requesting a team. If a manual case has a brief or a second opinion, verification requires current evidence and a correct grade for the latest assessments. The app does not retroactively change closed cases.

[Tests](../tests/test_verification.py) cover partial retries, invalid source bindings, missing citations, payload isolation and held jobs. [Worker controls](OPERATIONS.md#review-checkpoints-and-budget) describe retry timing and budget checks.

## Run and try it

From the extracted source directory, use a Python 3.12 virtual environment. Run `python -m pip install -r requirements.txt` and then `python start.py --web`. Open [the workspace](http://127.0.0.1:8741/). The offline HTML preview only simulates actions.

1. Create a manual case with fictional evidence. Assign it and start monitoring. Before work starts, schedule a first review within 90 days. Keep the service running and monitoring enabled. You can cancel before execution. Changing the monitoring session, provider binding, assignment or evidence can invalidate a queued review.
2. Inspect Agent runs. Model-generated briefs, second opinions, handoffs and case answers are asked to cite labels such as `[E1]`. Each label points to a 360-character section of the evidence for that run. The run stores the evidence hash and cited extracts. A missing label leaves a coverage gap. An unknown label blocks the draft. Read each cited passage to confirm the claim actually follows from it.
3. Add a follow-up named “Collect owner confirmation” and make “Record decision” depend on it. The second cannot be completed first. Reopen in reverse order. Monitoring records overdue tasks and expired risk acceptances in Activity using UTC dates. Similar titles in the same source and workflow can produce related-case suggestions. Cases remain separate.
4. In the limits dialog, optionally reserve a fixed number of US cents per API attempt. A 100-cent monthly allowance at 5 cents per attempt permits 20 such reservations. Enter any estimate separately. Actual provider charges require a manual [usage check](Phase-G-Budget-Validation.md). A restored workspace requires that check before a cloud connection can be selected.

## How memory works

Each agent keeps eight recent entries per case. Older entries become short extracts of up to 180 characters, one per kind for up to five kinds. Clearing the case context removes that digest too. Keep lasting instructions in approved lessons. These are separate from the working window.

Recall excludes expired and out-of-scope lessons. It ranks eligible guidance using pins, workflow scope and related terms, selecting up to four. A rule checks selected notes for some contradictory wording and day counts. Suspected conflicts are withheld for review. The check can miss a conflict or flag compatible guidance.

For optional semantic recall, allow both notes and vector ranking in Model access, choose Ollama and set `HUSHCREW_LOCAL_EMBEDDINGS` to the exact installed embedding model name before launching. In PowerShell use `$env:HUSHCREW_LOCAL_EMBEDDINGS = "your-installed-model:tag"`. In bash use `export HUSHCREW_LOCAL_EMBEDDINGS="your-installed-model:tag"`. Restart the web service. Local Ollama receives a query with up to 1,200 characters of case notes and up to 64 eligible recent lessons. Vectors are computed on demand. If unavailable, retrieval falls back to related terms. Check the recall method in the run. Unset the variable to disable this option.

### Saved notes and corrections

Open **Security team → agent → Memory**. Choose **Edit** to correct a note, change its priority or renew its expiry. A corrected note gets a new ID and links to the previous ID. The original source stays attached. Removing or correcting a note affects future recall. It removes dependent context from future prompts. Original case records, replies and existing backups remain available. Use **Clear this context** to remove all recent entries and older extracts for that appointment and case.

For example, suppose an owner approves a note from SEC-014. A later amendment changes the evidence in SEC-014. The note now says **Recall paused**. The owner can choose **Review note**, compare it with the current evidence, and select **Approve revision**. The server checks participation and binds the replacement to the current evidence version. Older notes without version metadata count as version 1 in the interface. If the case already has newer evidence, these notes also need review.

```mermaid
flowchart TD
    A[Case review] --> B{Notes permitted?}
    B -->|No| C[Skip recall]
    B -->|Yes| D[Filter eligible notes]
    D --> E{8 to 512 notes?}
    E -->|No| F[Scan all eligible notes]
    E -->|Yes| G{Index matches?}
    G -->|Yes| H[Look up query terms]
    G -->|No| I[Build eligible index]
    I --> H
    F --> J[Rank and check conflicts]
    H --> J
    J --> K{Still permitted?}
    K -->|Yes| L[Send up to four notes]
    K -->|No| M[Stop request]
```

### Which replies can be reused?

Suppose the specialist used a note about a 30-day deadline. The chief summarized that brief and an analyst asked a follow-up. If the owner corrects the deadline to 60 days, selecting the new note alone would leave the earlier answer in the conversation. Hushcrew checks the inputs behind each reply before using it again.

```mermaid
flowchart TD
    A[New case question] --> B[Find recent entries and older excerpts]
    B --> C{Same case, author and evidence?}
    C -->|No| D[Keep original case history only]
    C -->|Yes| E{Are all sources still usable?}
    E -->|No| D
    E -->|Yes| F[Build permitted context]
    F --> G{Still valid after tool reads?}
    G -->|No| H[Stop before model request]
    G -->|Yes| I[Save reply and source links]
    I --> J{Source later withdrawn?}
    J -->|Yes| D
    J -->|No| K[Eligible for a later question]
```

The [source checks](../hushcrew/agents/lineage.py) run in the application alongside workspace permissions. Rust continues to rank eligible text and vectors. Each run stores direct and inherited references to notes, approved procedures and skills. These include fingerprints so an earlier revision cannot pass as its replacement. Entries and older excerpts point back to a run and evidence version. The model sees the permitted text without the internal tracking fields.

- A reply can inherit a note through another reply, a chief comparison or a suggested task. Removing the note stops those copies from returning to model context. Confirmed historical decisions and existing backups stay intact.
- Stale generated task titles stay on the owner’s list. The model receives eligible titles through the permitted task read. The plan uses a generic next step for outstanding tasks.
- Closing the case clears reusable working memory. An older release’s untracked conversation cannot be checked, so it stays out of new prompts. Grade the old brief and request a fresh one if verification is blocked.
- The owner still controls evidence and manual notes. An independently pasted copy, a model provider’s retained data or a previously downloaded report cannot be recalled by this mechanism.

### After restoring a backup

An offline backup cannot reveal a later correction or revocation. Hushcrew starts in Guided mode and treats recovered notes as paused, even after a model reconnects. **Settings → Recovery** lists agents with notes to check. Compare each against current records, remove withdrawn notes and approve only current revisions. For a retired agent, remove obsolete notes and use the active appointment for any new guidance.

Restoring drops reusable excerpts, keeps human feedback as history, archives active or paused procedures, and uninstalls owner-created skills. Review procedures in Learning and local skills in Marketplace before enabling them. Historical cases remain available to the owner. Separately reconcile current case restrictions, owner preferences and approvals with the authoritative records before reconnecting any provider or sharing evidence. Hushcrew cannot infer those later decisions from an old file.


### What the index stores

The [index](../hushcrew/agents/note_index.py) maps normalized words to note positions in blocks of 64. A position is meaningful only for the current ordered list. The server checks workspace, appointment, source evidence version, sharing, protection, workflow and UTC expiry before matching. Reuse also depends on the ordered note IDs and text, nearest expiry, vocabulary, Unicode version, index format and a digest of the stored blocks. A different search can reuse the same blocks. Every search ranks the current notes again.

Only one eligible set per appointment is retained. The encrypted vault holds the word map and term counts in its private section. The map can reveal words from the notes, so it stays out of the browser state, recovery export, case export and model inputs. The index stores no queries, search results or embedding vectors. Recovery restores the notes and rebuilds the index on demand. A normal checkpoint removes expired indexes and those for retired appointments. Expired notes remain available to the owner for renewal or removal.

- Below 8 or above 512 eligible notes, or with a legacy note longer than 600 characters, the engine scans the full eligible list. These are caching thresholds. They never truncate keyword search.
- A block set larger than 64 KiB is used for that search only. Amending evidence, restricting sharing or protection, or changing case model permissions clears cached indexes. A note change clears its appointment’s index.
- Guided mode, assignment and disabled recall skip saved notes. The local embedding request rechecks candidates after model discovery. Connected generation validates the note texts against current eligible notes before reserving a request.
- The [regression suite](../tests/test_note_index.py) compares indexed and direct matches, exercises corrections and expiry, and reopens an encrypted workspace. It uses synthetic records and simulated providers.

## Where Rust helps

Profiling a disposable Guided-mode rehearsal showed 244 workspace seals across setup, 60 distinct alerts, 10 repeats and recovery. Re-encoding a growing workspace takes CPU time on every save. The app now writes compact UTF-8 JSON through pydantic-core, already required by the web stack. The encrypted envelope, version check and reader are unchanged. A regression test checks old and new JSON, Unicode, large integers and rejection of a modified ciphertext.

The [Rust extension](../rust/recall/README.md) processes short-lived inputs locally. Python owns the access checks, workflow state, ranking policy, model calls, MCP connections and final decisions. Source checkouts can run with or without the extension. The web installer checks all six native capabilities on supported platforms.

- **Review deadlines.** The worker checks source settings once per queue pass and evaluates consent separately for each record. It sends only receipt times and target minutes to Rust. The result contains deadlines, row positions and the earliest receipt time. It drives queue order, the attention list, overdue counts and selection among eligible reviews. The worker rechecks authorization and model access before running the selected job. [Scheduling rules](OPERATIONS.md)
- **Related cases.** For a new Standard case, Python considers up to 500 existing records matching its workflow and feed or source. It removes Local, Sealed and owner-only candidates before comparing titles. Up to three eligible suggestions may appear. Previously a restricted result could consume a suggestion slot before being removed.
- **Agent notes.** Guided reviews skip saved-note recall. Model reviews use only permitted notes, with scope and expiry checked before matching. Rust builds and searches the saved keyword index for eligible ASCII data. It also scores direct scans. Python handles full Unicode case folding, combines scores, applies pins and recency, and screens for conflicts. Ollama remains optional.
- **MCP communication.** The Python SDK and HTTPX handle sessions, DNS, TLS and JSON-RPC. The [transport](../hushcrew/integrations/connectors.py) checks the configured endpoint, the owner and response headers. The [reader](../hushcrew/integrations/mcp_stream.py) counts raw bytes before handing server-sent events to [Rust](../rust/recall/src/stream.rs) or the Python fallback. A partial event stays in its response buffer. A complete event goes to the SDK. Ordinary JSON replies use the SDK directly after the same transport checks. [Limits and failure handling](Model-Access.md#custom-mcp-upgrade)
- **MCP previews.** Python validates the server, selected resource and each part's URI and media type. Large multipart ASCII text goes to Rust to make a 12,000-character preview and check every part for a null character. No new tool, outbound request or automated action is enabled.

### Enable or remove local scoring

1. Install `requirements.txt` in the app’s Python environment. This includes the Rust-backed checkpoint encoder. The default scorer works without a local Rust compiler.
2. For native scoring, install a stable Rust toolchain with Cargo and your platform’s build tools. From the repository root run `python -m pip install ./rust/recall`. Restart the app and any active worker. Use the same environment for both.
3. Run `python start.py --runtime-info` to inspect the installed capabilities without opening a workspace. Local vector comparisons also require an authorized Ollama configuration.
4. To return to Python scoring, run `python -m pip uninstall hushcrew-recall` in the same environment and restart. No workspace migration is required.

The app requests uncompressed replies and stops reading beyond 16 MiB. The optional scorer accepts one query and up to 64 notes with 1–8,192 finite values per row. Missing rows, zero length, inconsistent dimensions, unsupported encoding, invalid data and timeouts cancel semantic ranking for that call. Hushcrew continues with local term matching. It never sends the query to a different model as a fallback. Scores are rounded to 12 decimal places before ranking. No vectors are saved by Hushcrew.

### Reproduce the measurements

Run `python -m tools.benchmark_runtime` in the native environment to compare local note matching, case titles, review deadlines, MCP stream decoding and preview processing against the portable implementation. It checks identical results before timing and reports medians of seven batches. These measurements exclude model requests and network latency. See [the measurement notes](../rust/recall/README.md#measurements) for sample inputs.

Run `python tests/benchmark_agent.py` from the repository root. It uses temporary synthetic data. Per-call timing is the median of five batches of ten calls on one Linux x86-64 host with Python 3.12 and a release build of the module.

| Operation | Comparison | Rust path | Local ratio |
| --- | ---: | ---: | ---: |
| Encode one 60-case checkpoint, about 1.1 MB | 7.328 ms with the previous standard JSON encoder | 2.087 ms with pydantic-core | 3.5× |
| Parse and score 64 notes of 768 dimensions | 23.982 ms with the portable Python scorer | 3.138 ms with hushcrew-recall | 7.6× |

These timings exclude encryption, disk access and model inference. They apply only to the measured operations. Re-run on target hardware before making a capacity estimate. The synthetic tests compare numerical results and ranking against a separate calculation.

From the repository root, run `cargo fmt --check`, `cargo test --locked` and `cargo clippy --locked --all-targets -- -Dwarnings`. At the project root, run the Python suite with and without the extension. Compare the results of both runs and check which platform-specific tests were skipped. The earlier 0.11.1 packages do not include these changes.

## Validation and limits

Run `python -m tools.evaluate_memory --check` to compare selectors and fail on unexpected results. The previous version matched 42 of 56 expected sets and the current version matched 56. The fixture repeats eight patterns across seven workflows. This measures a narrow set of retrieval rules. It does not establish general model accuracy, embedding quality or incident detection rates.

The added lifecycle checks repeat ten scenarios across seven workflows with keyword ranking and simulated similarity scores. All 140 matched, including 98 expected empty selections. The date checks use a fixed UTC boundary. [Integration tests](../tests/test_lineage.py) exercise actual encrypted saves, session restart, recovery and the provider request body with a simulated adapter. A real Ollama embedding comparison and representative human-scored cases remain open.

Run `python -m unittest discover -s tests` for backend regression tests. Website checks use `npm test` and `python tests/check_browser.py` with browser dependencies installed. Provider mocks exercise error paths without live customer data.

This is a local workspace. Remaining work includes live-provider evaluation, parallel worker recovery under load, hosted tenant isolation, validation with a real identity proxy, retention policies, external audit, billing reconciliation, deployment testing and a supervised pilot. Treat independent security assessment and production readiness as unverified.
