# Workspace access

**Phase B · Web source · 19 December 2026**

[Case levels, branch checklists and optional signed identity](Access-Controls.md) add controls to the local accounts below. Active sharing requires Standard protection. With a signed proxy, bearer review codes are disabled and owner and employee logins require the matching signed identity.

## Choose a workspace

Each branch and department gets its own local Hushcrew process, encrypted vault, owner passphrase, agents, history, usage limits, alert folders, recovery copies, worker locks and health counters. A branch owner can read the entire contents of that one workspace. Employees sign in to one assigned task. A separate review code can open a single evidence copy. The private workspace owner can manage revocation across explicitly linked branch accounts on this computer.

Install the web requirements in a Python 3.12 virtual environment. For an existing private workspace use `python start.py --web`. To try two independent groups, open two terminals in the source folder.

| Group | Start command | Local address |
| --- | --- | --- |
| East SOC | `python start.py --web --branch east --department soc --port 8742` | [East](http://127.0.0.1:8742/) |
| West SOC | `python start.py --web --branch west --department soc --port 8743` | [West](http://127.0.0.1:8743/) |

Use different strong passphrases. Confirm the branch and department at login and in **Settings → Workspace access** before creating records. Each name starts with a lowercase letter and uses up to 32 lowercase letters, digits or hyphens. The branch name `private` is reserved. A new name selects a new location. The port only determines which server the browser reaches.

A named workspace lives under `spaces/b-<branch>/d-<department>` inside `HUSHCREW_DIR` or the default `~/.hushcrew`. Keep it on a trusted local disk. A separate service or a `watch.py` command must have the same base directory and the matching `HUSHCREW_BRANCH` and `HUSHCREW_DEPARTMENT` environment variables. Workers launched in the web app inherit these. Windows sign-in restart is restricted to the default installation.

## Invite an employee

Start with a fictional case on a trusted local computer. Browser tabs in the same profile share the session. Use separate profiles for simultaneous users. Never give an employee the owner passphrase or access to the owner’s browser profile, password manager or OS account.

1. As owner, open **Settings → Employee access → Invite employee**. Choose a unique login and one assignment. Review the evidence or exact proposal before sharing. Invited and completed accounts still count toward the limit of 100 accounts.
2. If the account needs a [directory link](#link-an-employee-across-branches), complete the link before sending the invitation. Give the intended person their login and one-time invitation through a trusted private channel. The invitation expires after 30 minutes. Anyone with both values and local server access could claim it first. The app does not verify the recipient’s employment.
3. For a supervised handoff, choose **Switch to team sign-in**. This ends the owner browser session and allows employee sign-in on this server for up to one hour. Use a separate browser profile for the employee. Alternatively, keep the owner session open in a private profile during the review.
4. The employee chooses **Employee sign-in → Use a one-time invitation**, enters the login and invitation, and chooses a personal passphrase of 15–256 characters. Later sign-ins need just that login and passphrase while team access is open. Sign out when finished.
5. The owner chooses **Refresh access** to see new activations or **Recent decisions** to read the newest 50 results. Choose **Reassign** to replace an active employee’s assignment. A new sign-in is required. If an invitation expires, a passphrase is lost or a recipient changes, revoke the account and invite again.

| Role | What the employee can see | Permitted action |
| --- | --- | --- |
| Case reviewer | One case number, title, workflow, priority, source and full evidence | Return one assessment and a note to the owner. This never grades an agent, closes a case or enters agent memory. |
| Learning approver | One pending rule, its proposed text, origin, version and whether it replaces a rule | Approve the displayed text unchanged or reject it. Approval can change future matching work. Inspect the full proposal first. |
| Notification operator | Whether the assigned Slack connection is available | Disconnect that connection once. The URL is hidden. Only the owner can reconnect it. Older connections need an owner reconnect before delegation. |

The owner alone manages accounts, sources, credentials, monitoring, budgets, agent runs, grades, recovery and case closure. Employee actions are committed directly with the current assignment. They cannot enqueue work. A separate process may continue previously authorized owner jobs. Disconnecting Slack cannot recall messages already sent.

```mermaid
flowchart TD
    A["Employee request"] --> B{"Open workspace and valid session?"}
    B -->|No| X["Deny access"]
    B -->|Yes| C{"Valid grant and any required directory link?"}
    C -->|No| X
    C -->|Yes| D{"Assigned item unchanged?"}
    D -->|No| E["Hide item and require reassignment"]
    D -->|Yes| F{"Request type"}
    F -->|Read| G["Show assigned fields"]
    F -->|Allowed decision| H["Record once and close assignment"]
    F -->|Other| X
```

### Revocation and recovery

**Revoke** removes the account from this workspace. After a successful save the server refuses its next read and write. If another job holds the writer lock, retry and confirm the account disappears. The employee browser checks every 15 seconds when free and on return to a visible tab. Background tabs can be delayed. Revocation cannot remove material someone has already copied or seen.

**Lock** ends all employee sessions on this web server. A fresh owner sign-in or a server restart also clears them. Employee sessions expire after 15 minutes without a qualifying request or one hour total. The automatic check never extends either limit. Reloading the employee page refreshes the idle timer. A second sign-in to the same account replaces the first session. The employee passphrase can only authenticate while the workspace key is available to the server.

Assignment changes require new permission. Editing evidence, revising a pending procedure or reconnecting Slack makes the previous item unavailable. Reusing a login after revocation creates a new account ID. Recovery exports retain recorded decisions and private reviewer notes. They omit invitations, account credentials, current grants and sessions. Reissue accounts after a restore. Revoke separate evidence codes independently.

## Link an employee across branches

Use this when the same person reviews work in several departments. Each login keeps its own passphrase and assignment. A link lets the private owner stop those logins together. It gives nobody access to another branch’s cases.

### Set up once on one trusted computer

Stop previous workers and clients. Keep protected backups. Start every server and worker from the same updated build. Point `HUSHCREW_DIR` to the same absolute base folder in every process. For an existing installation use its current folder, including any legacy location. Leave `HUSHCREW_BRANCH` and `HUSHCREW_DEPARTMENT` unset for the private server. Keep the servers on loopback.

Start `python start.py --web --port 8741` and finish setup as the private owner. Start the branches on separate ports using the commands above and complete their setup. The private owner manages links. The branch owners manage their own invitations, assignments and local revocations.

### Approve one link per account

1. **Branch owner** — In **Settings → Employee access**, choose **Link account → Create branch request** for an existing employee or pending invitation. Creating the request immediately ends access and replaces the grant. Copy the request now and give it privately to the directory owner. It contains the branch, department and login.
2. **Private owner** — In **Settings → Branch directory → Approve link**, paste the request. Confirm the account details and the person’s identity with the branch owner through a separate trusted channel. Select an existing person or enter a unique label, confirm the check and approve.
3. **Branch owner** — Refresh access and check for **Linked**. Existing employees sign back in. New employees use their original invitation. The single-use request and the employee invitation each expire 30 minutes after their own creation. Approval does not restart the invitation clock. If either is lost or expires before use, revoke the branch account and invite again.
4. **Other branches** — Repeat these steps for each account. Select the same directory entry for that person. Identical names or passwords never connect accounts automatically.

### End access

In the private workspace select **Settings → Branch directory → Revoke all links → Confirm revocation**. After the save, all approved links for that person permanently stop working. This covers open sessions on the next request and invitations that have yet to be claimed. Refresh the branch view to see the change. The branch owner can remove the disabled accounts to free their slots. To correct a mistaken link, revoke the individual account locally and start with a fresh invitation.

Accounts without a link, including private workspace employees, require separate local revocation. Review codes, owner sessions and existing owner jobs have separate permissions. Check for any independent accounts or pending requests during offboarding. No action can recall previously viewed information or completed work.

| Branch status | What to do |
| --- | --- |
| Local | Manage in the branch. No directory decision applies. |
| Pending | Access is blocked. Verify the one-time request with the private owner. |
| Linked | Normal local assignment and session checks apply. |
| Revoked | Keep blocked. Remove the local account when appropriate. |
| Unavailable | Keep blocked. Check the private workspace path, file access and version before trying again. |

### How the check works

The [directory service](../hushcrew/access/staff_directory.py) stores names and the list of links inside the private encrypted vault. The branch SQLite table `staff_requests` stores request fingerprints. The private table `staff_links` contains fingerprints and an enabled flag. The private owner sees account labels, branch, department, login and link times. The directory does not include case text. Protect the files and operating system account against modification.

A branch checks the private vault identity and current decision on each protected operation. It holds the directory read transaction through a branch decision so a revocation cannot finish midway through that save. Keep the default SQLite DELETE journal mode. A missing or replaced directory blocks linked accounts. The private owner can sign out after approval. This setup provides no remote login, single sign-on or multi-factor authentication.

## Restrict evidence sharing for a case

Choose **Settings → Workspace access → Restrict sharing**. Confirm the case and choose **Disable evidence sharing**. This one-way change invalidates review codes and branch checklists, stops exports and blocks employee access to this evidence and linked proposals. It follows saved links to cases that used this guidance. An already signed-in employee loses the item on the next read. Other assignments stay available.

The owner can still open the case. This control leaves agent work, model requests and notifications in place. It stops cross-case reuse of linked notes and procedures. Review those settings separately before adding sensitive material. A person may retain a copy seen before the change.

## Share a read-only evidence copy

| Operation | Owner | Holder of a valid review code |
| --- | --- | --- |
| Read selected title, priority, source, workflow and evidence text | Yes | Yes |
| Browse other cases, related titles, comments, runs and memory | Yes | No |
| Read queue counts, budgets, settings and health | Yes | No |
| Execute reviews, grade work or approve learning | Yes | No |
| Connect services, issue or revoke access, or create backups | Yes | No |
| Read another workspace with this session or code | No | No |

1. The owner selects **Settings → Workspace access → Share evidence**. Check the entire selected evidence and source for private information first. Choose the case, label and duration. Copy the code while it is shown.
2. Give it only to the intended reviewer through a trusted channel. Keep the owner session private. Lock the workspace before handing over the device. The reviewer uses **Open a case with a review code** on the locked local page.
3. The code works for up to 24 hours. The dialog closes at expiry or after five minutes. A user who still has a valid code can reopen the evidence. The recipient label is for the owner’s reference. Anyone with the code and access to that server can read the copy.
4. Select **Revoke** to prevent future reads. Amending the evidence also invalidates its codes. Revoking cannot erase a copy, screenshot or already open view. Locking the owner session alone leaves explicitly shared copies available.

```mermaid
flowchart TD
    A["Local request"] --> B{"Credential"}
    B -->|Employee| L["Check assigned task as shown above"]
    B -->|Owner| C["Verify vault and location"]
    C -->|Valid| D["Validate record scopes"]
    C -->|Mismatch| E["Deny"]
    D -->|Valid| F["Owner workspace"]
    D -->|Mismatch| E
    B -->|Review code| G["Find encrypted case copy"]
    G --> H{"Valid and unexpired?"}
    H -->|No| E
    H -->|Yes| I["Read five evidence fields"]
```

## Upgrade an existing private vault

1. Stop monitoring and any service with the previous version. Close other clients. Make a verified, protected backup outside the workspace. Retain the old installation and original copy for recovery.
2. Start the updated web source without branch flags for an existing private workspace. At login confirm the upgrade and enter the passphrase. The format change is one way. Older clients cannot read the upgraded database.
3. The upgrade checks process locks, assigns a private workspace ID and owner ID, links follow-ups and case notes, and verifies an encrypted recovery copy before committing. The new copy is a recovery export with credentials and live grants omitted. Keep the original backup as well.
4. Check case and agent counts. Notes with unresolved source numbers remain encrypted in quarantine, outside agent recall. Settings shows how many were set aside. Investigate them using the original backup before re-entering reviewed guidance. Duplicate case numbers or inconsistent links stop migration.
5. Review model settings, connections and queued records before enabling any work. The upgrade clears monitoring and scheduled grants, source enrollment, continuous work and notification settings. It retains the existing private model and MCP configuration. No private records are automatically reassigned to a named group.

If an upgrade fails, keep the old files intact, keep the old worker stopped and resolve the reported lock, data or storage issue. Never open the same folder with two versions. A successful upgrade cannot be reversed in place. A rollback uses the separately retained original copy on an isolated host.

## Recover without reviving access

Use a fresh directory and the same branch and department, or the default private location for an older unscoped copy. Restore the encrypted `.hcrew` export and compare case numbers, source records and task counts. Restores use Guided mode, without connections, review codes, active worker credentials or scheduled jobs. Reconnect approved sources and models. After reconciling the backlog, choose **Settings → Workspace access → Approve matching queued records**. Only entries matching the original source and model settings can be released. Start monitoring separately.

Recovery exports omit directory people and links. Recreate accounts and verify every new link after restoring. Restoring only the private vault can leave older branch links unavailable. Revoke those local accounts and reissue them. Use the recovery export for transfers. A raw database copy can retain historical authorizations. The application cannot enforce a later revocation on an independently copied database. Protect every copy and the underlying OS account. Input JSON exports and health counters are stored outside the vault.

## Verification and remaining work

Two simultaneous local processes were tested with identical synthetic credentials and alert IDs. Their cases, inboxes and review grants remained separate. An upgrade from the Phase A source and a separate restore preserved the case, four run records, the original appointment and a linked lesson. The automated tests include invalid names, missing scope, blocked migration, wrong-location restore, code expiry, revocation, evidence edits and replay after restore.

This is a local deployment for a trusted OS account. Anyone controlling that account can access files and processes. Keep the service on loopback. The optional identity proxy and cross-branch checklist sharing were tested locally. Production identity synchronization and an independent security assessment remain open. The review code grants read-only access to evidence and carries no authority over agent work.

The same employee login and passphrase were tested on two local branches. Invitations were rejected outside their source branch. Revoking one account kept the other branch available. The browser test covered enrollment, review, reassignment, revocation and clearing another owner tab during handoff.

The [four-server browser test](../tests/check_directory.py) covers revocation of a signed-in employee and an unused invitation, a same-name independent login, destination-bound checklist sharing and revocation, sealed evidence and a narrow mobile view. Run `python tests/check_directory.py` with Playwright and a local Chromium binary specified by `CHROME`.

Review [employee tests](../tests/test_members.py), [browser checks](../tests/check_browser.py) and [membership code](../hushcrew/access/members.py). Technical references include the OWASP [authorization](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html) and [password storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) guides.

See [Implementation-Plan.md](Implementation-Plan.md), [Verification-Plan.md](Verification-Plan.md) and [the access tests](../tests/test_boundaries.py).
