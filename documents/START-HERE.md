# hushcrew by rahasec

## Hushcrew Web

[Install and open the website with one command](../README.md#start-in-the-browser). For an existing installation, stop monitoring, close all Hushcrew processes and back up your workspace first. See [the web setup guide](../INSTALL.md#web-installation) to reopen, update or remove the web app. Try **Integrations → Send test alert** in Guided mode, then open Inbox to see the next review step.

## Legacy desktop preview

**Desktop 0.11.1** uses real Qt controls. The application menu opens the workspace directly, with no webview, browser tab or always-on web server. Read [INSTALL.md](../INSTALL.md) to use the release installers or migrate from Wardline. [HELP.md](HELP.md) explains the workflow.

## Run from source

Extract this ZIP to a writable directory and install Python 3.12. Run `python3 start.py` on Linux or macOS, or `py -3 start.py` on Windows. Alternatively use the supplied Open-hushcrew launchers. Setup creates a local virtual environment and installs the packages in `desktop-requirements.txt`. Normal launches need no internet for Guided mode. The desktop does not install models for Ollama.

For an existing Python environment with both the engine packages and PySide6, run `python3 desktop.py` directly. To use a distribution-provided Qt binding, run `/usr/bin/python3 desktop.py --engine /absolute/path/to/python` where the second Python has the packages from `requirements.txt`. The Qt process supports PySide6 and PySide2. Close the window to exit.

## First alert

Open Integrations and choose Send test alert in Guided mode. Then try the Custom app folder and `examples/send_alert.py` using the steps in [HELP.md](HELP.md). Both clients check folders while the workspace is open, unlocked and idle. For unattended reviews see [operations](OPERATIONS.md). Switch between light and dark in the top bar.

## Desktop architecture

- `alerts.py` reads local JSON, orders events and checks for duplicates. `planning.py` derives current review steps and validates suggested tasks. The central service handles state transitions, request limits and saved checkpoints. The web views use `static/glass.js` and `static/glass.css`.

- `desktop.py` owns the Qt event loop, lifecycle, visual shell, setup and navigation. `pages.py` contains the workspace, team, case, learning, marketplace and settings views. `widgets.py` contains portrait widgets and reusable native controls.
- The sign-in and initial connection screens use the transparent Lora illustration, the blue folds wallpaper and the app mark in `static`. The web rules in `harbor.css` and native `EntryArt` align Lora’s hand with the divider. Setup then moves to a plain profile form. The post-login default is Inbox.
- `models.py` draws the small native crew portraits. `progression.py` calculates cosmetic ranks. Old scene preferences and rendering code in `ocean.py` and `voyage.py` remain compatible with earlier workspaces. The main navigation and startup no longer show a ship.
- `engine.py` runs in a child process under QProcess. Requests and responses use newline-delimited JSON over standard input and output. The engine holds the workspace lock. Local commands call the existing application handlers through an in-memory ASGI transport. The desktop never navigates to a URL to show a workspace.
- For optional plan consent only, the worker opens a temporary callback at `127.0.0.1:8741/auth/callback`. The operating system handles opening the provider’s sign-in page. The callback closes after completion, timeout, locking or quit. Provider availability and permissions depend on the account. The setup guide covers the separate API key and Ollama options.
- `start.py` selects the workspace and provides the shared process lock. `vault.py` retains the previous encryption format. Never rename the associated data bytes when changing product names. No databases, passphrases or local credentials are included.
- `domain.py` and `runtime.py` manage the ten roles, cases, spending controls and review stages. `memory.py`, `academy.py` and `bridge.py` manage recall, proposed checks, personality and conversation. `connectors.py`, `providers.py` and `handbook.py` contain the integration adapters.
- The optional browser development client in `static` and the fictional playground in `docs` are source-only references. Run `python3 start.py --web` with the engine dependencies to use the development client explicitly. The packaged desktop contains only native artwork, fonts and notices in its assets directory. See [API.md](API.md) for the shared command contract.

## Tests and packaging

Use a Python interpreter with the engine dependencies for `python3 -m unittest discover -s tests`. Run `python3 tests/check_native.py` with both sets of dependencies, or `/usr/bin/python3 tests/check_native.py /absolute/path/to/engine/python` on Linux with system PySide. The native test drives real Qt control events, including onboarding, walking, waking, meeting, camera projection, hiring, preferences, delegation, scoring, customization, locking and reopening. It uses a temporary workspace.

Install NSIS 3 for the Windows EXE. Without makensis the build still produces the ZIP packages. Run `python3 distribution/build.py /path/to/output` on Linux with Python 3.12. The Debian edition needs dpkg-deb. Run `python3 distribution/check_release.py /path/to/output` with engine dependencies installed in a base interpreter and system PySide available. Release tests require tar, unzip, desktop-file-validate, Qt's offscreen plugin and dpkg-deb for the Debian edition. Tests use preinstalled packages with the Unix `--system-python` option. No installation into system directories is required to exercise the extracted Debian payload.

Run `python3 tests/check_browser.py` with Playwright and Chromium installed to exercise a disposable local web workspace. Set CHROME to a browser executable path if needed. Use `npm run dev` for a preview of the offline sample only. The native portraits render at runtime. Rebuild icons with `python3 distribution/icons.py` using Pillow. The master image is `static/hushcrew.png`. The development client tests use `node tests/check_ui.js` and `node tests/check_playground.js` after `python3 examples/build_playground.py`. The included notices cover Inter and Lucide. Inspect dependency licenses and resolved versions before publishing a commercial build.

This edition is a single-owner preview for defensive review of user-supplied records. Keep human review enabled for decisions. There is no guarantee of correctness, compliance or suitability for production data. Confirm controls, retention and provider access before working with sensitive material.

## Monitoring options

Start with fictional exports. Check [the operations guide](OPERATIONS.md) before enabling background reviews, Windows sign-in restart or Slack delivery.
