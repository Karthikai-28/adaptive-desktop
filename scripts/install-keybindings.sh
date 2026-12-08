#!/usr/bin/env bash
set -Eeuo pipefail

BASE="/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings"
. "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/adaptive-paths.sh"
REPO="$ADAPTIVE_REPO"

# A private scratch file: a fixed name in /tmp belongs to whichever user made it first.
LIST="$(mktemp)"
trap 'rm -f "$LIST"' EXIT
python3 - "$BASE" <<'PY' >"$LIST"
import ast
import sys

base = sys.argv[1].rstrip("/")
raw = __import__("subprocess").check_output(
    ["gsettings", "get", "org.gnome.settings-daemon.plugins.media-keys", "custom-keybindings"],
    text=True,
).strip()
if raw.startswith("@as "):
    raw = raw[4:]
try:
    values = list(ast.literal_eval(raw))
except Exception:
    values = []

for name in [
    "adaptive-command",
    "adaptive-projects",
    "adaptive-window-smart",
    "adaptive-window-left",
    "adaptive-window-right",
    "adaptive-window-center",
    "adaptive-window-maximize",
    "adaptive-window-fullscreen",
    "adaptive-window-save-project",
    "adaptive-window-restore-project",
    "adaptive-quick-note",
    "adaptive-dropdown-terminal",
    "adaptive-shortcuts",
    "adaptive-annotate",
    "adaptive-screen-text",
    "adaptive-cast",
    "adaptive-mario",
    "adaptive-air",
    "adaptive-home",
    "adaptive-shelf",
    "adaptive-glance",
    "adaptive-hud",
    "adaptive-mode-deep-work",
    "adaptive-mode-dev",
    "adaptive-mode-meeting",
    "adaptive-mode-present",
    "adaptive-mode-play",
]:
    key = f"{base}/{name}/"
    if key not in values:
        values.append(key)

print(repr(values))
PY

gsettings set org.gnome.settings-daemon.plugins.media-keys custom-keybindings "$(cat "$LIST")"

set_binding() {
    local name="$1"
    local title="$2"
    local command="$3"
    local binding="$4"
    local key="${BASE}/${name}/"

    gsettings set "org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:${key}" name "${title}"
    gsettings set "org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:${key}" command "${command}"
    gsettings set "org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:${key}" binding "${binding}"
}

set_binding "adaptive-command" "Adaptive Command" "${REPO}/scripts/adaptive-command-launch.sh" "<Alt>space"
set_binding "adaptive-projects" "Adaptive Projects" "${REPO}/scripts/adaptive-projects-launch.sh" "<Alt>p"
set_binding "adaptive-window-smart" "Adaptive Smart Tile" "${REPO}/scripts/window-cli.py tile smart" "<Super><Alt>space"
set_binding "adaptive-window-left" "Adaptive Tile Left" "${REPO}/scripts/window-cli.py tile left" "<Super><Alt>Left"
set_binding "adaptive-window-right" "Adaptive Tile Right" "${REPO}/scripts/window-cli.py tile right" "<Super><Alt>Right"
set_binding "adaptive-window-center" "Adaptive Center Window" "${REPO}/scripts/window-cli.py tile center" "<Super><Alt>Down"
set_binding "adaptive-window-maximize" "Adaptive Maximize Around Dock" "${REPO}/scripts/window-cli.py tile maximize" "<Super><Alt>Up"
set_binding "adaptive-window-fullscreen" "Adaptive Toggle Fullscreen" "${REPO}/scripts/window-cli.py fullscreen" "<Super><Alt>f"
set_binding "adaptive-window-save-project" "Adaptive Save Project Window Placement" "${REPO}/scripts/window-cli.py save-project" "<Super><Alt>s"
set_binding "adaptive-window-restore-project" "Adaptive Restore Project Window Placement" "${REPO}/scripts/window-cli.py restore-project" "<Super><Alt>r"
set_binding "adaptive-quick-note" "Adaptive Quick Note" "${REPO}/scripts/adaptive-quick-note.py" "<Super><Alt>n"
# The drop-down terminal lives in the shell (dropdownTerminal.js), which is
# the only thing that can place and toggle a window reliably.
set_binding "adaptive-dropdown-terminal" "Adaptive Drop-down Terminal" "gdbus call --session -d org.gnome.Shell -o /org/adaptive/Shell -m org.adaptive.Shell.Run dropdown-terminal" "<Super>Return"
set_binding "adaptive-shortcuts" "Adaptive Keyboard Shortcuts" "${REPO}/scripts/adaptive-command-launch.sh --query 'keys '" "<Super>slash"
set_binding "adaptive-annotate" "Adaptive Annotate Screenshot" "${REPO}/apps/adaptive-annotate/main.py" "<Super><Shift>s"

