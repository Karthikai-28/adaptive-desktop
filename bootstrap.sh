#!/usr/bin/env bash
#
# Set up Adaptive Desktop on a fresh Ubuntu machine - everything, from the apt
# packages to the phone - in one command, and check it. Ubuntu 22.04, 24.04
# and 26.04 are tested (config/ubuntu-releases.json); a newer release installs
# with the newest tested settings and is reported as untested.
#
#   bash <(curl -fsSL https://raw.githubusercontent.com/Karthikai-28/adaptive-desktop/master/get.sh)
#
# (get.sh clones the repository and runs this), or from a clone anywhere:
#
#   adaptive-desktop/bootstrap.sh
#
#   ./bootstrap.sh                    run every stage (asks for sudo once), then verify
#   ./bootstrap.sh --upgrade          bring an installed machine to the newest version:
#                                     pull, redo what the new version or a new Ubuntu
#                                     release needs, verify; put the old version back
#                                     if the new one fails its checks
#   ./bootstrap.sh --verify           only the checks (the verify stage)
#   ./bootstrap.sh --restore FILE     also bring settings from the old machine
#                                     (made there with scripts/adaptive-backup.py export)
#   ./bootstrap.sh --link-cloud FILE  the Adaptive Link Google project's five values
#                                     (link-cli.py setup FILE) for pairing away from home
#   ./bootstrap.sh --skip A,B         leave stages out (see --list); e.g. --skip ollama,terminal
#   ./bootstrap.sh --only NAME        one stage
#   ./bootstrap.sh --redo             run stages again that already finished
#   ./bootstrap.sh --status           what has run, and install.sh --status
#   ./bootstrap.sh --list             the stages, in order
#   ./bootstrap.sh --finish           the last part, run at the first Adaptive Desktop
#                                     login: sign-ins, pairing the phone, checks
#   ./bootstrap.sh --platform         what this Ubuntu release gets
#
# Every stage is safe to run again. A stage that finished is skipped on the
# next run unless --redo is given; one that failed is tried again. The normal
# Ubuntu session is never changed: Adaptive's GNOME settings are written to
# the Adaptive session's own dconf database, and stock Nautilus stays.
# Log: ~/.local/state/adaptive-desktop/bootstrap.log. Guide: docs/NEW_MACHINE.md.
set -Euo pipefail

. "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/scripts/adaptive-paths.sh"
REPO="$ADAPTIVE_REPO"
S="$REPO/scripts"
STATE="$HOME/.local/state/adaptive-desktop/bootstrap"
STATE_DIR="$HOME/.local/state/adaptive-desktop"
LOG="$HOME/.local/state/adaptive-desktop/bootstrap.log"
UUID="adaptive-shell@local"
# The node stage and others link tools into ~/.local/bin, which Ubuntu puts on
# PATH only at a login after it exists: a first install would not find them.
case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) export PATH="$HOME/.local/bin:$PATH" ;; esac
HOOK="$HOME/.config/autostart/adaptive-first-login.desktop"
LINK_DIR="$HOME/.config/adaptive-desktop/link"

# name | what it is | optional (can be skipped and fails softly)
STAGES=(
    "preflight|Check the machine: Ubuntu release, GNOME, disk, network|no"
    "packages|System packages (apt), including GNOME if it is missing|no"
    "groups|plugdev and input groups (USB switches, touchpad gestures)|no"
    "python|Python packages the link needs for video and away access|no"
    "node|Node.js 22 in ~/.local (the checks parse the shell and office JavaScript)|yes"
    "terminal|KTERM: Terminator, Zsh and the Nerd Font|yes"
    "files-fork|Build the Adaptive Files fork of Nautilus 42.6 (10-20 min; Ubuntu 22.04)|yes"
    "session|The Adaptive Desktop login session (GDM entry, own dconf profile)|no"
    "restore|Settings from the old machine (--restore FILE)|yes"
    "desktop|Shell, theme, shortcuts, apps, services, Files, Link, Agent Office|no"
    "gnome|Turn the shell on and Ubuntu Dock off, in the Adaptive session only|no"
    "link-extras|Phone as webcam, extra display, drawing pen, USB switches|yes"
    "link-cloud|Adaptive Link's Google project (--link-cloud FILE)|yes"
    "ollama|Ollama and the Agent Office's local model|yes"
    "tailscale|Tailscale (the network tile in Control Center)|yes"
    "verify|Check everything: what is installed, every check, the shell in a sandboxed GNOME Shell|no"
    "first-login|Finish setup at the first Adaptive Desktop login|no"
)

MODE=run
ONLY=""
SKIP=","
REDO=0
RESTORE=""
LINK_CLOUD=""
UPGRADE_FROM=""
NO_FETCH=0
PASS_ON=()   # options the upgrade hands to the new version when it carries on
while [ $# -gt 0 ]; do
    case "$1" in
        --status) MODE=status ;;
        --list) MODE=list ;;
        --finish) MODE=finish ;;
        --first-login) MODE=first-login ;;
        --redo) REDO=1; PASS_ON+=(--redo) ;;
        --only) ONLY="${2:-}"; shift ;;
        --skip) SKIP=",${2:-},"; PASS_ON+=(--skip "${2:-}"); shift ;;
        --restore) RESTORE="$(realpath -m "${2:-}")"; PASS_ON+=(--restore "$RESTORE"); shift ;;
        --link-cloud) LINK_CLOUD="$(realpath -m "${2:-}")"; PASS_ON+=(--link-cloud "$LINK_CLOUD"); shift ;;
        --upgrade) MODE=upgrade ;;
        --upgrade-apply) MODE=upgrade-apply; UPGRADE_FROM="${2:-}"; shift ;;
        --no-fetch) NO_FETCH=1 ;;
        --verify) MODE=run; ONLY=verify ;;
        --platform) MODE=platform ;;
        -h|--help) sed -n '2,38p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "unknown option: $1 (try --help)" >&2; exit 2 ;;
    esac
    shift
