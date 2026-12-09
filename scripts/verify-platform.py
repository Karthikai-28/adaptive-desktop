#!/usr/bin/env python3
"""Checks for running on more than one Ubuntu release, with no VM needed.

1. The platform decisions (scripts/adaptive_platform.py) for every case that
   matters: each tested release, an interim one, a newer one than the table,
   a too-old one, a GNOME with no build, a derivative, something not Ubuntu.
2. The shell source calls no GNOME API that a supported GNOME removed except
   through compat.js, where both answers live.
3. The GNOME 45+ build is made and checked (scripts/build-shell-esm.py --check).
4. The installer entry points parse (get.sh, bootstrap.sh, the command).
5. Every GObject library the shell imports is either part of GNOME Shell
   itself or installed by bootstrap.sh: one missing typelib stops the whole
   extension from loading (26.04's desktop has no GUdev of its own).

The real installs are scripts/verify-ubuntu-release.sh, in virtual machines.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import adaptive_platform as P  # noqa: E402

failures = 0


def check(ok, what):
    global failures
    print(f"{'OK  ' if ok else 'FAIL'} {what}")
    if not ok:
        failures += 1


TABLE = json.loads((REPO / "config" / "ubuntu-releases.json").read_text())


def ubuntu(version, codename="", **extra):
    return {"ID": "ubuntu", "VERSION_ID": version, "VERSION_CODENAME": codename,
            "PRETTY_NAME": f"Ubuntu {version}", **extra}


X11 = Path("/usr/share/xsessions/ubuntu.desktop")
WAYLAND = Path("/usr/share/wayland-sessions/ubuntu.desktop")

# ------------------------------------------------------------------ platform
r = P.describe(ubuntu("22.04", "jammy"), 42, TABLE, X11, WAYLAND)
check((r["support"], r["shell_build"], r["session"], r["files_fork"]) == ("tested", "legacy", "x11", True),
      f"22.04 + GNOME 42: tested, legacy build, X11, Files fork ({r['support']}, {r['shell_build']}, {r['session']})")

r = P.describe(ubuntu("24.04", "noble"), 46, TABLE, Path("/usr/share/xsessions/ubuntu-xorg.desktop"), WAYLAND)
check((r["support"], r["shell_build"], r["session"], r["files_fork"]) == ("tested", "esm", "x11", False),
      "24.04 + GNOME 46: tested, ES module build, X11 session kept, stock Files")

r = P.describe(ubuntu("26.04", "resolute"), 50, TABLE, None, WAYLAND)
check((r["support"], r["shell_build"], r["session"]) == ("tested", "esm", "wayland"),
      "26.04 + GNOME 50: tested, ES module build, Wayland (no X11 session there)")

r = P.describe(ubuntu("26.04", "resolute"), None, TABLE, None, None)
check((r["shell_build"], r["session"], r["gnome"]) == ("esm", "wayland", 50),
      "26.04 before GNOME is installed: the table's GNOME 50 and Wayland")

r = P.describe(ubuntu("26.10", "stonking"), 51, TABLE, None, WAYLAND)
check((r["support"], r["shell_build"], r["extra_shell_version"]) == ("untested", "esm", "51"),
      "a release newer than the table: installed as untested, GNOME 51 added to the build")

r = P.describe(ubuntu("25.10", "questing"), 49, TABLE, None, WAYLAND)
check((r["support"], r["shell_build"], r["extra_shell_version"]) == ("untested", "esm", ""),
      "an interim release between two tested ones: untested, nearest settings")

r = P.describe(ubuntu("23.04", "lunar"), 44, TABLE, X11, WAYLAND)
check(r["support"] == "unsupported" and "44" in r["reason"], "GNOME 43/44 (no build loads there): refused with the reason")

r = P.describe(ubuntu("20.04", "focal"), 3, TABLE, X11, None)
check(r["support"] == "unsupported" and "older" in r["reason"], "Ubuntu 20.04: refused as too old")

r = P.describe({"ID": "debian", "VERSION_ID": "13", "PRETTY_NAME": "Debian 13"}, 48, TABLE)
check(r["support"] == "unsupported", "not Ubuntu: refused")

r = P.describe({"ID": "linuxmint", "ID_LIKE": "ubuntu debian", "VERSION_ID": "22",
                "UBUNTU_CODENAME": "noble", "PRETTY_NAME": "Linux Mint 22"}, 46, TABLE, X11, None)
check((r["version"], r["support"], r["shell_build"]) == ("24.04", "untested", "esm"),
      "an Ubuntu derivative: judged by its Ubuntu base, never 'tested'")

versions = [str(v) for v in TABLE["esm_shell_versions"]]
check(all(str(row["gnome"]) in versions for row in TABLE["releases"].values() if row["shell_build"] == "esm"),
      "every tested GNOME 45+ release is in the build's shell-version list")

# ------------------------------------------------------------ removed APIs
SHELL = REPO / "shell" / "adaptive-shell@local"
# pattern, what GNOME did; compat.js is where the version is chosen.
REMOVED = [
    (r"\.add_actor\(", "add_actor() is gone in GNOME 46 (add_child, or Compat.setScrollChild)"),
    (r"\.remove_actor\(", "remove_actor() is gone in GNOME 46 (remove_child)"),
    (r"\.get_maximized\(\)", "get_maximized() is gone in GNOME 49 (Compat.maximizeFlags / isMaximized)"),
    (r"maximize\(Meta\.MaximizeFlags", "maximize/unmaximize take no flags in GNOME 49 (Compat.maximize / unmaximize)"),
    (r"new MessageTray\.(Source|Notification)\(", "MessageTray takes one object of properties in GNOME 46 (Compat.notificationSource / showNotification)"),
    (r"\bsigma\s*:", "Shell.BlurEffect's sigma is radius in GNOME 46 (Compat.blurProps)"),
    (r"statusArea\.aggregateMenu\b(?!\s*\?|\s*$)", "the aggregate menu is gone in GNOME 43 (Compat.systemMenu)"),
    (r"Clutter\.Color\b", "Clutter.Color is gone in GNOME 47 (Cogl.Color)"),
    (r"Meta\.Rectangle\b", "Meta.Rectangle is Mtk.Rectangle from GNOME 45"),
    (r"Calendar\.(TimeLabel|NotificationMessage)\b", "GNOME 46 dropped Calendar.TimeLabel and moved NotificationMessage (Compat.notificationMessage)"),
    (r"['\"]icon-updated['\"]", "a tray source's icon-updated signal is notify::icon in GNOME 46 (Compat.SOURCE_ICON_CHANGED)"),
    (r"notification\.connect(Object)?\(\s*['\"]updated['\"]", "GNOME 46 dropped a notification's 'updated' signal (Compat.NOTIFICATION_UPDATED)"),
    (r"\.[vh]scroll\b(?!bar)", "GNOME 48 removed St.ScrollView's vscroll/hscroll (Compat.scrollAdjustment)"),
    (r"\bevent\.get_source\(\)", "on GNOME 50 an event's source no longer names its actor (Compat.eventActor)"),
    (r"\.get_seat_state\(\)", "GNOME 48 dropped Clutter.Grab's seat state (Compat.grabHoldsSeat)"),
    (r"new Clutter\.Image\(", "GNOME 50 has no Clutter.Image (Compat.imageFromPixbuf)"),
    (r"_bluetooth\._client\b|bt\._proxy\b", "the Bluetooth indicator wraps its client from GNOME 43 (Compat.bluetoothClient / bluetoothRfkill)"),
    (r"\bMain\.[A-Za-z_$][\w$]*\s*=(?!=)",
     "Main is a read-only ES module from GNOME 45: keep shared state on global, not Main"),
]
found = []
for path in sorted(SHELL.glob("*.js")):
    if path.name == "compat.js":
        continue
    for number, line in enumerate(path.read_text().splitlines(), 1):
        code = line.split("//")[0]
        for pattern, why in REMOVED:
            if re.search(pattern, code) and "Compat." not in code:
                # A guarded read (`aggregateMenu ? aggregateMenu._power : null`) is fine.
                if "aggregateMenu" in pattern and re.search(r"aggregateMenu\s*$|aggregateMenu\s*\?", code):
                    continue
                found.append(f"{path.name}:{number}: {why}")
for item in found:
    print("     " + item)
check(not found, f"the shell calls no API a supported GNOME removed, except through compat.js ({len(found)})")

# ------------------------------------------------------------ the 45+ build
result = subprocess.run([sys.executable, str(REPO / "scripts" / "build-shell-esm.py"), "--check"],
                        capture_output=True, text=True)
print("     " + (result.stdout.strip().splitlines() or ["(no output)"])[-1])
check(result.returncode == 0, "the GNOME 45+ build is made and every module checks")
result = subprocess.run([sys.executable, str(REPO / "scripts" / "build-shell-esm.py"), "--check",
                         "--source", str(REPO / "scripts" / "nested-probe" / "adaptive-probe@local")],
                        capture_output=True, text=True)
check(result.returncode == 0, "the nested check's probe builds for GNOME 45+")

# ----------------------------------------------------------- entry points
for script in ("get.sh", "bootstrap.sh", "install.sh", "uninstall.sh", "scripts/adaptive-desktop",
               "scripts/adaptive-platform-check.sh", "scripts/verify-ubuntu-release.sh", "scripts/sync-shell.sh"):
    ok = subprocess.run(["bash", "-n", str(REPO / script)], capture_output=True).returncode == 0
    check(ok, f"{script} parses")
get = (REPO / "get.sh").read_text()
check(get.rstrip().endswith('main "$@"; exit $?'),
      "get.sh runs nothing until it has been read to its last line (safe to pipe into bash)")
help_text = subprocess.run(["bash", str(REPO / "bootstrap.sh"), "--list"], capture_output=True, text=True).stdout
check("verify " in help_text, "bootstrap.sh ends with a verify stage")

# --------------------------------------------- upgrade: packages stage again
# bootstrap.sh's upgrade_prepare, under the script's own set -Euo pipefail,
# with a stage-mark folder of its own: it reruns the packages stage only for a
# package the new list adds that is not installed.
UPGRADE_TEST = r"""
set -Euo pipefail
REPO="$1"; S="$REPO/scripts"; STATE="$2"; UPGRADE_FROM=HEAD
. "$S/adaptive-paths.sh"
eval "$(sed -n '/^resolve_packages() {/,/^}/p; /^upgrade_prepare() {/,/^}/p' "$REPO/bootstrap.sh")"
note() { :; }; warn() { :; }
python3() { [ "${2:-}" = --changed ] && return 1; command python3 "$@"; }   # Ubuntu did not change
IFS=' ' read -ra PACKAGES <<<"$3"
printf '%s\n' $4 > "$STATE/packages.list"
touch "$STATE/packages.done"
upgrade_prepare
[ -f "$STATE/packages.done" ] && echo kept || echo redo
"""
def upgrade_case(packages, recorded):
    import tempfile
    with tempfile.TemporaryDirectory() as state:
        out = subprocess.run(["bash", "-c", UPGRADE_TEST, "_", str(REPO), state, packages, recorded],
                             capture_output=True, text=True)
        return out.stdout.strip().splitlines()[-1:] or [f"died ({out.returncode}): {out.stderr.strip()[-200:]}"]
if subprocess.run(["sh", "-c", "command -v apt-cache && command -v dpkg-query"], capture_output=True).returncode == 0:
    check(upgrade_case("bash", "bash") == ["kept"], "upgrade: nothing added, the packages stage is not redone")
    check(upgrade_case("bash ?no-such-package-xyz", "bash") == ["kept"],
          "upgrade: an added optional package this release lacks does not redo it")
    check(upgrade_case("bash no-such-package-xyz", "bash") == ["redo"],
          "upgrade: an added package this machine lacks redoes it")
else:
    print("SKIP upgrade package checks: no apt here")

# ------------------------------------------------------- shell typelibs
# What gnome-shell's own package already depends on, on every release.
WITH_SHELL = {"Clutter", "Cogl", "Meta", "Shell", "St", "Gio", "GLib", "GObject", "Graphene",
              "Pango", "GdkPixbuf", "Soup", "Gvc", "Atk", "Cairo"}
# Namespace -> the package that ships its typelib.
GIR_PACKAGE = {"GUdev": "gir1.2-gudev-1.0", "NM": "gir1.2-nm-1.0", "Gtk": "gir1.2-gtk-3.0",
               "Secret": "gir1.2-secret-1", "Gst": "gir1.2-gstreamer-1.0"}
shell_dir = REPO / "shell/adaptive-shell@local"
imported = set()
for path in shell_dir.glob("*.js"):
    text = path.read_text()
    imported |= set(re.findall(r"imports\.gi\.([A-Za-z0-9]+)", text))
    for names in re.findall(r"\{([^}]*)\}\s*=\s*imports\.gi\b", text):
        imported |= {n.split(":")[0].strip() for n in names.split(",") if n.strip()}
bootstrap = (REPO / "bootstrap.sh").read_text()
packages = set(re.findall(r"[?\"]*([a-z0-9][a-z0-9.+-]+)", bootstrap.split("PACKAGES=(", 1)[1].split("\n)", 1)[0]))
unknown = sorted(n for n in imported - WITH_SHELL if n not in GIR_PACKAGE)
missing = sorted(n for n in imported - WITH_SHELL if n in GIR_PACKAGE and GIR_PACKAGE[n] not in packages)
check(not unknown, f"every GObject library the shell imports is known to this check ({', '.join(unknown) or 'all'})")
check(not missing, f"bootstrap.sh installs the typelib of every library the shell imports ({', '.join(missing) or 'all'})")

print()
print("Platform checks passed" if not failures else f"{failures} platform check(s) failed")
sys.exit(1 if failures else 0)
