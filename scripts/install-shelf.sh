#!/usr/bin/env bash
set -Eeuo pipefail

# Install the Adaptive Shelf: drag a file up to the island and put it down under it.
#
#   ./scripts/install-shelf.sh            install (or update) for this user
#   ./scripts/install-shelf.sh --status   installed, out of date, or not installed
#   ./scripts/install-shelf.sh --remove   take it away again (what is on it stays saved)
#
# The Shelf is started by D-Bus when first asked for org.adaptive.Shelf (by the shell
# when a drag reaches the island, by the palette, Quick Look and Files, or by
# Super+Ctrl+S). This puts its service file in ~/.local/share/dbus-1/services. It needs
# nothing from apt and no root. What is on the Shelf is kept in
# ~/.local/state/adaptive-desktop/shelf.json; --remove leaves it there.

. "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/adaptive-paths.sh"
REPO="$ADAPTIVE_REPO"
NAME="org.adaptive.Shelf.service"
SOURCE="$REPO/apps/adaptive-shelf/$NAME"
TARGET="${XDG_DATA_HOME:-$HOME/.local/share}/dbus-1/services/$NAME"

rendered() { sed "s|@ADAPTIVE_REPO@|$ADAPTIVE_REPO|g" "$SOURCE"; }

case "${1:-}" in
    --status)
        if [ ! -f "$TARGET" ]; then
            echo "not installed"; exit 1
        elif [ "$(rendered)" = "$(cat "$TARGET")" ]; then
            echo "installed"; exit 0
        else
            echo "out of date"; exit 1
        fi
        ;;
    --remove)
        if [ -f "$TARGET" ]; then
            rm -f "$TARGET"
            echo "Removed $TARGET"
        else
            echo "Nothing to remove"
        fi
        # A running Shelf goes when it has been hidden ten minutes.
        exit 0
        ;;
    "") ;;
    *) echo "usage: $0 [--status|--remove]" >&2; exit 2 ;;
esac

chmod +x "$REPO/apps/adaptive-shelf/shelf.py"
adaptive_render "$SOURCE" "$TARGET"
echo "Installed:"
echo "  $TARGET"
echo "Drag a file up to the clock in the top bar, or press Super+Ctrl+S."
