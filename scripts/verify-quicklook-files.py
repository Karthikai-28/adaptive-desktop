#!/usr/bin/env python3
"""Space in the real Files opens Adaptive Quick Look, arrows move it, Space closes it.

    scripts/verify-quicklook-files.py [--shot FILE]

Starts the Nautilus fork and the previewer on a virtual display with a throwaway HOME
and session bus (scripts/sandbox_display.py), opens a folder of three files, clicks the
first one and presses Space: the previewer must show that file. Down in the previewer
must make Files select the next file and the previewer follow (SelectionEvent, then
ShowFile again). Space closes it. Skips when the fork is not built.
"""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PREFIX = REPO / ".local" / "adaptive-nautilus"
sys.path.insert(0, str(REPO / "scripts"))
import sandbox_display  # noqa: E402


def inner(sandbox, check):
    home = Path.home()
    tree = home / "look"
    tree.mkdir()
    (tree / "a-notes.txt").write_text("first file\n" * 5)
    (tree / "b-plan.md").write_text("# Second\n\nThe **second** file.\n")
    (tree / "c-script.py").write_text("print('third')\n")

    previewer = subprocess.Popen([sys.executable, str(REPO / "apps/adaptive-quicklook/quicklook.py")],
                                 stdout=open(sandbox / "quicklook.log", "w"), stderr=subprocess.STDOUT)
    env = dict(os.environ)
    env.update({
        "PATH": f"{PREFIX}/bin:{env['PATH']}",
        "LD_LIBRARY_PATH": f"{PREFIX}/lib/x86_64-linux-gnu:{PREFIX}/lib:{env.get('LD_LIBRARY_PATH', '')}",
        "XDG_DATA_DIRS": "/usr/local/share:/usr/share",
        "GSETTINGS_SCHEMA_DIR": f"{PREFIX}/share/glib-2.0/schemas",
        "GDK_BACKEND": "x11",
        "GTK_THEME": "Adwaita:dark",
    })
    typelibs = PREFIX / "lib/x86_64-linux-gnu/girepository-1.0"
    if typelibs.is_dir():
        env["GI_TYPELIB_PATH"] = f"{typelibs}:{env.get('GI_TYPELIB_PATH', '')}"
    subprocess.run(["gsettings", "set", "org.gnome.nautilus.window-state", "initial-size", "(900, 640)"],
                   env=env, check=False, capture_output=True)
    subprocess.run(["gsettings", "set", "org.gnome.nautilus.preferences", "default-folder-viewer", "list-view"],
                   env=env, check=False, capture_output=True)
    nautilus = subprocess.Popen([str(PREFIX / "bin/nautilus"), "--new-window", str(tree)],
                                env=env, stdout=open(sandbox / "nautilus.log", "w"), stderr=subprocess.STDOUT)

    def xdo(*args):
        return subprocess.run(["xdotool", *args], capture_output=True, text=True).stdout.strip()

    def biggest(cls):
        import re
        best = (0, "")
        for wid in xdo("search", "--onlyvisible", "--classname", cls).split():
            match = re.search(r"Geometry: (\d+)x(\d+)", xdo("getwindowgeometry", wid))
            if match and int(match.group(1)) * int(match.group(2)) > best[0]:
                best = (int(match.group(1)) * int(match.group(2)), wid)
        return best[1]

    def preview_title():
        wid = biggest("adaptive-quicklook")
        return xdo("getwindowname", wid) if wid else ""

    def wait(predicate, seconds=8.0):
        end = time.time() + seconds
        while time.time() < end:
            if predicate():
                return True
            time.sleep(0.2)
        return predicate()

    try:
        window = ""
        for _ in range(120):
            window = biggest("nautilus")
            if window:
                break
            time.sleep(0.25)
        check(bool(window), "Files opens a window")
        if not window:
            return
        time.sleep(2.5)
        xdo("windowmove", window, "0", "0")
        xdo("windowfocus", "--sync", window)
        time.sleep(1)
        # The list view: the first row sits under the header. Click it, then Home
        # to be sure the first file is the one selected.
        xdo("mousemove", "300", "130", "click", "1")
        time.sleep(0.6)
        xdo("key", "Home")
        time.sleep(0.6)
        xdo("key", "space")
        check(wait(lambda: preview_title().startswith("a-notes.txt")), f"Space shows the selected file ({preview_title()!r})")
        if os.environ.get("QL_SHOT"):
            subprocess.run(["import", "-window", "root", os.environ["QL_SHOT"]], check=False)
        wid = biggest("adaptive-quicklook")
        if wid:
            xdo("windowfocus", "--sync", wid)
            time.sleep(0.4)
            # The list view moves with Up and Down only (the grid takes all four).
            xdo("key", "Down")
            check(wait(lambda: preview_title().startswith("b-plan.md")), f"Down moves Files and the preview to the next file ({preview_title()!r})")
            xdo("key", "Up")
            check(wait(lambda: preview_title().startswith("a-notes.txt")), f"Up moves back ({preview_title()!r})")
            xdo("windowfocus", "--sync", biggest("adaptive-quicklook") or wid)
            time.sleep(0.3)
            xdo("key", "space")
            check(wait(lambda: not biggest("adaptive-quicklook")), "Space in the preview closes it")
        # Space from Files toggles it the way sushi does.
        xdo("windowfocus", "--sync", window)
        time.sleep(0.4)
        xdo("key", "space")
        check(wait(lambda: bool(biggest("adaptive-quicklook"))), "Space in Files opens it again")
        xdo("windowfocus", "--sync", window)
        time.sleep(0.4)
        xdo("key", "space")
        check(wait(lambda: not biggest("adaptive-quicklook")), "and Space in Files closes it")
        # Space held down in Files (auto-repeat starts after half a second) must leave
        # the preview it opened on screen.
        xdo("windowfocus", "--sync", window)
        time.sleep(0.4)
        xdo("keydown", "space")
        time.sleep(1.2)
        xdo("keyup", "space")
        time.sleep(0.8)
        check(bool(biggest("adaptive-quicklook")), "a Space held down in Files leaves the preview open")
        wid = biggest("adaptive-quicklook")
        if wid:
            xdo("windowfocus", "--sync", wid)
            time.sleep(0.4)
            xdo("key", "Escape")
            check(wait(lambda: not biggest("adaptive-quicklook")), "Escape closes it")
        check(nautilus.poll() is None and previewer.poll() is None, "Files and the previewer are still running")
    finally:
        nautilus.terminate()
        previewer.terminate()
        for proc in (nautilus, previewer):
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
    log = (sandbox / "quicklook.log").read_text(errors="replace")
    check("Traceback" not in log, "no Python errors in the previewer" + (": " + log[-600:] if "Traceback" in log else ""))


def main():
    if not (PREFIX / "bin/nautilus").exists():
        print("SKIP Quick Look in Files: the Nautilus fork is not built")
        return 0
    if not shutil.which("xdotool"):
        print("SKIP Quick Look in Files: xdotool is not installed")
        return 0
    if "--shot" in sys.argv:
        os.environ["QL_SHOT"] = str(Path(sys.argv[sys.argv.index("--shot") + 1]).resolve())
    return sandbox_display.run(__file__, inner, "Quick Look in Files", timeout=180)


if __name__ == "__main__":
    sys.exit(main())