done

# ---------------------------------------------------------------- helpers

bold() { printf '\033[1m%s\033[0m\n' "$*"; }
note() { printf '   %s\n' "$*"; }
warn() { printf '   \033[33m! %s\033[0m\n' "$*"; }
die() { printf '\033[31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }
mark() { mkdir -p "$STATE"; date -Is > "$STATE/$1.done"; }
is_done() { [ -f "$STATE/$1.done" ]; }

in_adaptive_session() {
    [ "${DCONF_PROFILE:-}" = adaptive ] || [ "${GDMSESSION:-}" = adaptive-desktop ] ||
        [ "${XDG_SESSION_DESKTOP:-}" = adaptive-desktop ]
}

# gsettings for the Adaptive session's own database. dconf picks the database
# from DCONF_PROFILE, so this works from any session once the session stage
# has put /etc/dconf/profile/adaptive in place - and the normal Ubuntu
# session's settings are never touched.
adaptive_gsettings() { DCONF_PROFILE=adaptive gsettings "$@"; }

# Add one entry to a string-list setting, keeping what is there.
list_add() {
    local schema="$1" key="$2" value="$3"
    DCONF_PROFILE=adaptive python3 - "$schema" "$key" "$value" <<'PY'
import ast, subprocess, sys
schema, key, value = sys.argv[1:]
raw = subprocess.check_output(["gsettings", "get", schema, key], text=True).strip()
raw = raw[4:] if raw.startswith("@as ") else raw
values = list(ast.literal_eval(raw))
if value not in values:
    values.append(value)
    subprocess.run(["gsettings", "set", schema, key, repr(values)], check=True)
PY
}

list_remove() {
    local schema="$1" key="$2" value="$3"
    DCONF_PROFILE=adaptive python3 - "$schema" "$key" "$value" <<'PY'
import ast, subprocess, sys
schema, key, value = sys.argv[1:]
raw = subprocess.check_output(["gsettings", "get", schema, key], text=True).strip()
raw = raw[4:] if raw.startswith("@as ") else raw
values = list(ast.literal_eval(raw))
if value in values:
    subprocess.run(["gsettings", "set", schema, key, repr([v for v in values if v != value])], check=True)
PY
}

apt_install() {
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "$@"
}

# apt-get install, tried a second time after repairing dpkg: one package
# whose script failed on a slow network (a snap download) should not end the
# stage when trying again succeeds.
apt_retry() {
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y "$@" && return 0
    warn "apt failed; repairing and trying once more"
    sudo DEBIAN_FRONTEND=noninteractive dpkg --configure -a || true
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -f || true
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y "$@"
}

ask_yes() {  # ask_yes "question" -> 0 for yes; default no; no terminal means no
    local answer
    [ -t 0 ] || return 1
    read -r -p "   $1 [y/N] " answer
    [[ "$answer" =~ ^[Yy] ]]
}

secure_boot_on() { mokutil --sb-state 2>/dev/null | grep -qi 'SecureBoot enabled'; }

# ----------------------------------------------------------------- stages

stage_preflight() {
    [ "$EUID" -ne 0 ] || die "Run this as your normal user, not with sudo. It asks for sudo itself."
    adaptive_platform
    note "$PLATFORM_PRETTY, $(uname -m)"
    [ "$(uname -m)" = x86_64 ] || die "x86_64 only (the Files fork and its extensions are built for it)."
    case "$PLATFORM_SUPPORT" in
        tested) note "a tested release: GNOME ${PLATFORM_GNOME}, $PLATFORM_SESSION session, $PLATFORM_SHELL_BUILD shell build" ;;
        untested) warn "$PLATFORM_REASON" ;;
        *) [ -n "${ADAPTIVE_ALLOW_OS_OVERRIDE:-}" ] ||
               die "$PLATFORM_REASON. Adaptive Desktop needs Ubuntu 22.04, 24.04 or 26.04 (docs/NEW_MACHINE.md)." ;;
    esac
    command -v gnome-shell >/dev/null || note "GNOME Shell is not installed yet; the packages stage installs it."

    local free_gb
    free_gb=$(( $(df --output=avail / | tail -1 | tr -d ' ') / 1024 / 1024 ))
    note "about $free_gb GB free"
    [ "$free_gb" -ge 30 ] || die "Needs at least 30 GB free on / (the session installer alone refuses below 25)."

    systemctl --user show-environment >/dev/null 2>&1 ||
        die "No user session manager here. Run this from a terminal in your desktop (not through su or a bare SSH login)."

    # What apt fetches first; the archive's root listing can answer 403.
    curl -fsSI -o /dev/null --max-time 20 "http://archive.ubuntu.com/ubuntu/dists/${PLATFORM_CODENAME:-jammy}/Release" ||
        die "Cannot reach archive.ubuntu.com; connect to the internet first."
    note "network ok"

    note "checkout: $REPO"
    case "$REPO" in
        *[[:space:]]*) die "The checkout's path has a space in it ($REPO); systemd units and desktop entries cannot use it. Clone it somewhere without spaces." ;;
    esac
    adaptive_record_repo
    note "Secure Boot: $(secure_boot_on && echo on || echo 'off or unknown')"
}

