#!/usr/bin/env bash
#
# Install Adaptive Desktop on another Ubuntu release, in a virtual machine,
# exactly as a person would (bootstrap.sh), and check it there.
#
# This is how a release earns "tested" in config/ubuntu-releases.json: GNOME
# 46 and 50 cannot be run on the 22.04 machine itself, but a KVM guest of
# each can, with the real packages, the real gnome-shell and the real session.
#
#   scripts/verify-ubuntu-release.sh 24.04            install (first run) or upgrade (later runs), check
#   scripts/verify-ubuntu-release.sh 26.04 --fresh    start again from the cloud image
#   scripts/verify-ubuntu-release.sh 24.04 --only shell    just the shell in a sandboxed gnome-shell
#   scripts/verify-ubuntu-release.sh 24.04 --ssh      a shell in the guest (it keeps running)
#   scripts/verify-ubuntu-release.sh 24.04 --run CMD  one command in the guest (it keeps running)
#   scripts/verify-ubuntu-release.sh 24.04 --stop     shut the guest down
#   scripts/verify-ubuntu-release.sh 24.04 --worktree also the uncommitted changes (default: the last commit)
#
# Steps (--only picks one): install or upgrade (get.sh, exactly as a person
# runs it: bootstrap.sh, everything but the Ollama model and Tailscale, ending
# in its verify stage), shell (verify-shell-nested.sh in the guest's own
# gnome-shell, from the code under test), session (GDM logs in to the Adaptive
# Desktop session on the guest's virtual display; the session is checked).
#
# The guest's disk is kept in ~/.cache/adaptive-desktop/releases/ (an overlay on
# Ubuntu's checksummed cloud image), so the second run takes minutes, not an
# hour. Nothing runs on this machine but qemu; the guest gets a throwaway SSH
# key made for it, and no credential of this machine is copied in.
#
# Needs qemu-system-x86_64 with KVM, qemu-img, genisoimage, ssh, rsync.
set -Euo pipefail

. "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/adaptive-paths.sh"
REPO="$ADAPTIVE_REPO"
CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/adaptive-desktop/releases"
MEMORY_MB="${ADAPTIVE_VM_MEMORY_MB:-6144}"   # at 4 GB the desktop's services left gnome-shell to the OOM killer
CPUS="${ADAPTIVE_VM_CPUS:-4}"

RELEASE="${1:-}"
[ -n "$RELEASE" ] || { sed -n '3,25p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }
shift
ONLY=""
WORKTREE=0
FRESH=0
ACTION=run
while [ $# -gt 0 ]; do
    case "$1" in
        --only) ONLY="${2:-}"; shift ;;
        --fresh) FRESH=1 ;;
        --worktree) WORKTREE=1 ;;
        --ssh) ACTION=ssh ;;
        --run) ACTION=run-command; COMMAND="${2:-}"; shift ;;
        --stop) ACTION=stop ;;
        *) echo "unknown option: $1" >&2; exit 2 ;;
    esac
    shift
done

CODENAME="$(python3 -c '
import json, sys
table = json.load(open(sys.argv[1]))["releases"]
want = sys.argv[2]
for version, row in table.items():
    if want in (version, row["codename"]):
        print(row["codename"]); break' "$REPO/config/ubuntu-releases.json" "$RELEASE")"
[ -n "$CODENAME" ] || { echo "no release '$RELEASE' in config/ubuntu-releases.json" >&2; exit 2; }

mkdir -p "$CACHE"
BASE="$CACHE/$CODENAME-server-cloudimg-amd64.img"
DISK="$CACHE/$CODENAME.qcow2"
SEED="$CACHE/$CODENAME-seed.iso"
KEY="$CACHE/guest_ed25519"
PIDFILE="$CACHE/$CODENAME.pid"
PORTFILE="$CACHE/$CODENAME.port"
LOG="$CACHE/$CODENAME-$(date +%Y%m%d-%H%M%S).log"

