#!/usr/bin/env bash
set -Eeuo pipefail

. "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/adaptive-paths.sh"
PROJECT="$ADAPTIVE_REPO"
STAMP="$(date +%Y%m%d-%H%M%S)"
BACKUP="$PROJECT/backups/session-$STAMP"

WRAPPER="/usr/local/bin/adaptive-desktop-session"
DCONF_PROFILE_FILE="/etc/dconf/profile/adaptive"

fail() {
    echo
    echo "ERROR: $*"
    exit 1
}

echo "=========================================="
echo " Adaptive Desktop - Session Installer"
echo "=========================================="
echo

# ------------------------------------------------------------
# Safety checks
# ------------------------------------------------------------

[[ "$EUID" -ne 0 ]] || fail "Run this as your normal user, not with sudo."

source /etc/os-release
adaptive_platform

if [[ -z "${ADAPTIVE_ALLOW_OS_OVERRIDE:-}" && "$PLATFORM_SUPPORT" == unsupported ]]; then
    fail "$PLATFORM_REASON (set ADAPTIVE_ALLOW_OS_OVERRIDE=1 to bypass)."
fi

[[ -x /usr/bin/gnome-session ]] \
    || fail "/usr/bin/gnome-session not found."

[[ -f /usr/share/gnome-session/sessions/ubuntu.session ]] \
    || fail "Ubuntu GNOME session definition not found."

# The Adaptive session is Ubuntu's own session entry with another name and a
# wrapper: X11 where the release still has it (Ubuntu 22.04, 24.04), Wayland
# where it does not (26.04 and later). The other kind is removed, which is
# what a release upgrade from one to the other needs.
first_file() { local f; for f in "$@"; do [ -f "$f" ] && { echo "$f"; return 0; }; done; return 0; }
if [[ "$PLATFORM_SESSION" == x11 ]]; then
    TEMPLATE="$(first_file /usr/share/xsessions/ubuntu.desktop /usr/share/xsessions/ubuntu-xorg.desktop)"
    SESSION_ENTRY="/usr/share/xsessions/adaptive-desktop.desktop"
    OTHER_ENTRY="/usr/share/wayland-sessions/adaptive-desktop.desktop"
else
    TEMPLATE="$(first_file /usr/share/wayland-sessions/ubuntu.desktop /usr/share/wayland-sessions/ubuntu-wayland.desktop)"
    SESSION_ENTRY="/usr/share/wayland-sessions/adaptive-desktop.desktop"
    OTHER_ENTRY="/usr/share/xsessions/adaptive-desktop.desktop"
fi
[[ -n "$TEMPLATE" ]] || fail "Ubuntu's own $PLATFORM_SESSION session entry was not found."
echo "Session type: $PLATFORM_SESSION (from $TEMPLATE)"

FREE_KB="$(df --output=avail / | tail -1 | tr -d ' ')"
FREE_GB=$((FREE_KB / 1024 / 1024))

echo "Detected Ubuntu: $PRETTY_NAME"
echo "Free root space: approximately ${FREE_GB} GB"

if (( FREE_GB < 25 )); then
    fail "Less than 25 GB free. Refusing to continue."
fi

mkdir -p "$BACKUP"

# ------------------------------------------------------------
# Back up anything we might replace
# ------------------------------------------------------------

for file in \
    "$SESSION_ENTRY" \
    "$OTHER_ENTRY" \
    "$WRAPPER" \
    "$DCONF_PROFILE_FILE"
do
    if sudo test -e "$file"; then
        echo "Backing up existing $file"
        sudo cp -a "$file" "$BACKUP/"
    fi
done

# Current normal-session facts
{
    echo "date=$(date -Is)"
    echo "ubuntu=$PRETTY_NAME"
    echo "desktop=${XDG_CURRENT_DESKTOP:-}"
    echo "session=${XDG_SESSION_DESKTOP:-}"
    echo "session_type=${XDG_SESSION_TYPE:-}"
} > "$BACKUP/original-session.txt"

# ------------------------------------------------------------
# Separate dconf profile
# ------------------------------------------------------------

TMP_PROFILE="$(mktemp)"

if [[ -f /etc/dconf/profile/user ]]; then
    # Preserve any existing system/site databases and policies,
    # but replace the writable user database with "adaptive".
    awk '
        BEGIN { replaced=0 }
        /^user-db:/ && replaced==0 {
            print "user-db:adaptive"
            replaced=1
            next
        }
        { print }
        END {
            if (replaced==0)
                print "user-db:adaptive"
        }
    ' /etc/dconf/profile/user > "$TMP_PROFILE"

    # Ensure the writable database is first.
    if ! head -1 "$TMP_PROFILE" | grep -q '^user-db:adaptive$'; then
        {
            echo "user-db:adaptive"
            grep -v '^user-db:adaptive$' "$TMP_PROFILE"
        } > "${TMP_PROFILE}.fixed"

        mv "${TMP_PROFILE}.fixed" "$TMP_PROFILE"
    fi
else
    echo "user-db:adaptive" > "$TMP_PROFILE"
fi

sudo install -d -m 0755 /etc/dconf/profile
sudo install -m 0644 "$TMP_PROFILE" "$DCONF_PROFILE_FILE"
rm -f "$TMP_PROFILE"

