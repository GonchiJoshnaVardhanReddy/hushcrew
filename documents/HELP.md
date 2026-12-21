hushcrew by rahasec
Web update · For previous desktop instructions see below

Choose **Settings → Case protection** before importing alerts. Standard follows workspace permissions. Local permits local Ollama or Guided. Sealed uses Guided only. In a case, **Tighten protection** also restricts cases that relied on its saved notes or procedures. This cannot be reversed. Review the confirmation before changing access, connecting a service or closing a case. If a Slack delivery is uncertain, check the channel before allowing another attempt.

**Verify a team case.** The second reviewer reads the evidence without seeing the first draft. Check all three reviews, grade each and complete follow-ups. The Verification card lists anything missing. Choose **Record decision → Verified** only when the evidence supports the findings. Compare each cited statement with its source and check its box. If a finding is wrong or lacks a source, request a new brief. **Risk accepted** is a different decision and requires an expiry date.

**Correct an agent’s memory.** Open Security team, select an agent, then choose Memory. Select **Edit** to update the text, scope, priority or expiry date. Select **Review note** if the source changed or the note expired. Check the evidence and choose **Approve revision**. To renew an expired note, choose a future date or clear the date. These changes affect future recall. Previous records and backups can still contain earlier information.

[Step-by-step web guide](Access-Controls.md) · [How memory works](Agent-Engine.md#how-memory-works)

Desktop 0.11.0  /  Local security desk

Get started

1. Set a passphrase with at least 10 characters. Store it safely. There is no recovery key. Returning users can use their existing Wardline passphrase.
2. Select Guided mode for an offline walkthrough. Then name your chief and choose a voice and suit. The six prompts help your chief understand the work you want to review. Keep secrets out of your answers.
3. Follow the guide, or reopen Quick guide from the sidebar at any time.
4. Choose New case from Inbox. For a sample, choose Access review and enter a fictional note such as “Three approvals have a date. One is awaiting the owner’s response.” Add the register reference and owner.
5. Choose Team review to request a specialist brief, a second opinion and your chief’s handoff. You can also use Chief chat → Delegate to request these together. If a review pauses, check your limits and resume inside the existing case.
6. Verify what each agent wrote against your source. Grade each record and enter your reasoning. The case owner decides whether to sign off. This desk reviews supplied records. It can read exported alerts or selected PagerDuty incident metadata.

## Model access in the web source

Set model permissions on the connection screen or in **Settings → Model access → Edit access**. Each task defaults to the selected provider. To keep prompts local, use **Limit all to local models**, save and choose Guided mode or local Ollama. Model catalog discovery and other integrations have separate network settings. Restrict employee sharing separately.

Changing case permissions, notes or vector ranking pauses automatic review and sources. It cancels scheduled reviews and requires renewed consent for the existing queue. Reconnect older custom MCP servers before browsing. [Read the setup and recovery steps](Model-Access.md).

## Employee access in the web source

Use **Settings → Employee access** to give a named person one assignment. Check the selected item before sharing. Use **Switch to team sign-in** for a supervised session lasting up to an hour. Use **Lock** to end all employee sessions. For [linked branch accounts](Workspace-Access.md#link-an-employee-across-branches), the private owner can select **Settings → Branch directory → Revoke all links**. Revoke independent accounts and review codes separately. **Workspace access → Restrict sharing** permanently blocks employee delegation and codes for one case. It leaves model calls and notifications enabled according to their existing settings. Background monitoring keeps its own authorization. [Setup, limits and recovery](Workspace-Access.md#invite-an-employee).

Appearance

Use the Light or Dark button on the entrance or top bar at any time. The web and desktop apps remember their choices separately on this device. The web app starts with the browser preference. The native app starts in light mode.

Connect an application

1. Start in Guided mode with fictional data. Open Integrations and choose Send test alert. A sample case should appear with a specialist brief, peer review, chief handoff and two to-dos. This test exercises the case workflow directly.
2. Choose Custom app, Grafana or Alertmanager. On the web, open View details first. Choose Connect and watch. Each source has its own local folder. Copy its path and use the Example JSON shown there.
3. Test the folder itself by saving the sample as a UTF-8 file named first.json in that folder. Choose Check now. Return to Inbox and open the new case. Check now again should skip that event.
4. Have your application or an existing export job write a separate file per event. Write a temporary file and rename it to end in .json when complete. For remote Grafana or Alertmanager, an exporter on this computer needs to deliver the saved notifications. Hushcrew does not host a webhook.
5. Check Integrations for errors. Correct any files with missing fields. Disconnect to stop reading a folder. Disconnecting keeps imported cases and original files. Archive the files separately after you confirm import.

Custom app example

    {
      "id": "billing-42",
      "title": "Audit export delayed",
      "summary": "The billing audit export has no receipt for this period.",
      "priority": "High"
    }

Use unique IDs up to 100 characters per event in the Custom app folder, a title up to 130 characters and a summary up to 3,000 characters. Choose Urgent, High, Normal or Low. Normal is the default. Keep each file under 64 KiB. Repeating a source and ID never updates the original case. Add evidence inside that case for corrections.

Grafana and Alertmanager accept standard saved notification envelopes with 1 to 50 entries in alerts. Each firing entry needs status, fingerprint, startsAt, labels.alertname and annotations.summary or annotations.description. The optional labels.severity sets priority. Hushcrew uses the fingerprint and start time together to identify repeats. Resolved records are skipped. They never close a case. Other fields such as URLs and dashboards are ignored.

What runs automatically

- Connecting a source authorizes team reviews for that source, even if automatic review is off for manual cases. The default folder check takes one alert every 30 seconds while open, unlocked and idle.
- To continue after locking or closing, choose Integrations → Start monitoring. Read the consent message. The worker holds the key in memory and processes up to ten jobs per cycle while the computer is awake. Stop monitoring before an upgrade, backup or uninstall. After reboot restart monitoring manually unless you enabled Windows sign-in restart. Integrations also offers optional Slack status updates. OPERATIONS.md explains supervised Linux startup.
- To read from PagerDuty, open Integrations → PagerDuty, select the account region, enter one service ID and a read-only API key, then verify. Start monitoring for automatic import. The cloud check polls open incidents. It cannot change your provider’s records.
- Acknowledge an alert to record who picked it up. The first response targets are 15 minutes for Urgent, one hour for High, four hours for Normal and one day for Low. The health check and activity log flag overdue cases. Acknowledgment leaves the case open.
- The chief assigns an eligible reviewer. The team prepares the brief, second opinion and handoff. The owner gets two follow-ups. A paused case keeps completed steps. Check the budget and provider before choosing Resume review. The crew cannot change the connected application or sign a decision.
- Guided mode uses templates. With a model connected, a team review can use three requests per attempt, with up to two automatic retries for background reviews and share the supplied alert, profile and relevant agent context with that provider. Set role and workspace limits before connecting. Model changes can pause connections. Reconnect each source after checking the new settings.
- Only allow trusted exporters to write into the dedicated folders. They contain plaintext files outside the encrypted case store. Exclude secrets, personal data and raw logs. Use a small queue and archive processed files. All .json files are reconsidered on each pass.

Plans and to-dos

Open a case to see who owns each step and what has been completed for the current evidence. On the web choose Follow-ups, then Plan to-dos. On desktop use Plan to-dos next to Review plan. Guided mode applies a workflow checklist. A connected model uses one request for up to three suggestions. Hushcrew sets the owner and default due dates. Urgent is due today in UTC, High in one day, Normal in three days and Low in seven days. Dismiss irrelevant chief suggestions. Only mark a task done after checking it. Use Add follow-up for a custom owner and deadline. Ask your chief “What’s due?” for upcoming dates.

Your inbox

Choose Open, Needs review or Urgent to filter the queue. In the web app, select a row to preview the evidence and most recent note. Open the full case to review the work. All cases includes completed reviews and search. Chief chat and the team directory are always available in the sidebar.

Locker and promotions

Each completed run earns 5 XP. A correct grade adds 15 XP. A good escalation adds 5 XP. Grades also affect the separate performance score below. XP has no effect on access, case assignment or replacement. Each new appointment starts from zero.

- Deckhand starts at 0 XP with the standard kit.
- Navigator unlocks a sea-glass earring at 25 XP.
- First mate unlocks aurora plumes at 75 XP.
- Commodore unlocks pilot goggles at 160 XP.

Choose Locker on a desktop profile to equip an unlocked item. First watch recognizes a completed run. Steady hand recognizes three correct grades. Signal raised recognizes a good escalation. Chart maker recognizes an approved reusable check. Ranks and badges reflect the records in the workspace.

Your crew

Open Security team to see ten roles. Hire someone, or allow the chief to fill a qualified role during assignment. On a profile, Customize changes name, voice, suit, SOUL.md and USER.md. Import and export use your operating system’s file dialogs. Exported notes are unencrypted. The instructions describe preferences and cannot grant extra tools.

Memory shows recent context by case and longer-lived private notes. You can prioritize a note, set an expiry, remove it or clear a case’s recent context. These changes leave original records in place. Learning lists reusable checks. Review and approve them before reuse. No model weights are trained.

Your grades affect an appointment’s score. Correct earns two points, good escalation earns one, blocked leaves it unchanged, and a material error costs two points. Grading never replaces an agent. Earlier strike counts are historical only. Choosing Replace yourself transfers open assignments to a successor. Personal notes, identity and scores stay with the prior appointment. The remaining role budget carries over.

Settings and control

Guided mode uses templates. Ollama uses a local model you have already installed and started. OpenAI API requires a key, and optional account consent depends on provider support. Connected providers can receive workspace context. Check their terms before sharing data. The request cap counts requests rather than money. Switching providers or models resets automatic review.

The Marketplace includes reviewed local skills, plugins and a bundled MCP handbook. Custom MCP connections allow resource discovery and selected text reads. Tools listed by custom servers are not run. Agent runs shows actual recorded work. Character movements are illustrative. Turn them off in Settings.

Shortcuts

Use Ctrl on Windows and Linux, or Command on macOS.
1 opens Inbox. 2 opens Chief chat. N opens New case. K finds cases. L locks the workspace. Comma opens Settings. R reloads the workspace.

Privacy and exit

Stop monitoring in Integrations before you quit if you want all review work to end. Closing the window alone leaves an enabled worker running. Finish an active review first. Before copying or restoring data, close all instances. Settings lists your workspace folder. Back it up together with any manually exported files. For a shared machine, use a separate operating-system account. This preview is built for a single owner.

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
3. Put a copy of the selected file there, named exactly `restore.hcrew`. Open the app. Choose **Restore workspace** after entering the original passphrase twice. If the ordinary unlock screen appears, stop and check the account and directory. The restore flow refuses to overwrite a workspace.
4. Verify the latest case numbers, team, notes and queue count. Move the import file back to protected storage after checking the restored data. Record how long recovery took and which alerts arrived after the copy.
5. The restored workspace starts in Guided mode. Review model limits and reconnect authorized sources and notifications. Restored jobs stay on hold. Reconnect the original source and model, then use **Settings → Workspace access → Approve matching queued records** in the web app. Existing review codes and scheduled jobs are discarded. [Workspace access](Workspace-Access.md) explains the one-way upgrade. Reconcile missed events against the source before resuming monitoring on exactly one host. Verify one staged event and the heartbeat.

**Daily copies.** The first completed monitoring cycle each UTC day attempts a copy in the workspace recovery folder. It keeps the newest seven daily copies for that vault. Manual copies remain until removed. A sleeping or stopped worker creates no copies. A daily copy can miss later changes that same day. Local copies share the disk with the original. Make independent off-device copies at the interval your team requires.

If the dashboard shows **Recovery copy failed**, check storage, permissions and the 256 MiB copy limit. Move a damaged daily file aside for investigation. The worker retries on the next cycle and continues reviewing alerts. Confirm a fresh copy and a healthy probe. A successful write does not verify your off-device copy.
