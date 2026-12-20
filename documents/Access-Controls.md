# Case protection and accountable actions

**Hushcrew by RahaSec · Web source · 19 December 2026**

An owner chooses who may read evidence, where a model may process it and which action may leave the workspace. These controls are separate. A user who can review a case cannot enable a connection or start a background job. An agent may draft an answer. A draft carries no authority to operate the application.

[Technical guide](README.md) · [Workspace setup](Workspace-Access.md) · [Model access](Model-Access.md) · [Control tests](Verification-Plan.md) · [API](API.md)

## Protect a case

For a first trial, stop old workers and save a verified backup. Start the updated website. Open **Settings → Case protection**. Set the minimum for new cases and incoming alerts. Choose a stricter option on the new case form when needed.

| Case level | Permitted review method | Sharing and other uses |
| --- | --- | --- |
| Standard | Guided or a provider allowed by task policy | Eligible for owner-authorized review codes, employee access, evidence export, branch checklists and eligible Slack events. |
| Local | Guided or installed local Ollama, subject to task permission | Owner only. No cloud generation, Slack, case exports, shared review, model reflection or reuse in other cases. |
| Sealed | Guided templates and fixed local checks | Owner only. Local restrictions also apply. No model requests or embedding calls. |

Use **Tighten protection** in a case to move upward. There is no downgrade operation for an existing case. A future default change cannot relax a queued minimum. A provider mismatch stops the review. Select an allowed provider and resume from the case. If the worker held a job, check the current assignment and review the existing draft before resuming.

**Restrict sharing** stops employee review, evidence codes, branch checklists and exports while retaining the existing model policy. It also prevents new cross-case use of linked notes and procedures. Use Local or Sealed when cloud processing and Slack must also stop.

### What follows the source

```mermaid
flowchart TD
    A["Owner or approved job"] --> B["Check workspace and case"]
    B --> C{"Provider allowed?"}
    C -->|No| H["Hold for owner"]
    C -->|Yes| D["Filter notes and procedures"]
    D --> E["Save source case IDs"]
    E --> F["Run fixed checks and review"]
    F --> G{"Output valid?"}
    G -->|No| H
    G -->|Yes| I["Store draft in the case"]
    J["Tighten a source case"] --> K["Restrict dependent cases"]
    E --> K
    K --> L["Recheck sharing and delivery"]
```

A case keeps the identifiers of other cases whose notes and procedures it used. If case B used a note from A and case C used guidance from B, tightening A applies to B and C. Deleting the original note leaves the link in place. An owner-only sharing restriction follows the same links. Existing displays, downloaded files, backups, provider submissions and previously delivered messages cannot be recalled.

Older authenticated vaults start with Standard cases. Hushcrew reconstructs dependencies from saved run references. An unresolved note or procedure reference seals the affected case. Inspect migrated cases before enabling connections. Older records cannot prove the history of manually copied text. A user who pastes text into a new case, a profile, a skill or an owner note must classify that text appropriately. Local alert files and downloaded JSON remain outside vault encryption.

## Share the minimum

**Export evidence** requests a fresh projection using the case ID, workspace revision and evidence version. It includes the case number, workflow, priority, owner, state, title, source, case notes, protection, version, manual follow-ups and any attachment reference. It excludes agent prompts, drafts, chat, roster and connection credentials. Evidence can still contain personal information. Protect the downloaded JSON.

**Share checklist** is available from a shareable case in a named workspace. Enter another existing workspace such as `west/soc` on the same installation. Read the workflow name and fixed check, approve the destination and send the code privately to the recipient owner. They open **Settings → Case protection → Open a checklist**.

The recipient receives the workflow name, its built-in check and the expiry. The code identifies the sending branch and department. The source stores an encrypted projection bound to the source and recipient vault identities. There is no branch search or access to case text, employee details, case identifiers, counts or budgets. The owner can revoke the code from Settings. The next read fails after revocation, evidence amendment, protection change, restore or 15 minutes. Revocation cannot erase a viewed copy. This differs from a local evidence review code, which grants access to actual case content.

## Confirm a sensitive action

Read the action, workspace revision and applicable case, destination or account in the confirmation. Check the original form for details. Approval binds every submitted field, even those the summary omits. A different value, another session, a stale revision, an expired token or a replay cannot apply the same approval. A declined preview makes no change. The one-use token expires after 90 seconds and is cleared on lock. See [the action list](../hushcrew/access/approvals.py).

These checks establish that a current owner session authorized a particular request. They do not provide a second independent approver or protect a compromised owner device. Never grant agents the owner session, application API, passphrase or proxy signing key.

### Model and tool boundaries