# One name; "a|b": the first that this release has (a package renamed between
# releases); "?name": optional, left out with a note where the release has none.
PACKAGES=(
    # tools the shell, palette, link and scripts call
    git curl rsync unzip openssl sqlite3 xdotool xclip wmctrl x11-utils x11-xserver-utils xauth
    libinput-tools plocate lm-sensors zenity libnotify-bin imagemagick qrencode "adb|android-tools-adb" bluez
    dconf-cli desktop-file-utils gnome-terminal nautilus "?nautilus-extension-gnome-terminal"
    "?gnome-shell-extension-prefs" tesseract-ocr tesseract-ocr-eng "?fonts-inter" mokutil
    "libgdk-pixbuf2.0-bin|libgdk-pixbuf-2.0-bin|libgdk-pixbuf-2.0-0" ffmpegthumbnailer "?evince"
    # GNOME handles fingerprint login only when fprintd finds a supported reader.
    fprintd libpam-fprintd
    # phone apps run in a private display of their own; cvt works out the
    # phone-sized monitor's timings (Xorg brought it before 26.04)
    xvfb "?xfwm4" dbus xcvt
    # Wayland sessions (Ubuntu 26.04+): the clipboard from the command line
    "?wl-clipboard"
    # Python, and the GObject libraries the apps import
    python3 python3-pip python3-venv python3-gi python3-gi-cairo python3-cairo python3-pil python3-numpy
    python3-aiohttp python3-cryptography "?python3-nautilus"
    gir1.2-gtk-3.0 gir1.2-gtk-4.0 "gir1.2-gdkpixbuf-2.0" "?gir1.2-gnomedesktop-3.0" "?gir1.2-gtksource-4"
    "?gir1.2-handy-1" gir1.2-secret-1 gir1.2-vte-2.91 gir1.2-nm-1.0 "?gir1.2-nautilus-3.0"
    gir1.2-gstreamer-1.0 gir1.2-gst-plugins-base-1.0
    # Cast's TV remote (libsoup 2.4 where the release has it, else 3.0)
    "?gir1.2-soup-2.4" "?gir1.2-soup-3.0"
    # the Kinect app's and Mario's windows (WebKitGTK 4.0 on 22.04, 4.1 from 24.04)
    "gir1.2-webkit2-4.0|gir1.2-webkit2-4.1"
    # the shell's USB menu (26.04's desktop no longer brings it)
    gir1.2-gudev-1.0
    gstreamer1.0-plugins-base gstreamer1.0-plugins-good "gstreamer1.0-pulseaudio|gstreamer1.0-pipewire"
    gstreamer1.0-tools "?gstreamer1.0-x"
    # Agent Office's sandbox
    bubblewrap
    # Air builds libfreenect (the Kinect) from source
    cmake gcc pkg-config libusb-1.0-0-dev
    # OpenCV for the system Python: Kinect Motion's scanner and the Kinect checks
    # (the Air and Kinect services have their own in .local/air-venv)
    python3-opencv
    # the checks: the phone-session check opens a small tkinter window
    python3-tk
    # Play mode: frame times drawn inside the game (docs/MODES.md); Steam: mangohud %command%
    "?mangohud"
)

# resolve_packages SPEC... -> RESOLVED=(names this release has); fails on a
# required one it does not have.
resolve_packages() {
    local spec optional alt found missing=() left_out=()
    RESOLVED=()
    for spec in "$@"; do
        optional=0
        [[ "$spec" == \?* ]] && { optional=1; spec="${spec#\?}"; }
        found=""
        IFS='|' read -ra alts <<<"$spec"
        for alt in "${alts[@]}"; do
            if apt-cache show --no-all-versions "$alt" 2>/dev/null | grep -q '^Package:'; then
                found="$alt"; break
            fi
        done
        if [ -n "$found" ]; then
            RESOLVED+=("$found")
        elif [ "$optional" = 1 ]; then
            left_out+=("$spec")
        else
            missing+=("$spec")
        fi
    done
    [ "${#left_out[@]}" = 0 ] || note "not on $PLATFORM_PRETTY, left out: ${left_out[*]}"
    [ "${#missing[@]}" = 0 ] || { warn "not available on $PLATFORM_PRETTY: ${missing[*]}"; return 1; }
}

stage_packages() {
    note "enabling the universe component"
    sudo add-apt-repository -y universe >/dev/null 2>&1 || apt_install software-properties-common
    sudo add-apt-repository -y universe >/dev/null
    sudo apt-get update -q
    if ! command -v gnome-shell >/dev/null || ! [ -f /usr/share/gnome-session/sessions/ubuntu.session ]; then
        note "installing the Ubuntu GNOME desktop"
        # Without the Firefox package: on these releases it only fetches the
        # snap, which makes apt depend on the snap store answering.
        apt_retry ubuntu-desktop-minimal gdm3 firefox-
    fi
    adaptive_platform
    resolve_packages "${PACKAGES[@]}" || die "required packages are missing (above); the release is not one Adaptive Desktop knows"
    apt_retry --no-install-recommends "${RESOLVED[@]}"
    # What this stage installed from: an upgrade compares its own list with it.
    mkdir -p "$STATE"
    printf '%s\n' "${PACKAGES[@]}" > "$STATE/packages.list"
    # Kernel headers for the link's camera and display modules (dkms).
    apt_install "linux-headers-$(uname -r)" 2>/dev/null || warn "no headers for $(uname -r); the camera and display modules may not build"
    sudo updatedb 2>/dev/null || true
    adaptive_platform
    [ "$PLATFORM_SHELL_BUILD" != none ] || die "GNOME Shell ${PLATFORM_GNOME:-?} after installing: $PLATFORM_REASON"
    note "GNOME Shell $PLATFORM_GNOME: the $PLATFORM_SHELL_BUILD shell build, $PLATFORM_SESSION session"
}

