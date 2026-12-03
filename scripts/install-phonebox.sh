#!/usr/bin/env bash
# Install the separately supervised Desk Panel engine. Does not restart Adaptive Link.
set -Eeuo pipefail
. "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/adaptive-paths.sh"
if [[ "${1:-}" == --status ]]; then
    systemctl --user status adaptive-phonebox.service --no-pager
    exit
fi
if [[ ! -x "$ADAPTIVE_REPO/dist/phonebox/PhoneBoxAgent" ]]; then
    "$ADAPTIVE_REPO/scripts/build-phonebox.sh"
fi
config_dir="${XDG_CONFIG_HOME:-$HOME/.config}/adaptive-desktop/phonebox"
mkdir -p "$config_dir"
chmod 700 "$config_dir"
if [[ ! -e "$config_dir/config.json" ]]; then
    # Do not attach to every adb device or wake a phone merely by installing.
    # Pick a device or turn on paired Wi-Fi in the local editor.
    (umask 077; python3 - "$config_dir/config.json" "$ADAPTIVE_REPO" <<'PY'
import json
import sys
from pathlib import Path
adb = Path(sys.argv[2]) / '.local/android-sdk/platform-tools/adb'
config = {'deviceSerial': 'adaptive-link-select-device-in-settings',
          'updates': {'auto': False}, 'display': {'openOnConnect': False},
          'lan': {'enabled': False}}
if adb.is_file():
    config['adbPath'] = str(adb)
with open(sys.argv[1], 'x') as stream:
    json.dump(config, stream, indent=2)
PY
    )
fi
unit_dir="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
adaptive_render "$ADAPTIVE_REPO/services/adaptive-phonebox.service" "$unit_dir/adaptive-phonebox.service"
systemctl --user daemon-reload
systemctl --user enable --now adaptive-phonebox.service
printf '%s\n' 'Desk Panel editor: http://127.0.0.1:8765' \
    'Select your USB phone or enable paired Wi-Fi, then open Desk Panel in Adaptive Link.'
