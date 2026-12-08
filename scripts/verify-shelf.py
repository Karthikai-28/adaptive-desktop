#!/usr/bin/env python3
"""Check the Adaptive Shelf: its rules always, the real Shelf on a display.

    python3 scripts/verify-shelf.py [--shots DIR]
    python3 scripts/verify-shelf.py --pure      the rules only, no window (verify-all --quick)

The rules (apps/adaptive-shelf/store.py): what goes on, what survives a restart, that
taking a file off never deletes it while a note or picture kept only by the Shelf
goes with it, and how Zip names and fills its archive.

The Shelf itself runs on a virtual display, a session bus and a HOME of its own
(never the desktop's, whatever DISPLAY says). It is started by D-Bus activation from
its service file, then driven as the shell, the palette and the pointer would: methods
and properties, a peek that hides itself, a file dragged in from another window
(offered as copy or move, the way Files offers it: the file must stay where it is),
words dropped in, and a tile dragged out into another window.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
APP = REPO / "apps" / "adaptive-shelf"
sys.path.insert(0, str(APP))
import store as S  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(f"{'OK  ' if ok else 'FAIL'} {name}" + (f" ({detail})" if detail and not ok else ""))
    if not ok:
        FAILED.append(name)


def until(condition, timeout=6.0, step=0.1):
    end = time.time() + timeout
    while time.time() < end:
        if condition():
            return True
        time.sleep(step)
    return condition()


# ------------------------------------------------------------------ rules

def pure():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        state, data = root / "state/shelf.json", root / "data"
        mine = root / "mine.txt"
        mine.write_text("keep me")
        folder = root / "Folder"
        (folder / "sub").mkdir(parents=True)
        (folder / "a.txt").write_text("a")
        (folder / "sub" / "b.txt").write_text("b")
        os.symlink("/etc/passwd", folder / "link")

        shelf = S.Shelf(state, data, now=lambda: 1000.0)
        check("an empty Shelf says what it is for", shelf.summary().startswith("Drop"))
        added = shelf.add_uris([mine.as_uri(), "https://example.org/page", folder.as_uri() + "/", ""])
        kinds = [item["kind"] for item in shelf.items]
        check("files by URI, a web link as a note", kinds == ["file", "file", "note"], str(kinds))
        check("a folder's trailing slash is dropped", shelf.items[1]["path"] == str(folder))
        check("added items are returned", len(added) == 3)
        shelf.add_paths([str(mine)])
        check("the same file twice moves it to the end, once",
              [i["path"] for i in shelf.items if i["kind"] == "file"] == [str(folder), str(mine)])
        check("a relative path is refused", shelf.add_paths(["relative/x"]) == [] and len(shelf.items) == 3)

        again = S.Shelf(state, data)
        check("what is on it survives a restart", [i["id"] for i in again.items] == [i["id"] for i in shelf.items])

        note = shelf.add_text("  \n  Buy milk and then a very long line that goes on past the title limit\nsecond")
        check("a note is named by its first words", note["name"].startswith("Buy milk") and note["name"].endswith("…"))
        check("a note's file is the Shelf's own", shelf.owns(note["path"]) and Path(note["path"]).exists())
        check("blank words are not a note", shelf.add_text("   \n ") is None)
        picture = shelf.add_image(b"\x89PNG fake", "Screenshot")
        check("a picture is kept as a PNG of its own", picture["name"].startswith("Screenshot") and picture["name"].endswith(".png"))

        file_item = next(i for i in shelf.items if i["path"] == str(mine))
        shelf.remove(file_item["id"])
        check("taking a file off leaves the file alone", mine.exists() and mine.read_text() == "keep me")
        shelf.remove(note["id"])
        check("taking a note off deletes its file", not Path(note["path"]).exists())
        check("removing what is not there is refused", shelf.remove("nope") is False)

        # A state file tampered with to point a "note" at a file of yours: never deleted.
        raw = json.loads(state.read_text())
        raw["items"].append({"id": "evil", "kind": "note", "path": str(mine), "name": "x", "added": 0})
        state.write_text(json.dumps(raw))
        tampered = S.Shelf(state, data)
        tampered.remove("evil")
        check("a note outside the Shelf's folder is never deleted", mine.exists())
        state.write_text("{not json")
        check("a broken state file is an empty Shelf", S.Shelf(state, data).items == [])
        state.write_text(json.dumps({"items": [{"id": 1, "kind": "file", "path": 3}, "x"]}))
        check("malformed items are skipped", S.Shelf(state, data).items == [])

        shelf = S.Shelf(state, data)
        shelf.clear()
        shelf.add_paths([str(mine), str(root / "gone.txt")])
        check("a file that went is counted", shelf.summary() == "2 items · 1 no longer there", shelf.summary())
        check("paths() leaves out what went", shelf.paths() == [str(mine)])
        shelf.add_text("note to clear")
        owned = [i["path"] for i in shelf.items if i["kind"] == "note"]
        shelf.clear()
        check("Clear empties it, deletes its notes, keeps your files",
              shelf.items == [] and not any(Path(p).exists() for p in owned) and mine.exists())

        many = S.Shelf(state, data)
        for n in range(S.LIMIT + 5):
            many.add_paths([f"/tmp/item-{n}"])
        check("it holds at most LIMIT items", len(many.items) == S.LIMIT)
        many.clear()

        check("a file:// URI with %20 becomes a path", S.path_of_uri("file:///a%20b/c") == "/a b/c")
        check("other schemes and hosts are not paths",
              S.path_of_uri("https://x/y") is None and S.path_of_uri("file://host/x") is None)
        check("a uri-list skips comments and blanks",
              S.uris_from_text("# c\r\nfile:///a\r\n\r\nfile:///b\n") == ["file:///a", "file:///b"])

        check("one file zips under its own name", S.zip_name([str(mine)]) == "mine.zip")
        check("one folder zips under its name", S.zip_name([str(folder)]) == "Folder.zip")
        check("several zip as Shelf and the time", S.zip_name(["/a", "/b"], 0).startswith("Shelf "))
        members = S.zip_members([str(folder), str(mine)])
        names = [name for _, name in members]
        check("a folder is zipped whole, links left out",
              names == ["Folder/a.txt", "Folder/sub/b.txt", "mine.txt"], str(names))
        target = S.unique_target(root, "mine.txt")
        check("a taken name gets a number", target.name == "mine 2.txt")
        archive = root / "out.zip"
        with zipfile.ZipFile(archive, "w") as out:
            for disk, name in members:
                out.write(disk, name)
        with zipfile.ZipFile(archive) as back:
            check("the archive opens with every file", back.namelist() == names
                  and back.read("Folder/sub/b.txt") == b"b")


# ------------------------------------------------------------------- live

# Two windows of another app: one that offers a file to drag (copy or move, as Files
# does) and records whether it was asked to delete it, one that takes drops.
HELPER = r"""
import json, sys
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk
uri, log_path = sys.argv[1], sys.argv[2]
log = open(log_path, "a", buffering=1)
def note(**kw): log.write(json.dumps(kw) + "\n")

