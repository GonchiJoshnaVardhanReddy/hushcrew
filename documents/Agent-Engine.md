# Hushcrew agent engine

**Current web source · [a9be70c](https://github.com/GonchiJoshnaVardhanReddy/hushcrew/tree/a9be70c43b637ccb8d0b67557ef636495f4a25f0) · 15 December 2026**

[Current technical guide](README.md) · [Next implementation stages](Implementation-Plan.md) · [Proposed defenses](Prompt-Injection-Defense.md) · [Proposed tests](Verification-Plan.md)

### Current behavior and planned changes

| Area | Current web branch | Planned change |
| --- | --- | --- |
| Roles | Ten defined roles and seven workflows in one local workspace | Separate authorized scopes. Keep proposed job titles distinct from executable roles. |
| Grading | A third material error confirmed by the owner replaces the appointment and transfers open work | Keep grades and historical records. Hold firing and automatic transfers. |
| Verification | Peer sees the draft. Reference validation checks labels. | Check original sources independently before comparing conclusions. |
| Tool use | Role-specific local reads and selected MCP text resources | Enforce a separate application decision for each authorized data flow. |
| Feedback | Pending procedures can be approved by the owner | Compare proposed changes on held-out cases before approval. |

The plans have not changed the deployed behavior. A failed review job is held after three attempts. This retry policy is separate from agent grades.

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
  H --> I[Second opinion and chief handoff]
  I --> J[Owner decision]
  J --> K[Follow-up tasks]
  J --> L[Owner-approved lessons]
  L --> F
```

This is a typical review path. The owner can request individual steps. The scheduler starts one eligible review. It does not grant permission to close an incident, accept risk or change external systems.

## Run and try it

From the extracted source directory, use a Python 3.12 virtual environment. Run `python -m pip install -r requirements.txt` and then `python start.py --web`. Open [the workspace](http://127.0.0.1:8741/). The offline HTML preview only simulates actions.

1. Create a manual case with fictional evidence. Assign it and start monitoring. Before work starts, schedule a first review within 90 days. Keep the service running and monitoring enabled. You can cancel before execution. Changing the monitoring session, provider binding, assignment or evidence can invalidate a queued review.
2. Inspect Agent runs. Model-generated briefs, second opinions, handoffs and case answers are asked to cite labels such as `[E1]`. Each label points to a 360-character section of the evidence for that run. The run stores the evidence hash and cited extracts. Missing or unknown labels are flagged. Read each cited passage to confirm the claim actually follows from it.
3. Add a follow-up named “Collect owner confirmation” and make “Record decision” depend on it. The second cannot be completed first. Reopen in reverse order. Monitoring records overdue tasks and expired risk acceptances in Activity using UTC dates. Similar titles in the same source and workflow can produce related-case suggestions. Cases remain separate.
4. In the limits dialog, optionally reserve a fixed number of US cents per API attempt. A 100-cent monthly allowance at 5 cents per attempt permits 20 such reservations. Provider invoices depend on actual usage. This control does not reconcile invoices or cap charges outside Hushcrew.

## How memory works

Each agent keeps eight recent entries per case. Older entries become short extracts of up to 180 characters, one per kind for up to five kinds. Clearing the case context removes that digest too. Keep lasting instructions in approved lessons. These are separate from the working window.

Recall excludes expired and out-of-scope lessons. It ranks eligible guidance using pins, workflow scope and related terms, selecting up to four. A rule checks selected notes for some contradictory wording and day counts. Suspected conflicts are withheld for review. The check can miss a conflict or flag compatible guidance.

For optional semantic recall, choose Ollama and set `HUSHCREW_LOCAL_EMBEDDINGS` to the exact installed embedding model name before launching. In PowerShell use `$env:HUSHCREW_LOCAL_EMBEDDINGS = "your-installed-model:tag"`. In bash use `export HUSHCREW_LOCAL_EMBEDDINGS="your-installed-model:tag"`. Restart the web service. Local Ollama receives a query with up to 1,200 characters of case notes and up to 64 eligible recent lessons. Vectors are computed on demand. If unavailable, retrieval falls back to related terms. Check the recall method in the run. Unset the variable to disable this option.

## Validation and limits

Run `python evaluate_memory.py` to compare selectors. The previous version matched 42 of 56 expected sets and the current version matched 56. The fixture repeats eight patterns across seven workflows. This measures a narrow set of retrieval rules. It does not establish general model accuracy, embedding quality or incident detection rates.

Run `python -m unittest discover -s tests` for backend regression tests. Website checks use `npm test` and `python tests/check_browser.py` with browser dependencies installed. Provider mocks exercise error paths without live customer data.

This is a local workspace. Remaining work includes live-provider evaluation, parallel worker recovery under load, hosted tenant isolation, enterprise identity and role controls, retention policies, external audit, billing reconciliation, deployment testing and a supervised pilot. Treat independent security assessment and production readiness as unverified.
