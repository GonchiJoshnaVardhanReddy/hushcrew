# hushcrew by rahasec

Before upgrading, backing up or uninstalling, choose **Integrations → Stop monitoring** and wait for the worker to exit. Stop any separately configured service too. Closing a window or locking the workspace leaves an enabled worker running. See [operations](documents/OPERATIONS.md).

## Web installation

[Copy the one-line command for your platform](README.md#start-in-the-browser). Run it as your normal user in PowerShell on Windows or Terminal on macOS and Linux. Setup requires internet access and a 64-bit x86 or ARM system. Mac and Linux need `curl`, `unzip`, `mktemp`, `find` and either `sha256sum` or `shasum`. Follow your device’s software policy. If verification fails, stop and check the published command and download.

The command pins a specific installer revision. Setup verifies the web bundle and the uv download, prepares Python 3.12 and installs dependencies in a private environment. No browser extension or system service is required. To try a first review, open [the local site](http://127.0.0.1:8741/), set your passphrase, select Guided mode and send a test alert in Integrations.

| System | Reopen the app | Application folder |
| --- | --- | --- |
| Windows | Start → Hushcrew Web or `Hushcrew Web.cmd` in the application folder | `%LOCALAPPDATA%\Programs\HushcrewWeb` |
| macOS | `~/Applications/Hushcrew Web.command` | `~/Library/Application Support/HushcrewWeb` |
| Linux | `~/.local/bin/hushcrew` | `~/.local/share/hushcrew-web` |

If the shortcut is unavailable, run the launcher inside the application folder. On macOS and Linux its name is `hushcrew`. Leave the server window open while working. Press **Ctrl+C** there to stop the web server. Background monitoring has its own stop control in Integrations.

**Rust components.** Setup verifies the bundled extension on Windows x64, Apple Silicon and Linux x64 with glibc 2.34 or newer. Look for `Rust keyword matching, review deadlines, MCP streams and previews verified.` in the installation output. Other targets use Python. No compiler, Ollama server or new model permission is needed for local keyword matching. [How Rust and Python share the work](rust/recall/README.md)

**Update.** After stopping all workers and the server, back up the entire workspace. Use the command from the release you want. Repeating the same command reuses that release. Once the database upgrades, avoid opening it with an older build. [Workspace locations, backups and restore steps](documents/Workspace-Access.md).

**Remove the web app.** Stop the server and workers, then remove the Hushcrew Web shortcut and the application folder listed above. Remove only shortcuts pointing to this installation. This keeps your workspace and shared uv runtimes and caches. New workspaces default to `~/.hushcrew`. Check Settings for a custom or legacy location before removing any data. Deleting that folder permanently erases its records and can affect other installations.

## Legacy desktop installation

**Native desktop preview 0.11.1** for a single local owner. Use one edition for your computer. The normal installation downloads a private Python runtime and the required packages. No separate Python installation is needed. Once installed, Guided mode works offline.

## Full removal

Upgrade older installations to 0.11.1 first. Stop monitoring and exit the desktop and web clients. Use the uninstaller for your platform below. On Windows, macOS or the Linux archive choose **D** for full removal, then type **DELETE** after reviewing the paths. Choose **K** to remove only the application and runtime. The legacy unattended Unix option `--yes` keeps data. On Debian or Ubuntu run `hushcrew --purge-data` as the desktop user before removing the package. Use `--remove-runtime` instead to keep records.

**Deletion is permanent.** It includes the current user's Hushcrew and Wardline vaults, agent history, saved connections, local recovery copies and desktop theme. A recognized custom workspace selected by the current environment is included when listed. Other custom paths are not discovered. A fresh install cannot restore deleted records. Move any backups you want to keep outside those folders beforehand.

User-supplied alert files, independent exports, other accounts, third-party services, browser storage and downloaded archives stay separate. Remove any manually installed services separately. This is ordinary file deletion. It does not erase filesystem snapshots or revoke remote API keys. For a source checkout, run `python cleanup.py` with the same account after stopping all processes.

## If you used Wardline

Close the previous version and back up the entire `.wardline` folder under your home directory. Open hushcrew with the same account and passphrase. When `.hushcrew/workspace.sqlite` does not exist and the older database does, hushcrew reads and writes the older workspace in place. Existing records are not copied or deleted on launch. If both exist, the new location takes priority. Check the path in Settings before working. Keep one version running at a time.

New workspaces are in `~/.hushcrew` on macOS and Linux, or `%USERPROFILE%\.hushcrew` on Windows. Full removal includes both locations. A custom `HUSHCREW_DIR` takes priority over the legacy `WARDLINE_DIR` and both defaults. Keep user files outside the program directory.

## Windows

Download **hushcrew-0.11.1-Setup.exe** and run it as your normal Windows user. Keep the setup and download windows open until setup finishes. Choose **hushcrew** in Start. Once the installed app opens, you can delete the setup file.

The ZIP is an alternative package. Extract **hushcrew-0.11.1-Windows.zip** and double-click **Install hushcrew.cmd**. The shortcut launches the windowed Python runtime directly. The installer uses curl, Windows PowerShell and the Windows Script Host shortcut component. The target platforms are 64-bit Windows 10 and 11, including ARM64 where supported by the dependencies.

Use **Settings → Apps → Installed apps → hushcrew → Uninstall** or choose **Uninstall hushcrew** in Start. The Windows ZIP also contains an uninstaller for interrupted installations. This per-user installation lives in `%LOCALAPPDATA%\Programs\hushcrew`.

## macOS

Extract **hushcrew-0.11.1-macOS.zip**. Run **Install hushcrew.command** from the complete extracted folder. It installs **hushcrew.app** in **Finder → Go → Home → Applications**. Launch that installed app and drag it to the Dock if desired. This edition targets macOS 13 or later on Intel and Apple silicon.

Quit the window. Run **Uninstall hushcrew.command** in your home Applications folder or the extracted ZIP. Moving only the app to Trash leaves the private runtime in `~/Library/Application Support/hushcrew Desktop`.

## Debian and Ubuntu

On minimal Ubuntu installations, install the desktop libraries libegl1, libgl1, libxkbcommon0 and libxcb-cursor0 before setup. Use a desktop system with a supported 64-bit processor and Python 3.10 or newer. Your package manager must offer `python3-pyside6.qtwidgets` or `python3-pyside2.qtwidgets` and Zenity. Open **hushcrew_0.11.1_all.deb** in the package manager or run the following from the download folder.

```sh
sudo apt install ./hushcrew_0.11.1_all.deb
```

Open **hushcrew** in the applications menu and wait for the first-run download. Run `hushcrew` from a terminal to see any setup error. To remove, close the window and run the following. The first command deletes the current user’s workspace data after confirmation and clears the private runtime. The second removes the system package.

```sh
hushcrew --purge-data
sudo apt remove hushcrew
```

## Other Linux desktops

Use an x86-64 desktop with glibc 2.34 or newer, or ARM64 with glibc 2.39 or newer. You need a graphical desktop, the Qt platform libraries including XCB cursor support, curl, unzip, certificates, coreutils, find and cmp. On a Debian-like distribution, the XCB cursor package is commonly called `libxcb-cursor0`. Install as your normal user.

```sh
tar -xzf hushcrew-0.11.1-Linux.tar.gz
cd hushcrew-Linux
sh install.sh
```

Open **hushcrew** in the application menu. You can also launch `"$HOME/.local/share/hushcrew-desktop/hushcrew"` directly. Close the app and choose **Uninstall hushcrew**, or run `sh uninstall.sh` in the extracted folder.

## Release notes

These are unsigned network installers. No Apple notarization or Windows code signing is included. Your system may block them. Follow your device policy and do not disable security protections. Use the supplied SHA-256 list to check for transfer damage.

The normal setup verifies the pinned [uv download](https://pypi.org/project/uv/0.13.13/) and uses it to install private Python 3.12.16. PyPI, Astral and GitHub must be accessible. Windows, macOS and the per-user Linux archive target [Qt for Python 6.10.2](https://pypi.org/project/PySide6-Essentials/6.10.2/). The Debian package uses the distribution’s Qt bindings. Transitive packages are resolved at installation. The app runs in a standalone Qt window and uses local process pipes. Only the optional account sign-in starts a temporary loopback callback on port 8741 and opens a browser for consent.

Tests used a Linux offscreen Qt 5 desktop with PySide2 and preinstalled dependencies. This included native onboarding, a case review and reopening a saved workspace. Windows was checked structurally. Mac installer scripts were exercised on Linux. The Debian payload was tested after extraction. Native Windows and macOS execution, a system-wide Debian installation, ARM, Qt 6 runtime, fresh network downloads and live provider accounts have not been verified here.

## Optional Windows startup

After starting monitoring, open Integrations and choose Set up sign-in restart. This stores a copy of the workspace key protected by the Windows user account. Anyone able to run software under that account may gain access. Use only on a trusted personal account. See [recovery](documents/OPERATIONS.md#recovery-on-a-desktop).
