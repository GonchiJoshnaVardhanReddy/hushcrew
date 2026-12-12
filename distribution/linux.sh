#!/bin/sh
set -eu
base=$(CDPATH='' cd "$(dirname "$0")" && pwd -P)
runtime="$base/runtime-__RUNTIME__"
py="$runtime/env/bin/python"
cd "$base/app"
if [ -f "$runtime/system-qt" ]; then
    exec /usr/bin/python3 -E -s -B "$base/app/desktop.py" --engine "$py"
fi
exec "$py" -E -s -B "$base/app/desktop.py"