source = Gtk.Window(title="drag-source")
source.set_default_size(200, 160)
source.move(60, 420)
box = Gtk.EventBox()
box.add(Gtk.Label(label="drag me"))
box.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, [Gtk.TargetEntry.new("text/uri-list", 0, 0)],
                    Gdk.DragAction.COPY | Gdk.DragAction.MOVE)
box.connect("drag-data-get", lambda w, c, d, i, t: d.set_uris([uri]))
box.connect("drag-data-delete", lambda *a: note(event="delete-asked"))
box.connect("drag-end", lambda w, c: note(event="drag-end", action=int(c.get_selected_action())))
source.add(box)

text = Gtk.Window(title="text-source")
text.set_default_size(200, 160)
text.move(60, 700)
words = Gtk.EventBox()
words.add(Gtk.Label(label="drag words"))
words.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, [Gtk.TargetEntry.new("UTF8_STRING", 0, 1)], Gdk.DragAction.COPY)
words.connect("drag-data-get", lambda w, c, d, i, t: d.set_text("Remember the milk", -1))
text.add(words)

target = Gtk.Window(title="drop-target")
target.set_default_size(300, 200)
target.move(1300, 600)
target.drag_dest_set(Gtk.DestDefaults.ALL, [Gtk.TargetEntry.new("text/uri-list", 0, 0)], Gdk.DragAction.COPY)
target.connect("drag-data-received", lambda w, c, x, y, d, i, t: note(event="received", uris=d.get_uris()))
target.add(Gtk.Label(label="drop here"))
for window in (source, text, target):
    window.show_all()