# ------------------------------------------------------------
# Session wrapper
# ------------------------------------------------------------

TMP_WRAPPER="$(mktemp)"

cat > "$TMP_WRAPPER" <<'WRAPPER'
#!/usr/bin/env bash
set -Eeuo pipefail

#
# Adaptive Desktop
#
# IMPORTANT:
# Ubuntu's normal session does NOT execute this wrapper.
# Therefore everything exported here is local to this login session.
#

export DCONF_PROFILE=adaptive
export GNOME_SHELL_SESSION_MODE=ubuntu
export XDG_CURRENT_DESKTOP=ubuntu:GNOME

#
# Put the Adaptive Nautilus prefix ahead of the system one so this session
# resolves the file manager's desktop entry, mime defaults, icons, themes and
# search provider to our build. D-Bus activation is handled separately by
# scripts/install-files-session-integration.sh, because the session bus fixes
# its service directories before this wrapper ever runs.
#
# Wherever the user's checkout is (install.sh records it); this wrapper is
# shared by every account on the machine, so it names no folder itself.
ADAPTIVE_REPO="$(cat "${XDG_CONFIG_HOME:-$HOME/.config}/adaptive-desktop/repo" 2>/dev/null || true)"
ADAPTIVE_REPO="${ADAPTIVE_REPO:-$HOME/adaptive-desktop}"
export ADAPTIVE_REPO
ADAPTIVE_FILES_SHARE="$ADAPTIVE_REPO/.local/adaptive-nautilus/share"

if [ -d "$ADAPTIVE_FILES_SHARE" ]; then
    export XDG_DATA_DIRS="${ADAPTIVE_FILES_SHARE}:${XDG_DATA_DIRS:-/usr/local/share:/usr/share}"
fi

exec /usr/bin/gnome-session --session=ubuntu
WRAPPER

sudo install -m 0755 "$TMP_WRAPPER" "$WRAPPER"
rm -f "$TMP_WRAPPER"

# ------------------------------------------------------------
# GDM session entry
#
# Start from Ubuntu's own session entry so Jammy-specific
# keys remain intact.
# ------------------------------------------------------------

TMP_DESKTOP="$(mktemp)"

cp "$TEMPLATE" "$TMP_DESKTOP"

# Remove localized Ubuntu names/comments so GDM always displays
# our own session name.
sed -i -E \
    '/^(Name|Comment)\[[^]]+\]=/d' \
    "$TMP_DESKTOP"

sed -i -E \
    's/^Name=.*/Name=Adaptive Desktop/' \
    "$TMP_DESKTOP"

if grep -q '^Comment=' "$TMP_DESKTOP"; then
    sed -i -E \
        's/^Comment=.*/Comment=Reversible custom desktop experience/' \
        "$TMP_DESKTOP"
else
    echo 'Comment=Reversible custom desktop experience' >> "$TMP_DESKTOP"
fi

if grep -q '^Exec=' "$TMP_DESKTOP"; then
    sed -i \
        's|^Exec=.*|Exec=/usr/local/bin/adaptive-desktop-session|' \
        "$TMP_DESKTOP"
else
    echo 'Exec=/usr/local/bin/adaptive-desktop-session' >> "$TMP_DESKTOP"
fi

if grep -q '^TryExec=' "$TMP_DESKTOP"; then
    sed -i \
        's|^TryExec=.*|TryExec=/usr/local/bin/adaptive-desktop-session|' \
        "$TMP_DESKTOP"
else
    echo 'TryExec=/usr/local/bin/adaptive-desktop-session' >> "$TMP_DESKTOP"
fi

sudo install -d -m 0755 "$(dirname "$SESSION_ENTRY")"
sudo install -m 0644 "$TMP_DESKTOP" "$SESSION_ENTRY"
rm -f "$TMP_DESKTOP"
sudo rm -f "$OTHER_ENTRY"

# ------------------------------------------------------------
# Record installed state
# ------------------------------------------------------------

# What was installed, for whoever has to undo it by hand: kept with the
# machine's state, never in the checkout (an upgrade must find it clean).
SESSION_RECORD="${XDG_STATE_HOME:-$HOME/.local/state}/adaptive-desktop/session-installed.txt"
mkdir -p "$(dirname "$SESSION_RECORD")"
{
    echo "Installed: $(date -Is)"
    echo
    echo "[Session Entry]"
    cat "$SESSION_ENTRY"

    echo
    echo "[dconf Profile]"
    cat "$DCONF_PROFILE_FILE"

    echo
    echo "[Wrapper]"
    cat "$WRAPPER"

    echo
    echo "[Checksums]"
    sha256sum \
        "$SESSION_ENTRY" \
        "$DCONF_PROFILE_FILE" \
        "$WRAPPER"
} > "$SESSION_RECORD"

echo
echo "=========================================="
echo " Installation complete"
echo "=========================================="
echo
echo "Nothing has been done to the normal Ubuntu session."
echo
echo "Backup:"
echo "  $BACKUP"
echo
echo "Next:"
echo "  Save your work and log out."
echo "  At GDM select the gear icon."
echo "  Select: Adaptive Desktop"
echo
