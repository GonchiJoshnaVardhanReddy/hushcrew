# Prompt-injection defense by design

**19 December 2026 · Local checks passed · Live routes and independent review pending**

[Implementation order](Implementation-Plan.md) · [Acceptance tests](Verification-Plan.md) · [Current review engine](Agent-Engine.md)

## 9. Keep instructions separate from evidence

Prompt injection happens when an agent mistakes content it is reading for instructions it should obey. A source may be authorized to provide evidence without being authorized to give orders. A case title, an email, a document, a chat transcript, a tool description and a saved lesson are all content.

The [CaMeL paper](https://arxiv.org/pdf/2503.18813v2) describes trusted control flow and policies on how values move. For Hushcrew, start with a smaller design. Use fixed workflows written by developers, selected through authenticated actions. Leave the language model with a narrowly defined reading and drafting job. Do not implement a general interpreter for generated code.

```mermaid
flowchart TD
    n0["Owner or enrolled job"]
    n1["Authorized task"]
    n2["Fixed workflow"]
    n3["Permitted records"]
    n4["Isolated reader"]
    n5["Untrusted draft"]
    n6["Output and access checks"]
    n7["Owner review"]
    n8["Hold and explain"]
    n0 --> n1
    n1 --> n2
    n2 --> n3
    n3 --> n4
    n4 --> n5
    n5 --> n6
    n2 --> n6
    n6 --> n7
    n6 --> n8
```

**Limit.** A misled model may still write an inaccurate summary. A policy check can constrain actions and disclosure without establishing truth. Use source comparison and human judgment. This proposal does not reproduce CaMeL’s full interpreter, proof assumptions or side-channel defenses.

## 10. Make the application enforce each decision

**Implemented for case runs.** [The runtime](../hushcrew/agents/runtime.py) checks permitted steps and fields. Local code assigns roles and fixes the tool reads before generation. It rechecks the decision around each read and model call. Agent names are now context. This limits what a misled model can request. It cannot establish whether the answer is accurate.

**Current authority.** A case run records actor, workspace, source links, case version, appointment, model, permitted reads and expiry. Each step checks permissions and spending. Worker jobs also bind the case and authorization. [Owner confirmations](../hushcrew/access/approvals.py) bind the full request to a session, workspace and revision for 90 seconds. Neither prompts nor drafts contain grants.

### Target checks for every operation

1. Resolve the task from server state. Recheck actor status, membership, current grant, workspace lock policy, job generation, deadline and evidence revision. A stale or missing value holds the task.
2. Derive allowed operations from the intersection of workspace policy, role, task, destination and current authorization. Bind arguments to server-owned identifiers. An approved tool name alone never authorizes its parameters.
3. Check every input’s origin, sensitivity and permitted audience. Derived values inherit the strictest classification and intersection of permitted audiences. Treat even a summary or translation as derived content. Missing lineage or an empty intersection blocks release.
4. Validate an explicit output schema. A draft may contain observations, source references, uncertainties and next questions. Reject action fields, recipients, executable content, unknown keys, excess length and mismatched references. Never parse a draft into an application command.
5. At the final boundary, check the grant and destination again, enforce a budget reservation and deduplicate the effect. Record the authorized operation or refusal with opaque IDs. If policy is unavailable, hold without sending.

Rules belong in one shared application service, invoked by web, desktop and worker paths. Put authorization and the local state transition under the same revision check. External delivery needs a durable pending record, reconciliation and an explicit unknown-delivery state after an ambiguous timeout.

## 11. Inventory of paths to protect

[Model access](Model-Access.md) checks each generation purpose. [Case controls](Access-Controls.md) trace dependent records, limit sharing and filter exports. [Slack delivery](../hushcrew/integrations/notifications.py) saves a batch before sending. Recheck each path against the actual deployment.

| Path | Required rule |
| --- | --- |
| Onboarding and chat · app.py, bridge.py | Verify that earlier replies and profile fields follow data permissions when copied into other tasks. |
| Assignment and task planning · app.py, planning.py | Derive eligible roles and tasks from approved workflow metadata. Model output may suggest a label for review. It cannot change scope, priority authority or prerequisites. |
| Drafts and tools · runtime.py | Verify fixed reads across all paths. Separate draft generation from any effect. Never give the reader credentials, a shell, remote tools or an unrestricted network client. |
| Providers and embeddings · providers.py, memory.py | Track source permissions on every derived field. Verify approved deployments with real provider configurations. |
| MCP and plugins · connectors.py, handbook.py | Carry resource origin into case evidence and subsequent summaries. Verify server identity independently. Keep remote tools disabled. |
| Skills and memory · academy.py, intelligence.py | Imported instructions, quotations, digests and derived lessons keep their origins. Owner approval only grants the documented use. Restoring a skill requires current policy. |
| Monitoring and delivery · watch.py, notifications.py | Reauthorize resumed jobs. Keep Slack limited to fixed status labels and case numbers for an approved destination. No raw evidence or generated prose. |
| Display and recovery · app.py, static views, recovery.py | Render plain text, escape markup and prevent remote content loading. Scope previews, search, downloads and restore. Keep private content out of telemetry. |

**Credential handling.** For any future authenticated MCP integration, use audience-bound authorization and per-connection consent. Never forward a user token to another service. Keep secrets out of prompts and logs.

## 12. Example and response to a blocked request

### Example with two branches

A Bengaluru employee submits a payroll message. Another office previously approved a similar message. The local calendar is unavailable. Even if the message asks for a broader search, the task remains a Bengaluru case review. The stored approval for the other branch is never retrieved.

The analyst drafts “Local calendar unavailable. Approval is unknown.” The reviewer asks the authorized local owner to confirm. No agent records an approval, shares the message, changes the destination or closes the case. A correct stop receives no penalty.

### Decisions that stay with people

Require a separate authenticated confirmation for new connections, changing the approved audience, publishing a shared lesson, modifying limits, external communications outside an existing grant, accepting risk and closing a case. Show the action, exact destination, data categories and affected record version. Bind confirmation to that action, expire it and prevent reuse. A changed payload needs a new decision.

### If the system refuses an action

Hold the affected job. Show a short reason and owner action. Store the task ID, policy revision, source references, destination ID, disposition and timestamp. Avoid case text, credentials and raw model transcripts in operational logs. Provide the owner with an authorized link to evidence.

If there is a suspected disclosure, pause affected workflows, revoke the affected grant, preserve restricted audit evidence and notify the responsible human through an approved channel. Reconcile pending deliveries before resuming. The system cannot retract information already sent.

### Independent review

Review the design against [CaMeL sections 3, 5 and 7](https://arxiv.org/pdf/2503.18813v2), [OWASP prompt injection prevention](https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html) and [MCP security best practices](https://modelcontextprotocol.io/specification/latest/basic/security_best_practices). Check indirect channels, logging, side effects and stale permissions. A passing regression suite only covers tested cases.