stage_groups() {
    local group changed=0
    for group in plugdev input; do
        if id -nG "$USER" | tr ' ' '\n' | grep -qx "$group"; then
            note "already in $group"
        else
            sudo usermod -aG "$group" "$USER"
            note "added to $group (takes effect at the next login)"
            changed=1
        fi
    done
    [ "$changed" = 0 ] || note "input lets the gesture service read the touchpad (docs/ADAPTIVE_LINK.md explains why the pen does not use it)"
}

stage_python() {
    local pydeps="$REPO/.local/link-pydeps"
    local wanted="$REPO/services/adaptive-link/requirements-direct.txt"
    # Present is not enough: a cryptography of 51 or later there (OpenSSL 4.1)
    # leaves every direct connection without a handshake, so it is replaced.
    if PYTHONPATH="$pydeps" python3 -c "import aiortc, av, cryptography, sys; sys.exit(int(cryptography.__version__.split('.')[0]) >= 51)" 2>/dev/null; then
        note "aiortc already in $pydeps"
    else
        mkdir -p "$pydeps"
        python3 -m pip install --quiet --upgrade --target "$pydeps" -r "$wanted"
        PYTHONPATH="$pydeps" python3 -c "import aiortc, av" || die "aiortc did not install"
        note "aiortc (screen as video, away access) in $pydeps"
    fi
    python3 -c "import aiohttp, cryptography" || die "aiohttp and cryptography are missing (packages stage)"
}

stage_node() {
    # Jammy's nodejs is 12, too old to parse the shell's JavaScript (?. and ??); CI uses 22 too.
    local have
    have="$(node --version 2>/dev/null || true)"
    have="$(sed -E 's/^v([0-9]+).*/\1/' <<<"$have")"
    if [ "${have:-0}" -ge 22 ] && [ "$REDO" = 0 ]; then
        note "node $(node --version) already installed"
        return 0
    fi
    local base="https://nodejs.org/dist/latest-v22.x" dest="$HOME/.local/opt/node" tmp line file
    tmp="$(mktemp -d)"
    line="$(curl -fsSL "$base/SHASUMS256.txt" | grep -E ' node-v22\.[0-9.]+-linux-x64\.tar\.xz$')" ||
        die "could not read the Node.js 22 release list"
    file="${line##* }"
    curl -fsSL -o "$tmp/$file" "$base/$file"
    (cd "$tmp" && printf '%s\n' "$line" | sha256sum -c --quiet -) || die "the Node.js download failed its checksum"
    rm -rf "$dest" && mkdir -p "$dest" "$HOME/.local/bin"
    tar -xJf "$tmp/$file" -C "$dest" --strip-components=1
    rm -rf "$tmp"
    local tool
    for tool in node npm npx; do ln -sfn "$dest/bin/$tool" "$HOME/.local/bin/$tool"; done
    note "node $("$dest/bin/node" --version) in $dest, linked into ~/.local/bin"
}

stage_terminal() {
    bash "$REPO/terminal/install-kterm-ubuntu.sh"
    python3 "$S/install-terminal.py" --apply
}

stage_files_fork() {
    adaptive_platform
    if [ "$PLATFORM_FILES_FORK" != yes ]; then
        # The fork is Nautilus 42 with GTK 3 extensions; later Ubuntus ship
        # Nautilus 46+ on GTK 4, which it cannot replace (docs/GNOME_PORT.md).
        note "not on $PLATFORM_PRETTY: Files is Ubuntu's own Nautilus there, without the inspector"
        return 0
    fi
    if [ -x "$REPO/.local/adaptive-nautilus/bin/nautilus" ] && [ "$REDO" = 0 ]; then
        note "the fork is already built"
    else
        # apt-get source needs the source repositories.
        if ! grep -RhsE '^[[:space:]]*deb-src[[:space:]]+' /etc/apt/sources.list /etc/apt/sources.list.d | grep -q .; then
            note "enabling Ubuntu's source repositories (deb-src)"
            sudo cp -a /etc/apt/sources.list "/etc/apt/sources.list.before-adaptive"
            sudo sed -i -E 's/^#[[:space:]]*deb-src[[:space:]]/deb-src /' /etc/apt/sources.list
            if ! grep -RhsE '^[[:space:]]*deb-src[[:space:]]+' /etc/apt/sources.list /etc/apt/sources.list.d | grep -q .; then
                grep -E '^[[:space:]]*deb[[:space:]]' /etc/apt/sources.list | sed -E 's/^([[:space:]]*)deb /\1deb-src /' |
                    sudo tee /etc/apt/sources.list.d/adaptive-deb-src.list >/dev/null
            fi
        fi
        "$S/install-nautilus-build-deps.sh"
        "$S/prepare-nautilus-fork.sh"
        "$S/build-nautilus-fork.sh"
    fi
    # Installs into the repo's .local prefix only, and links the system's
    # Open in Terminal and nautilus-python extensions into it.
    "$S/install-nautilus-fork-local.sh"
    "$S/install-files-session-integration.sh"
}

stage_session() {
    "$S/install-adaptive-session.sh"
    [ -f /etc/dconf/profile/adaptive ] || die "the Adaptive dconf profile was not installed"
}

stage_restore() {
    if [ -z "$RESTORE" ]; then
        note "nothing to restore (--restore FILE brings the old machine's settings)"
        return 0
    fi
    [ -f "$RESTORE" ] || die "no such file: $RESTORE"
    DCONF_PROFILE=adaptive "$S/adaptive-backup.py" import "$RESTORE"
}

