#!/usr/bin/env bash
set -Eeuo pipefail

. "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/adaptive-paths.sh"
REPO="$ADAPTIVE_REPO"
SOURCE="${REPO}/shell/adaptive-shell@local"
LIVE="${HOME}/.local/share/gnome-shell/extensions/adaptive-shell@local"

for module in "${SOURCE}/"*.js; do
  node --check "${module}"
done

test -f "${SOURCE}/metadata.json"
test -f "${SOURCE}/stylesheet.css"
test -d "${SOURCE}/assets/dock"

for icon in overview files apps workspaces search settings; do
  test -f "${SOURCE}/assets/dock/${icon}.svg"
done

# The live copy is the source on GNOME 42 and the ES module build on 45+.
BUILT="$SOURCE"
read -r build _ < <("$REPO/scripts/sync-shell.sh" --print 2>/dev/null) || build=legacy
if [ "$build" = esm ]; then
  BUILT="$(mktemp -d)"
  trap 'rm -rf "$BUILT"' EXIT
  "$REPO/scripts/build-shell-esm.py" --out "$BUILT" >/dev/null
  BUILT="$BUILT/adaptive-shell@local"
fi

if [ -d "$LIVE" ]; then
  for module in "${BUILT}/"*.js "${BUILT}/stylesheet.css"; do
    cmp -s "${module}" "${LIVE}/$(basename "${module}")" || {
      echo "Live extension differs from the repo ($(basename "${module}")): run scripts/sync-shell.sh"
      exit 1
    }
  done
fi

echo "Adaptive Shell source verified."
