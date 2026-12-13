# hushcrew by rahasec

**Desktop 0.6.0** uses real Qt controls. The application menu opens the workspace directly, with no webview, browser tab or always-on web server. Read [INSTALL.md](INSTALL.md) to use the release installers or migrate from Wardline. [HELP.md](HELP.md) explains the workflow.

## Run from source

Extract this ZIP to a writable directory and install Python 3.12. Run `python3 start.py` on Linux or macOS, or `py -3 start.py` on Windows. Alternatively use the supplied Open-hushcrew launchers. Setup creates a local virtual environment and installs the packages in `desktop-requirements.txt`. Normal launches need no internet for Guided mode. The desktop does not install models for Ollama.

For an existing Python environment with both the engine packages and PySide6, run `python3 desktop.py` directly. To use a distribution-provided Qt binding, run `/usr/bin/python3 desktop.py --engine /absolute/path/to/python` where the second Python has the packages from `requirements.txt`. The Qt process supports PySide6 and PySide2. Close the window to exit.

## Desktop architecture

- `desktop.py` owns the Qt event loop, lifecycle, visual shell, setup and navigation. `pages.py` contains the workspace, team, case, learning, marketplace and settings views. `widgets.py` contains portrait widgets and reusable native controls.
- `models.py` generates the ship, jointed sailors and role-specific props from 3D geometry. An orthographic camera projects meshes on the CPU. Cached layers and pose frames are composited by Qt. Rotation is bounded to keep the deck readable. `identity.py` draws the ship emblem.
- `ocean.py` renders the sky, water, lighting and weather and synthesizes optional wave audio locally. `voyage.py` handles interaction, walking, roster selection and the loading animation. The local engine starts concurrently with the splash, so launch time varies. Visual interactions never start a model request. Only explicit workspace actions such as Hire or New case reach the engine.
- `progression.py` derives cosmetic XP, levels and achievements by appointment. The engine validates ship settings and unlocked gear before saving. The ship name, weather, light, sail color and equipped items remain inside the existing vault. Positions, greetings, camera and sound are temporary. The native redesign leaves the earlier web playground unchanged.
- `engine.py` runs in a child process under QProcess. Requests and responses use newline-delimited JSON over standard input and output. The engine holds the workspace lock. Local commands call the existing application handlers through an in-memory ASGI transport. The desktop never navigates to a URL to show a workspace.
- For optional plan consent only, the worker opens a temporary callback at `127.0.0.1:8741/auth/callback`. The operating system handles opening the provider’s sign-in page. The callback closes after completion, timeout, locking or quit. Provider availability and permissions depend on the account. The setup guide covers the separate API key and Ollama options.
- `start.py` selects the workspace and provides the shared process lock. `vault.py` retains the previous encryption format. Never rename the associated data bytes when changing product names. No databases, passphrases or local credentials are included.
- `domain.py` and `runtime.py` manage the ten roles, cases, spending controls and review stages. `memory.py`, `academy.py` and `bridge.py` manage recall, proposed checks, personality and conversation. `connectors.py`, `providers.py` and `handbook.py` contain the integration adapters.
- The optional browser development client in `static` and the fictional playground in `docs` are source-only references. Run `python3 start.py --web` with the engine dependencies to use the development client explicitly. The packaged desktop contains only native artwork, fonts and notices in its assets directory. See [API.md](API.md) for the shared command contract.

## Tests and packaging

Use a Python interpreter with the engine dependencies for `python3 -m unittest discover -s tests`. Run `python3 tests/check_native.py` with both sets of dependencies, or `/usr/bin/python3 tests/check_native.py /absolute/path/to/engine/python` on Linux with system PySide. The native test drives real Qt control events, including onboarding, walking, waking, meeting, camera projection, hiring, preferences, delegation, scoring, customization, locking and reopening. It uses a temporary workspace.

Run `python3 distribution/build.py /path/to/output` on Linux with Python 3.12. The Debian edition needs dpkg-deb. Run `python3 distribution/check_release.py /path/to/output` with engine dependencies installed in a base interpreter and system PySide available. Release tests require tar, unzip, desktop-file-validate, Qt's offscreen plugin and dpkg-deb for the Debian edition. Tests use preinstalled packages with the Unix `--system-python` option. No installation into system directories is required to exercise the extracted Debian payload.

The native meshes render at runtime. Rebuild icons with `python3 distribution/icons.py` using Pillow and a Qt binding. Supply the Qt Python path as the first argument if it differs. The development client tests use `node tests/check_ui.js` and `node tests/check_playground.js` after `python3 examples/build_playground.py`. The included notices cover Inter and Lucide. Inspect dependency licenses and resolved versions before publishing a commercial build.

This edition is a single-owner preview for defensive review of user-supplied records. Keep human review enabled for decisions. There is no guarantee of correctness, compliance or suitability for production data. Confirm controls, retention and provider access before working with sensitive material.
