# Hushcrew 0.11 · Running background reviews

**Single-owner pilot.** Use fictional incidents first. Keep your existing monitoring and paging system active. Hushcrew reviews supplied alerts. It cannot observe an endpoint directly, isolate a device, change access, acknowledge a PagerDuty incident or sign off for you.

## Model access in the web source

Set model permissions on the connection screen or in **Settings → Model access → Edit access**. Each task defaults to the selected provider. To keep prompts local, use **Limit all to local models**, save and choose Guided mode or local Ollama. Model catalog discovery and other integrations have separate network settings. Restrict employee sharing separately.

Changing case permissions, notes or vector ranking pauses automatic review and sources. It cancels scheduled reviews and requires renewed consent for the existing queue. Reconnect older custom MCP servers before browsing. [Read the setup and recovery steps](Model-Access.md).

## Employee access in the web source

Use **Settings → Employee access** to give a named person one assignment. Check the selected item before sharing. Use **Switch to team sign-in** for a supervised session lasting up to an hour. Use **Lock** to end all employee sessions. For [linked branch accounts](Workspace-Access.md#link-an-employee-across-branches), the private owner can select **Settings → Branch directory → Revoke all links**. Revoke independent accounts and review codes separately. **Workspace access → Restrict sharing** permanently blocks employee delegation and codes for one case. It leaves model calls and notifications enabled according to their existing settings. Background monitoring keeps its own authorization. [Setup, limits and recovery](Workspace-Access.md#invite-an-employee).

## Start on the desktop

1. Select Guided mode for the first run. Check the workspace and role request limits before connecting a model. Guided mode uses deterministic templates.
2. Open Integrations. Under Custom app, choose Connect and watch. Copy the folder path and write the example JSON as a new file with a unique event ID. See [Help](HELP.md) for the fields. A test alert entered through the UI bypasses the folder and the worker.
3. Choose Start monitoring and confirm. Refresh until the worker reports Running. Check that the case contains an assignment, specialist brief, second opinion, chief handoff and owner tasks.
4. Lock the UI. Deliver another fictional file with a fresh ID. Unlock after the next check, refresh and verify one new case. Repeat the same ID and verify the count stays the same.
5. Choose Acknowledge when a person takes responsibility. This is a local receipt. Check the evidence before grading and recording a final decision.
6. Use Stop monitoring before you quit if you want all work to end. Wait for active work to finish. A busy writer may take up to 90 seconds per attempt. Refresh and retry if necessary. A cloud request already in flight may finish. A stopped worker checks its authorization again before committing more work.

The worker is a separate process. It receives the workspace key once over a private pipe. Closing the window or locking the dashboard does not remove that key from worker memory. Only enable this on a trusted, access-controlled device. Sleep, shutdown, sign-out, a process failure or reboot can interrupt coverage. Check the heartbeat after restarting. If the UI says Stale, stop the old authorization and restart monitoring. An always-on host and process supervisor are needed for continuous service.

## Sources and boundaries

- Local folders are the Custom app, Grafana and Alertmanager formats in [Help](HELP.md). Source files remain plaintext. Restrict writers to the authorized exporter. Retain them until ingestion is confirmed and archive processed files outside the watched folders.
- PagerDuty uses the [list incidents API](https://docs.pagerduty.com/developer/api/reference/rest/incidents/list-incidents). Choose the US or EU account region and a service ID. Supply a dedicated read-only key in Integrations. Verify and connect performs a read. It cannot verify that the key has no write grants. Enable background reviews separately. Only the first five pages of up to 100 triggered or acknowledged incidents are read, newest first. The worker imports incident ID, title, reported urgency, status and creation time. The key stays in the encrypted workspace. Disconnect it in the UI and revoke it at the provider when retiring the connection.
- This is snapshot polling. Short-lived incidents resolved between checks may be missed. Repeated IDs are skipped. Changes or reopenings under the same ID are not synchronized. A successful empty response cannot prove that the service ID or permissions are correct. Test a known incident in a dedicated nonproduction service.
- Credentials are excluded from the model input. Selected model providers can receive case content, profile, role preferences and relevant memory. Use sanitized data. A model change pauses affected connections. Jobs queued under another scope remain suspended until that scope is restored and authorized. Review any retained backlog before reconnecting.
- The encrypted queue holds 500 new records. Admitted jobs are ordered by acknowledgment deadline. The probe reports hushcrew_queueoverdue for waiting jobs past their target and hushcrew_oldestwait in seconds. Keep originals available when the queue is full so the next poll can pick up remaining alerts. One cycle can start up to ten jobs, yielding the writer lock between jobs. Scheduled reviews and retries can share this limit even when no new alerts arrive. The worker checks for a stop request or a workspace change before starting another job. It stops starting additional jobs once the 20-second window after the first dispatch has elapsed. A slow review can delay the next scan. The normal delay between cycles is 30 seconds. Queue overflow or truncated cloud pages signal Attention. Retain the original feed and reconcile gaps with the upstream system. Disconnected jobs may occupy queue capacity.

## What gets escalated

| Incoming priority | Initial reviewer | Local acknowledgment target |
| --- | --- | --- |
| Urgent, including high-urgency PagerDuty incidents | Incident lead L3, then an L2 peer | 15 minutes |
| High | SOC L2 | 1 hour |
| Normal | Eligible specialist by role and review history | 4 hours |
| Low | Eligible specialist by role and review history | 24 hours |

Equal deadlines preserve order within the queue. An existing eligible case takes precedence over a new alert at the same deadline. The scheduled time and retry delay determine eligibility. The acknowledgment deadline determines the order among eligible jobs.

Targets start at queue receipt for worker jobs or case creation for manual folder intake. The worker checks overdue open cases each cycle. It records one escalation in Activity and exposes a count for external monitoring. Waiting records have no visible case until assignment. Acknowledge is distinct from grading, completing tasks and signing the case. Slack delivery is optional. Maintain an independent on-call path for outages.

Each background review can consume three model requests per attempt under existing monthly caps. Failed stages retry after approximately one and two minutes. Completed review stages are retained. After three attempts the case is held for an operator. Retry failures leave team scores and assignments unchanged. Grades cannot trigger automatic replacement in the Phase A source. Stop older workers before switching versions. Check budget, model and connection, then open the held case and resume. Delivery to a model provider can repeat if a process dies before saving its response.

### Reauthorize pending work

Disconnecting a source pauses its waiting records and incomplete feed reviews. Stopping monitoring explicitly does the same for all feeds. An ordinary process restart under the same valid grant can resume work. Reconnecting a source or starting a new worker does not release a hold.

1. Verify the current owner, original source and model, case policy and remaining allowance. A changed role policy, skill, limit or workspace profile can require fresh approval. Model-backed reviews also need renewed approval after the UTC budget month changes. An older queue without a saved policy stays paused.
2. In **Settings → Workspace access**, compare the matching count with the source register. The confirmation lists eligible records by source type. It omits incident text and identifiers. If any matching record is uncertain, leave the batch paused. Approving releases only matching records. Reconcile the rest separately.
3. Open each assigned case on hold. Check the saved stages, evidence, budget and restrictions before resuming the team review. It still requires owner grades, follow-ups and a decision. A held review cannot be marked **Verified**.

## Recovery on a desktop

A supervisor holds the same workspace key in memory. If the child process exits with an error, it tries again after 2, 4 and 8 seconds. After five stable minutes the retry count resets on the next failure. A clean exit or an explicit stop ends supervision. A hung process, a supervisor crash or a sleeping laptop can still leave a gap. Watch the heartbeat independently and reconcile the source during recovery.

On the installed Windows desktop with the default workspace, start monitoring and choose **Set up sign-in restart** in Integrations. Confirm only on a trusted, single-user account. This creates a Startup shortcut called Hushcrew background reviews and saves a copy of the workspace key protected with [Windows DPAPI](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata). Software running as that account may be able to decrypt the workspace without your passphrase. The dashboard still requires your passphrase.

The next sign-in can restart monitoring. Check the heartbeat after login. Windows startup restrictions may prevent it. **Disable sign-in restart** removes the shortcut and key copy while leaving current monitoring active. **Stop monitoring** also revokes the current run. Check these settings again after an upgrade. On macOS restart monitoring manually.

## Optional Slack summaries

1. Create an [incoming webhook](https://docs.slack.dev/messaging/sending-messages-using-incoming-webhooks/) for an approved channel. Treat its URL as a secret.
2. In Integrations open Slack and enter the URL. It is kept in the encrypted workspace. Start monitoring. Only new, open, non-sample Standard feed cases qualify. Connecting again resets that cutoff.
3. Test with a fictional urgent event in a staging feed. Expect a case number and a status label for an unacknowledged urgent alert, overdue acknowledgment or held review. Messages omit the alert title, evidence, names and model output. Compare the number with the local inbox. Acknowledgment in Hushcrew stops further acknowledgment reminders.
4. A batch contains up to 20 updates. A 429 response triggers backoff. Four rate limits hold the batch. An ambiguous response or crash leaves an unconfirmed delivery. Check the case numbers and labels in Slack. Select **Already delivered** or **Allow retry** in Integrations. Retrying an accepted message may duplicate it. Closed cases drop out. Disconnect to remove the URL and stop retries. Revoke the webhook at Slack if it was exposed.

In the textfile metrics, `hushcrew_deliverypending` counts waiting updates and `hushcrew_deliveryerror` signals delivery trouble. Monitor these separately from Slack.

## Supervised Linux option

The source package includes [a systemd example](../distribution/hushcrew-watch.service). This is an administrator-deployed alternative to starting a desktop worker. Use a single host, one dedicated OS account and a local filesystem. Do not share SQLite files across machines. No system service is installed automatically.

1. Provide a dedicated hushcrew account, a read-only source checkout at /opt/hushcrew and an environment at /opt/hushcrew/.venv with the pinned engine dependencies. Create a private, owner-only workspace at /var/lib/hushcrew. Run the local setup under the same account and HUSHCREW_DIR. Configure sources and finish onboarding. Keep the desktop worker stopped.
2. For local sign-in, run the command below from the source directory as that account with the same workspace path. Enter the passphrase at the prompt to authorize supervised restarts. With a signed identity proxy, use the signed owner’s web controls instead. The service passphrase cannot renew a proxy grant.

```sh
HUSHCREW_DIR=/var/lib/hushcrew .venv/bin/python watch.py --enable
```

3. Provision the passphrase as an encrypted systemd credential named workspace using the host administrator’s credential process. The template expects /etc/credstore.encrypted/hushcrew.workspace. Check [systemd credential support](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html#LoadCredential=). Do not paste the passphrase into a unit, command line or environment variable. The supervisor supplies the runtime credential through CREDENTIALS_DIRECTORY.
4. Install the reviewed unit in the system service directory. Verify its paths, permissions and runtime on the target host, then enable the service through the administrator’s service manager. The underlying command is `watch.py --run`. It exits without starting when authorization has been withdrawn. A supervisor should restart on failure. An intentional stop requires a fresh authorization before restart.
5. Run the health probe independently under the same workspace account. Verify process failure, restart and host reboot in staging. A dashboard must use the same workspace directory, account and host. The service template is not a multi-user deployment.

## Health and recovery

Run the following in the matching source environment. For a managed setup set HUSHCREW_DIR to the service workspace first.

```sh
python watch.py --health
python watch.py --health --metrics /path/to/collector/hushcrew.prom
```

The probe needs no passphrase. It returns JSON and exits nonzero for stopped, stale, failed, overloaded or degraded service. The optional textfile contains aggregate counters. The probe must have write permission in the collector directory and the collector needs permission to read the file. Schedule the probe independently. Alert on a missing series, a heartbeat older than 125 seconds, a zero healthy gauge, a growing queue, held jobs or overdue alerts. Route alarms through the existing on-call system and test delivery to the designated owner. The monitoring dashboard alone cannot warn you of host failure.

For a graceful stop outside the dashboard, run `python watch.py --stop` under the same account and enter the workspace passphrase. Also stop the supervisor before maintenance. Verify the process has exited before making a raw folder backup. Close the client, take an access-controlled backup of the whole workspace and retain the passphrase separately. Folder exports remain plaintext. Test restoration in isolation without a network connection or running supervisor. Check case counts, queued jobs, source permissions and model caps before reauthorizing the restored workspace. Avoid operating two copies.

## Continuous review

Choose **Settings → Enable continuous review**. This also turns on automatic review for future owner-created cases and delegations. You can opt out when creating a case. Existing cases are unchanged. Only sanitized records should be added. Use Guided mode for local checklists or choose a model for generated text.

1. The chief assigns a specialist and schedules two owner checks with due dates. A separate reviewer checks the brief. The chief compares both accounts and prepares a handoff.
2. After grading the current brief, add new evidence to trigger another review and a new pair of checks. Previously assigned checks remain in the case. Marking the latest brief as a material error starts at most one correction per evidence version. A second error waits for you.
3. For unattended retries choose **Integrations → Start monitoring** and leave the machine awake. Completed stages are checkpointed. Each attempt may send the supplied record, profile, feedback and memory to the configured provider and use up to three model requests. Two retries are allowed. Check monthly request caps first. Review held cases manually.
4. Stop continuous review in Settings to revoke enrollment. Enabling again only covers future cases. Changing models, restoring a backup or turning off automatic review also ends enrollment. Reassigning an individual case removes it from the continuous workflow. Check Integrations separately to stop background monitoring and connected alert feeds.

Agents prepare records. The owner acknowledges alerts, verifies facts, grades work, completes owner checks and signs off. No remote remediation is performed.

## Restore a workspace

**Save first.** In Settings choose **Create recovery copy**. Hushcrew writes and decrypts a copy to verify it, then shows the file location. Copy that .hcrew file to a separate, access-controlled device. Keep the original passphrase separately. There is no passphrase reset. Keep your original folder and exported alert files until a recovery drill succeeds.

**Check restored memory before reconnecting.** Open **Settings → Recovery** and review paused notes by agent. Compare them with the current records before approving or removing each one. Review archived procedures in Learning and disabled local skills in Marketplace. Check current case restrictions separately. A backup cannot tell you about later withdrawals. [What gets held](Agent-Engine.md#after-restoring-a-backup)

**What survives.** Cases, notes, assignments, reviewer history, usage, role settings, memories and queued records are included. The copy omits directory links, employee accounts, invitations, saved connection credentials, live monitoring authorization, MCP connections and external files. Anything pasted into notes or evidence stays there. Treat the file as confidential. The copy uses AES-GCM with the existing workspace key and a fresh nonce. A restored vault uses a fresh salt. Use the same app version for recovery.

1. Stop monitoring and any service on the original host. Quit the app. Choose a clean OS account or an empty workspace on a trusted device. Keep the original workspace intact.
2. Create the folder `%USERPROFILE%\.hushcrew` on Windows or `~/.hushcrew` on macOS or Linux. If using `HUSHCREW_DIR`, use that empty directory instead. A legacy .wardline workspace may take precedence. Check the path in Settings first.
3. Put a regular copy of the selected file there, named exactly `restore.hcrew`. Avoid symbolic or hard links. Open the app. Choose **Restore workspace** after entering the original passphrase twice. If the ordinary unlock screen appears, stop and check the account and directory. The restore flow refuses to overwrite a workspace or import while a supervisor, worker or writer holds a lock.
4. Verify the latest case numbers, team, notes and queue count. Move the import file back to protected storage after checking the restored data. Record how long recovery took and which alerts arrived after the copy.
5. The restored workspace starts in Guided mode. In **Settings → Recovery**, compare each case, evidence revision, protection level and sharing setting with the current permission register. Apply any later restrictions from the case. If records are missing, leave the workspace paused. Confirm the review only after matching the current register. Approval records the reviewing owner and time. It cannot recreate old codes, accounts or worker grants.
6. Reconcile [monthly usage](#review-checkpoints-and-budget) before selecting a cloud provider. Reconnect the authorized source and model separately. Review the pending records and use **Settings → Workspace access → Approve matching queued records** only when appropriate. Reconcile missed events against the source before resuming monitoring on exactly one host. Verify one staged event and the heartbeat. [Workspace access](Workspace-Access.md) explains the one-way upgrade.

**Daily copies.** The first completed monitoring cycle each UTC day attempts a copy in the workspace recovery folder. It keeps the newest seven daily copies for that vault. Manual copies remain until removed. A sleeping or stopped worker creates no copies. A daily copy can miss later changes that same day. Local copies share the disk with the original. Make independent off-device copies at the interval your team requires.

If the dashboard shows **Recovery copy failed**, check storage, permissions and the 256 MiB copy limit. Move a damaged daily file aside for investigation. The worker retries on the next cycle and continues reviewing alerts. Confirm a fresh copy and a healthy probe. A successful write does not verify your off-device copy.

## Release rehearsal

Run `python tests/rehearse.py` from a source checkout with the engine dependencies. It uses temporary folders, local Guided reviews, 60 distinct fictional events, 10 duplicate deliveries and a separate restore. It checks unique case IDs, briefs, second opinions, queue drain and restored case contents after dropping worker authorization. It runs cycles back to back without a worker polling delay. Its timing cannot predict real provider latency or sustained capacity.

## Before any production use

This is a controlled pilot. Validate the real source and model with approved data, independent notification delivery, missed-event reconciliation, sustained peak throughput, retention, restore times and failover. Obtain independent security and privacy review. This release lacks multi-user identity enforcement, high availability, immutable remote audit storage and unattended pre-login startup on Windows and macOS. The encrypted workspace is rewritten on each checkpoint. Establish workload limits before deployment.

## Restricted cases and identity service

Follow the [operator guide](Access-Controls.md) for a named workspace, the optional signed proxy policy, a revocation drill and delivery reconciliation. Restarting a service without its proxy environment selects local mode. Keep the listener on loopback and verify the service environment before starting. A changed owner identity needs fresh sign-in and worker authorization. Do not enroll a proxy-backed installation in Windows sign-in startup.

## Review checkpoints and budget

On a scheduled, continuous or queued worker review, Hushcrew checks the evidence, owner scope, assignment, provider and model choices, role policies, installed capabilities and limits against the saved job. A missing or changed policy snapshot puts a pending job on hold. Older pending jobs can need manual review after upgrading. A changed source or expired permission must be reconciled before restarting automation.

Team reviews reserve the remaining steps under the writer lock before the first request. A saved brief and independent assessment need only one chief request. A fresh team review needs three. The worker also counts earlier requests, including timeouts, toward its job limit. An owner can start another attempt after a hold. All paths still enforce the workspace and role caps and any enabled API allowance on every request.

Use **Settings → Monthly budget → Reconcile usage** after a restore and whenever provider records become available. Compare the current UTC month’s request totals by role with trusted usage records. Include retries and interrupted requests. Enter the internal cents reserved and the API charges confirmed to date separately. Verify the figures before confirming. Reservations and request totals cannot decrease. Leave cloud connections paused when records are missing. Reconciliation never selects a provider, reconnects credentials or restarts a job. [Budget controls and tests](Phase-G-Budget-Validation.md)

When a review is held, inspect the case, permissions, evidence and usage. Reconnect an approved source if required. The owner can explicitly resume from the case under current permissions. A saved peer opinion is used only when it matches the current brief and evidence. An interrupted provider request may have consumed budget even when the result was never saved. No job can mark the case verified.

Run `python tests/rehearse.py` to check the disposable 60-case queue, 10 duplicate inputs, two tasks per case, independent reviews and offline restore. The fixture checks the saved digests after restore and requires the owner’s decisions to remain pending. It uses Guided mode. Run `python -m unittest discover -s tests -p "test_worker_recovery.py"` to exercise interrupted writes, repeated approval attempts, UTC rollover, signed owner rotation and mid-request revocation with test providers. Live provider recovery, external delivery and sustained production load require separate validation.