stage_desktop() {
    # The theme, wallpaper and shortcut installers write GNOME settings; with
    # DCONF_PROFILE=adaptive those land in the Adaptive session's database,
    # exactly as if they were run from inside it.
    export DCONF_PROFILE=adaptive
    local failed=0
    "$REPO/install.sh" || failed=1
    # Starts at every login, so the office is there when the desktop is.
    "$S/install-agent-office.sh" --autostart || failed=1

    # The lid watcher (docs/POWER_POLICY.md): lock, then sleep, when the lid
    # closes - GNOME does neither while an external display is attached.
    adaptive_render "$REPO/services/adaptive-lid-watch.desktop" "$HOME/.config/autostart/adaptive-lid-watch.desktop"
    note "lid watcher set to start at login"
    unset DCONF_PROFILE
    return "$failed"
}

stage_gnome() {
    list_add org.gnome.shell enabled-extensions "$UUID"
    list_remove org.gnome.shell disabled-extensions "$UUID"
    # Adaptive has its own dock. Ubuntu Dock stays installed and stays on in
    # the normal Ubuntu session.
    list_add org.gnome.shell disabled-extensions "ubuntu-dock@ubuntu.com"
    adaptive_gsettings set org.gnome.shell disable-user-extensions false
    note "in the Adaptive session: $UUID on, Ubuntu Dock off"
    note "enabled: $(adaptive_gsettings get org.gnome.shell enabled-extensions)"
    note "normal Ubuntu session unchanged: $(gsettings get org.gnome.shell enabled-extensions)"
}

stage_link_extras() {
    local failed=0
    if secure_boot_on; then
        warn "Secure Boot is on. The camera and display modules need a key enrolled once:"
        warn "apt will ask you to choose a password now; at the next reboot a blue"
        warn "'Perform MOK management' screen asks for it - choose Enroll MOK, Continue, Yes."
    fi
    # These run on the terminal itself (no log) so apt's Secure Boot questions can be answered.
    "$S/install-link-pen.sh" || { warn "pen: failed"; failed=1; }
    "$S/install-link-usb.sh" || { warn "USB switches: failed (needs the plugdev group from the groups stage, after a re-login)"; failed=1; }
    "$S/install-link-camera.sh" || { warn "phone camera: failed"; failed=1; }
    "$S/install-link-display.sh" || { warn "extra display: failed (often Secure Boot; it works after the reboot's key enrollment)"; failed=1; }
    return "$failed"
}

stage_link_cloud() {
    if [ -f "$LINK_DIR/cloud.json" ] && [ -z "$LINK_CLOUD" ]; then
        note "the Google project is set already (restored or set before)"
        return 0
    fi
    if [ -z "$LINK_CLOUD" ]; then
        note "no Google project given: pairing works by QR code on the same network."
        note "for away-from-home pairing later: scripts/link-cli.py setup FILE, then link-cli.py signin"
        return 0
    fi
    [ -f "$LINK_CLOUD" ] || die "no such file: $LINK_CLOUD"
    systemctl --user start adaptive-link.service 2>/dev/null || true
    sleep 1
    "$S/link-cli.py" setup "$LINK_CLOUD"
}

stage_ollama() {
    if ! command -v ollama >/dev/null; then
        curl -fsSL https://ollama.com/install.sh | sh
    fi
    local model
    model="$(python3 -c "import json;c=json.load(open('$REPO/services/agent-office/config.json'));print(next((p['model'] for p in c.get('providers',{}).values() if p['engine']=='ollama'),''))")"
    [ -n "$model" ] || { note "no local model in the office's config"; return 0; }
    for _ in $(seq 1 20); do curl -fsS -o /dev/null http://127.0.0.1:11434/api/version && break; sleep 1; done
    ollama pull "$model"
    note "local model $model ready"
}

stage_tailscale() {
    if ! command -v tailscale >/dev/null; then
        curl -fsSL https://tailscale.com/install.sh | sh
    fi
    note "installed; sign in during the first login (or: sudo tailscale up)"
}

stage_first_login() {
    mkdir -p "$(dirname "$HOOK")"
    cat > "$HOOK" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Finish Adaptive Desktop setup
Comment=Sign-ins, pairing the phone and checks; removes itself when done
Exec=$REPO/bootstrap.sh --first-login
NoDisplay=true
X-GNOME-Autostart-enabled=true
X-GNOME-Autostart-Delay=8
DESKTOP
    note "at the first Adaptive Desktop login a terminal opens to finish (it runs in no other session)"
}

stage_verify() {
    adaptive_platform
    local problems=0 status
    note "$PLATFORM_PRETTY ($PLATFORM_SUPPORT): GNOME $PLATFORM_GNOME, $PLATFORM_SESSION session, $PLATFORM_SHELL_BUILD shell build"

    # Every part install.sh puts in place is there and current, read from the
    # Adaptive session's settings database, where the desktop stage wrote them.
    status="$(DCONF_PROFILE=adaptive "$REPO/install.sh" --status 2>&1)"
    printf '%s\n' "$status" | sed 's/^/   /'
    if grep -q '^  needed ' <<<"$status"; then
        warn "not everything is installed (the 'needed' lines above)"
        problems=$((problems + 1))
    fi

    # Every check that needs no physical machine, including the shell loaded
    # into a real, sandboxed gnome-shell of this release.
    echo
    if "$S/verify-all.sh" >"$STATE_DIR/verify-all.log" 2>&1; then
        note "every check passed ($(grep -c '^   passed' "$STATE_DIR/verify-all.log") steps)"
    else
        # verify-all ends with "N check(s) failed:" and their names. (Stages
        # run under set -e: a grep that finds nothing must not end this one.)
        sed -n '/check(s) failed:$/,$p' "$STATE_DIR/verify-all.log" | tail -n +2 |
            sed 's/^ */   FAILED: /' || true
        warn "checks failed; the full output is in $STATE_DIR/verify-all.log"
        problems=$((problems + 1))
    fi

    [ "$problems" = 0 ] || return 1
    # What this install was made for, so an Ubuntu release upgrade is noticed.
    python3 "$S/adaptive_platform.py" --record
    note "Adaptive Desktop $(git -C "$REPO" log -1 --format='%h (%cs)' 2>/dev/null) is installed and verified"
}

