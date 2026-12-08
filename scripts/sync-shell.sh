#!/usr/bin/env bash
#
# Put the shell extension in its live folder, in the form this GNOME loads:
# the source itself on GNOME 42, the ES module build (scripts/build-shell-esm.py)
# on GNOME 45 and later. The live copy is what GNOME runs at the next login
# (or shell restart on X11).
#
#   scripts/sync-shell.sh            copy the right build
#   scripts/sync-shell.sh --print    say which build this machine gets, copy nothing
set -Eeuo pipefail

UUID="adaptive-shell@local"

. "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/adaptive-paths.sh"
adaptive_platform
TARGET="$HOME/.local/share/gnome-shell/extensions/$UUID"

case "$PLATFORM_SHELL_BUILD" in
    legacy) SOURCE="$ADAPTIVE_REPO/shell/$UUID" ;;
    esm)
        extra=()
        [ -z "$PLATFORM_EXTRA_SHELL_VERSION" ] || extra=(--shell-version "$PLATFORM_EXTRA_SHELL_VERSION")
        if [ "${1:-}" != --print ]; then
            "$ADAPTIVE_REPO/scripts/build-shell-esm.py" "${extra[@]}" >/dev/null
        fi
        SOURCE="$ADAPTIVE_REPO/.local/shell-esm/$UUID"
        ;;
    *)
        echo "No shell build for GNOME Shell ${PLATFORM_GNOME:-?} on $PLATFORM_PRETTY: $PLATFORM_REASON" >&2
        exit 1
        ;;
esac

if [ "${1:-}" = --print ]; then
    echo "$PLATFORM_SHELL_BUILD $SOURCE"
    exit 0
fi

# The live copy cannot see where it came from; the shell reads this.
adaptive_record_repo
mkdir -p "$TARGET"
rsync -a --delete --exclude __pycache__ "$SOURCE/" "$TARGET/"

echo "Adaptive Shell synced ($PLATFORM_SHELL_BUILD build for GNOME ${PLATFORM_GNOME}):"
echo "$SOURCE"
echo " -> "
echo "$TARGET"
[ -z "$PLATFORM_EXTRA_SHELL_VERSION" ] ||
    echo "note: GNOME $PLATFORM_EXTRA_SHELL_VERSION is newer than any version this build was tested on"
