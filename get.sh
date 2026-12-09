#!/usr/bin/env bash
#
# Adaptive Desktop in one command: installs it on a machine that has never
# had it, upgrades it on one that has, and verifies the result either way.
#
#   bash <(curl -fsSL https://raw.githubusercontent.com/Karthikai-28/adaptive-desktop/master/get.sh)
#
# A new machine: the repository is cloned into ~/adaptive-desktop and
# bootstrap.sh installs everything (asking for sudo once), then checks it.
# An installed machine: its checkout is upgraded (bootstrap.sh --upgrade): the
# newest version, what it or a newer Ubuntu release needs, the checks, and the
# old version put back if the new one fails them.
#
# Options go to bootstrap.sh, e.g.
#   bash <(curl -fsSL .../get.sh) --skip ollama,tailscale
# Environment: ADAPTIVE_DIR (where to clone; default ~/adaptive-desktop),
# ADAPTIVE_REPO_URL (another clone source), ADAPTIVE_BRANCH (default master).
#
# Ubuntu 22.04, 24.04 and 26.04 are tested; see config/ubuntu-releases.json.

# Everything is inside main(), called on the last line: a download cut short
# runs nothing, and `curl ... | bash` works as well as `bash <(curl ...)`.
main() {
    set -Eeuo pipefail
    local url="${ADAPTIVE_REPO_URL:-https://github.com/Karthikai-28/adaptive-desktop.git}"
    local branch="${ADAPTIVE_BRANCH:-master}"
    local recorded dir

    say() { printf '\033[1m%s\033[0m\n' "$*"; }
    die() { printf '\033[31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

    [ "$(id -u)" -ne 0 ] || die "Run this as your normal user, not with sudo; it asks for sudo itself."
    [ -r /etc/os-release ] || die "This is not Ubuntu (no /etc/os-release)."
    # shellcheck disable=SC1091
    local os_id os_like os_pretty
    os_id="$(. /etc/os-release; echo "${ID:-}")"
    os_like="$(. /etc/os-release; echo "${ID_LIKE:-}")"
    os_pretty="$(. /etc/os-release; echo "${PRETTY_NAME:-unknown}")"
    [ "$os_id" = ubuntu ] || [[ " $os_like " == *" ubuntu "* ]] ||
        die "This is $os_pretty. Adaptive Desktop installs on Ubuntu (22.04, 24.04 or 26.04)."

    # Piped into bash, stdin is the script; questions need the terminal.
    if [ ! -t 0 ] && [ -r /dev/tty ] && (exec </dev/tty) 2>/dev/null; then
        exec </dev/tty
    fi

    local need=()
    command -v git >/dev/null || need+=(git)
    command -v python3 >/dev/null || need+=(python3)
    command -v curl >/dev/null || need+=(curl)
    if [ "${#need[@]}" != 0 ]; then
        say "Installing ${need[*]} (sudo)"
        sudo apt-get update -q
        sudo DEBIAN_FRONTEND=noninteractive apt-get install -y "${need[@]}"
    fi

    # An installed machine knows where its checkout is.
    recorded="$(cat "${XDG_CONFIG_HOME:-$HOME/.config}/adaptive-desktop/repo" 2>/dev/null || true)"
    dir="${ADAPTIVE_DIR:-${recorded:-$HOME/adaptive-desktop}}"

    if [ -x "$dir/bootstrap.sh" ] && git -C "$dir" rev-parse --git-dir >/dev/null 2>&1; then
        say "Adaptive Desktop is installed in $dir: upgrading it"
        # The installed bootstrap.sh may be too old to clear git's lock after
        # an interrupted run, and then could never fast-forward to the version
        # that does: this script is always the newest, so it does it here.
        if [ -e "$dir/.git/index.lock" ] && ! pgrep -x git >/dev/null; then
            say "removing a stale git lock left by an interrupted run"
            rm -f "$dir/.git/index.lock"
        fi
        # Older installs wrote into tracked files (the file icons redrawn by this
        # release's cairo, the session record); their changes would stop the
        # fast-forward. Only these, which the installer writes, are put back.
        for written in icons/AdaptiveFilesIcons/scalable config/adaptive-session-installed.txt; do
            git -C "$dir" diff --quiet -- "$written" 2>/dev/null || git -C "$dir" checkout -- "$written"
        done
        exec "$dir/bootstrap.sh" --upgrade "$@"
    fi
    if [ -e "$dir" ] && [ -n "$(ls -A "$dir" 2>/dev/null)" ]; then
        die "$dir exists and is not an Adaptive Desktop checkout; set ADAPTIVE_DIR to another folder."
    fi
    case "$dir" in
        *[[:space:]]*) die "The folder's path has a space in it ($dir); choose one without (ADAPTIVE_DIR)." ;;
    esac

    say "Getting Adaptive Desktop into $dir"
    git clone --branch "$branch" "$url" "$dir"
    exec "$dir/bootstrap.sh" "$@"
}

main "$@"; exit $?