# ----------------------------------------------------------------- upgrade

upgrade() {
    bold "Upgrading Adaptive Desktop"
    local before upstream after
    before="$(git -C "$REPO" rev-parse HEAD 2>/dev/null)" ||
        die "$REPO is not a git checkout; install a fresh one with get.sh"
    # An upgrade cut off half way (a closed terminal, a lost connection) can
    # leave git's lock behind; with no git running it is stale.
    if [ -e "$REPO/.git/index.lock" ] && ! pgrep -x git >/dev/null; then
        note "removing a stale git lock left by an interrupted run"
        rm -f "$REPO/.git/index.lock"
    fi
    if [ "$NO_FETCH" = 0 ]; then
        upstream="$(git -C "$REPO" rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null)" ||
            die "this checkout's branch follows no remote branch, so there is nothing to upgrade from (--no-fetch upgrades it as it is)"
        note "fetching $upstream"
        git -C "$REPO" fetch --quiet "${upstream%%/*}" || die "could not reach ${upstream%%/*}; nothing was changed"
        # What older installs wrote into tracked files (get.sh does the same):
        # put back, or the fast-forward below would stop at them.
        local written
        for written in icons/AdaptiveFilesIcons/scalable config/adaptive-session-installed.txt; do
            git -C "$REPO" diff --quiet -- "$written" 2>/dev/null || git -C "$REPO" checkout -- "$written"
        done
        # Fast-forward only: local commits or changes the new version touches
        # stop the upgrade before anything is changed.
        local merge_out
        merge_out="$(git -C "$REPO" merge --ff-only --quiet "$upstream" 2>&1)" || {
            printf '%s\n' "$merge_out" | sed 's/^/   /' >&2
            die "this checkout has commits or changes that the new version conflicts with; nothing was changed (see git status)"
        }
        after="$(git -C "$REPO" rev-parse HEAD)"
        if [ "$before" = "$after" ]; then
            note "already the newest version: $(git -C "$REPO" log -1 --format='%h %s')"
        else
            note "$(git -C "$REPO" rev-list --count "$before..$after") new commit(s), now $(git -C "$REPO" log -1 --format='%h %s')"
        fi
    fi
    # bash reads a script while it runs it, and the pull may have replaced
    # this one: the new version carries on from here.
    exec "$REPO/bootstrap.sh" --upgrade-apply "$before" "${PASS_ON[@]}"
}

# Before the stages run: decide which of them the upgrade repeats.
upgrade_prepare() {
    local changed stage
    # PLATFORM_* for resolve_packages below (it names the release; unset, the
    # script would stop there under set -u).
    adaptive_platform
    if changed="$(python3 "$S/adaptive_platform.py" --changed)"; then
        warn "Ubuntu changed since Adaptive Desktop was installed: $changed"
        note "repeating everything that was built for the old release"
        for stage in preflight packages python node terminal files-fork session link-extras; do
            rm -f "$STATE/$stage.done"
        done
    fi
    # A package the new version added to the list and this machine has not
    # got: the packages stage again. Only added ones, so a package the owner
    # removed on purpose is not put back, and asked of dpkg, so there is no
    # sudo when nothing is new.
    # The list the packages stage last installed from; from before that was
    # recorded, the list of the version being upgraded from.
    local old_list added=() spec
    if [ -f "$STATE/packages.list" ]; then
        old_list="$(cat "$STATE/packages.list")"
    else
        old_list="$(git -C "$REPO" show "${UPGRADE_FROM:-HEAD}:bootstrap.sh" 2>/dev/null |
            sed -n '/^PACKAGES=(/,/^)/p' | sed 's/#.*//' | tr ' \t' '\n\n' | tr -d '"' | grep -v '^PACKAGES=($\|^)$\|^$')"
    fi
    for spec in "${PACKAGES[@]}"; do
        grep -qxF -- "$spec" <<<"$old_list" || added+=("$spec")
    done
    if [ "${#added[@]}" -gt 0 ]; then
        local installed="" redo=0
        if ! resolve_packages "${added[@]}" >/dev/null 2>&1; then
            redo=1      # a required one this release lacks: the stage says which
        elif [ "${#RESOLVED[@]}" -gt 0 ]; then
            # dpkg-query fails for a package it has never seen: read its answer
            # first (under pipefail its failure would hide grep's).
            installed="$(dpkg-query -W -f='${Status}\n' "${RESOLVED[@]}" 2>&1 || true)"
            grep -qv '^install ok installed$' <<<"$installed" && redo=1
        fi
        if [ "$redo" = 1 ]; then
            note "the new version needs packages this machine does not have yet: ${added[*]}"
            rm -f "$STATE/packages.done"
        fi
    fi
    # The new version's files, settings and checks, every time.
    for stage in desktop gnome verify; do
        rm -f "$STATE/$stage.done"
    done
}

# The new version failed: put the one that was installed before back.
rollback() {
    local from="$1"
    [ -n "$from" ] && [ "$from" != "$(git -C "$REPO" rev-parse HEAD)" ] || return 1
    warn "the new version failed its checks; putting back $(git -C "$REPO" log -1 --format='%h %s' "$from")"
    # --keep refuses rather than overwrite a file with local changes.
    git -C "$REPO" reset --quiet --keep "$from" || { warn "could not move back: local changes are in the way"; return 1; }
    DCONF_PROFILE=adaptive "$REPO/install.sh" >>"$LOG" 2>&1 || warn "install.sh reported problems putting the old version back (log: $LOG)"
    note "rolled back. The next 'adaptive-desktop upgrade' tries the new version again."
}

