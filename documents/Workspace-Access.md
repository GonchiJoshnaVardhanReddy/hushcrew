# Workspace access

**Phase B · Local web build · 19 December 2026**

## Choose a workspace

Each branch and department gets its own local Hushcrew process, encrypted vault, owner passphrase, agents, history, usage limits, alert folders, recovery copies, worker locks and health counters. A branch owner can read the entire contents of that one workspace. A review code can open a single evidence copy. There is no shared company directory.

Install the web requirements in a Python 3.12 virtual environment. For an existing private workspace use `python start.py --web`. To try two independent groups, open two terminals in the source folder.

| Group | Start command | Local address |
| --- | --- | --- |
| East SOC | `python start.py --web --branch east --department soc --port 8742` | [East](http://127.0.0.1:8742/) |
| West SOC | `python start.py --web --branch west --department soc --port 8743` | [West](http://127.0.0.1:8743/) |

Use different strong passphrases. Confirm the branch and department at login and in **Settings → Workspace access** before creating records. Each name starts with a lowercase letter and uses up to 32 lowercase letters, digits or hyphens. The branch name `private` is reserved. A new name selects a new location. The port only determines which server the browser reaches.

A named workspace lives under `spaces/b-<branch>/d-<department>` inside `HUSHCREW_DIR` or the default `~/.hushcrew`. Keep it on a trusted local disk. A separate service or a `watch.py` command must have the same base directory and the matching `HUSHCREW_BRANCH` and `HUSHCREW_DEPARTMENT` environment variables. Workers launched in the web app inherit these. Windows sign-in restart is restricted to the default installation.

## Who can see what?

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

Use the recovery export for transfers. A raw database copy can retain historical authorizations. The application cannot enforce a later revocation on an independently copied database. Protect every copy and the underlying OS account. Input JSON exports and health counters are stored outside the vault.

## Verification and remaining work

Two simultaneous local processes were tested with identical synthetic credentials and alert IDs. Their cases, inboxes and review grants remained separate. An upgrade from the Phase A source and a separate restore preserved the case, four run records, the original appointment and a linked lesson. The automated tests include invalid names, missing scope, blocked migration, wrong-location restore, code expiry, revocation, evidence edits and replay after restore.

This is a local deployment for a trusted OS account. Anyone controlling that account can access files and processes. Keep the service on loopback. Individual employee sign-in, central membership revocation, distinct administrative roles, cross-branch publication and an independent security assessment remain open. The review code grants read-only access to evidence and carries no authority over agent work.

See [Implementation-Plan.md](Implementation-Plan.md), [Verification-Plan.md](Verification-Plan.md) and [the access tests](../tests/test_boundaries.py).
