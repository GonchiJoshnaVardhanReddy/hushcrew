#!/bin/sh
set -eu
umask 077
here=$(CDPATH='' cd "$(dirname "$0")" && pwd -P)
fail() { printf '%s\n' "$*" >&2; exit 1; }
case "${HOME:-}" in /?*) ;; *) fail "A desktop home folder is required." ;; esac
case "$(basename "$0")" in
    *.command)
        platform=mac
        base="$HOME/Library/Application Support/hushcrew Desktop"
        target="$HOME/Applications/hushcrew.app"
        payload="$here/hushcrew.app"
        inner="Contents/Resources/app"
        remove="Uninstall hushcrew.command"
        ;;
    *)
        platform=linux
        base="$HOME/.local/share/hushcrew-desktop"
        target="$base/app"
        payload="$here/app"
        inner=.
        remove=uninstall.sh
        ;;
esac
marker="hushcrew Desktop $platform v1"
runtime="$base/runtime-__RUNTIME__"
is_owned() {
    [ ! -L "$1" ] && [ "$(cat "$1" 2>/dev/null || :)" = "$marker" ]
}
check_idle() {
    for p in "$base"/runtime-*/env/bin/python; do
        if [ -x "$p" ] && [ -f "$target/$inner/start.py" ]; then
            "$p" -E -s -B "$target/$inner/start.py" --check-idle || fail "Stop hushcrew before continuing."
        fi
    done
}
exists() { [ -e "$1" ] || [ -L "$1" ]; }
if exists "$base"; then
    [ ! -L "$base" ] && is_owned "$base/.hushcrew-desktop" || fail "Unrecognized program directory. No changes made."
fi
if exists "$target"; then
    [ ! -L "$target" ] && is_owned "$target/$inner/hushcrew.release" || fail "An unrelated application is at $target."
fi
for folder in "$base" "$target"; do
    if [ -d "$folder" ]; then
        found=$(find "$folder" -name workspace.sqlite -print) || fail "Cannot check for a workspace in $folder."
        [ -z "$found" ] || fail "Move your workspace out of the application folder first. No files removed."
    fi
done
check_idle
if [ "$(basename "$0")" = "$remove" ]; then
    if ! exists "$base" && ! exists "$target"; then echo "hushcrew is already removed."; exit 0; fi
    if [ "${1:-}" != --yes ]; then
        printf 'Uninstall hushcrew. D deletes local data, K keeps data, Enter cancels [D/K] '
        read -r answer || exit 1
        case "$answer" in
            d|D)
                helper="$target/$inner/cleanup.py"
                if [ -f "$payload/$inner/cleanup.py" ]; then helper="$payload/$inner/cleanup.py"; fi
                py="$runtime/env/bin/python"
                if [ ! -x "$py" ]; then py=python3; fi
                "$py" -E -s -B "$helper" || fail "Removal stopped."
                ;;
            k|K) ;;
            *) echo "Cancelled."; exit 0 ;;
        esac
    fi
    if [ "$platform" = linux ]; then
        if [ -f "$base/menu-path" ]; then
            IFS= read -r menu < "$base/menu-path"
            for name in hushcrew-local hushcrew-local-remove; do
                item="$menu/$name.desktop"
                if [ ! -L "$item" ] && grep -Fqx "X-Hushcrew-Owner=hushcrewDesktop" "$item" 2>/dev/null; then rm -f "$item"; fi
            done
        fi
    else
        rm -rf "$target"
        link="$HOME/Applications/$remove"
        if [ -L "$link" ] && [ "$(readlink "$link")" = "$base/$remove" ]; then rm "$link"; fi
    fi
    rm -rf "$base"
    echo "hushcrew removed."
    exit 0
fi
[ -f "$payload/$inner/start.py" ] && is_owned "$payload/$inner/hushcrew.release" || fail "Please extract the complete hushcrew archive first."
if ! exists "$base"; then
    mkdir -p "$(dirname "$base")"
    mkdir "$base"
    printf '%s\n' "$marker" > "$base/.hushcrew-desktop"
fi
if [ "$platform" = mac ]; then
    link="$HOME/Applications/$remove"
    if exists "$link"; then
        [ -L "$link" ] && [ "$(readlink "$link")" = "$base/$remove" ] || fail "An unrelated item is at $link."
    fi
fi
sh "$here/bootstrap.sh" "$payload/$inner" "$runtime" "$platform" "$@"
mkdir -p "$(dirname "$target")"
stage=$(mktemp -d "$(dirname "$target")/.hushcrew-stage.XXXXXXXX")
cleanup() {
    if [ -d "$stage/previous" ] && ! exists "$target"; then mv "$stage/previous" "$target" || return; fi
    rm -rf "$stage"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
cp -R "$payload" "$stage/new"
cp "$here/$remove" "$base/$remove"
chmod 700 "$base/$remove"
if [ "$platform" = linux ]; then
    cp "$here/hushcrew" "$base/hushcrew"
    chmod 700 "$base/hushcrew"
    "$runtime/env/bin/python" -I -B "$here/menu.py" "$base"
else
    chmod 700 "$stage/new/Contents/MacOS/hushcrew"
    if ! exists "$link"; then ln -s "$base/$remove" "$link"; fi
fi
check_idle
if exists "$target"; then mv "$target" "$stage/previous"; fi
mv "$stage/new" "$target"
echo "Installed. Open hushcrew from your Applications menu."
if [ "$platform" = linux ]; then echo "You can also run $base/hushcrew"; fi
