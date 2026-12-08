#!/usr/bin/env bash
set -Eeuo pipefail

# Install Adaptive Quick Look: Space in Files shows the selected file at full size.
#
#   ./scripts/install-quicklook.sh            install (or update) for this user
#   ./scripts/install-quicklook.sh --status   installed, out of date, or not installed
#   ./scripts/install-quicklook.sh --remove   take it away again
#
# Files asks for a preview by calling org.gnome.NautilusPreviewer on the session bus.
# This puts a D-Bus service file in ~/.local/share/dbus-1/services that starts
# apps/adaptive-quicklook/quicklook.py for that name. The user's own service folder
# comes before the system's, so it is used even if GNOME's sushi is installed later;
# --remove gives the name back. It needs nothing from apt and no root. Stock Nautilus
# in the normal Ubuntu session calls the same name, so Space previews there too.

. "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/adaptive-paths.sh"
REPO="$ADAPTIVE_REPO"
NAME="org.gnome.NautilusPreviewer.service"
SOURCE="$REPO/apps/adaptive-quicklook/$NAME"
TARGET="${XDG_DATA_HOME:-$HOME/.local/share}/dbus-1/services/$NAME"

rendered() { sed "s|@ADAPTIVE_REPO@|$ADAPTIVE_REPO|g" "$SOURCE"; }

case "${1:-}" in
    --status)
        if [ ! -f "$TARGET" ]; then
            echo "not installed"; exit 1
        elif [ "$(rendered)" = "$(cat "$TARGET")" ]; then
            echo "installed"; exit 0
        elif grep -q "adaptive-quicklook" "$TARGET"; then
            echo "out of date"; exit 1
        else
            echo "another previewer's service file is in $TARGET"; exit 1
        fi
        ;;
    --remove)
        if [ -f "$TARGET" ] && grep -q "adaptive-quicklook" "$TARGET"; then
            rm -f "$TARGET"
            echo "Removed $TARGET"
        else
            echo "Nothing to remove"
        fi
        # A running copy keeps the name until it exits by itself (two minutes idle).
        exit 0
        ;;
    "") ;;
    *) echo "usage: $0 [--status|--remove]" >&2; exit 2 ;;
esac

if [ -f "$TARGET" ] && ! grep -q "adaptive-quicklook" "$TARGET"; then
    cp "$TARGET" "$TARGET.before-adaptive"
    echo "Kept the service file that was there as $TARGET.before-adaptive"
fi
chmod +x "$REPO/apps/adaptive-quicklook/quicklook.py"
adaptive_render "$SOURCE" "$TARGET"
echo "Installed:"
echo "  $TARGET"
echo "Select a file in Files and press Space. A running previewer picks up a new"
echo "version two minutes after its last preview closes."
