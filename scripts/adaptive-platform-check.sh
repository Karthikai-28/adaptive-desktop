#!/usr/bin/env bash
#
# At login: notice that Ubuntu (or GNOME) was upgraded since Adaptive Desktop
# was installed, and say what to do.
#
# A release upgrade replaces GNOME, and GNOME then refuses the shell build made
# for the old one; 26.04 also has no X11 session for the old login entry. This
# does what needs no sudo straight away - it puts the shell build for the new
# GNOME in place, so the next login has it - and asks once for the rest:
# `adaptive-desktop upgrade` (packages, session entry, checks).
#
# It runs in every session, because after such an upgrade the Adaptive session
# may be the one that cannot start. It changes nothing when nothing changed.
set -Euo pipefail

. "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/adaptive-paths.sh"
STATE="${XDG_STATE_HOME:-$HOME/.local/state}/adaptive-desktop"

changed="$(python3 "$ADAPTIVE_REPO/scripts/adaptive_platform.py" --changed)" || exit 0

# Said once per change, not at every login.
[ "$(cat "$STATE/platform-notified" 2>/dev/null)" != "$changed" ] || exit 0
mkdir -p "$STATE"

"$ADAPTIVE_REPO/scripts/sync-shell.sh" >"$STATE/platform-check.log" 2>&1 || true

notify-send -a "Adaptive Desktop" -i system-software-update -u critical \
    "Ubuntu was upgraded" \
    "$changed. To finish, open a terminal and run: adaptive-desktop upgrade" 2>/dev/null || true
printf '%s\n' "$changed" >"$STATE/platform-notified"