# ----------------------------------------------------------- first login

first_login() {
    # Autostart entries run in every GNOME session; this one acts only in Adaptive.
    in_adaptive_session || exit 0
    local term_bin
    term_bin="$(command -v kterm-terminal || echo "$HOME/.local/bin/kterm-terminal")"
    if [ -x "$term_bin" ]; then
        exec "$term_bin" -T "Finish Adaptive Desktop setup" -x \
            bash -c "'$REPO/bootstrap.sh' --finish; echo; read -r -p 'Press Enter to close. ' _"
    fi
    exec gnome-terminal --title="Finish Adaptive Desktop setup" --wait -- \
        bash -c "'$REPO/bootstrap.sh' --finish; echo; read -r -p 'Press Enter to close. ' _"
}

finish() {
    in_adaptive_session || die "Run --finish from inside Adaptive Desktop (pick it with the gear on the login screen)."
    bold "Finishing Adaptive Desktop setup"
    echo

    bold "== services in this session"
    systemctl --user import-environment DISPLAY XAUTHORITY 2>/dev/null || true
    systemctl --user restart adaptive-link.service 2>/dev/null && note "Adaptive Link restarted with this display" ||
        warn "Adaptive Link did not start: journalctl --user -u adaptive-link -n 30"
    gnome-extensions info "$UUID" 2>/dev/null | grep -q 'State: ENABLED' && note "shell extension running" ||
        warn "shell extension not running yet: gnome-extensions enable $UUID, then log out and in"
    echo

    bold "== sign-ins (each needs you once)"
    export PATH="$HOME/.local/bin:$PATH"
    if command -v claude >/dev/null; then
        if claude auth status --json 2>/dev/null | python3 -c 'import json,sys; sys.exit(0 if json.load(sys.stdin).get("loggedIn") else 1)' 2>/dev/null; then
            note "claude: signed in"
        elif ask_yes "Sign in to Claude Code now (the Agent Office's manager)?"; then
            claude auth login || claude || true
        fi
    fi
    if command -v agy >/dev/null; then
        if agy models 2>/dev/null | grep -q '^gemini-'; then
            note "agy: signed in"
        elif ask_yes "Sign in to agy now (Gemini agents; the Google account with AI Pro)? Quit it once signed in."; then
            agy || true
        fi
    fi
    if command -v tailscale >/dev/null; then
        if tailscale status >/dev/null 2>&1; then
            note "tailscale: connected"
        elif ask_yes "Connect this machine to your tailnet now?"; then
            sudo tailscale up || true
        fi
    fi
    echo

    bold "== your phone"
    local phones=0
    [ -s "$LINK_DIR/phones.json" ] && phones="$(python3 -c "import json;print(len(json.load(open('$LINK_DIR/phones.json'))['phones']))" 2>/dev/null || echo 0)"
    if [ "$phones" -gt 0 ]; then
        note "$phones device(s) paired already"
    else
        if [ -f "$LINK_DIR/cloud.json" ] && ask_yes "Sign this computer in to your Google account (pairing from anywhere)?"; then
            "$S/link-cli.py" signin || true
        fi
        if ask_yes "Pair your phone now? Open Adaptive Link on it, + (add computer), Scan pairing code."; then
            "$S/link-cli.py" pair || true
            note "when both screens show the same six digits, press Pair on this computer"
            read -r -p "   Press Enter once the phone shows it is connected. " _
        fi
    fi
    if ! is_done link-extras && ask_yes "Set up the phone's camera, display, pen and USB switches again? (they failed before the reboot)"; then
        stage_link_extras && mark link-extras
        systemctl --user restart adaptive-link.service 2>/dev/null || true
    fi
    if [ -s "$LINK_DIR/phones.json" ] && ! grep -q link-approve /etc/pam.d/sudo 2>/dev/null; then
        if ask_yes "Let your phone's fingerprint approve sudo here (password still works)?"; then
            "$S/install-link-sudo.sh" || true
        fi
    fi
    "$S/link-cli.py" status 2>/dev/null | sed 's/^/   /' || true
    echo

    bold "== checks"
    "$REPO/install.sh" --status
    echo
    "$S/verify-live-readiness.sh" 2>&1 | tail -15 || true
    echo

    rm -f "$HOOK"
    mark finish
    bold "Adaptive Desktop is set up."
    note "Alt+Space  command palette      Super+/  every shortcut"
    note "Agent Office  http://127.0.0.1:8790"
    note "Normal Ubuntu is still on the login screen's gear menu if anything misbehaves."
    note "Run '$REPO/bootstrap.sh --finish' again any time to redo this part."
}

# ------------------------------------------------------------------- main

stage_fn() { echo "stage_${1//-/_}"; }

if [ "$MODE" = list ]; then
    for entry in "${STAGES[@]}"; do
        IFS='|' read -r name what optional <<<"$entry"
        printf '  %-12s %s%s\n' "$name" "$what" "$([ "$optional" = yes ] && echo '  (optional)')"
    done
    exit 0
fi

if [ "$MODE" = first-login ]; then first_login; exit 0; fi
if [ "$MODE" = finish ]; then finish; exit 0; fi
if [ "$MODE" = platform ]; then python3 "$S/adaptive_platform.py"; exit $?; fi
if [ "$MODE" = upgrade ]; then upgrade; exit $?; fi
if [ "$MODE" = upgrade-apply ]; then upgrade_prepare; fi

