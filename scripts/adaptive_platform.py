#!/usr/bin/env python3
"""Which Ubuntu this is, and what Adaptive Desktop does on it.

One answer for every installer, from config/ubuntu-releases.json and what is
really installed (os-release, gnome-shell --version, the session entries):

    scripts/adaptive_platform.py              a readable summary
    scripts/adaptive_platform.py --shell      KEY=value lines for `eval` (adaptive-platform.sh)
    scripts/adaptive_platform.py --json
    scripts/adaptive_platform.py --record     remember this platform (after an install)
    scripts/adaptive_platform.py --changed    exit 0 if the OS or GNOME changed since --record

Support levels: "tested" (scripts/verify-ubuntu-release.sh passed there),
"untested" (a release newer than the table, or an interim release between
two in it: installed with the nearest tested release's settings), and
"unsupported" (refused, with the reason).
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TABLE = REPO / "config" / "ubuntu-releases.json"
STATE = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state")) / "adaptive-desktop" / "platform.json"


def version_key(version):
    try:
        return tuple(int(part) for part in version.split(".")[:2])
    except ValueError:
        return (0, 0)


def read_os_release(path="/etc/os-release"):
    data = {}
    try:
        for line in Path(path).read_text().splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                data[key] = value.strip().strip('"')
    except OSError:
        pass
    return data


def gnome_major():
    """The installed GNOME Shell's major version, or None."""
    try:
        out = subprocess.run(["gnome-shell", "--version"], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    match = re.search(r"(\d+)(?:\.\w+)*", out)
    return int(match.group(1)) if match else None


def session_entries(root="/usr/share"):
    """Ubuntu's own session entries: which session types GDM can start here."""
    root = Path(root)
    x11 = next((p for p in (root / "xsessions" / "ubuntu.desktop", root / "xsessions" / "ubuntu-xorg.desktop")
                if p.is_file()), None)
    wayland = next((p for p in (root / "wayland-sessions" / "ubuntu.desktop",
                                root / "wayland-sessions" / "ubuntu-wayland.desktop") if p.is_file()), None)
    return x11, wayland


def describe(os_release, gnome, table, x11_entry=None, wayland_entry=None):
    """The pure decision: what to do on this OS with this GNOME."""
    os_id = os_release.get("ID", "")
    like = os_release.get("ID_LIKE", "").split()
    version = os_release.get("VERSION_ID", "")
    if os_id != "ubuntu" and "ubuntu" in like:
        # A derivative: decide by the Ubuntu release it is built on.
        version = {v["codename"]: k for k, v in table["releases"].items()}.get(
            os_release.get("UBUNTU_CODENAME", ""), version)
    result = {
        "os": os_id, "version": version, "codename": os_release.get("VERSION_CODENAME", ""),
        "pretty": os_release.get("PRETTY_NAME", f"{os_id} {version}"), "gnome": gnome,
        "support": "unsupported", "reason": "", "shell_build": "none", "session": "none",
        "x11": False, "files_fork": False, "extra_shell_version": "",
    }
    if os_id != "ubuntu" and "ubuntu" not in like:
        result["reason"] = f"{result['pretty']} is not Ubuntu; Adaptive Desktop is built on Ubuntu's GNOME"
        return result
    if version_key(version) < version_key(table["minimum"]):
        result["reason"] = f"Ubuntu {version} is older than {table['minimum']}"
        return result

    releases = table["releases"]
    known = releases.get(version)
    if known:
        row, support = known, known["support"]
    else:
        older = [k for k in releases if version_key(k) <= version_key(version)]
        row = releases[max(older, key=version_key)]
        support = "untested"
    if os_id != "ubuntu" and support == "tested":
        support = "untested"

    gnome = gnome or row["gnome"]
    result["gnome"] = gnome
    if gnome == 42:
        build = "legacy"
    elif gnome >= 45:
        build = "esm"
        if str(gnome) not in [str(v) for v in table["esm_shell_versions"]]:
            result["extra_shell_version"] = str(gnome)
            support = "untested"
    else:
        result["reason"] = f"GNOME Shell {gnome} (Ubuntu {version}) is no longer supported by Ubuntu; upgrade to the next LTS"
        return result

    # The session: X11 where Ubuntu still ships it (the desktop's window tools
    # are X11 tools), otherwise Wayland. With no gnome-shell yet, the table says.
    has_x11 = bool(x11_entry) if (x11_entry or wayland_entry) else row["x11"]
    result.update(support=support, shell_build=build, x11=has_x11,
                  session="x11" if has_x11 else "wayland",
                  files_fork=bool(row.get("files_fork")) and gnome == 42)
    if support == "untested":
        result["reason"] = (f"Ubuntu {version} with GNOME {gnome} has not been through "
                            "scripts/verify-ubuntu-release.sh; installing with the nearest tested settings")
    return result


def current():
    table = json.loads(TABLE.read_text())
    x11, wayland = session_entries()
    return describe(read_os_release(), gnome_major(), table, x11, wayland)


def main(argv):
    info = current()
    if "--json" in argv:
        print(json.dumps(info, indent=2))
    elif "--shell" in argv:
        for key, value in info.items():
            value = {True: "yes", False: "no", None: ""}.get(value, value)
            text = str(value).replace("'", "'\\''")
            print(f"PLATFORM_{key.upper()}='{text}'")
    elif "--record" in argv:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps({k: info[k] for k in ("version", "gnome", "session", "shell_build")}) + "\n")
    elif "--changed" in argv:
        try:
            before = json.loads(STATE.read_text())
        except (OSError, ValueError):
            return 1
        now = {k: info[k] for k in ("version", "gnome", "session", "shell_build")}
        if before != now:
            print(f"Ubuntu {before.get('version')} / GNOME {before.get('gnome')} -> "
                  f"Ubuntu {now['version']} / GNOME {now['gnome']}")
            return 0
        return 1
    else:
        print(f"{info['pretty']}, GNOME Shell {info['gnome'] or 'not installed'}")
        print(f"  support      {info['support']}{': ' + info['reason'] if info['reason'] else ''}")
        print(f"  shell build  {info['shell_build']}  (legacy = GNOME 42, esm = GNOME 45+)")
        print(f"  session      {info['session']}")
        print(f"  Files fork   {'built here' if info['files_fork'] else 'not on this release (stock Files)'}")
    return 0 if info["support"] != "unsupported" or "--shell" in argv or "--json" in argv else 3


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