set_binding "adaptive-screen-text" "Adaptive Copy Text from Screen" "gdbus call --session -d org.gnome.Shell -o /org/adaptive/Shell -m org.adaptive.Shell.CopyScreenText" "<Super><Shift>t"
# Cast to the last TV, or stop casting (apps/adaptive-cast).
set_binding "adaptive-cast" "Adaptive Cast to TV" "${REPO}/scripts/adaptive-cast-launch.sh --toggle" "<Super>k"
# Air: hand-gesture control through the Kinect; the camera is on only while Air runs.
set_binding "adaptive-air" "Air (hand gestures)" "${REPO}/scripts/adaptive-air.sh --toggle" "<Super>g"
set_binding "adaptive-mario" "Mario" "${REPO}/apps/mario-home/host.py --panel" "<Super>j"
# Home: your day, mail and calendar over whatever you are doing; the same key sends it away.
set_binding "adaptive-home" "Home" "${REPO}/scripts/adaptive-home.sh" "<Super>h"
# Glance: the day's cards under the island (shell/adaptive-shell@local/glance.js); again closes it.
set_binding "adaptive-glance" "Glance" "gdbus call --session -d org.gnome.Shell -o /org/adaptive/Shell -m org.adaptive.Shell.Run glance" "<Super>i"
# Modes (docs/MODES.md): the same key again ends the mode. The HUD: load, git, last check.
SHELL_RUN="gdbus call --session -d org.gnome.Shell -o /org/adaptive/Shell -m org.adaptive.Shell.Run"
set_binding "adaptive-mode-deep-work" "Mode: Deep Work" "$SHELL_RUN mode-deep-work" "<Super><Alt>1"
set_binding "adaptive-mode-dev" "Mode: Dev" "$SHELL_RUN mode-dev" "<Super><Alt>2"
set_binding "adaptive-mode-meeting" "Mode: Meeting" "$SHELL_RUN mode-meeting" "<Super><Alt>3"
set_binding "adaptive-mode-present" "Mode: Present" "$SHELL_RUN mode-present" "<Super><Alt>4"
set_binding "adaptive-mode-play" "Mode: Play" "$SHELL_RUN mode-play" "<Super><Alt>5"
set_binding "adaptive-hud" "HUD" "$SHELL_RUN hud" "<Super><Alt>d"
# The Shelf: what was put down under the island (apps/adaptive-shelf); again hides it.
set_binding "adaptive-shelf" "Shelf" "gdbus call --session -d org.adaptive.Shelf -o /org/adaptive/Shelf -m org.adaptive.Shelf.Toggle" "<Super><Control>s"

#
# GNOME's own switch-to-workspace-left/right also list Super+Alt+Left/Right.
# Window-manager keybindings win the grab, so the Adaptive window-placement
# shortcuts silently never bind and gnome-shell logs "Failed to grab
# accelerator". Drop just those two accelerators; workspace switching keeps
# Super+Page_Up/Down and Ctrl+Alt+Left/Right.
#
release_accelerator() {
    local schema="$1"
    local key="$2"
    local unwanted="$3"

    python3 - "$schema" "$key" "$unwanted" <<'PY'
import ast
import subprocess
import sys

schema, key, unwanted = sys.argv[1], sys.argv[2], sys.argv[3]

raw = subprocess.check_output(["gsettings", "get", schema, key], text=True).strip()
if raw.startswith("@as "):
    raw = raw[4:]

try:
    values = list(ast.literal_eval(raw))
except Exception:
    sys.exit(0)

if unwanted not in values:
    sys.exit(0)

kept = [v for v in values if v != unwanted]

# Never strip a binding down to nothing; that would leave the action
# unreachable, which is worse than the conflict.
if not kept:
    print(f"  kept {unwanted} on {key}: it is the only binding left")
    sys.exit(0)

subprocess.run(["gsettings", "set", schema, key, repr(kept)], check=True)
print(f"  released {unwanted} from {key} -> {kept}")
PY
}