Gtk.main()
"""


def bus():
    from gi.repository import Gio
    return Gio.bus_get_sync(Gio.BusType.SESSION, None)


def call(method, signature=None, *args, reply=None):
    """One method call on the Shelf (starting it if need be); the reply's values, or None."""
    from gi.repository import GLib
    try:
        out = bus().call_sync("org.adaptive.Shelf", "/org/adaptive/Shelf", "org.adaptive.Shelf", method,
                              GLib.Variant(signature, args) if signature else None,
                              GLib.VariantType(reply) if reply else None, 0, 20000, None)
        return out.unpack() if out is not None else ()
    except GLib.Error as error:
        print(f"     {method}: {error.message}")
        return None


def prop(name):
    from gi.repository import GLib
    try:
        out = bus().call_sync("org.adaptive.Shelf", "/org/adaptive/Shelf", "org.freedesktop.DBus.Properties",
                              "Get", GLib.Variant("(ss)", ("org.adaptive.Shelf", name)), None, 0, 5000, None)
        return out.unpack()[0]
    except GLib.Error:
        return None


def listed():
    out = call("List", reply="(s)")
    return json.loads(out[0]) if out else []


def visible():
    return prop("Visible") is True


def has_owner():
    out = subprocess.run(["gdbus", "call", "--session", "-d", "org.freedesktop.DBus", "-o", "/org/freedesktop/DBus",
                          "-m", "org.freedesktop.DBus.NameHasOwner", "org.adaptive.Shelf"],
                         capture_output=True, text=True).stdout
    return "true" in out


def window_id(name):
    """The visible window with that title; the largest when several match (a
    drag's icon window can carry its app's title too)."""
    out = subprocess.run(["xdotool", "search", "--onlyvisible", "--name", f"^{name}$"],
                         capture_output=True, text=True).stdout.split()
    if not out:
        return None
    sized = []
    for wid in out:
        try:
            _x, _y, width, height = geometry(wid)
        except (KeyError, ValueError):
            continue
        sized.append((width * height, wid))
    return max(sized)[1] if sized else None


def geometry(wid):
    out = subprocess.run(["xdotool", "getwindowgeometry", "--shell", wid], capture_output=True, text=True).stdout
    values = dict(line.split("=", 1) for line in out.split() if "=" in line)
    return int(values["X"]), int(values["Y"]), int(values["WIDTH"]), int(values["HEIGHT"])


def drag(start, end, steps=24):
    """Press, move in steps (XDND needs motion), release - as a hand would."""
    xdo = ["xdotool"]
    subprocess.run(xdo + ["mousemove", str(start[0]), str(start[1])])
    time.sleep(0.2)
    subprocess.run(xdo + ["mousedown", "1"])
    time.sleep(0.15)
    for n in range(1, steps + 1):
        x = start[0] + (end[0] - start[0]) * n // steps
        y = start[1] + (end[1] - start[1]) * n // steps
        subprocess.run(xdo + ["mousemove", str(x), str(y)])
        time.sleep(0.03)
    time.sleep(0.3)
    subprocess.run(xdo + ["mouseup", "1"])
    time.sleep(0.8)


