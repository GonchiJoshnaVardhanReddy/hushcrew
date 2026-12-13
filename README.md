# hushcrew by rahasec

**Nightjar · Native desktop preview 0.6.0**

hushcrew helps small teams review security records. Give the security chief a case, its source and a human owner. The chief assigns a specialist, collects a second opinion and prepares a handoff. You check the evidence, grade the work and make the final decision.

![Nightjar sailing at dusk with six members of a fictional security crew](downloads/0.6.0/Ship.png)

[Watch the desktop preview](downloads/0.6.0/Nightjar.mp4) · [See the Desk view](downloads/0.6.0/Desk.png)

**Ship** puts your crew on a moving pirate ship. Pick a sailor, click an empty spot to walk there or choose **Meet** to greet a teammate. Drag to turn the camera. Open **Customize** for a new ship name, sail color, sky and weather. **Pause** stops the animation.

**Desk** opens the review queue, chief chat, cases, memory and settings. Press Ctrl+1 for Ship or Ctrl+2 for Desk. Use Command on Mac. Movement, greetings and cosmetic ranks leave model usage and case decisions unchanged.

![Desk showing a fictional review queue and assigned crew](downloads/0.6.0/Desk.png)

## Install

Choose one package and read the [installation and removal guide](INSTALL.md). These preview builds are unsigned. Setup needs internet access. Guided mode works offline after setup.

| Platform | Package | First step |
| --- | --- | --- |
| Windows | [Windows ZIP](downloads/0.6.0/hushcrew-0.6.0-Windows.zip) | Extract all files and run **Install hushcrew.cmd** |
| macOS | [macOS ZIP](downloads/0.6.0/hushcrew-0.6.0-macOS.zip) | Extract and open **Install hushcrew.command** |
| Debian or Ubuntu | [Debian package](downloads/0.6.0/hushcrew_0.6.0_all.deb) | Open in the package manager |
| Other supported Linux desktops | [Linux archive](downloads/0.6.0/hushcrew-0.6.0-Linux.tar.gz) | Extract and run `sh install.sh` as your regular user |

[SHA-256 checksums](downloads/0.6.0/hushcrew-0.6.0-SHA256.txt) · [Source archive](downloads/0.6.0/hushcrew-0.6.0-Source.zip)

Moving from Wardline? Quit the old version and back up the encrypted workspace first. The [migration notes](INSTALL.md#if-you-used-wardline) explain which location hushcrew opens.

## Try your first review

1. Create a passphrase, name your chief and select **Guided mode** to try the local templates.
2. Finish or skip the tour and select **Desk**. Open **New case** and choose **Access review**. Use a fictional register as the source and record which approvals have dates.
3. Choose **Team review**. Read the brief, the second opinion and the handoff before grading each result.

The native Qt desktop supports ten roles, customizable personalities, scoped memory, reusable checks, request budgets and a marketplace for skills, plugins and MCP resources. Model connections are optional. The app reviews records you supply. Live monitoring is outside this preview.

## Run from source

With Python 3.12 installed, run the following in the project root on macOS or Linux.

```sh
python3 start.py
```

On Windows, run `py -3 start.py`. The launcher creates a local virtual environment and installs the desktop dependencies.

- [User guide](HELP.md)
- [Architecture, development and tests](START-HERE.md)
- [Internal command reference](API.md)
- [Platform requirements and testing limits](INSTALL.md#release-notes)
- [Earlier 0.5 web playground with fictional data](docs/hushcrew-05-Playground.html) — download and open locally.

## Privacy

The workspace belongs to one local user. Keep your passphrase safe and back up the workspace while the app is closed. Connected model providers may receive submitted context. Use sanitized records and review your provider settings before working with sensitive data.