claim_accelerator() {
    local schema="$1"
    local key="$2"
    local wanted="$3"

    python3 - "$schema" "$key" "$wanted" <<'PY'
import ast
import subprocess
import sys

schema, key, wanted = sys.argv[1], sys.argv[2], sys.argv[3]

raw = subprocess.check_output(["gsettings", "get", schema, key], text=True).strip()
if raw.startswith("@as "):
    raw = raw[4:]

try:
    values = list(ast.literal_eval(raw))
except Exception:
    values = []

if wanted in values:
    sys.exit(0)

values.append(wanted)
subprocess.run(["gsettings", "set", schema, key, repr(values)], check=True)
print(f"  claimed {wanted} for {key} -> {values}")
PY
}

echo "Resolving accelerator conflicts:"
# Super+H is Home. GNOME used it to minimise the focused window; that moves to Super+Alt+H
# (a binding of Mutter's own would win over ours, so it cannot stay on the same key).
if gsettings get org.gnome.desktop.wm.keybindings minimize | grep -q "'<Super>h'"; then
    gsettings set org.gnome.desktop.wm.keybindings minimize "['<Super><Alt>h']"
    echo "  moved minimize from <Super>h to <Super><Alt>h"
fi
release_accelerator org.gnome.desktop.wm.keybindings switch-to-workspace-left '<Super><Alt>Left'
release_accelerator org.gnome.desktop.wm.keybindings switch-to-workspace-right '<Super><Alt>Right'
# Super+Space stays GNOME's keyboard-layout switch (the top bar's input source). An earlier
# Mario build borrowed it; give it back. Mario is on Super+J.
claim_accelerator org.gnome.desktop.wm.keybindings switch-input-source '<Super>space'

# Project mode moved to Alt+P so Super+P stays with Mutter's switch-monitor -
# the display projection switcher (mirror / extend / single). Earlier versions
# of this script released it, so claim it back explicitly.
claim_accelerator org.gnome.mutter.keybindings switch-monitor '<Super>p'

#
# Alt+Space opens the Command palette. GNOME's activate-window-menu holds it by
# default and has no second binding, so it is moved rather than released -
# dropping it outright would leave the window menu unreachable from the
# keyboard, which is an accessibility regression.
#
if [ "$(gsettings get org.gnome.desktop.wm.keybindings activate-window-menu)" = "['<Alt>space']" ]; then
    gsettings set org.gnome.desktop.wm.keybindings activate-window-menu "['<Alt>F3']"
    echo "  moved activate-window-menu from <Alt>space to <Alt>F3"
fi
echo

cat <<'EOF'
Installed Adaptive Desktop shortcuts:
  Alt+Space          Command palette
  Alt+P              Project mode
  Super+P            Switch display mode (mirror / extend)
  Super+Alt+Space    Smart tile active window
  Super+Alt+Left     Tile active window left
  Super+Alt+Right    Tile active window right
  Super+Alt+Down     Center active window
  Super+Alt+Up       Maximize active window around dock
  Super+Alt+F        Toggle fullscreen
  Super+Alt+S        Save active project window placement
  Super+Alt+R        Restore active project window placement
  Super+Alt+N        Quick note
  Super+Return       Drop-down terminal
  Super+/            Keyboard shortcuts (this list, searchable)
  Super+Shift+S      Annotate a screenshot
  Super+Ctrl+S       Shelf: what you put down under the island
  Super+I            Glance: the day's cards under the island
  Super+Alt+1..5     Modes: Deep Work, Dev, Meeting, Present, Play (again ends it)
  Super+Alt+D        HUD: load, git, last check, AI limit
  Super+Shift+T      Select and copy text from screen
  Super+J            Mario (again or Esc closes it)
  Super+G            Air: hand-gesture control on / off
EOF