if [ "$MODE" = status ]; then
    for entry in "${STAGES[@]}"; do
        IFS='|' read -r name what _ <<<"$entry"
        if is_done "$name"; then
            printf '  done     %-12s %s\n' "$name" "$(cat "$STATE/$name.done")"
        else
            printf '  pending  %-12s %s\n' "$name" "$what"
        fi
    done
    finish_state=pending
    if is_done finish; then finish_state="done"; fi
    printf '  %-8s %-12s %s\n' "$finish_state" finish "at the first Adaptive Desktop login"
    echo
    [ -x "$REPO/install.sh" ] && "$REPO/install.sh" --status
    exit 0
fi

if [ -n "$ONLY" ]; then
    printf '%s\n' "${STAGES[@]}" | cut -d'|' -f1 | grep -qx "$ONLY" || { echo "no stage called '$ONLY' (see --list)" >&2; exit 2; }
fi

mkdir -p "$(dirname "$LOG")" "$STATE"
{ echo; echo "===== bootstrap $(date -Is) $*"; } >>"$LOG"

bold "Adaptive Desktop bootstrap"
note "log: $LOG"
# sudo only when a stage that uses it will run (an upgrade often needs none).
needs_sudo=0
for entry in "${STAGES[@]}"; do
    name="${entry%%|*}"
    case "$name" in packages|groups|files-fork|session|link-extras|ollama|tailscale) ;; *) continue ;; esac
    [ -z "$ONLY" ] || [ "$ONLY" = "$name" ] || continue
    [[ "$SKIP" == *",$name,"* ]] && continue
    if ! is_done "$name" || [ "$REDO" = 1 ] || [ -n "$ONLY" ]; then needs_sudo=1; fi
done
case "$needs_sudo" in
    0) ;;
    *)
        note "sudo is needed for packages, the login session and the link's kernel modules"
        # A NOPASSWD rule makes `sudo -n` enough; `sudo -v` would still ask
        # when any other rule (the sudo group's) wants a password.
        sudo -n true 2>/dev/null || sudo -v || die "sudo is needed"
        # Keep sudo's ticket fresh through the long stages (the Files build).
        ( while kill -0 "$$" 2>/dev/null; do sudo -n true 2>/dev/null; sleep 50; done ) &
        KEEPALIVE=$!
        trap 'kill "$KEEPALIVE" 2>/dev/null' EXIT
        ;;
esac
echo

failed=()
skipped=()
for entry in "${STAGES[@]}"; do
    IFS='|' read -r name what optional <<<"$entry"
    [ -z "$ONLY" ] || [ "$ONLY" = "$name" ] || continue
    if [[ "$SKIP" == *",$name,"* ]]; then
        [ "$optional" = yes ] || warn "$name is not optional; skipping it on request leaves the setup incomplete"
        skipped+=("$name"); continue
    fi
    if is_done "$name" && [ "$REDO" = 0 ] && [ -z "$ONLY" ] && [ "$name" != preflight ] && [ "$name" != verify ]; then
        printf '\033[2m== %s: done %s (--redo to run again)\033[0m\n' "$name" "$(cat "$STATE/$name.done")"
        continue
    fi
    bold "== $name: $what"
    status=0
    if [ "$name" = link-extras ]; then
        # On the terminal itself, for apt's Secure Boot dialog.
        ( set -Ee; "$(stage_fn "$name")" ) || status=$?
    else
        ( set -Ee; "$(stage_fn "$name")" ) 2>&1 | tee -a "$LOG"
        status=${PIPESTATUS[0]}
    fi
    if [ "$status" = 0 ]; then
        mark "$name"
        echo
    else
        echo "   $name failed (exit $status)." | tee -a "$LOG"
        echo
        failed+=("$name")
        [ "$optional" = yes ] || [ "$name" = desktop ] || [ "$name" = verify ] || {
            # An upgrade is rolled back only when the new version fails its
            # checks; one stopped by the machine (the network, apt) is
            # finished by running it again.
            echo "Stopping here: later stages depend on '$name'. Fix the error above and run this again;"
            echo "finished stages are skipped."
            [ "$MODE" != upgrade-apply ] || echo "(adaptive-desktop upgrade carries on from here)"
            exit 1
        }
    fi
done

echo
verified=1
for name in "${failed[@]}"; do [ "$name" = verify ] && verified=0; done
if [ "$MODE" = upgrade-apply ] && [ "$verified" = 0 ]; then
    rollback "$UPGRADE_FROM" || true
fi
if [ "${#failed[@]}" != 0 ]; then
    bold "Done, with ${#failed[@]} stage(s) to look at: ${failed[*]}"
    note "Run ./bootstrap.sh again to retry them (finished stages are skipped). Log: $LOG"
elif [ "$MODE" = upgrade-apply ]; then
    bold "Upgraded and verified."
    note "The shell loads its code at login: log out and in for the new version of the shell."
elif [ -z "$ONLY" ]; then
    bold "Installed and verified."
else
    bold "Done."
fi
[ "${#skipped[@]}" = 0 ] || note "skipped on request: ${skipped[*]}"
if [ -z "$ONLY" ] && [ "$MODE" != upgrade-apply ]; then
    cat <<EOF

   Next:
     1. Reboot. (New groups, kernel modules$(secure_boot_on && echo ', and the Secure Boot key enrollment screen') need it.)
     2. On the login screen, pick your name, then the gear (bottom right) -> Adaptive Desktop.
     3. A terminal opens there to finish: sign-ins, pairing your phone, checks.
EOF
fi
[ "${#failed[@]}" = 0 ]
