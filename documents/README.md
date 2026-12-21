# Hushcrew by RahaSec

**Web source guide · 21 December 2026**

[Source map](../README.md#source-map) · [Getting started](START-HERE.md) · [Help](HELP.md) · [API](API.md) · [Operations](OPERATIONS.md) · [Rust agent runtime](../rust/recall/README.md)

[Technical guide PDF from the previous layout](Hushcrew-Technical-Guide.pdf) · [Agent engine](Agent-Engine.md) · [Implementation plan PDF](Hushcrew-Implementation-Plan.pdf)

## Read this first

| Question | Where to go |
| --- | --- |
| What can I run today? | [Current agent engine](Agent-Engine.md), followed by sections 1–19 below. |
| What can leave my workspace? | [Model permissions, memory and MCP checks](Model-Access.md) |
| What changes are planned? | [Implementation order and ownership](Implementation-Plan.md) |
| How will prompt injection be handled? | [Current and planned trust controls](Prompt-Injection-Defense.md) |
| What must pass before a pilot? | [Verification, rollback and research](Verification-Plan.md) |

**Phase B and C controls passed local checks.** [Case protection and operator guide](Access-Controls.md) covers the three case levels, signed proxy, revocation, branch checklists, confirmations and Slack recovery. Live identity, provider and independent assessments remain open. [Back up before upgrading](Workspace-Access.md).

The web source adds numbered evidence, better recall, optional local embeddings, dependent follow-ups, scheduled reviews and an API allowance. Desktop 0.11.1 is an earlier packaged preview with the old firing policy. Stop its workers and use only the updated source for this workspace.

## Contents

1. [What Hushcrew does](#s1)
2. [Two clients, one review engine](#s2)
3. [Where the code lives](#s3)
4. [From alert to owner decision](#s4)
5. [A complete example](#s5)
6. [Automation controls](#s6)
7. [How the chief selects a team](#s7)
8. [What happens inside a run](#s8)
9. [Memory and feedback](#s9)
10. [Grading and replacement](#s10)
11. [Alerts and notifications](#s11)
12. [Tools, MCP and the marketplace](#s12)
13. [Monitoring and deadlines](#s13)
14. [Data and concurrency](#s14)
15. [Models, limits and privacy](#s15)
16. [Command and state contract](#s16)
17. [Backup and restore](#s17)
18. [Installation and diagnosis](#s18)
19. [Verification and release limits](#s19)

<a id="s1"></a>

## 1. What Hushcrew does

Hushcrew helps a small team turn a reported security event into a reviewable case. It records the source, assigns a specialist, obtains a second opinion and puts the unresolved decision in front of a named owner.

### A first shift

Start in Guided mode with a fictional record. Name the chief, finish the workspace brief and use Delegate to request a team review. Open the case to compare the brief with the peer’s opinion. Check Agent runs for the inputs, selected tools and request count.

| Responsibility | Hushcrew | Human owner |
| --- | --- | --- |
| Intake | Reads connected records and suppresses repeat IDs. | Selects approved sources and checks for gaps. |
| Review | Assigns eligible roles and prepares a handoff. | Verifies evidence and corrects mistakes. |
| Follow-up | Adds checks, calculates due dates and reports overdue work. | Acknowledges alerts and performs real follow-up. |
| Decisions | Records grades, sign-offs and evidence versions. | Approves lessons and accepts or rejects risk. |

### Where the product fits

Keep the existing alert source and on-call service active. Hushcrew sees only the data they supply. It cannot establish that an endpoint is healthy, make production changes, or confirm that an incident is resolved on its own.

> **Deployment boundary**<br>
> Each local vault has one owner and ten role profiles. Branches run separately. The owner can grant employees limited access to one item. Directory links cover local revocation only. The 45 proposed job titles are a catalogue idea.

**Source files**<br>
[README.md](../README.md) · [HELP.md](HELP.md) · [OPERATIONS.md](OPERATIONS.md)

<a id="s2"></a>

## 2. Two clients, one review engine

The source tree includes web and desktop clients that use common command handlers. The web branch has newer features than the packaged desktop preview. Choose one client per workspace. A separate, authorized worker can process records while the client is closed.

```mermaid
flowchart TD
    n0["Desktop · Qt"]
    n1["Engine · JSON pipes"]
    n2["Browser · local"]
    n3["Uvicorn · loopback"]
    n4["FastAPI commands"]
    n5["Review functions"]
    n6["Background worker"]
    n7["Encrypted workspace"]
    n8["Selected model"]
    n9["Read-only tools"]
    n0 --> n1
    n2 --> n3
    n1 --> n4
    n3 --> n4
    n4 --> n5
    n6 --> n5
    n5 --> n7
    n5 --> n8
    n5 --> n9
```

### Native desktop

Qt starts engine.py as a child. Newline-delimited JSON carries commands, results and progress over private process pipes. HTTPX invokes FastAPI in memory through ASGI. Normal desktop operation needs no web server. Optional account consent temporarily opens a loopback callback.

### Local web client

Uvicorn serves the application on 127.0.0.1, using port 8741 by default. JavaScript renders the views. TypeScript supplies the chief’s shift panel. The owner uses a session and workspace revision. Each local employee session is bound to one assignment. Run `python start.py --web` from a prepared Python 3.12 environment.

> **Separate lifetimes**<br>
> Locking the owner interface ends employee sessions. Read-only codes remain valid until revoked or expired. A separately authorized monitoring process can retain the workspace key and continue reviewing.

**Source files**<br>
[start.py](../start.py) · [desktop.py](../desktop.py) · [engine.py](../engine.py) · [app.py](../hushcrew/web/app.py) · [watch.py](../watch.py) · [vault.py](../hushcrew/core/vault.py)

<a id="s3"></a>

## 3. Where the code lives

The table maps a change request to its first implementation file. The desktop and web interfaces share business logic but render their own views.

| Change area | Main files | Responsibility |
| --- | --- | --- |
| Startup | start.py, desktop.py, engine.py | Resolve workspace, lock the client and exchange commands with the engine. |
| Native UI | pages.py, widgets.py, ocean.py, models.py | Qt views, reusable controls and character rendering. Model providers live in providers.py. |
| Web UI | static/app.js, team.js, harbor.js, glass.js, shift.ts | Screen navigation, chat, monitoring controls and the chief’s queue. |
| Commands | app.py, domain.py, bridge.py | Validate requests, create cases, manage role appointments and handle chief chat. |
| Review | planning.py, runtime.py, memory.py, lineage.py | Compute next steps, assemble prompts, select tools and recall notes. |
| Intelligence | intelligence.py, providers.py, academy.py | Compare cases, check references, connect models and manage reviewed guidance. |
| Integrations | alerts.py, connectors.py, handbook.py | Read exported alerts, browse MCP resources and run the bundled checklist. |
| Operations | watch.py, notifications.py, signin.py | Queue work, supervise retries, send optional Slack summaries and resume on Windows. |
| Persistence | vault.py, recovery.py | Encode state with Rust via pydantic-core. Encrypt and restore offline copies. |
| Native processing | [rust/recall](../rust/recall/README.md) | Compare approved text, score Ollama embeddings, sort deadlines, assemble MCP events and limit text previews. |

### Runtime choices

The packaged desktop installer provisions a private Python runtime. The distributed requirements pin FastAPI, Uvicorn, HTTPX, cryptography, PyJWT and the MCP SDK. The native runtime adds Qt bindings and Windows integration where applicable. The packaged clients use compiled JavaScript without a Node service.

**Source files**<br>
[distribution/build.py](../distribution/build.py) · [package.json](../package.json) · [requirements.txt](../requirements.txt) · [desktop-requirements.txt](../desktop-requirements.txt)

<a id="s4"></a>

## 4. From alert to owner decision

The worker processes connected feeds. Manual cases enter at assignment. Both paths preserve the outputs of individual reviewers so the owner can compare them with the original record.

```mermaid
flowchart TD
    n0["JSON exports"]
    n1["Normalize and deduplicate"]
    n2["PagerDuty"]
    n3["Encrypted queue"]
    n4["Assign specialist"]
    n5["Manual case"]
    n6["Brief and peer review"]
    n7["Chief handoff"]
    n8["Owner decision"]
    n9["Verified"]
    n10["Risk accepted"]
    n11["More work"]
    n0 --> n1
    n2 --> n1
    n1 --> n3
    n3 --> n4
    n5 --> n4
    n4 --> n6
    n6 --> n7
    n7 --> n8
    n8 --> n9
    n8 --> n10
    n8 --> n11
```

### Related cases and owner decisions

The current web source can suggest up to three cases with similar titles in the same workflow and matching feed or source. These links do not merge cases or carry over approvals.

Acknowledge records who took responsibility for a feed alert. Grade evaluates an individual contribution. Sign-off records the disposition and the evidence behind it. Acknowledgment alone leaves the case open.

> **Evidence boundary**<br>
> A source reporting “resolved” cannot close a Hushcrew case. The owner must record the final decision.

**Source files**<br>
[alerts.py](../hushcrew/integrations/alerts.py) · [watch.py](../watch.py) · [app.py](../hushcrew/web/app.py) · [domain.py](../hushcrew/core/domain.py)

<a id="s5"></a>

## 5. A complete example

Imagine that a billing audit export is late. This is a fictional test record. The missing delivery receipt creates uncertainty about timing and does not establish a security incident.

### 1   Supply the record

Choose Guided mode. In Integrations, connect Custom app and copy the displayed folder path. Save the JSON below in that folder using a temporary filename, then rename it to billing-42.json. Choose Start monitoring.

```json
{
  "id": "billing-42",
  "title": "Audit export delayed",
  "priority": "High",
  "summary": "No receipt for the approved reporting window."
}
```

### 2   Check the result

| Expected observation | Why it matters |
| --- | --- |
| One case, even after a repeated file | The custom app ID identifies this event. Use a fresh ID for a distinct event. |
| L2 reviewer and a different peer role | High priority sets the default specialist. A second role checks the draft. |
| Two owner checks | Confirm the source and time window, then compare reviews and record a decision. |
| One-hour acknowledgment target | The timer starts at queue receipt. The High priority follow-up date is the next UTC day. |

### 3   Make the human decision

Acknowledge the case. Ask the report owner for a dated receipt. Grade the draft and peer opinion against the source. If proof is missing, record Needs work. Once the evidence is available, update the case, request review as needed and record the final disposition.

**Source files**<br>
[alerts.py](../hushcrew/integrations/alerts.py) · [planning.py](../hushcrew/agents/planning.py) · [watch.py](../watch.py) · [examples/send_alert.py](../examples/send_alert.py)

<a id="s6"></a>

## 6. Automation controls

Review settings determine which steps run after assignment. A background worker can continue while the client is closed.

| Control | Applies to | Result |
| --- | --- | --- |
| Auto-review | New manual cases | Runs the brief, peer check and chief handoff unless the owner opts out. |
| Continuous review | Newly enrolled manual cases and delegations | Enables auto-review, creates versioned owner checks and revisits qualifying updates. |
| Background monitoring | Connected sources and eligible retry jobs | Continues after lock or close on an awake host, with permission to keep the key in memory. |
| Schedule one review | Unstarted, manually assigned case | Requires active monitoring. Schedule within 90 days or cancel before execution. |

### Enrollment rules

Select Settings → Enable continuous review. The app creates an enrollment ID. New owner cases inherit it unless auto is false. Existing cases stay outside the enrollment. Delegation can request a team review even with ordinary auto-review off.

After grading the latest brief, adding evidence increments the version. An enrolled case gets another pair of checks and a fresh review. The first material error on the current brief can trigger one correction per version. Another error on that version waits for the owner.

### How to stop work

Turning off continuous review revokes its enrollment and disables automatic review for new manual cases. Re-enabling creates a new enrollment. Model changes, restore and manual reassignment can also end eligibility. Feed authorizations have separate controls.

> **Two stop controls**<br>
> To stop unattended work, choose Integrations → Stop monitoring and stop any separately managed service. Disconnect local sources too if you want foreground checks to stop.

**Source files**<br>
[bridge.py](../hushcrew/agents/bridge.py) · [app.py](../hushcrew/web/app.py) · [watch.py](../watch.py) · [planning.py](../hushcrew/agents/planning.py)

<a id="s7"></a>

## 7. How the chief selects a team

A role defines a job and the allowed tools. An appointment is one named agent filling that role. The first setup creates the chief. Assignment hires an eligible specialist if the role is vacant.

| Workflow | Eligible roles in default order |
| --- | --- |
| Alert review | SOC analyst L1, SOC analyst L2, incident lead L3 |
| Incident handoff | Incident lead L3, SOC analyst L2, SOC analyst L1 |
| Access review | Access reviewer, governance analyst |
| Report follow-up | Evidence reviewer, assurance lead |
| Fix verification | Assurance lead, evidence reviewer, blue team lead |
| AI security | AI security specialist, governance analyst |
| Control review | Blue team lead, governance analyst, access reviewer |

### The selection rule

Local routing clamps each active score to the range −5 through +3, then subtracts the role’s zero-based position in the workflow. A vacant role starts at zero before that subtraction. The highest rank wins, with list order breaking ties.

An access reviewer with score −2 ranks below a governance analyst with score 0, whose rank is −1. For feed alerts, High selects L2 and Urgent selects L3. Manual cases use local routing. The owner can select a different eligible role. Assignment uses no model request.

### Who checks the specialist?

The peer must use a different eligible role. The highest-scoring alternative normally wins, counting a vacancy as zero. Urgent alerts prefer L2 when eligible. Both roles can share a model and data, so their agreement still needs evidence.

**Source files**<br>
[domain.py](../hushcrew/core/domain.py) · [app.py](../hushcrew/web/app.py) · [memory.py](../hushcrew/agents/memory.py) · [bridge.py](../hushcrew/agents/bridge.py)

<a id="s8"></a>

## 8. What happens inside a run

One case can produce multiple runs. Each captures a specific task, its author and the policy version used. An assignment, a draft and a peer opinion are separate records.

```mermaid
flowchart TD
    n0["Role and persona"]
    n1["Build run context"]
    n2["Evidence and plan"]
    n3["Scoped memory"]
    n4["Allowed tools"]
    n5["Guided template"]
    n6["Connected model"]
    n7["Record run and output"]
    n0 --> n1
    n2 --> n1
    n3 --> n1
    n1 --> n4
    n4 --> n5
    n4 --> n6
    n5 --> n7
    n6 --> n7
```

### What the model sees

The runtime combines defensive rules, role duties, review focus, format, voice and the current task. It supplies the source, case notes, owner, plan, working context and approved guidance separately. The independent reviewer gets the current source, a fixed one-step plan and permitted record or date reads. It receives no draft, profile, private memory or earlier feedback. The chief receives both saved reviews. [How verification works](Agent-Engine.md#independent-team-review)

For model briefs, peer checks, handoffs and case answers, each [E1]-style label references a 360-character passage. Unknown passage numbers block the draft. Accepted runs store cited extracts and an evidence hash. A matching label can still support the wrong claim. Review the original text.

### What the application controls

The server limits each step to [fixed reads](Agent-Engine.md#case-read-permissions) allowed for that role and enabled by the owner. A to-do plan can read only record details and open tasks through tools. Names and personal instructions travel as context. The runtime checks the evidence revision, role, model and permissions again before using results.

> **Inspect the record**<br>
> Agent runs shows stage, author, provider, model, tool activity and status. A completed run means text was produced. It does not prove the text is correct.

**Source files**<br>
[runtime.py](../hushcrew/agents/runtime.py) · [memory.py](../hushcrew/agents/memory.py) · [app.py](../hushcrew/web/app.py) · [providers.py](../hushcrew/integrations/providers.py)

<a id="s9"></a>

## 9. Memory and feedback

Knowledge stays in the encrypted workspace. The application selects a small portion for each run. Feedback changes future context and assignment scores. It does not train or update model weights.

| Layer | Scope and limits | Use |
| --- | --- | --- |
| Working context | Per appointment and case. Last 8 entries, up to 800 characters each. | Keeps recent discussion, work and feedback in view. |
| Older excerpts | Up to five kinds per case, 180 characters each. | Keeps one short extract per kind as older entries leave the window. |
| Owner notes | Up to 600 characters per note. At most 4 recalled. | Records reviewed guidance with scope, optional expiry, source and pin. |
| Chief chat | Last 50 turns stored per chief. Only recent chat turns from this connection can enter a prompt, up to six. | Answers questions with a queue summary and preferences. |
| Persona | SOUL.md and USER.md fields, up to 1,400 characters each. | Stores tone and audience preferences as data. |
| Procedures | Match appointment, workflow and task type. | Reuses human-approved instructions and traces their effects. |

### How recall works

The [saved-note index](Agent-Engine.md#what-the-index-stores) speeds up repeated searches inside the encrypted vault. Each search filters current access, evidence version, expiry and workflow first. It ranks pins, similarity, workflow specificity and recency. Local Ollama embeddings are optional via `HUSHCREW_LOCAL_EMBEDDINGS`. If unavailable, matching uses related terms. Simple conflict rules withhold some contradictory guidance. Check the source when instructions disagree.

The one-line web installer includes the Rust scorer on [supported platforms](../rust/recall/README.md). For a source checkout, run `python -m pip install ./rust/recall` with Rust and Cargo installed. Restart the app. Python still filters eligible notes before the local request. See the [agent engine](Agent-Engine.md) for timings and limits.

### How to change a memory

Open the agent’s **Memory** view to add, edit or remove a note or clear working context. When evidence changes, use **Review note** to check the source before approving a revision. A case-linked note requires that agent’s participation. Past outputs, logs and existing recovery copies can still contain earlier information. [How source tracking works](Agent-Engine.md#which-replies-can-be-reused) explains which excerpts are removed. Restored notes stay paused until the owner reviews them in **Settings → Recovery**.

> **Data handling**<br>
> Context sent to a connected model may include selected memory and case content. Use sanitized records and choose a provider approved for the data.

**Source files**<br>
[memory.py](../hushcrew/agents/memory.py) · [bridge.py](../hushcrew/agents/bridge.py) · [academy.py](../hushcrew/agents/academy.py) · [domain.py](../hushcrew/core/domain.py)

<a id="s10"></a>

## 10. Grading and replacement

**Phase A.** Grades never fire an agent or transfer a case. The legacy strike count is frozen. Previously retired appointments remain in history.

Each grade belongs to one authored item. The owner can grade work, agent assignment decisions, peer opinions and messages. An owner override is excluded from agent scoring.

```mermaid
flowchart TD
    n0["Owner grade"]
    n1["Update score"]
    n2["Eligible suggestion"]
    n3["Future assignments"]
    n4["Owner chooses replacement"]
    n5["Human reviews rule"]
    n6["New agent inherits open cases"]
    n7["Approve or reject"]
    n0 --> n1
    n0 --> n2
    n1 --> n3
    n2 --> n5
    n4 --> n6
    n5 --> n7
```

| Grade | Score | Consequence |
| --- | --- | --- |
| Correct | +2 | A correct specialist draft moves an open case to Ready. |
| Good escalation | +1 | Rewards the escalation. A graded brief still needs follow-up. |
| Blocked | 0 | Leaves the score unchanged and proposes no procedure. |
| Material error | −2 | Records the correction. The appointment stays active. |

### How the learning loop stays reviewable

A qualifying grade can generate a pending procedure. The owner can edit, approve or reject it. A delegated learning approver can approve the exact proposal or reject it. Approval archives the previous active version for that scope. An error on a run using an active procedure pauses it. With curation enabled, an unpinned active procedure unused for 30 days can be archived on a later write.

> **Job retries and staffing**<br>
> Three unsuccessful worker attempts hold the job. The owner can inspect it and resume. A manual replacement carries over the remaining role budget. Personal lessons stay with the original agent.

**Source files**<br>
[domain.py](../hushcrew/core/domain.py) · [academy.py](../hushcrew/agents/academy.py) · [memory.py](../hushcrew/agents/memory.py)

<a id="s11"></a>

## 11. Alerts and notifications

Hushcrew reads exported files and optionally polls one PagerDuty service. Local feeds use separate folders under the workspace. Protect the original exports because those files remain plaintext.

| Source | Contract | Identity and behavior |
| --- | --- | --- |
| Custom app | JSON object. ID up to 100 characters, title 130 and summary 3,000. | Feed plus ID. Priority defaults to Normal. |
| Grafana and Alertmanager | Saved JSON envelope with 1–50 entries. A firing record needs a fingerprint, startsAt, alertname and summary or description. | Feed plus fingerprint and start time. Resolved entries are skipped. |
| PagerDuty | Read-only key, US or EU region and one service ID. Polls triggered and acknowledged incidents. | Region, service and incident ID. Up to 5 pages of 100. High urgency maps to Urgent. |

### Local intake

Write one complete file and rename it to end in .json. The local file limit is 65,536 bytes. Grafana and Alertmanager map critical to Urgent, warning or high to High, info to Low and other severities to Normal. Duplicate IDs suppress repeats. They do not update an existing case.

### Outbound Slack notices

Connect an approved incoming webhook in Integrations. Monitoring sends case numbers and status labels for qualifying future feed cases. Urgent, overdue or held events qualify. Sample cases, titles, evidence and customer names are excluded from the generated message.

> **Delivery semantics**<br>
> Each batch holds up to 20 updates from eligible Standard cases. Four rate limits hold delivery. Check unconfirmed batches in Slack before allowing a retry. A mistaken retry can duplicate a message. Maintain independent paging.

**Source files**<br>
[alerts.py](../hushcrew/integrations/alerts.py) · [watch.py](../watch.py) · [notifications.py](../hushcrew/integrations/notifications.py)

<a id="s12"></a>

## 12. Tools, MCP and the marketplace

Model Context Protocol (MCP) connects the workspace to reference material. The bundled handbook and an external resource server have different execution paths.

```mermaid
flowchart TD
    n0["Owner selects resource"]
    n1["External MCP server"]
    n2["Role grants checklist"]
    n3["Bundled handbook"]
    n4["Read listed text"]
    n5["Workflow checklist"]
    n6["Owner attaches context"]
    n7["Review context"]
    n0 --> n1
    n2 --> n3
    n1 --> n4
    n3 --> n5
    n4 --> n6
    n5 --> n7
    n6 --> n7
```

### Available review tools

| Tool ID | What it returns |
| --- | --- |
| record / tasks | Record metadata and word count, or up to 10 open follow-ups by due date. |
| dates / history | Up to 16 distinct date-shaped strings, or the last 4 sign-offs. |
| capacity | Qualified roles, vacancies, scores and open assignment counts. |
| checklist | A workflow checklist from the local handbook process. Only the workflow name is passed. |

### Remote resources and extensions

External MCP uses public HTTPS or explicit loopback ports above 1023. [Reconnect older servers](Model-Access.md#custom-mcp-upgrade). Hushcrew checks reported versions, resource metadata and response URIs. The HTTP client accepts JSON replies and server-sent events. Each event stream has its own buffer. The response bodies in one browse session share a 2 MiB limit. It previews up to 12,000 characters. Verify the text before attaching it. External tools stay display-only.

Skills add review guidance. Shipped plugins provide views such as workload or the decision register. Installing a handbook does not grant every role the checklist. Enable it in the role policy.

**Source files**<br>
[runtime.py](../hushcrew/agents/runtime.py) · [connectors.py](../hushcrew/integrations/connectors.py) · [handbook.py](../hushcrew/integrations/handbook.py) · [memory.py](../hushcrew/agents/memory.py) · [academy.py](../hushcrew/agents/academy.py)

<a id="s13"></a>

## 13. Monitoring and deadlines

The worker scans authorized sources, admits new items to an encrypted queue and dispatches eligible jobs by acknowledgment deadline. A background cycle can start up to ten jobs and releases its writer lock between them. Scheduled jobs and retries can run even when the incoming queue is empty. The [deadline code](../rust/recall/src/schedule.rs) gets only timestamps and target minutes. Python checks each job’s authorization before it runs.

| Priority | Acknowledgment target | Owner follow-up date |
| --- | --- | --- |
| Urgent | 15 minutes | Today in UTC |
| High | 1 hour | Next UTC day |
| Normal | 4 hours | In 3 days |
| Low | 24 hours | In 7 days |

### Two clocks

For background jobs, the acknowledgment clock starts at queue receipt. Foreground folder intake uses case creation. Task due dates are calendar dates calculated at planning time. A queued event can cross its target before assignment. The dashboard shows overdue queued items and the age of the oldest waiting item.

### Scheduling and retry

One-time reviews bind to the monitoring session, evidence version, reviewer and connection. Monitoring records overdue tasks and expired risk acceptances in Activity. Follow-ups can depend on an earlier task. Complete the prerequisite first and reopen in reverse order.

The normal gap between cycles is 30 seconds. A long model call can extend it. The queue admits up to 500 new records. Suspended items occupy capacity. At capacity, retain original files and reconcile against the source. Polling open incidents can miss short-lived events between checks.

The worker records each attempt before review, uses a 90-second attempt timeout and normally waits about one and two minutes before the second and third attempts. A later cycle can start a retry only when the source or enrollment, evidence version, reviewer and other eligibility checks still match.

> **Recovery example**<br>
> If the brief and peer check succeeded but the handoff failed, resuming reuses those two records. After three unsuccessful attempts, the owner must inspect the held review.

**Source files**<br>
[watch.py](../watch.py) · [alerts.py](../hushcrew/integrations/alerts.py) · [notifications.py](../hushcrew/integrations/notifications.py)

<a id="s14"></a>

## 14. Data and concurrency

Each branch and department gets its own encrypted vault. Launch with `python start.py --web --branch east --department soc --port 8742`. Use distinct ports and passphrases. [Setup and access controls](Workspace-Access.md).

```mermaid
flowchart TD
    n0["Client command"]
    n1["Writer lock"]
    n2["Worker checkpoint"]
    n3["Check current revision"]
    n4["Stale request"]
    n5["Seal next revision"]
    n6["Refresh and retry"]
    n7["SQLite commit"]
    n0 --> n1
    n2 --> n1
    n1 --> n3
    n3 --> n4
    n3 --> n5
    n4 --> n6
    n5 --> n7
```

| Collection | Key relationship |
| --- | --- |
| Agents and policies | Agent ID identifies one appointment. Role policy holds the version, format and granted tools. |
| Cases | Each case points to its agent. A peer opinion and chief handoff reference the draft ID they checked. |
| Runs and learning | Runs refer to cases and appointments. Approved procedures link back to graded source items. |
| Private settings | Provider connections, monitoring authorization, queued records and Slack settings stay out of the normal public state. |

### Persistence boundary

The vault derives a 32-byte key with scrypt using a 16-byte salt, N = 65,536, r = 8 and p = 1. Each save seals a new JSON snapshot with AES-GCM and a fresh 12-byte nonce. SQLite checks the vault identity and revision. Read-only review copies use a separate encrypted table. Full-document writes make storage and latency sensitive to case history size.

> **Outside the vault**<br>
> Health counters, source exports and process lock files live separately. Keep the workspace on a local disk under a trusted OS account.

**Source files**<br>
[members.py](../hushcrew/access/members.py) · [boundaries.py](../hushcrew/access/boundaries.py) · [vault.py](../hushcrew/core/vault.py) · [start.py](../start.py) · [app.py](../hushcrew/web/app.py) · [engine.py](../engine.py) · [watch.py](../watch.py)

<a id="s15"></a>

## 15. Models, limits and privacy

Choose a model connection during setup or in Settings. A per-agent model override can replace the default for the selected provider. Changing the model can pause feeds and end continuous enrollment. Recheck both afterward.

| Mode | Execution | What to check |
| --- | --- | --- |
| Guided | Local templates, no model requests. | Good for training and testing. Text follows fixed rules. |
| Ollama | Local HTTP model catalog and chat on port 11434. | Install and start a local model. The app excludes remote-host and cloud entries. |
| OpenAI API | Connected model selected using an API key. | Verify the model, billing and permission to send the case context. |
| ChatGPT plan | Browser consent and eligible account access. | Availability depends on the account and provider. A subscription does not guarantee model access. |

### Model access and budget

Choose **Settings → Model access** to limit tasks to Ollama or disable generation. Each task defaults to the selected provider. Changing case or memory access pauses sources and automation. [Resume instructions](Model-Access.md#resume-work-safely).

The initial limits are 100 model requests per workspace and 40 per role per UTC month. Requests are reserved and saved before inference. Failed attempts can consume the limit. Reported tokens are tracked separately. The optional API allowance reserves fixed US cents per attempt. For example, 100 cents with a 5-cent reservation permits 20 attempts under this control. This is an internal estimate. Invoice amounts may differ.

A normal connected team review uses up to three requests for draft, peer assessment and handoff. The monitoring worker checks the remaining stages against workspace, role and API budgets before starting an attempt. Direct owner requests still check limits per call. Check all limits before resuming. Task suggestions can consume an additional request. Routing and read selection run locally.

> **What may leave the device**<br>
> A selected cloud provider can receive the workspace profile, case notes, reviewer preferences, recalled notes, selected tool results and earlier drafts. Keep sensitive material out of unapproved connections.

**Source files**<br>
[model_policy.py](../hushcrew/access/model_policy.py) · [providers.py](../hushcrew/integrations/providers.py) · [runtime.py](../hushcrew/agents/runtime.py) · [app.py](../hushcrew/web/app.py) · [domain.py](../hushcrew/core/domain.py)

<a id="s16"></a>

## 16. Command and state contract

The web app separates owner sessions from employee assignments. The web interface uses JSON over loopback. The native engine forwards an action and data object to the same application through an in-process transport.

| Operation | Contract |
| --- | --- |
| GET /api/state | Returns locked status, a filtered employee task or the owner dashboard with revision and plans. |
| GET /api/live | Owner only. Returns the current in-process stage. Worker health and case status are separate. |
| POST /api/unlock | Creates or opens the local workspace. The passphrase must contain 10 to 512 characters. A recovery import requires a new workspace. |
| POST /api/create | Takes a title, workflow group, priority, owner, source, notes and review options. Returns the case ID and updated state. |
| POST /api/protectCase | Confirms a stricter level for a case and dependent records. |
| POST /api/exportCase | Returns selected evidence only after fresh access and version checks. |
| POST /api/continuous | Uses a boolean enabled value. Enrollment applies to future owner cases. |
| POST /api/background | Starts or stops monitoring. Starting requires a connected source or continuous review. |
| POST /api/scheduleReview | Supply case id and at in Unix seconds or cancel set to true. Requires the current revision. |
| POST /api/requestLink | The branch owner suspends access and issues a request for the private owner. |
| POST /api/approveLink | The private owner binds the account to a directory person. |
| POST /api/revokePerson | Blocks all approved links for one person on this installation. |
| POST /api/restrictSharing | Permanently blocks case codes and employee delegation for this case. |
| POST /api/memberEnroll | Redeem one invitation. The employee session gives access to a single assignment. |
| POST /api/inspectReview | A valid code returns five evidence fields plus recipient label and expiry. It grants no session. |
| POST /api/lock | Clears the owner and employee sessions. The background worker has its own authorization. |

### Writing changes

For ordinary owner changes, send the current rev. Employee decisions require a valid grant for an unchanged task. Preserve the local origin, application header and JSON content type. The request boundary limits the declared body to 150,000 bytes. See [API.md](API.md) for each command. A task can also specify a prerequisite ID in `requires`. The limits action accepts an optional `allocation` with enabled, cents and perCall.

If another process has advanced the revision, reload and recheck the intended change. A model request may have committed a reservation or draft already. Inspect the case and runs before repeating an operation.

> **Integration choice**<br>
> Use a supported alert export or the PagerDuty connector for intake. Sensitive commands require an exact one-use confirmation within 90 seconds. See the internal contract for details.

**Source files**<br>
[API.md](API.md) · [app.py](../hushcrew/web/app.py) · [engine.py](../engine.py) · [domain.py](../hushcrew/core/domain.py)

<a id="s17"></a>

## 17. Backup and restore

Use Settings → Create recovery copy before upgrading. Copy the verified .hcrew file to protected storage on a different device. Keep the original passphrase separately. A local copy cannot protect against loss of the entire disk.

```mermaid
flowchart TD
    n0["Manual copy"]
    n1["Offline snapshot"]
    n2["First daily worker cycle"]
    n3["Encrypt and verify"]
    n4["Protected copy"]
    n5["Empty workspace"]
    n6["Guided mode"]
    n7["Verify and reconnect"]
    n0 --> n1
    n2 --> n1
    n1 --> n3
    n3 --> n4
    n4 --> n5
    n5 --> n6
    n6 --> n7
```

### What comes back

Cases, agents, notes, rules, usage and queues survive. Recovery preserves decision history and removes directory links, employee accounts, invitations, service credentials, review grants, schedules and monitoring permissions. The restored vault starts in Guided mode. Use the same branch and department. Older unscoped exports restore only into the private location.

### Restore drill

Stop the original worker. Place a copy named restore.hcrew in an empty workspace folder. Start Hushcrew and enter the original passphrase twice. Compare case numbers, notes and queue counts. Reconnect the original source and model. Reconcile missing events. In Settings choose Approve matching queued records. Resume on one host only.

> **Retention**<br>
> Monitoring attempts one daily copy per UTC day and keeps up to seven for that vault. Manual copies remain until removed. The recovery file limit is 256 MiB.

**Source files**<br>
[recovery.py](../hushcrew/core/recovery.py) · [vault.py](../hushcrew/core/vault.py) · [signin.py](../hushcrew/operations/signin.py) · [OPERATIONS.md](OPERATIONS.md)

<a id="s18"></a>

## 18. Installation and diagnosis

Install requirements.txt in a Python 3.12 virtual environment. Stop old workers, exit clients and back up before upgrading. Run `python start.py --web`. Confirm the one-way upgrade at login. Older packages cannot open this vault. See [the upgrade guide](Workspace-Access.md).

| Platform | Installation and restart |
| --- | --- |
| Windows | Run the Setup.exe as the current user. Optional sign-in restart stores a Windows account-protected key copy and a Startup shortcut. It starts after login. |
| macOS | Extract the complete package and run Install hushcrew.command. Restart monitoring manually after a reboot. |
| Linux | Use the Debian package or install.sh from the extracted archive. The supplied systemd example is a separate administrator-managed option. |

### Health checks

Run the following in the matching source environment under the workspace account. The default workspace is .hushcrew in the home directory. HUSHCREW_DIR overrides it. The application can also reopen an older .wardline workspace.

```sh
python watch.py --health
python watch.py --health --metrics /path/to/collector/hushcrew.prom
```

| Symptom | Check first |
| --- | --- |
| Stale or Offline | Verify power and worker status. Heartbeats older than 125 seconds are stale. Stop and restart monitoring if necessary. |
| Held review | Inspect the last completed stage, model connection, both caps and current evidence. Resume only after the cause is resolved. |
| Missing alert | Check the source binding, ID, JSON format, queue capacity and upstream record. A repeat ID does not create another case. |
| Slack held | Check the approved destination and retry held updates. Use independent paging during outages. |
| Backup failed | Inspect free disk space, file size and folder permissions. Verify a new copy and perform a restore drill. |

**Source files**<br>
[INSTALL.md](../INSTALL.md) · [START-HERE.md](START-HERE.md) · [OPERATIONS.md](OPERATIONS.md) · [distribution/hushcrew-watch.service](../distribution/hushcrew-watch.service)

<a id="s19"></a>

## 19. Verification and release limits

The Linux workflows run the suite with and without the Rust extension. The [MCP tests](../tests/test_mcp_stream.py) cover fragmented events, invalid encoding, incomplete replies, closing a stream, and the byte limit across requests. Scheduling tests cover stable ties, permission changes, legacy time formats and stopping between due jobs. Browser, TypeScript, four-server sharing, signed test identities and desktop pipe tests passed. Memory matched 56 expected sets. A rehearsal restored 60 distinct alerts with 10 duplicates suppressed. Live model accuracy remains unmeasured.

### Historical desktop checks

Version 0.11.0 was checked on hosted Windows Server 2022, macOS 15 and Ubuntu 24.04 runners. These checks covered scripted installation, the backend suite, an offscreen native workflow and a synthetic review and recovery exercise.

| Environment | Recorded result |
| --- | --- |
| Windows | 72 tests passed, including the temporary Windows key protection and shortcut test. |
| macOS and Ubuntu | 71 passed on each. One Windows-only test skipped on each. |
| Offline rehearsal | Each job processed 60 unique events plus 10 duplicates. The test compared restored case records with the originals. |

### Repeat the checks

From the repository root, with the desktop dependencies installed, run these commands. The rehearsal uses temporary workspaces and Guided mode. It bypasses normal poll delays and cannot predict a live provider’s response time.

```sh
python -m unittest discover -s tests
python tests/check_native.py
python tests/rehearse.py
```

### Release evidence

The [historical desktop run](https://github.com/GonchiJoshnaVardhanReddy/hushcrew/actions/runs/49169163254) covers the [older desktop revision](https://github.com/GonchiJoshnaVardhanReddy/hushcrew/tree/521c32caa9900c8fd8301a0e1ea0bdf6fbbb8170) only. A passing job does not establish continuous availability, accuracy of live model judgments or end-to-end delivery to a real on-call team.

> **Before handling customer incidents**<br>
> Validate connectors and models with authorized staging data. Rehearse missed-event reconciliation, recovery time and peak load. Arrange independent review and signed distribution. Local-only accounts, whole-document writes and lack of high availability remain material design limits.

**Source files**<br>
[tests/test_members.py](../tests/test_members.py) · [tests/test_watch.py](../tests/test_watch.py) · [tests/rehearse.py](../tests/rehearse.py) · [distribution/accept.py](../distribution/accept.py)
