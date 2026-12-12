#!/bin/sh
# Arguments: application payload, runtime directory, platform, optional offline Python.
set -eu
umask 077
app=$1
runtime=$2
platform=$3
shift 3
fail() { printf '%s\n' "$*" >&2; exit 1; }
[ -n "$HOME" ] && [ "$HOME" != / ] || fail "Please use your regular desktop account."
[ ! -L "$runtime" ] || fail "Cannot install into a linked directory."
if [ -e "$runtime" ]; then
    [ "$(cat "$runtime/.hushcrew-runtime" 2>/dev/null || :)" = "hushcrew private runtime v1" ] || fail "Unrecognized runtime directory. No files removed."
else
    mkdir -p "$(dirname "$runtime")"
    mkdir "$runtime"
    printf '%s\n' "hushcrew private runtime v1" > "$runtime/.hushcrew-runtime"
fi
envdir="$runtime/env"
py="$envdir/bin/python"
if [ -f "$runtime/ready" ] && [ -x "$py" ] && cmp -s "$runtime/ready" "$app/requirements.txt"; then
    if "$py" -E -s -B "$app/check_install.py" 2>/dev/null; then exit 0; fi
fi
mkdir "$runtime/.setup" 2>/dev/null || fail "Another setup may still be running. Wait for it to finish."
work="$runtime/.setup"
trap 'rm -rf "$work"' EXIT
trap 'exit 1' HUP INT TERM
rm -f "$runtime/ready"
[ ! -L "$envdir" ] || fail "The application environment is linked. Setup stopped."
if [ "$#" -gt 0 ]; then
    [ "$#" -eq 2 ] && [ "$1" = --system-python ] && [ -x "$2" ] || fail "Usage: --system-python /absolute/path/to/python3"
    echo "Using installed Python and packages for offline setup."
    "$2" -I -m venv --without-pip --system-site-packages --clear "$envdir"
else
    for tool in curl unzip find; do command -v "$tool" >/dev/null || fail "Please install $tool first."; done
    arch=$(uname -m)
    case "$platform:$arch" in
        linux:x86_64) url='__LNX64_URL__'; sha=__LNX64_SHA__ ;;
        linux:aarch64|linux:arm64) url='__LNARM_URL__'; sha=__LNARM_SHA__ ;;
        mac:arm64) url='__MACARM_URL__'; sha=__MACARM_SHA__ ;;
        mac:x86_64) url='__MAC64_URL__'; sha=__MAC64_SHA__ ;;
        *) fail "Unsupported platform $platform / $arch." ;;
    esac
    echo "Downloading the hushcrew runtime manager…"
    curl -q --proto '=https' --proto-redir '=https' --fail --location --retry 2 --connect-timeout 30 --output "$work/uv.zip" "$url"
    if [ "$platform" = mac ]; then
        actual=$(shasum -a 256 < "$work/uv.zip")
    else
        actual=$(sha256sum < "$work/uv.zip")
    fi
    [ "${actual%% *}" = "$sha" ] || fail "Runtime manager checksum did not match. Stopping."
    unzip -q "$work/uv.zip" -d "$work/tools"
    uv=$(find "$work/tools" -type f -name uv -print)
    [ -f "$uv" ] || fail "Missing runtime manager."
    chmod 700 "$uv"
    export UV_CACHE_DIR="$work/cache" UV_PYTHON_INSTALL_DIR="$runtime/python" UV_PYTHON_BIN_DIR="$runtime/bin"
    export UV_LINK_MODE=copy UV_NO_PROGRESS=1
    unset UV_INDEX UV_INDEX_URL UV_EXTRA_INDEX_URL UV_DEFAULT_INDEX UV_FIND_LINKS UV_INSECURE_HOST UV_PYTHON_INSTALL_MIRROR
    echo "Preparing private Python 3.12.16…"
    "$uv" python install --no-config --no-bin --no-registry 3.12.16
    "$uv" venv --no-config --no-project --managed-python --no-python-downloads --clear --python 3.12.16 "$envdir"
    req="$app/desktop-requirements.txt"
    if [ -f "$app/system-qt" ]; then req="$app/requirements.txt"; fi
    "$uv" pip install --no-config --no-python-downloads --only-binary :all: --python "$py" --default-index https://pypi.org/simple -r "$req"
fi
"$py" -E -s -B "$app/check_install.py"
rm -f "$runtime/system-qt"
if [ -f "$app/system-qt" ] || { [ "$#" -gt 0 ] && ! "$py" -E -s -B -c 'from PySide6 import QtWidgets' 2>/dev/null; }; then
    (cd "$app" && /usr/bin/python3 -E -s -B -c 'import widgets, pages') || fail "System Python needs PySide 6 or 2 with Qt Widgets."
    touch "$runtime/system-qt"
else
    "$py" -E -s -B -c 'from PySide6 import QtWidgets' || fail "Qt could not load. Check your system libraries."
fi
cp "$app/requirements.txt" "$runtime/ready"
echo "hushcrew runtime ready."
