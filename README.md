# Hushcrew by RahaSec

A local workspace for reviewing security alerts. Your chief assigns a specialist, a teammate checks the findings and you decide what happens next.

**[Install](#start-in-the-browser)** · [Try the offline demo](docs/hushcrew-Preview.html) · [Source map](#source-map) · [Rust components](rust/recall/README.md) · [Technical guide](documents/README.md)

![Hushcrew web inbox with the case queue, evidence and team handoff](docs/screens/Inbox.jpg)

[Light theme](docs/screens/Inbox.jpg) · [Dark theme](docs/screens/Inbox-dark.jpg) · [Mobile](docs/screens/Inbox-mobile.jpg) · [Team](docs/screens/Team.jpg) · [Integrations](docs/screens/Integrations.jpg)

## Start in the browser

**Install Hushcrew Web** with the command for your computer. Use a regular account with internet access. Setup installs Python and the app dependencies for you. Each command checks the installer’s SHA-256 before running it. [Review the Windows script](install.ps1) or [the Mac and Linux script](install.sh).

**Upgrading an existing workspace?** First stop monitoring in Integrations, close all Hushcrew processes and back up the whole workspace. The database upgrade is one way. [Check your data location and restore options](documents/Workspace-Access.md).

### Windows PowerShell

```powershell
& { $p=New-TemporaryFile -ErrorAction Stop; try { Invoke-WebRequest -UseBasicParsing 'https://raw.githubusercontent.com/GonchiJoshnaVardhanReddy/hushcrew/e4abfd6ec3ead34fe3e15a603c37c1f8a292ebb8/install.ps1' -OutFile $p.FullName -ErrorAction Stop; if ((Get-FileHash $p.FullName).Hash -ne 'f90a1728060d73e9866ab6327a306d33037771c02c8629ae40c9301ae099febf') { throw 'Checksum mismatch' }; & ([scriptblock]::Create([IO.File]::ReadAllText($p.FullName))) } finally { Remove-Item -LiteralPath $p.FullName -Force } }
```

### macOS and Linux Terminal

```sh
(set -e; p=$(mktemp); trap 'rm -f "$p"' EXIT; curl -fsSL 'https://raw.githubusercontent.com/GonchiJoshnaVardhanReddy/hushcrew/e4abfd6ec3ead34fe3e15a603c37c1f8a292ebb8/install.sh' -o "$p"; if command -v sha256sum >/dev/null; then sum=$(sha256sum < "$p"); else sum=$(shasum -a 256 < "$p"); fi; [ "${sum%% *}" = '3b2a91eadb71a4db7e5c9770161e076cc7c00820ecba542ac76f25fa9ae9c415' ] || { echo 'Checksum mismatch' >&2; exit 1; }; sh "$p")
```

The app opens at [127.0.0.1:8741](http://127.0.0.1:8741/). Keep the server window open. Reopen from **Hushcrew Web** in Windows Start, **Hushcrew Web.command** in your Mac’s Applications folder or `~/.local/bin/hushcrew` on Linux. [Installation, updates and removal](INSTALL.md#web-installation).

### Explore the workspace

Open the [offline demo](docs/hushcrew-Preview.html) and choose **Open sample inbox** for a tour with fictional records. Reloading clears your changes.

**Testing the development branch?** The install commands above still fetch the pinned release. From a checkout with Python 3.12, run `python -m distribution.build_web --check` to verify the development ZIP offline. Run `python -m distribution.check_web` to install and reopen that ZIP in a temporary home. This second check downloads the pinned runtime manager and dependencies. It leaves your existing launcher and workspace alone. [Development checks](documents/Verification-Plan.md#development-package-checks)

Press **Ctrl K** or **⌘ K** to find a page, case or active agent. In Inbox, press **/** to search the queue, **↓** to focus results, then **↑** or **↓** to preview cases and **Enter** to open one. On a phone, swipe through the case cards and tap to preview. Filter by review stage to see who needs to act next. Search Settings to jump straight to the matching controls.

## Source map

| If you want to change… | Start here |
| --- | --- |
| Agent plans, roles, memory or task execution | [hushcrew/agents](hushcrew/agents) |
| Rust components | [Note and case matching](rust/recall/src/lexical.rs) · [Vector scores](rust/recall/src/lib.rs) · [Review deadlines](rust/recall/src/schedule.rs) · [MCP streams](rust/recall/src/stream.rs) · [MCP previews](rust/recall/src/resource.rs) |
| The browser interface | [static](static) · [TypeScript inbox](static/shift.ts) |
| The local API | [hushcrew/web](hushcrew/web) |
| Case protection, people or model permissions | [hushcrew/access](hushcrew/access) |
| Alert sources, MCP servers or model connections | [hushcrew/integrations](hushcrew/integrations) |
| Case records, backups or workspace locks | [hushcrew/core](hushcrew/core) |
| Monitoring, sign-in or cleanup | [hushcrew/operations](hushcrew/operations) |
| The legacy Qt client | [hushcrew/desktop](hushcrew/desktop) |
| Packaging or installation | [distribution](distribution) · [Release bundles](downloads) |
| Tests and evaluations | [tests](tests) · [tools](tools) · [Examples](examples) |

Python coordinates reviews, checks permissions and talks to MCP servers. The [Rust extension](rust/recall/README.md) builds and searches private note indexes, compares eligible case titles, scores local embeddings, orders review deadlines, assembles streamed MCP events and prepares large multipart text previews. The web installer bundles it on Windows x64, Apple Silicon and Linux x64 with glibc 2.34 or later. Other platforms retain the portable Python implementation. Use `python start.py --runtime-info` in a source checkout to see which components are available.

[How agents work](documents/Agent-Engine.md) · [User guide](documents/HELP.md) · [API](documents/API.md) · [Operations](documents/OPERATIONS.md)

## Workspace controls

**Independent team reviews.** The specialist and a second role assess the evidence separately. The chief compares the saved results. Open **Verification** in the case to see missing steps and compare findings with their source passages. [Review workflow and sign-off](documents/Agent-Engine.md#independent-team-review)

**Agent memory.** Open **Security team → agent → Memory** to edit approved notes or renew an expiry. A correction removes dependent replies and excerpts from future model inputs. After restoring a backup, open **Settings → Recovery** to check paused notes before approving them again. [How the encrypted index and corrections work](documents/Agent-Engine.md#saved-notes-and-corrections)

**Case protection.** In Settings, Local permits Guided and local Ollama. Sealed permits Guided only. Both block evidence downloads, shared reviews and Slack. [Case levels, confirmations and signed identity](documents/Access-Controls.md).

**Local branch directory.** [Link each branch account](documents/Workspace-Access.md#link-an-employee-across-branches) to a verified person for one-step revocation on this computer. Use **Settings → Workspace access → Restrict sharing** to permanently block employee review and review codes for a case. Model and notification settings are separate.

**Model access.** Choose which tasks can use cloud models, local Ollama or no model. Set this before onboarding or in **Settings → Model access**. Changing case or memory permissions pauses automatic reviews and sources. [See how to resume and reconnect existing MCP servers](documents/Model-Access.md).

**MCP resources.** In MCP servers, choose a listed text resource and review the preview before attaching it to a case. External tool names are visible for reference. Agents cannot run them. [Connection limits and troubleshooting](documents/Model-Access.md#custom-mcp-upgrade)

**Agent permissions.** Assignment uses local rules. Each review step has a fixed set of reads limited by the role and owner settings. [See the runtime and remaining controls](documents/Agent-Engine.md#case-read-permissions).

**Local employee sign-in.** Open **Settings → Employee access → Invite employee** to delegate one case assessment, one proposed rule decision or disconnection of one Slack destination. [Employee setup and revocation](documents/Workspace-Access.md#invite-an-employee) covers personal passphrases and supervised handoff. This feature requires the running web app on a trusted local machine.

**Grading policy.** Grades change a score without triggering replacement. Historical strike counts are frozen. Older desktop 0.11.1 packages below still use the previous policy. Use the web app for reviews and avoid opening the same workspace in older builds. See the [implementation plan](documents/Implementation-Plan.md).

## Legacy desktop preview

**Version 0.11.1** is an unsigned preview. Setup downloads a private runtime and needs internet access. Use fictional records to try it. See the [installation and removal guide](INSTALL.md) before upgrading.

| Platform | Download | First step |
| --- | --- | --- |
| Windows 10 or 11 | [Single installer](https://github.com/GonchiJoshnaVardhanReddy/hushcrew/raw/refs/heads/main/downloads/0.11.1/hushcrew-0.11.1-Setup.exe) | Run setup. Open hushcrew from Start. You can then delete the installer. |
| macOS | [Mac package](downloads/0.11.1/hushcrew-0.11.1-macOS.zip) | Extract the folder and run Install hushcrew.command |
| Ubuntu and Debian | [Debian package](downloads/0.11.1/hushcrew_0.11.1_all.deb) | Open in the package manager |
| Other Linux desktops | [Linux archive](downloads/0.11.1/hushcrew-0.11.1-Linux.tar.gz) | Extract the folder and run `sh install.sh` |

[Windows ZIP](downloads/0.11.1/hushcrew-0.11.1-Windows.zip) · [Source archive](downloads/0.11.1/hushcrew-0.11.1-Source.zip) · [Checksums](downloads/0.11.1/hushcrew-0.11.1-SHA256.txt)

Desktop acceptance uses GitHub-hosted runners and offscreen Qt. Follow your device policy. Never disable operating system protections to run a preview.

## Continuous review

Under Settings, enable [continuous review](documents/OPERATIONS.md#continuous-review) to plan owner checks, draft, cross-check, prepare handoffs and revisit new evidence for future cases. Start monitoring in Integrations for background retries. Grading and sign-off remain with the owner.

The chief’s current shift panel uses TypeScript on the web. Run `node tests/build-shift.mjs` with Node 24 after editing `static/shift.ts`, then `python examples/build_playground.py` to regenerate the offline preview. The native app uses Qt with Python and shares the review engine.

## Recovery

In **Settings → Create recovery copy**, save an encrypted copy of your cases, team and queued work. Store it separately from your computer. Monitoring also keeps up to seven daily copies locally. [Restore instructions and limits](documents/OPERATIONS.md#restore-a-workspace).

## Background monitoring

[Operations guide](documents/OPERATIONS.md) · [Monitoring dashboard](docs/screens/Monitoring.jpg) · [Linux service template](distribution/hushcrew-watch.service)

Connect a local source or verify a read-only PagerDuty connection for one service. Choose **Integrations → Start monitoring** to enable a separate process that continues after lock or window close on an awake computer. The worker can start up to ten eligible reviews per cycle, including scheduled work when no new alerts arrive. The dashboard shows queue depth, last check, overdue acknowledgments and held reviews. Use **Stop monitoring** before upgrading or uninstalling. A supervised Linux deployment needs separate setup.

The desktop retries a crashed worker up to three times. In Integrations you can separately opt into Windows sign-in restart and Slack summaries for new urgent, overdue or held reviews. Review [what is stored and sent](documents/OPERATIONS.md#recovery-on-a-desktop) before enabling either option.

## From an alert to a review

Choose **Integrations → Send test alert** to see the full review flow with a sample. For an actual source, connect **Custom app**, **Grafana** or **Alertmanager** and copy the local folder path. An exporter needs to save sanitized JSON files there. The [setup guide](documents/HELP.md) lists accepted fields, duplicate handling, privacy implications and queue limits.

To publish a sample from your own app, run the [Python example](examples/send_alert.py) from this checkout with the folder you copied. Choose **Check now**, then open **Inbox**.

```sh
python examples/send_alert.py "/path/to/your/custom-app-folder"
```

Each event creates one case. The specialist prepares a brief, a peer checks it and the chief prepares a handoff. A human owns the follow-ups and signs the decision. Use **Plan to-dos** for case-specific suggestions. With a connected model this costs one request. Guided mode uses local checklists.

[Light theme](docs/screens/Chief-light.jpg) · [Dark theme](docs/screens/Chief-dark.jpg) · [Integrations](docs/screens/Integrations.jpg) · [Native dark mode](docs/screens/Desktop-dark.png)

## Try a review

1. Create your local passphrase and store it safely. Choose Guided mode to work offline. Optional connections include a ChatGPT plan where eligible, a separately billed OpenAI API key or an installed Ollama model.
2. Give the chief a name and voice. Answer the short questions about your team and priorities.
3. Select **New case** in the inbox and choose **Access review**. Try a fictional register with four entries and one missing approval. Give the register a reference and name the person responsible for follow-up.
4. Request a team review. Compare the brief and second opinion with the source. Record your feedback and the human decision.

![Native inbox showing a review queue, assigned specialists and the monthly budget](docs/screens/Desktop.png)

## Run the web app locally

Use Python 3.12 in a virtual environment. Install dependencies with `python -m pip install -r requirements.txt`, then run `python start.py --web`. Open [the local workspace](http://127.0.0.1:8741/) on the same computer. For native desktop startup use `python start.py`. Close one before starting the other. Both use the same encrypted local workspace.

Agent checkpoints use the Rust-backed pydantic-core encoder. To include Hushcrew's native processing in a source checkout, install Rust and Cargo and run `python -m pip install ./rust/recall` in the app's environment. Restart the web service and any worker. [Setup and measurements](documents/Agent-Engine.md#where-rust-helps)

To try the interface without a workspace, download [hushcrew-Preview.html](docs/hushcrew-Preview.html) and open the saved file in your browser. **Open sample inbox** shows a populated example. **Try setup** lets you name the chief and answer the setup questions. The demo simulates work in memory and excludes real connections, signing in, and some editing actions. Reloading clears your demo changes.

## Scope

This version reviews records you supply. By default local folders are checked while the workspace is open, unlocked and idle. The optional worker automates intake and review. This single-owner pilot requires human sign-off and cannot remediate remote systems. Connected services can receive relevant context. Keep secrets out of records and personality notes. Back up your workspace when the app is closed. [Web removal](INSTALL.md#web-installation) · [Desktop removal](INSTALL.md#full-removal)

[Development and testing](documents/START-HERE.md) · [Command reference](documents/API.md) · [Design review](documents/design-qa.md)

## Inbox development

The browser inbox and chief’s work queue use strict TypeScript 7 in `static/shift.ts`. The browser loads the generated JavaScript directly. The native desktop uses Qt 6. Both clients keep the existing Python review engine. Search stays local and checks case IDs, titles, owners, agents, groups, sources, priorities and states. Selecting another queue clears the search. Priority sorts by severity, then acknowledgment deadline, then oldest case number.

Use Node 24, npm and Python 3 for frontend development. Run `npm ci`, edit the TypeScript source, then run `npm run build` and `npm test`. Commit the generated `static/shift.js` and `docs/hushcrew-Preview.html` with source changes. Users opening the offline demo need only a browser.
