# hushcrew by rahasec · 0.11 internal command contract

The Qt desktop uses a persistent engine over process pipes. Messages contain an action and a data object. The engine calls the local application in memory and returns result, stage, fatal or consent messages. The HTTP-shaped contract below describes that interface and the optional source-only development server. Dashboard traffic never requires a listening port in desktop mode.

## Confirmations and case controls in the web source

Owner commands that change access, share data, authorize service use or close a case can require two requests. [The server list](../hushcrew/access/approvals.py) specifies which actions and options require confirmation. With no approval header an eligible request returns HTTP 428 and `{approval, summary, expiresIn}`. A client sending `X-Hushcrew-Preview: 1` instead receives the same challenge with HTTP 200. An `approval` result means the action has **not** run. Display the summary as plain text, wait for the owner's decision, then repeat the exact request with `X-Hushcrew-Approval` set to the token. Qt uses the top-level pipe field `approval` for this second request. Do not automatically confirm. When cancelling, discard the token.

Each token binds the unlocked owner session, workspace, action, full JSON payload and current revision. It expires after 90 seconds. A changed payload consumes the token without applying the action. A stale revision requires a refresh. Locking clears the session. These grants cannot be used by employees or supplied by model output. Treat challenges as sensitive.

| Owner command | Request and result |
| --- | --- |
| `defaultProtection` | Send `rev` and `protection` equal to `Standard`, `Local` or `Sealed`. Changing the future minimum never downgrades a case or queued record. |
| `create` | Optional `protection` must meet the workspace minimum. Optional `preview` refers to a single resource preview. Preserve the original text in `notes`. |
| `protectCase` | Send `rev`, case `id` and a stricter `protection`. Applies to recorded dependants. |
| `exportCase` | Send `rev`, case `id` and integer `version` matching the current evidence version, initially 0. Only a shareable Standard case returns `record`. |
| `shareChecklist` | Send `rev`, case `id`, `workflow` equal to its group, and `destination` in `branch/department` format. Returns a 15-minute `code`. |
| `inspectChecklist` | Send `rev` and `code` from the destination owner account. Returns `bulletin` containing `workflow`, `check` and `expires` in Unix seconds. |
| `revokeChecklist` | Send `rev` and `id` from `state.bulletins`. Revocation prevents subsequent reads. |
| `reconcileDelivery` | Send `rev`, current `operations.slack.uncertain.id` as `id`, and `decision` equal to `delivered` or `retry`. Only current eligible events may be sent again. |

