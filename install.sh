#!/bin/sh
# Hushcrew Web by RahaSec. No superuser privileges or shell profile edits.
set -eu
umask 077
bundle='https://raw.githubusercontent.com/GonchiJoshnaVardhanReddy/hushcrew/65393393a3c8621e7928518fe38d0cad5eaab3ff/downloads/web/hushcrew-web.zip'
checksum='8370914b473c7b9bdd45195437a4f99c0bedaef788c81e4ae8452ec8da515252'
fail() { printf '%s\n' "$*" >&2; exit 1; }
[ -n "$HOME" ] && [ "$HOME" != / ] || fail 'Use your regular user account.'
case "$(uname -s):$(uname -m)" in
    Darwin:arm64) platform=mac-arm64 ;;
    Darwin:x86_64) platform=mac-x64 ;;
    Linux:arm64|Linux:aarch64) platform=linux-arm64 ;;
    Linux:x86_64) platform=linux-x64 ;;
    *) fail 'Use 64-bit Linux or macOS on Intel, AMD or ARM.' ;;
esac
for tool in curl unzip mktemp find; do
    command -v "$tool" >/dev/null || fail "Missing $tool. Install it before setup."
done
work=$(mktemp -d "${TMPDIR:-/tmp}/hc.XXXXXXXX")
cleanup() { rm -rf "$work"; }
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
get_archive() {
    file="$work/$3.zip"
    curl --proto '=https' --proto-redir '=https' -fsSL --retry 2 --connect-timeout 25 --max-time 240 "$1" -o "$file"
    if command -v sha256sum >/dev/null; then
        sum=$(sha256sum <"$file")
    else
        sum=$(shasum -a 256 <"$file")
    fi
    [ "${sum%% *}" = "$2" ] || fail "Download verification failed for $3. Stopping."
    unzip -q "$file" -d "$work/$3"
}
echo 'Downloading and verifying Hushcrew Web...'
get_archive "$bundle" "$checksum" bundle
spec="$work/bundle/tools/$platform.txt"
get_archive "$(sed -n '1p' "$spec")" "$(sed -n '2p' "$spec")" runtime
uv=$(find "$work/runtime" -name uv -type f -print)
[ -f "$uv" ] || fail 'Missing runtime manager.'
chmod 700 "$uv"
echo 'Preparing Python and the private app environment...'
(
    unset VIRTUAL_ENV UV_INDEX UV_INDEX_URL UV_DEFAULT_INDEX UV_INSECURE_HOST UV_EXTRA_INDEX_URL UV_FIND_LINKS UV_PYTHON_INSTALL_MIRROR UV_PYTHON_INSTALL_DIR UV_PYTHON
    "$uv" run --no-config --no-project --no-env-file --managed-python --python 3.12 python -I -B "$work/bundle/setup_web.py" "$uv"
)
case "$platform" in
    mac-*) entry="$HOME/Library/Application Support/HushcrewWeb/hushcrew" ;;
    *) entry="$HOME/.local/share/hushcrew-web/hushcrew" ;;
esac
cleanup
trap - EXIT HUP INT TERM
if [ "${HUSHCREW_INSTALL_ONLY:-0}" != 1 ]; then
    exec "$entry"
fi
