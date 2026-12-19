# hushcrew by rahasec

A local security review workspace for a small team. Give your chief a record, an owner and a question. A specialist prepares a brief, a teammate checks it and the chief returns a handoff. You review the evidence and make the decision.

**Web source update · 19 December 2026.** Set a case minimum in **Settings → Case protection**. Local permits Guided and local Ollama. Sealed permits Guided only. Both block evidence downloads, shared reviews and Slack. [Case levels, confirmations, branch checklists and signed identity setup](documents/Access-Controls.md).

[Agent framework, memory and scheduling](documents/Agent-Engine.md)

[Technical guide and workflow diagrams](documents/README.md) · [Download the PDF](documents/Hushcrew-Technical-Guide.pdf)

[Download the offline demo](docs/hushcrew-Preview.html) · [Light inbox](docs/screens/Inbox.jpg) · [Dark inbox](docs/screens/Inbox-dark.jpg) · [Native desktop](docs/screens/Desktop.png) · [User guide](HELP.md)

![Hushcrew web inbox with the case queue, evidence and team handoff](docs/screens/Inbox.jpg)

## Start in the browser

Open the offline demo and choose **Open sample inbox** for a tour with fictional records. Reloading clears your changes. To use the review engine with persistent data, [run the web app locally](#run-the-web-app-locally).

Press **Ctrl K** or **⌘ K** to find a page, case or active agent. Use the arrow keys and Enter to open a result, or Escape to close search. The inbox search filters the current queue. On narrow screens, swipe across the case cards to change the preview.

[Mobile inbox](docs/screens/Inbox-mobile.jpg) · [Team directory](docs/screens/Team.jpg) · [Integrations](docs/screens/Integrations.jpg)

**Before upgrading**, stop previous workers and make an independent backup. The web build can now isolate local branches and departments. The upgrade is one way. See [Workspace access](documents/Workspace-Access.md) for separate server commands, limited review codes and restore steps.

**Local branch directory.** [Link each branch account](documents/Workspace-Access.md#link-an-employee-across-branches) to a verified person for one-step revocation on this computer. Use **Settings → Workspace access → Restrict sharing** to permanently block employee review and review codes for a case. Model and notification settings are separate.

**Model access.** Choose which tasks can use cloud models, local Ollama or no model. Set this before onboarding or in **Settings → Model access**. Changing case or memory permissions pauses automatic reviews and sources. [See how to resume and reconnect existing MCP servers](documents/Model-Access.md).

**Agent permissions.** Assignment uses local rules. Each review step has a fixed set of reads limited by the role and owner settings. [See the runtime and remaining controls](documents/Agent-Engine.md#case-read-permissions).

**Local employee sign-in.** Open **Settings → Employee access → Invite employee** to delegate one case assessment, one proposed rule decision or disconnection of one Slack destination. [Employee setup and revocation](documents/Workspace-Access.md#invite-an-employee) covers personal passphrases and supervised handoff. This feature requires the running web app on a trusted local machine.

**Grading policy.** Grades change a score without triggering replacement. Historical strike counts are frozen. Older desktop 0.11.1 packages below still use the previous policy. Use this source for reviews and avoid opening the same workspace in older builds. See the [implementation plan](documents/Implementation-Plan.md).

## Install the desktop preview

**Version 0.11.1** is an unsigned preview. Setup downloads a private runtime and needs internet access. Use fictional records to try it. See the [installation and removal guide](INSTALL.md) before upgrading.

| Platform | Download | First step |
| --- | --- | --- |
| Windows 10 or 11 | [Single installer](https://github.com/GonchiJoshnaVardhanReddy/hushcrew/raw/refs/heads/main/downloads/0.11.1/hushcrew-0.11.1-Setup.exe) | Run setup. Open hushcrew from Start. You can then delete the installer. |
| macOS | [Mac package](downloads/0.11.1/hushcrew-0.11.1-macOS.zip) | Extract the folder and run Install hushcrew.command |
| Ubuntu and Debian | [Debian package](downloads/0.11.1/hushcrew_0.11.1_all.deb) | Open in the package manager |
| Other Linux desktops | [Linux archive](downloads/0.11.1/hushcrew-0.11.1-Linux.tar.gz) | Extract the folder and run `sh install.sh` |

[Windows ZIP](downloads/0.11.1/hushcrew-0.11.1-Windows.zip) · [Source archive](downloads/0.11.1/hushcrew-0.11.1-Source.zip) · [Checksums](downloads/0.11.1/hushcrew-0.11.1-SHA256.txt)

Windows and macOS have not been run on their native systems in this build. Follow your device policy. Never disable operating system protections to run a preview.

## Continuous review

Under Settings, enable [continuous review](OPERATIONS.md#continuous-review) to plan owner checks, draft, cross-check, prepare handoffs and revisit new evidence for future cases. Start monitoring in Integrations for background retries. Grading and sign-off remain with the owner.

The chief’s current shift panel uses TypeScript on the web. Run `node tests/build-shift.mjs` with Node 24 after editing `static/shift.ts`, then `python examples/build_playground.py` to regenerate the offline preview. The native app uses Qt with Python and shares the review engine.

## Recovery

In **Settings → Create recovery copy**, save an encrypted copy of your cases, team and queued work. Store it separately from your computer. Monitoring also keeps up to seven daily copies locally. [Restore instructions and limits](OPERATIONS.md#restore-a-workspace).

## Background monitoring

[Operations guide](OPERATIONS.md) · [Monitoring dashboard](docs/screens/Monitoring.jpg) · [Linux service template](distribution/hushcrew-watch.service)

Connect a local source or verify a read-only PagerDuty connection for one service. Choose **Integrations → Start monitoring** to enable a separate process that continues after lock or window close on an awake computer. The dashboard shows queue depth, last check, overdue acknowledgments and held reviews. Use **Stop monitoring** before upgrading or uninstalling. A supervised Linux deployment needs separate setup.

The desktop retries a crashed worker up to three times. In Integrations you can separately opt into Windows sign-in restart and Slack summaries for new urgent, overdue or held reviews. Review [what is stored and sent](OPERATIONS.md#recovery-on-a-desktop) before enabling either option.

## From an alert to a review

Choose **Integrations → Send test alert** to see the full review flow with a sample. For an actual source, connect **Custom app**, **Grafana** or **Alertmanager** and copy the local folder path. An exporter needs to save sanitized JSON files there. The [setup guide](HELP.md) lists accepted fields, duplicate handling, privacy implications and queue limits.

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

Agent checkpoints use a Rust-backed JSON encoder by default. With Rust and Cargo installed, run `python -m pip install ./native/recall` in the same environment to accelerate optional Ollama memory scoring. Restart the app and any worker. The Python scorer remains available. See [setup and benchmarks](documents/Agent-Engine.md#where-rust-helps).

To try the interface without a workspace, download [hushcrew-Preview.html](docs/hushcrew-Preview.html) and open the saved file in your browser. **Open sample inbox** shows a populated example. **Try setup** lets you name the chief and answer the setup questions. The demo simulates work in memory and excludes real connections, signing in, and some editing actions. Reloading clears your demo changes.

## Scope

This version reviews records you supply. By default local folders are checked while the workspace is open, unlocked and idle. The optional worker automates intake and review. This single-owner pilot requires human sign-off and cannot remediate remote systems. Connected services can receive relevant context. Keep secrets out of records and personality notes. Back up your workspace when the app is closed. For full removal, [follow the uninstall instructions](INSTALL.md#full-removal).

[Development and testing](START-HERE.md) · [Command reference](API.md) · [Design review](design-qa.md)

## Inbox development

The browser inbox and chief’s work queue use strict TypeScript 7 in `static/shift.ts`. The browser loads the generated JavaScript directly. The native desktop uses Qt 6. Both clients keep the existing Python review engine. Search stays local and checks case IDs, titles, owners, agents, groups, sources, priorities and states. Selecting another queue clears the search. Priority sorts by severity, then acknowledgment deadline, then oldest case number.

Use Node 24, npm and Python 3 for frontend development. Run `npm ci`, edit the TypeScript source, then run `npm run build` and `npm test`. Commit the generated `static/shift.js` and `docs/hushcrew-Preview.html` with source changes. Users opening the offline demo need only a browser.