Owner state includes `protectionVersion`, `defaultProtection`, `identityProxy`, `bulletins` and `checklistTemplates`. Case `inputs` lists recorded source cases. MCP `browse` with a resource returns `catalog.preview`, valid for one attachment in the current session for ten minutes. An optional [signed proxy](Access-Controls.md#optional-signed-identity-proxy) changes the accepted Host and Origin and requires a fresh proxy assertion on every request. Local credentials and membership checks still apply.

## Phase B local web changes

Branch and department are selected by the process. A command cannot choose a different scope. Owner sessions are local to the server. Review codes are separate bearer credentials. See [Workspace access](Workspace-Access.md).

| Action | Authorization and data |
| --- | --- |
| `unlock` | When locked state includes `upgrade: true`, stop old workers and keep a separate backup. The owner sends `upgrade: true` with the existing passphrase to confirm the one-way change. |
| `issueReview` | Owner, current revision, `case` ID, `name` recipient label, integer `hours` from 1 through 24. Returns a code once. |
| `revokeReview` | Owner, current revision and `id` from `reviewAccess`. Invalidates future reads. |
| `inspectReview` | Send only `code` by POST. No cookie or revision required. Returns `review.name`, `review.expires` in Unix seconds and `review.evidence` with title, source, notes, group and priority. No session is issued. |
| `authorizeQueue` | Owner and current revision. Releases pending restored entries that match current source and model permissions. Start monitoring separately. |

## Employee access in the local web build

Employee requests use the same local origin and JSON header checks. The server derives the account, location and role. Employee commands do not accept the owner revision as authority. Only an owner can reach the ordinary command dispatcher. The web owner view adds `teamAccess.accounts`, `teamAccess.deliveryReady` and the latest 50 decisions in `teamAccess.history`.

| Action | Parameters and result |
| --- | --- |
| `inviteMember` | Owner with `rev` sends `handle`, `role` and `target`. The target is a case ID for `reviewer`, pending rule ID for `learning` or `slack` for `delivery`. Returns `invite` once. |
| `assignMember` | Owner sends `rev`, account `id`, current `grant`, new `role` and `target`. A new grant ends previous sessions. |
| `revokeMember` | Owner sends `id` and current `grant`. Revocation checks that exact pair even if other writes advanced the revision. It cannot remove a replacement account by name. |
| `requestLink` | Branch owner sends `rev`, account `id` and current `grant`. Disables the local grant immediately. Returns `linkRequest` once, valid for 30 minutes. |
| `approveLink` | Private owner sends `rev`, `linkRequest` and either the existing person’s `id` or a unique new `name` of up to 64 characters. The server verifies the current branch request. |
| `revokePerson` | Private owner sends `rev` and directory person `id`. Permanently blocks all approved links for that person, including unused invitations. |
| `restrictSharing` | Owner sends `rev` and case `id`. Sets `sharing` to `Owner` permanently. Missing `sharing` defaults to `Delegatable`. Case codes, employee review and delegation of pending proposals sourced from this case are blocked. Agent and delivery permissions are unchanged. |
| `teamDesk` | Owner hands off the web server for up to one hour. Clears owner access and pending browser consent. |
| `memberEnroll` | Send only `handle`, `invite` and `password` within 30 minutes. The one-time invitation is consumed on successful save. |
| `memberLogin` | Send only `handle` and `password` while team access is open. Authentication returns the employee view and an HttpOnly, SameSite Strict cookie. |
| `memberSync` | Return the current employee view without extending the session. A missing or expired session returns 401. |
| `memberReview` | Assigned reviewer sends `grant`, `decision` of `Reviewed`, `Missing evidence` or `Escalate` and a `note` of 1–600 characters. |
| `memberRule` | Assigned approver sends `grant` and `decision` of `Approve` or `Reject`. The application supplies the bound proposal. Caller text is forbidden. |
| `memberDisconnect` | Assigned operator sends only `grant`. Disconnects the assigned Slack connection without exposing its URL. |
| `memberLogout` | Ends only the calling employee’s session. |

The private owner sees `teamAccess.directory`, an array of people with `id`, `name`, `revoked` and `links`. Each link includes `branch`, `department`, `handle` and `at`. Branch owners receive a null directory. Each `teamAccess.accounts` entry includes a `directory` status of `Local`, `Pending`, `Linked`, `Revoked` or `Unavailable`. Only local and currently linked accounts can authenticate. Keep requests and invitations out of logs.

The employee state contains only `member` with handle, role, grant, location, completion and the filtered task. A completed or invalidated item has a null task. Sessions are kept in process for 15 idle minutes and at most one hour. Only salted scrypt verifiers (N = 32768, r = 8, p = 3) are stored inside the encrypted vault. Eight failed attempts in one minute block further employee authentication in that workspace session temporarily with HTTP 429. The owner has a separate limiter. Replacing an assignment, revoking membership, owner lock or a new owner session invalidates affected tickets.

## Model access in the web source

The owner view includes `modelAccess`. Submit the current `rev` and a complete `policy` to `POST /api/modelAccess`. This also works before onboarding. Only the owner can submit it.

```json
{
  "rev": 8,
  "policy": {
    "cases": "local",
    "chat": "local",
    "setup": "off",
    "learning": "off",
    "notes": true,
    "embeddings": false
  }
}
```

For each task, `selected` permits the configured provider, `local` permits only Ollama and `off` prevents model generation. The default is `selected`. Both note flags must be booleans and default to true. Vector ranking additionally needs local Ollama and `HUSHCREW_LOCAL_EMBEDDINGS`. Guided templates are available without a model. See [Model access](Model-Access.md) for the separate task payloads and network limits.

Changing `cases`, `notes` or `embeddings` returns `paused: true`, pauses sources, disables automatic reviews, cancels scheduled runs and holds the existing queue for approval. The model provider is unchanged. A blocked setup or chief chat uses a local reply. A blocked generation for a case or lesson raises a refusal before the request reservation. Background refusals hold the job. Run records store `modelAccess` as the ordered values for `cases`, `notes` and `embeddings`.

## Continuous review in 0.11

Send `continuous` with a boolean `enabled`. Enabling also selects automatic review. A future owner-created case joins that enrollment unless `auto` is explicitly false. A graded amendment or a first material error on the current version can start another review. Disabling revokes enrollment. A returned `paused` flag indicates incomplete work. The worker retries only matching versions, assignments, model settings and enrollment.

## Recovery commands in 0.10

- `backup` accepts the current revision and returns `path` and updated `state`. The server selects the location. Copy creation requires an unlocked, configured workspace. It records the previously committed state, before the backup activity entry.
- For a new workspace with a local `restore.hcrew` file, `GET /api/state` includes `restore: true`. Send `unlock` with `create: true`, `restore: true` and the original `password`. Ordinary creation is blocked while this file is present. A restore never updates an existing vault.
- `operations.health.backupError` indicates a daily snapshot failure. The independent probe reports `hushcrew_backuperror`. No network backup service is used.

## Requests and results

- `GET /` serves the shell. `GET /assets/...` serves local assets. `GET /auth/callback` is reserved for the browser consent flow.
- `GET /api/state` returns the owner view, a restricted employee view or `{"locked":true,"exists":true}` when a workspace exists but is locked. The same field is false on first use. The owner view contains the complete case and memory collection. Provider secrets and connector bearers are omitted.
- `GET /api/live` with an active owner session returns `{"stage":{}}` when idle, or a stage with `agent`, `role`, `phase` and optional `number`. It does not wait behind the serialized command lock. Live status is ephemeral and describes the current case run, reflection or chief response.
- Commands use `POST /api/{action}`, the matching local origin, `Content-Type: application/json`, `X-Hushcrew: 1` and a JSON object of up to 150,000 bytes. Use the latest numeric `rev` from the owner view for ordinary owner changes. Lock, unlock, team handoff, grant-specific revocation, read-only review lookup and employee actions follow the rules above.
- Success returns `state` plus the command result when applicable. Use the returned revision. It can increase more than once when a step reserves a request, checkpoints a result or refreshes a provider connection. Failed operations can have durable partial results. Read state before retrying.
- Errors return an `error` message. Common statuses include 400 for a rejected operation, 401 for a locked workspace, 403 for a local request check, 413 for the request size limit and 502 for an unexpected service failure. Unknown action names are rejected. Text fields are trimmed and length checked. Dates use YYYY-MM-DD. Recorded timestamps use UTC.

## Identity, setup, chat and automation in 0.6

| Command | Parameters and effect |
| --- | --- |
| identify | Active appointment `id`, unique `name` (1–32), integer `color` (0–9), `voice` (Calm, Direct, Coach or Analytical), optional `soul` and `user` plain text up to 1,400 characters each. Replaces both notes, advances identity version and records the rename. |
| intake | `step` (0–3) and `value` for name, job, company and business, in that order. Permits revision of completed steps. Then use `question` with the complete profile and focus, followed by `profile` with the follow-up answer. |
| guide | `step` (0–7), or −1 to close. The workspace remembers the last step. |
| rigging | Save printable `ship` (1–28 characters), `sails` (Ember, Jade, Orchid, Marigold), `light` (Day, Night, Twilight, Local time) and `weather` (Clear, Rain, Fireflies, Changing) to `studio.shipOptions`. Older workspaces use Nightjar, Ember, Twilight and Clear. |
| outfit | Set active appointment `id` and integer `gear` (0–3). The engine checks the appointment’s records against thresholds of 0, 25, 75 and 160 XP. |
| motion | Boolean `paused`. The source-only browser client also checks the device's reduced-motion preference. |
| autoReview | Boolean `enabled`. Default false. Changes handling of future cases. Model or provider switches reset this preference. |
| chiefChat | `question` (1–1,200 characters). Returns the new `turn` ID. No action tools are executed. A connected reply uses one chief request. The thread retains 50 exchanges per chief, with only matching chat turns from the last six entries available to connected replies. Guided answers and delegated titles are excluded. Changing chat permission or the chief’s connection starts fresh context. |
| clearChat | Clears the current chief’s saved thread without removing cases, logs or prior provider requests. |

`create` accepts optional booleans `auto` and `fromChief`. Omit `auto` to use the persisted default. The Delegate UI sends both as true and uses local routing. The server first saves the new assignment, then runs the existing checkpointed team review. A partial result returns the saved `case` and `paused: true`. Inspect the latest case and run history, then call `teamReview` with its ID to resume. Avoid replaying `create` for the same record. A successful review has no automatic grade, human signature or external action.

`state.studio` stores the onboarding and review preferences. `agent.persona` stores versioned voice, suit index, SOUL.md and USER.md as strings in the vault. Subsequent case runs include `agentName` and `identityVersion`. Prior identity text is not archived as a version history. Case runs use the selected voice preset and role in instructions. The display name travels as context in `preferences.displayName`. New runs record `evidenceVersion` and `readPolicy` (`fixed-v1`). The contents of the two Markdown fields are included as unprivileged text in connected case context, chief chat and the chief’s model-generated onboarding question. They are excluded from the lesson editor. Guided mode uses fixed style wording and no free-form Markdown inference.


## Setup and account commands

| Command | Input fields and effects |
| --- | --- |
| unlock | `password` of 10–512 characters and boolean `create`. Existing workspaces require false. |
| lock | Clears the active service session and pending connection. |
| connect | Starts ChatGPT consent and returns `url`. Complete the browser flow. |
| welcome | Records acknowledgement of the connection notice. |
| models | `provider` and optional `apiKey`. Returns `models`. Provider IDs are `plan`, `api`, `ollama` and `guided`. Guided requires no model. |
| provider | `provider`, `model` for a connected provider, optional `apiKey` when configuring API. Validates the selected model against the catalog. |
| disconnect | `provider` equal to `plan` or `api`. Returns `revoked`. Removing an API key locally does not revoke it at its issuer. |
| question | `name` (60), `job` (100), `company` (80), `business` (600), `focus` (600). Saves onboarding state and a follow-up question. |
| profile | The five profile fields and optional `question` (300) and `detail` (600). Replaces the editable workspace brief. |
| limits | Integer `limit` and `caps` map with an integer per role, each 0–100000. Month boundaries are UTC. |

## Appointments and memory

Role IDs are `chief`, `triage`, `analyst`, `lead`, `access`, `evidence`, `quality`, `ai`, `blue` and `policy`. `state.groups` maps each workflow label to its eligible specialist roles. `state.agents` stores appointments with immutable IDs, role, generation, active flag, name, score, working windows, lessons and model overrides. The legacy `strikes` field remains for compatibility. It starts at zero on new appointments. Grading never changes it or triggers a replacement. Only an explicit owner action can retire an appointment.

| Command | Input fields and effects |
| --- | --- |
| hire | `role`. Only a vacancy can be filled. |
| replace | Appointment `id` and `reason`. Retires the appointment and moves open cases to its successor. |
| dismiss | Appointment `id`. Only an active specialist without open cases is eligible. |
| configure | Appointment `id`, `format` from `state.formats` and `tools` from `state.eligibleTools[role]`. Updates the shared role policy version. |
| modelOverride | Appointment `id` and `model` from the current provider, or empty to restore the default. |
| remember | Appointment `id`, `scope` matching an eligible workflow or `All workflows`, `text` (600), optional `pinned`, `expires` and participating case `source`. |
| reviseNote | Web owner only. Supply current workspace `rev`, appointment `id`, existing `lesson` ID, `scope`, `text` (600), optional `pinned` and `expires`. Omitting priority or expiry clears it. The server retains the original case and rejects a supplied `source`. Approval creates a new ID with `replaces` and, for linked notes, the current zero-based `sourceVersion`. |
| forget | Appointment `id` and `lesson` ID. Removes a private note. |
| clearContext | Appointment `id` and `case` ID. Clears the working window and older extracts for the case. Approved notes stay in place. |

Restored notes have `needsReview: true`. They remain unavailable for keywords, embeddings and prompts until the owner uses `reviseNote` or removes the note with `forget`. A revision always gets a fresh ID. `memoryRestoredAt` records the last restore time. `historyOnly` entries remain visible in the owner’s historical record.

`run.memorySources` records direct and inherited source fingerprints. `run.excerptCount` counts older excerpts. The agent’s `excerptSources` maps case and kind to an evidence version, run ID and text fingerprint. These fields are server managed. `verification[caseId].staleMemory` blocks a team sign-off that would rely on a withdrawn source. Finish grading the pending brief, then start a new review.

The model context is built on each run. Working entries are the last eight per case and appointment, each capped at 800 characters. When permitted, private recall selects at most four notes after scope and expiry checks. `capacity` summarizes eligible appointments, `record` summarizes case metadata, `history` returns up to four decisions, `dates` lists up to sixteen date-like strings, `tasks` lists up to ten open follow-ups and `checklist` invokes the bundled MCP handbook with the workflow name. Extracted date-like strings do not establish validity.

## Case commands

`create` returns `case` containing a new opaque identifier. Other commands in this table require that case ID as `id`. A displayed number such as SEC-004 is a human label. Review outputs live in `work`, `decisions`, `opinions` and `messages`. Human disposition records live in `signoffs`.

| Command | Fields and behavior |
| --- | --- |
| create | `title` (130), `owner` (100), `group`, `priority`, `source` (250), `notes` (12000). Assignment runs locally. `smart: true` is rejected. |
| assign | `role` within the case workflow. Owner override has no grade. |
| amend | `owner` and `note` (3000), subject to combined size. Advances the evidence revision. |
| draft | Produces a brief. Grade the last draft first. The application selects permitted reads. `plan: true` is rejected. |
| peer | Requests an independent assessment of the latest brief’s source. The peer receives no draft. The server saves one opinion per draft with `sourceOnly: true`. |
| teamReview | Runs or resumes a brief, independent assessment and chief comparison. Completed stages carry a `checkpoint` digest for the current case and evidence. |
| ask | `to` equal to `chief` or `agent`, `question` (800). Reads are fixed by step and role. `plan: true` is rejected. |
| task | `title` (160), `owner` (100), `due`. |
| toggleTask | `task` ID. Changes open to done or done to open. Avoid blind retries. |
| review | `kind` naming an output collection, `item` ID, `verdict` in `correct`, `escalate`, `blocked`, `error` and `reason` (400). Optionally set `saveLesson` and `lesson` (600). Each item accepts one grade. |
| resolve | `outcome` equal to `Verified`, `Risk accepted`, `Needs work` or `Inconclusive`. Include `signer` (100), `evidence` (600) and `detail` (200). Use a future expiry date for accepted risk. For team verification, all three current grades must be correct, all follow-ups finished and all connected findings cited. Submit the ordered list of `state.verification[id].checks[].id` in `checkedClaims` after individual human checks. A Guided-only review uses an empty list. |
| reopen | Reopens a terminal decision. If needed, assigns an active successor to the previous role. |

Example payload for `create`, with an illustrative revision

```json
{"rev":12,"group":"Access review","title":"Check approval records","priority":"Normal","owner":"Sample owner","source":"Register A","notes":"One approval date is missing."}
```

## Learning and extensions

| Command | Fields and behavior |
| --- | --- |
| curation | `enabled` boolean. Controls suggestions and age-based archival. |
| approveRule | Pending procedure `id`, final `text` (450). Archives any older active version in the same scope. |
| reflectRule | Pending `id`. Sends a single revision request through that role’s selected model. It is recorded in request usage and activity, outside the case run list. |
| rejectRule | Pending `id`. Rejected versions cannot be restored. |
| pinRule | Active `id`. Toggles protection against age-based archival. |
| archiveRule | Active or paused `id`. Removes the procedure from use. |
| restoreRule | Previously approved paused or archived `id` belonging to an active appointment. |
| install, uninstall | Catalog `id`. Uninstalling `handbook` revokes checklist grants. |
| addSkill | Unique `name` (60), `group` and `text` (450). Saves an uninstalled local skill. |
| removeSkill | Local skill `id`. Must be uninstalled. |
| addServer | `name` (60), `url` (600), optional `bearer` (2000). Returns `id` and `catalog` after discovery. Stores the endpoint, reported name, version and protocol for future comparisons. Reconnect older entries. |
| browse | Connector `id` or `builtin`. Omit `uri` for discovery. For a preview pass a listed `uri` (2000) and the resource’s `stamp` (64) from the catalog. The built-in handbook needs only the URI. Refresh changed listings. Preview returns `name`, `text` and `truncated` under `catalog`. |
| removeServer | Custom connector `id`. Removes the local endpoint and credential. |

The procedure key is appointment ID, workflow and run kind. Version numbers apply within that key. A source reference links the case, output collection and graded item. Each use can be traced from a case run to a procedure ID and any installed skill names and versions. Counts are descriptive and do not establish causation. Restoring a version reactivates its existing counters.

## Data lifecycle

`vault.py` persists a JSON workspace and separately encrypted evidence copies in SQLite using a new AES-GCM nonce on each save and a passphrase-derived key. `rev` protects against conflicting saves. `memory.prepare` and `academy.prepare` add defaults when reading older workspaces. Strong multi-user isolation, independent audit storage, online migrations, granular evidence erasure and third-party executable plugins are not implemented. Copy a stopped workspace before upgrading. See INSTALL.md and HELP.md for workspace management and evaluation limits.

## Alert intake and plans in 0.7

These commands run inside an unlocked workspace. There is no external ingestion endpoint. Exporters write files into the source-specific folders described in [HELP.md](HELP.md).

| Command | Input beyond the revision | Result |
| --- | --- | --- |
| `alertSource` | `feed` is `app`, `grafana` or `alertmanager` and `enabled` is a boolean | Connects with the current model choices or stops checking a folder |
| `checkAlerts` | None | Checks enabled sources for the highest-priority new event |
| `pollAlerts` | None | Same operation without extending the idle session |
| `testAlert` | None | Creates a fresh fictional case through the same delegation flow without reading the folder |
| `planTasks` | Case `id` | Generates dated follow-ups for the current evidence version |
| `dismissSuggestion` | Case `id` and `task` | Archives a pending chief suggestion with a timestamp |

The state exposes `alertSources` with path, sample, enabled flag, pause state and import count. `plans` maps case IDs to the steps, next step, outstanding count and evidence version. The steps are computed from case history. Review runs keep a snapshot, and model instructions remain visible in run history. Generated titles are validated as a short JSON string list. No model output is executed.

A scan returns `report` with checked time, remaining new event count, invalid file count and up to five affected filenames. Empty checks return `unchanged` and preserve the revision. The encrypted case carries a source-scoped event hash before the team starts. A failed review can therefore resume without duplicating the case. The alert review always uses local assignment. With a provider enabled the specialist, peer and chief may each consume one model request.

Format references for exported envelopes are [Grafana webhook payloads](https://grafana.com/docs/grafana/latest/alerting/configure-notifications/manage-contact-points/integrations/webhook-notifier/) and [Alertmanager webhook configuration](https://prometheus.io/docs/alerting/latest/configuration/#webhook_config). Only the documented subset is accepted.

## Background operations in 0.9

- `signIn` takes a boolean `enabled`. Enabling requires active monitoring in the installed Windows default workspace. A null `signIn` status means unsupported.
- `notifications` takes `enabled` and, for enable, a Slack incoming webhook `url`. Disabling removes the destination. Never record the request body in logs.
- `retryNotifications` resets a hold after four explicit rate limits. An uncertain batch requires `reconcileDelivery`. The next active monitoring cycle reevaluates pending updates. The `slack` status includes enabled, pending, attempts, sent and blocked. Counts refer to status updates, not HTTP requests.

See [operations](OPERATIONS.md) for opt-in behavior and recovery limits.

- `background` takes a boolean `enabled`. Enabling spawns a separate process using the current workspace key. Disabling invalidates its generation, preserving cases and queued records.
- `syncWatch` returns current state with `synced` true. It does not advance the revision or prolong the session. While monitoring, `pollAlerts` also returns this snapshot and `checkAlerts` is unavailable.
- `pager` takes `enabled`. Enabling requires `region` (US or EU), `service` and a read-only `token`. Disabling removes the stored connection. Only verified settings are saved. The private queue and key are excluded from responses.
- `acknowledge` takes the alert case `id`. It records the profile name and timestamp locally, independently of final sign-off.
- `state.operations` includes enabled status, latest health, queued count, unacknowledged alerts ordered by deadline, held case IDs and connection status. Deadline and health timestamps use Unix seconds.
- Workspace commands and background jobs share a writer lock. Wait for a running review to finish before retrying a busy command. Refresh the revision after a conflict. Locking the dashboard works during a background review and leaves the worker running.
