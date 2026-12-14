#!/bin/sh
set -eu
umask 077
case "${HOME:-}" in /?*) ;; *) echo "Use a desktop user account." >&2; exit 1 ;; esac
app=/usr/share/hushcrew
runtime="$HOME/.local/share/hushcrew-deb/runtime-__RUNTIME__"
py="$runtime/env/bin/python"
purged=no
if [ "${1:-}" = --purge-data ]; then
    /usr/bin/python3 -E -s -B "$app/cleanup.py"
    purged=yes
    set -- --remove-runtime
fi
if [ "${1:-}" = --remove-runtime ]; then
    if [ ! -d "$runtime" ]; then echo "No hushcrew runtime found."; exit 0; fi
    if [ -L "$runtime" ] || [ "$(cat "$runtime/.hushcrew-runtime" 2>/dev/null || :)" != "hushcrew private runtime v1" ]; then
        echo "Unknown directory. No changes made." >&2
        exit 1
    fi
    if [ "${purged:-}" != yes ] && [ -x "$py" ]; then "$py" -E -s -B "$app/start.py" --check-idle; fi
    found=$(find "$runtime" -name workspace.sqlite -print)
    if [ -n "$found" ]; then echo "Move the workspace out of the runtime first." >&2; exit 1; fi
    rm -rf "$runtime"
    rmdir "$(dirname "$runtime")" 2>/dev/null || :
    echo "Removed the current user's runtime. Use your package manager to remove hushcrew."
    exit 0
fi
if [ ! -x "$py" ] || ! cmp -s "$runtime/ready" "$app/requirements.txt"; then
    if [ -t 0 ]; then
        sh "$app/bootstrap.sh" "$app" "$runtime" linux "$@"
    else
        status=$(mktemp -d "$runtime-status.XXXXXXXX" 2>/dev/null || mktemp -d)
        trap 'rm -rf "$status"' EXIT
        (sh "$app/bootstrap.sh" "$app" "$runtime" linux "$@" >"$status/log" 2>&1 && touch "$status/ok") |
            zenity --progress --title="hushcrew by rahasec" --text="Setting up your private runtime for the first launch…" --pulsate --no-cancel --auto-close || :
        if [ ! -f "$status/ok" ]; then
            zenity --error --text="Setup failed. Run hushcrew in a terminal to see the setup messages and retry." || :
            exit 1
        fi
        rm -rf "$status"
        trap - EXIT
    fi
fi
cd "$app"
exec /usr/bin/python3 -E -s -B "$app/desktop.py" --engine "$py"