- The server selects the role, allowed local reads, task purpose, evidence version and model. A case step has a 180-second deadline. Spending is reserved before generation. A malformed reply can consume that reservation.
- A blocked setup policy also removes the saved profile from subsequent model prompts for that provider. A case's owner, source and notes are separate fields. The chief's model summary excludes Local and Sealed cases. Crew availability and workspace budget remain shared operational metadata.
- A verified resource preview receives a single-use attachment token for ten minutes. The original text must still be present. The server records connector ID, reported version, resource hash and text hash. Verification identifies the retrieved material. It cannot make the text reliable.
- Unknown passage references, structured tool requests and invalid to-do lists fail without creating a draft or tasks. A real citation can still support an incorrect statement. An owner checks the evidence before acting.
- Run history is sensitive owner data. New operational events use IDs and short status details in place of case titles, review reasons and model output. Keep prior logs and recovery copies protected.

## Reconcile Slack

Only eligible Standard alerts can produce a status notice. A durable batch marker is saved before the HTTP request. An explicit rate limit schedules a retry with backoff. Four rate limits hold delivery. An interruption, an uncertain response or a timeout leaves the batch for an owner to check. Open **Integrations → Slack** and compare the time, case numbers and event labels with the approved channel.

- Choose **Already delivered** when all listed events arrived.
- Choose **Allow retry** only after checking for duplicates. The next eligible cycle recomputes the current events. A retry can duplicate a message if Slack accepted the original.
- If you cannot determine the outcome, leave the batch pending and use the independent on-call process. Disconnecting removes the destination and its pending record. Reconnecting applies only to future cases.

## Optional signed identity proxy

This is an additional gate for a named workspace. The application still binds to loopback. It does not ship a public identity provider, TLS termination or a hosted tenant service. Leave `HUSHCREW_GATEWAY` unset for direct local use. Deploy one process per workspace with a stable origin and an isolated service account. Keep proxy configuration and signing keys outside the workspace.

1. Configure an authenticated TLS proxy on the same host. Strip all client-supplied `X-Hushcrew-Identity` headers. Inject one fresh signed assertion per request, including static assets. Preserve the public Host and browser Origin. Disable response caching and keep assertion values out of logs.
2. Store a protected JSON policy in an absolute path readable by the web and worker processes. The following example needs a real RSA public key of at least 2048 bits. The trusted issuer retains the private key.
3. Set `HUSHCREW_GATEWAY` to that path in the service environment. Launch `python start.py --web --branch east --department soc --port 8741`. Verify direct loopback requests fail. Keep this environment configured on restart. Removing the variable selects local mode.
4. Use the owner passphrase or an assigned employee's local credentials as usual. The proxy assertion alone cannot unlock the vault. The owner must open the workspace for employee use. Bearer review codes, new ChatGPT subscription linking and Windows startup enrollment are disabled through the proxy.

```json
{
  "origin": "https://east-soc.example.org",
  "issuer": "https://identity.example.org",
  "workspace": "east/soc",
  "publicKey": "-----BEGIN PUBLIC KEY-----\nREPLACE_WITH_PEM_DATA\n-----END PUBLIC KEY-----\n",
  "subjects": {
    "owner-subject": {"login": "owner", "version": 1},
    "employee-subject": {"login": "sam.lee", "version": 1}
  }
}
```

The assertion uses RS256 and the locally configured verification key. Required claims are `iss`, `sub`, a single `aud` equal to the configured origin, integer `iat` and `exp` in Unix seconds, `workspace` and an integer `version` matching the selected subject. Lifetime is at most 120 seconds. Synchronize clocks. Each login must map to one subject. See [JWT validation guidance](https://www.rfc-editor.org/rfc/rfc8725.html#section-3.8).

**Revocation drill.** Remove a subject or increase its version by atomically replacing the policy. Never reuse an old version for a revoked identity. Existing browser sessions need fresh sign-in. Workers record an owner grant separate from the short-lived browser assertion. They recheck the policy before collection and sensitive operations. A revoked owner grant stops the worker. Open the workspace again, review connections, approve eligible queued work, and start a new monitoring session. Changing identity-provider membership alone will not update this local policy. Operations must synchronize revocations and secure the host. A request already transmitted cannot be undone.

## Evidence required for rollout

| Check | Reproducible local evidence | Deployment check still needed |
| --- | --- | --- |
| B1 · branch separation | Four server processes, distinct credentials and destination-bound checklists | Validate host permissions, backups and isolation in the target environment. |
| B2 · revocation | Linked employee revocation, signed test identities, rotated grants and restoration | Verify the actual issuer, proxy, policy synchronization and service restart. |
| C1–C3 · inputs and replies | Controlled reads, MCP metadata changes, evidence lineage, malformed replies and task rejection | Review representative redacted records for misleading answers. |
| C4–C6 · effects | Single-use approval, timeouts, interrupted delivery, local model restrictions and desktop pipe tests | Verify approved staging connections, Windows sign-in and independent review. |

Run `python -m unittest discover -s tests`, `npm test`, `python tests/check_browser.py`, `python tests/check_directory.py`, `python -m tools.evaluate_memory` and `python tests/rehearse.py`. Browser checks require Playwright and Chromium. Provide `CHROME` for a custom executable. Repeat backend tests with the optional Rust recall extension installed. Record the source revision, environment, results and responsible reviewer before opening a pilot.