say() { printf '== %s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

for tool in qemu-system-x86_64 qemu-img genisoimage ssh rsync sha256sum; do
    command -v "$tool" >/dev/null || die "$tool is needed"
done
[ -w /dev/kvm ] || die "/dev/kvm is not usable by $USER (KVM is needed; a guest without it takes hours)"

running() { [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; }
guest() {
    ssh -q -i "$KEY" -p "$(cat "$PORTFILE")" -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
        -o ConnectTimeout=5 -o ServerAliveInterval=30 ubuntu@127.0.0.1 "$@"
}

stop_guest() {
    running || return 0
    guest 'sudo poweroff' >/dev/null 2>&1 || true
    for _ in $(seq 1 60); do running || break; sleep 1; done
    running && kill "$(cat "$PIDFILE")" 2>/dev/null
    rm -f "$PIDFILE"
}

if [ "$ACTION" = stop ]; then stop_guest; exit 0; fi

# ------------------------------------------------------------- the image
if [ ! -f "$BASE" ]; then
    say "downloading Ubuntu's $CODENAME cloud image"
    url="https://cloud-images.ubuntu.com/$CODENAME/current"
    curl -fsSL -o "$CACHE/$CODENAME.SHA256SUMS" "$url/SHA256SUMS" || die "cannot reach cloud-images.ubuntu.com"
    curl -fL --progress-bar -o "$BASE.part" "$url/$(basename "$BASE")" || die "download failed"
    (cd "$CACHE" && grep " \*\?$(basename "$BASE")$" "$CODENAME.SHA256SUMS" | sed 's/ \*/  /' |
        sed "s|$(basename "$BASE")$|$(basename "$BASE").part|" | sha256sum -c --quiet -) || die "the image failed its checksum"
    mv "$BASE.part" "$BASE"
fi

[ -f "$KEY" ] || ssh-keygen -q -t ed25519 -N '' -C adaptive-release-guest -f "$KEY"

if [ "$FRESH" = 1 ]; then
    stop_guest
    rm -f "$DISK"
fi
if [ ! -f "$DISK" ]; then
    qemu-img create -q -f qcow2 -b "$BASE" -F qcow2 "$DISK" 60G
    seed_dir="$(mktemp -d)"
    cat >"$seed_dir/user-data" <<EOF
#cloud-config
hostname: adaptive-$CODENAME
users:
  - name: ubuntu
    groups: [adm, sudo]
    shell: /bin/bash
    sudo: "ALL=(ALL) NOPASSWD:ALL"
    lock_passwd: true
    ssh_authorized_keys:
      - $(cat "$KEY.pub")
EOF
    printf 'instance-id: adaptive-%s-%s\nlocal-hostname: adaptive-%s\n' "$CODENAME" "$(date +%s)" "$CODENAME" >"$seed_dir/meta-data"
    genisoimage -quiet -output "$SEED" -volid cidata -joliet -rock "$seed_dir/user-data" "$seed_dir/meta-data"
    rm -rf "$seed_dir"
fi

# ------------------------------------------------------------- the guest
if ! running; then
    port="$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')"
    echo "$port" >"$PORTFILE"
    say "starting the $CODENAME guest (${MEMORY_MB} MB, $CPUS CPUs, ssh on 127.0.0.1:$port)"
    qemu-system-x86_64 -machine q35,accel=kvm -cpu host -smp "$CPUS" -m "$MEMORY_MB" \
        -drive "if=virtio,file=$DISK,format=qcow2" \
        -drive "if=virtio,file=$SEED,format=raw,readonly=on" \
        -netdev "user,id=net0,hostfwd=tcp:127.0.0.1:$port-:22" -device virtio-net-pci,netdev=net0 \
        -display none -serial "file:$CACHE/$CODENAME-console.log" \
        -daemonize -pidfile "$PIDFILE" || die "qemu did not start"
fi
for _ in $(seq 1 180); do guest true 2>/dev/null && break; sleep 2; done
guest true || die "the guest did not answer on ssh (console: $CACHE/$CODENAME-console.log)"
guest 'cloud-init status --wait >/dev/null 2>&1 || true'

if [ "$ACTION" = run-command ]; then
    guest "$COMMAND"
    exit $?
fi
if [ "$ACTION" = ssh ]; then
    exec ssh -i "$KEY" -p "$(cat "$PORTFILE")" -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null ubuntu@127.0.0.1
fi

# The checkout as it is now, uncommitted work included, becomes the newest
# commit of an "origin" in the guest - what a push to GitHub would be. The
# guest installs from it with get.sh, as a person does, so the first run is a
# fresh install and every later one is a real upgrade (fetch, fast-forward).
# What is committed, by default: other work in progress in this checkout
# (another session's, say) is not what is being checked.
SSH_CMD="ssh -q -i $KEY -p $(cat "$PORTFILE") -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null"
if [ "$WORKTREE" = 1 ]; then
    say "publishing this checkout, uncommitted changes included, to the guest's origin"
    (cd "$REPO" && git ls-files -co --exclude-standard -z) |
        rsync -a --delete-after --from0 --files-from=- -e "$SSH_CMD" \
            "$REPO/" ubuntu@127.0.0.1:staging/ || die "copy failed"
else
    say "publishing $(git -C "$REPO" log -1 --format='%h %s') to the guest's origin"
    SNAPSHOT="$(mktemp -d)"
    git -C "$REPO" archive HEAD | tar -x -C "$SNAPSHOT" || die "could not export HEAD"
    rsync -a --delete-after --exclude=/.git -e "$SSH_CMD" "$SNAPSHOT/" ubuntu@127.0.0.1:staging/ || die "copy failed"
    rm -rf "$SNAPSHOT"
fi
guest 'set -e
    [ -d origin.git ] || git init -q --bare -b master origin.git
    cd staging
    [ -d .git ] || { git init -q -b master; git remote add origin ~/origin.git; }
    git add -A
    git -c user.name=release-check -c user.email=release-check@localhost commit -q --allow-empty \
        -m "checkout under test $(date -Is)"
    git push -q origin master' || die "could not publish to the guest's origin"
INSTALLED="$(guest 'test -x ~/adaptive-desktop/bootstrap.sh && echo yes || echo no')"

failed=()
run_step() {  # run_step NAME COMMAND-IN-GUEST
    local name="$1" status
    [ -z "$ONLY" ] || [ "$ONLY" = "$name" ] || return 0
    say "$name: $2"
    guest "$2" 2>&1 | tee -a "$LOG"
    status=${PIPESTATUS[0]}
    if [ "$status" = 0 ]; then
        say "$name: passed"
    else
        say "$name: FAILED (exit $status)"
        failed+=("$name")
    fi
}

# A long step runs detached in the guest and is followed from here, so a
# dropped ssh connection (NetworkManager taking over the guest's link during
# the desktop install, say) does not kill the install: the host reconnects
# and carries on reading the guest's log from where it stopped.
run_detached() {  # run_detached NAME COMMAND-IN-GUEST
    local name="$1" status="" offset=0 part lost=0
    [ -z "$ONLY" ] || [ "$ONLY" = "$name" ] || return 0
    say "$name: $2 (detached in the guest)"
    guest "rm -f ~/.release-run.log ~/.release-run.status
        setsid nohup bash -c '$2; echo \$? > ~/.release-run.status' \
            > ~/.release-run.log 2>&1 < /dev/null &" || die "could not start $name in the guest"
    part="$(mktemp)"
    while :; do
        if guest "tail -c +$((offset + 1)) ~/.release-run.log" >"$part" 2>/dev/null; then
            lost=0
            cat "$part" | tee -a "$LOG"
            offset=$((offset + $(wc -c <"$part")))
            status="$(guest 'cat ~/.release-run.status 2>/dev/null' 2>/dev/null || true)"
            if [ -n "$status" ]; then
                guest "tail -c +$((offset + 1)) ~/.release-run.log" 2>/dev/null | tee -a "$LOG"
                break
            fi
        else
            lost=$((lost + 1))
            [ "$lost" = 1 ] && say "$name: lost the guest's ssh; reconnecting (the step keeps running there)"
            if [ "$lost" -ge 60 ]; then status=255; say "$name: the guest stayed unreachable"; break; fi
        fi
        sleep 10
    done
    rm -f "$part"
    if [ "$status" = 0 ]; then
        say "$name: passed"
    else
        say "$name: FAILED (exit $status)"
        failed+=("$name")
    fi
}

{ echo "===== $(date -Is) Ubuntu $CODENAME guest"; } >>"$LOG"
guest 'cat /etc/os-release | grep PRETTY; uname -r' | tee -a "$LOG"
# The one command a person runs (get.sh), from the guest's origin instead of
# GitHub: it installs the first time and upgrades after that. Ollama's model
# (gigabytes) and Tailscale (an account) are left out.
GET='ADAPTIVE_REPO_URL=~/origin.git bash ~/staging/get.sh --skip ollama,tailscale'
if [ "$INSTALLED" = no ]; then
    run_detached install "$GET"
else
    run_detached upgrade "$GET"
fi
# The shell from the code under test, in this release's own gnome-shell.
run_step shell 'cd ~/staging && gnome-shell --version && scripts/verify-shell-nested.sh'

# A real login: GDM logs the guest's user into the Adaptive Desktop session on
# the guest's virtual display, and the session is checked from outside - the
# wrapper, X11 or Wayland, the session's own dconf, the extension running.
session_step() {
    [ -z "$ONLY" ] || [ "$ONLY" = session ] || return 0
    say "session: log in to Adaptive Desktop through GDM"
    guest 'set -e
        sudo test -f /etc/gdm3/custom.conf
        sudo cp -n /etc/gdm3/custom.conf /etc/gdm3/custom.conf.before-release-check
        sudo sed -i -e "/^AutomaticLogin/d" -e "s/^\[daemon\]/[daemon]\nAutomaticLoginEnable=true\nAutomaticLogin=ubuntu/" /etc/gdm3/custom.conf
        printf "[User]\nSession=adaptive-desktop\nXSession=adaptive-desktop\nSystemAccount=false\n" |
            sudo tee /var/lib/AccountsService/users/ubuntu >/dev/null
        sudo systemctl set-default graphical.target >/dev/null 2>&1
        (sleep 1; sudo reboot) >/dev/null 2>&1 &' 2>&1 | tee -a "$LOG"
    sleep 15
    for _ in $(seq 1 90); do guest true 2>/dev/null && break; sleep 2; done
    local result status
    result="$(guest 'bash -s' 2>&1 <<'GUEST'
for _ in $(seq 1 60); do
    id=""
    for s in $(loginctl list-sessions --no-legend | awk '$3 == "ubuntu" {print $1}'); do
        if [ "$(loginctl show-session "$s" -p Class --value)" = user ] &&
           [ "$(loginctl show-session "$s" -p Type --value)" != tty ]; then id="$s"; break; fi
    done
    [ -n "$id" ] && break
    sleep 2
done
[ -n "$id" ] || { echo "no graphical session for ubuntu"; exit 1; }
sleep 25
echo "session type: $(loginctl show-session "$id" -p Type --value), desktop: $(loginctl show-session "$id" -p Desktop --value)"
pid=$(pgrep -u ubuntu -x gnome-shell | head -1)
[ -n "$pid" ] || { echo "gnome-shell is not running"; exit 1; }
env_of() { sudo cat "/proc/$pid/environ" | tr '\0' '\n' | sed -n "s/^$1=//p"; }
echo "DCONF_PROFILE=$(env_of DCONF_PROFILE) XDG_SESSION_DESKTOP=$(env_of XDG_SESSION_DESKTOP)"
export DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$(id -u)/bus"
state=$(gnome-extensions info adaptive-shell@local | sed -n 's/^ *State: //p')
echo "extension state: $state"
errors=$(sudo journalctl -b --no-pager -o cat "_PID=$pid" | grep -E 'JS ERROR|adaptive-shell@local.*(Error|error)' | head -20)
[ -z "$errors" ] || { echo "errors in the shell log:"; echo "$errors"; }
bridge=$(gdbus call --session -d org.gnome.Shell -o /org/adaptive/Shell -m org.adaptive.Shell.ListWindows 2>&1 | head -c 120)
echo "bridge: $bridge"
[ "$(env_of DCONF_PROFILE)" = adaptive ] || exit 1
[ "$(env_of XDG_SESSION_DESKTOP)" = adaptive-desktop ] || exit 1
[ "$state" = ACTIVE ] || [ "$state" = ENABLED ] || exit 1
[ -z "$errors" ] || exit 1
case "$bridge" in "('["*) ;; *) exit 1 ;; esac
GUEST
)"
    status=$?
    printf '%s\n' "$result" | tee -a "$LOG"
    # Back to no automatic login.
    guest 'sudo mv -f /etc/gdm3/custom.conf.before-release-check /etc/gdm3/custom.conf 2>/dev/null || true' >/dev/null 2>&1
    if [ "$status" = 0 ]; then say "session: passed"; else say "session: FAILED"; failed+=(session); fi
}
case " ${failed[*]} " in
    *" install "*|*" upgrade "*) ;;
    *) session_step ;;
esac

stop_guest
echo
echo "log: $LOG"
if [ "${#failed[@]}" != 0 ]; then
    echo "Ubuntu $CODENAME: ${#failed[@]} step(s) failed: ${failed[*]}"
    exit 1
fi
echo "Ubuntu $CODENAME: every step passed"
