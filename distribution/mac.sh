#!/bin/sh
set -eu
app=$(CDPATH='' cd "$(dirname "$0")/../Resources/app" && pwd -P)
runtime="$HOME/Library/Application Support/hushcrew Desktop/runtime-__RUNTIME__"
py="$runtime/env/bin/python"
if ! [ -x "$py" ]; then
    /usr/bin/osascript -e 'display alert "hushcrew needs setup" message "Open Install hushcrew.command in the extracted folder first."'
    exit 1
fi
cd "$app"
if [ -f "$runtime/system-qt" ]; then
    exec /usr/bin/python3 -E -s -B "$app/desktop.py" --engine "$py"
fi
exec "$py" -E -s -B "$app/desktop.py"