def shoot(shots, name):
    if shots is None:
        return
    wid = window_id("Shelf")
    if wid:
        subprocess.run(["import", "-window", wid, str(shots / f"shelf-{name}.png")], capture_output=True, timeout=20)


def live(shots):
    home = Path.home()
    files = home / "Files"
    files.mkdir()
    moved = files / "report.pdf"
    moved.write_bytes(b"%PDF-1.4\n% a small file that must stay where it is\n")
    picture = files / "photo.png"
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
    pixbuf = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 400, 300)
    pixbuf.fill(0x3478f6ff)
    pixbuf.savev(str(picture), "png", [], [])
    (files / "Project").mkdir()
    (files / "Project" / "notes.md").write_text("# notes\n")
    gone = files / "gone.txt"
    gone.write_text("x")
    log = home / "helper.log"
    log.write_text("")

    check("nothing runs before it is asked for", not has_owner())
    result = call("AddUris", "(as)", [picture.as_uri(), (files / "Project").as_uri(), gone.as_uri()])
    check("AddUris starts it from its service file", result is not None)
    check("it owns org.adaptive.Shelf", until(has_owner, 10))
    check("Count says how many", prop("Count") == 3, str(prop("Count")))
    check("an addition shows it, as a peek", until(visible, 5))
    gone.unlink()
    call("AddText", "(s)", "Words from the palette")
    items = listed()
    check("List gives every item with whether it is there",
          [i["kind"] for i in items] == ["file", "file", "file", "note"] and items[2]["present"] is False,
          str([(i["kind"], i.get("present")) for i in items]))
    time.sleep(0.6)
    shoot(shots, "peek")
    check("a peek hides itself when the pointer is elsewhere", until(lambda: not visible(), 8))

    call("Show")
    check("Show shows it", until(visible, 5))
    wid = until(lambda: window_id("Shelf"), 5) and window_id("Shelf")
    check("its window is mapped", bool(wid))
    if wid:
        x, y, width, height = geometry(wid)
        check("it sits at the top centre of the screen", abs((x + width // 2) - 960) <= 2 and y <= 60,
              f"{x},{y} {width}x{height}")
    time.sleep(1.0)
    check("shown outright it stays", visible())
    shoot(shots, "items")
    call("Hide")
    check("Hide hides it", until(lambda: not visible(), 5))
    call("Toggle")
    check("Toggle shows it", until(visible, 5))
    call("Toggle")
    check("Toggle again hides it", until(lambda: not visible(), 5))

    # The shell's part: something dragged over the island, then the drag ends elsewhere.
    call("ShowForDrag", "(ii)", 960, 32)
    check("ShowForDrag shows it under the island", until(visible, 5))
    wid = window_id("Shelf")
    if wid:
        x, y, width, height = geometry(wid)
        check("centred on the point the shell gave", abs((x + width // 2) - 960) <= 2 and 32 <= y <= 50, f"{x},{y}")
    call("DragEnd")
    check("a drag that ended elsewhere hides it", until(lambda: not visible(), 6))

    helper = subprocess.Popen([sys.executable, "-c", HELPER, moved.as_uri(), str(log)])
    try:
        check("the other app's windows are up", until(lambda: window_id("drag-source") and window_id("drop-target"), 10))
        time.sleep(0.8)
        call("ShowForDrag", "(ii)", 960, 0)
        until(visible, 5)
        time.sleep(0.5)
        wid = window_id("Shelf")
        sx, sy, sw, sh = geometry(wid)
        drag((160, 500), (sx + sw // 2, sy + sh // 2))
        items = listed()
        check("a file dragged in is on the Shelf", any(i["path"] == str(moved) for i in items),
              str([i["name"] for i in items]))
        check("and is still where it was", moved.exists())
        events = [json.loads(line) for line in log.read_text().splitlines() if line.strip()]
        check("the source was never asked to delete it", not any(e["event"] == "delete-asked" for e in events))
        ends = [e for e in events if e["event"] == "drag-end"]
        check("the drop was taken as a copy", bool(ends) and ends[-1]["action"] == 2, str(ends))
        check("dropped on, it stays while the pointer is over it", visible())

        drag((160, 780), (sx + sw // 2, sy + sh // 2))
        items = listed()
        check("words dragged in become a note", items and items[-1]["kind"] == "note"
              and items[-1]["name"] == "Remember the milk", str(items[-1:]))
        shoot(shots, "dropped")

        # Drag the first tile (the picture) out into the other app.
        sx, sy, sw, sh = geometry(window_id("Shelf"))
        tile = (sx + 14 + 12 + 40, sy + 4 + 10 + 34 + 30)
        drag(tile, (1450, 700))
        check("and a peek hides once the pointer has left", until(lambda: not visible(), 8))
        events = [json.loads(line) for line in log.read_text().splitlines() if line.strip()]
        received = [e for e in events if e["event"] == "received"]
        check("a tile dragged out gives the other app its file", bool(received)
              and received[-1]["uris"] == [picture.as_uri()], str(received))
        check("dragging out leaves it on the Shelf", any(i["path"] == str(picture) for i in listed()))

        # The handle in the header drags everything that is still there.
        call("Show")
        until(visible, 5)
        time.sleep(0.5)
        sx, sy, sw, sh = geometry(window_id("Shelf"))
        before = len(received)
        handle = (sx + sw - 141, sy + 4 + 10 + 13)
        subprocess.run(["xdotool", "mousemove", str(handle[0]), str(handle[1])])
        time.sleep(0.6)
        drag(handle, (1450, 700))
        events = [json.loads(line) for line in log.read_text().splitlines() if line.strip()]
        received = [e for e in events if e["event"] == "received"]
        everything = [Path(i["path"]).as_uri() for i in listed() if i["present"]]
        check("the handle drags everything that is there", len(received) > before
              and received[-1]["uris"] == everything, f"{received[-1:]} vs {len(everything)}")
        call("Hide")
    finally:
        helper.terminate()

    note = next((i for i in listed() if i["kind"] == "note"), None)
    if note:
        call("Remove", "(s)", note["id"])
    check("Remove takes one off and deletes its note", note is not None
          and not any(i["id"] == note["id"] for i in listed()) and not Path(note["path"]).exists())
    call("Clear")
    check("Clear empties it", listed() == [] and prop("Count") == 0)
    check("and every file of yours is still there", moved.exists() and picture.exists()
          and (files / "Project" / "notes.md").exists())
    state = home / ".local/state/adaptive-desktop/shelf.json"
    check("its list is kept in ~/.local/state", state.exists() and json.loads(state.read_text())["items"] == [])

    call("Show")
    until(visible, 5)
    time.sleep(0.6)
    shoot(shots, "empty")
    call("Hide")

    files_menu(moved)


def files_menu(path):
    """Files' Put on Shelf (extension/adaptive_preview.py), lifted out of the extension
    and run against the Shelf on this bus: offered only with the Shelf installed, and
    choosing it puts the selection on the Shelf."""
    import ast
    from gi.repository import Gio, GLib
    source = (REPO / "extension" / "adaptive_preview.py").read_text()
    tree = ast.parse(source)
    method = next(node for node in ast.walk(tree)
                  if isinstance(node, ast.FunctionDef) and node.name == "_shelf_item")
    method.decorator_list = []
    namespace = {}

    class MenuItem:
        def __init__(self, name, label, tip=""):
            self.name, self.label, self.handlers = name, label, []

        def connect(self, _signal, handler):
            self.handlers.append(handler)

    class Info:
        def __init__(self, uri):
            self.uri = uri

        def get_uri(self):
            return self.uri

    namespace.update(os=os, Gio=Gio, GLib=GLib, Nautilus=type("Nautilus", (), {"MenuItem": MenuItem}),
                     _log_exception=lambda message: print("     ", message))
    exec(compile(ast.Module(body=[method], type_ignores=[]), "adaptive_preview.py", "exec"), namespace)
    shelf_item = namespace["_shelf_item"]

    item = shelf_item(None, [Info(path.as_uri())])
    check("Files offers Put on Shelf with the Shelf installed", item is not None and item.label == "Put on Shelf")
    if item:
        item.handlers[0](item)
        # Files runs a main loop; here one is turned for a moment so the call goes out.
        context = GLib.MainContext.default()
        end = time.time() + 1.5
        while time.time() < end:
            context.iteration(False)
            time.sleep(0.02)
        check("choosing it puts the file on the Shelf", until(lambda: any(i["path"] == str(path) for i in listed()), 5),
              f"{[i['path'] for i in listed()]} vs {path}")
    service = Path(GLib.get_user_data_dir()) / "dbus-1" / "services" / "org.adaptive.Shelf.service"
    hidden = service.with_suffix(".off")
    service.rename(hidden)
    try:
        check("and not without it", shelf_item(None, [Info(path.as_uri())]) is None)
    finally:
        hidden.rename(service)


def main(argv):
    shots = None
    if "--shots" in argv:
        shots = Path(argv[argv.index("--shots") + 1]).resolve()
        shots.mkdir(parents=True, exist_ok=True)
    if "--live-only" not in argv:
        pure()
    if "--pure" in argv:
        pass
    elif os.environ.get("ADAPTIVE_SHELF_PRIVATE") != "1":
        # Always a display, a bus and a HOME of its own: the check drags with the
        # pointer and fills the Shelf; it must never do that on the desktop.
        if not all(shutil.which(tool) for tool in ("xvfb-run", "dbus-run-session", "xdotool")):
            print("skip: xvfb-run, dbus-run-session or xdotool missing; the Shelf itself was not checked")
        else:
            sandbox = Path(tempfile.mkdtemp(prefix="shelf-check-"))
            home = sandbox / "home"
            services = sandbox / "data" / "dbus-1" / "services"
            services.mkdir(parents=True)
            home.mkdir()
            template = (APP / "org.adaptive.Shelf.service").read_text()
            (services / "org.adaptive.Shelf.service").write_text(template.replace("@ADAPTIVE_REPO@", str(REPO)))
            env = {k: v for k, v in os.environ.items()
                   if k not in ("DBUS_SESSION_BUS_ADDRESS", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME",
                                "WAYLAND_DISPLAY", "GTK_THEME")}
            env.update(ADAPTIVE_SHELF_PRIVATE="1", HOME=str(home), XDG_DATA_HOME=str(sandbox / "data"),
                       XDG_DATA_DIRS="/usr/local/share:/usr/share", GDK_BACKEND="x11", NO_AT_BRIDGE="1")
            try:
                code = subprocess.run(["xvfb-run", "-a", "-s", "-screen 0 1920x1200x24", "dbus-run-session", "--",
                                       sys.executable, str(Path(__file__).resolve()), "--live-only", *argv[1:]],
                                      env=env, timeout=240).returncode
            except subprocess.TimeoutExpired:
                code = 1
                print("FAIL the Shelf check did not finish in 240 s")
            finally:
                shutil.rmtree(sandbox, ignore_errors=True)
            if code:
                FAILED.append("the Shelf on its own display and bus")
    if "--live-only" in argv:
        if os.environ.get("ADAPTIVE_SHELF_PRIVATE") != "1":
            print("refusing --live-only outside the private display, bus and HOME")
            return 2
        FAILED.clear()
        live(shots)
    if FAILED:
        print(f"\n{len(FAILED)} failed: " + ", ".join(FAILED))
        return 1
    print("\nShelf: all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
