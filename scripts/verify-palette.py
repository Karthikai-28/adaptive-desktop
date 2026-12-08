#!/usr/bin/env python3
"""Drive the real Command palette window and check what it lists.

verify-feature-logic.py checks the providers and modes as functions. This
opens the palette itself - the GTK window in apps/adaptive-command/main.py -
types queries into it and reads the rows back, so the wiring between the two
is checked as well: ranking, the worker thread, modes, and Enter.

It also checks the preview pane beside the results (a file's first lines, the
line an "In Files" hit is on, a folder's entries, a picture, a card for a row that
is not a file), that the window keeps its width whatever is selected, and the
file keys: Ctrl+Y asks Quick Look, Alt+Enter asks Files, Ctrl+Shift+S asks the
Shelf - each answered here by a stand-in service on the sandbox bus that writes
down what it was asked.

It runs on a virtual display with its own session bus and HOME, with the
Project Context Service started against that HOME, so it never sees or
changes your registry, snippets or notes.

    scripts/verify-palette.py [--shots DIR]
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import sandbox_display  # noqa: E402


# Answers Quick Look's, Files' and the Shelf's methods and writes each call down.
STAND_INS = r"""
import json, sys
from gi.repository import Gio, GLib
log = open(sys.argv[1], "a", buffering=1)
SERVICES = {
    "org.gnome.NautilusPreviewer": ("/org/gnome/NautilusPreviewer",
        '<node><interface name="org.gnome.NautilusPreviewer2"><method name="ShowFile">'
        '<arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="b" direction="in"/>'
        '</method></interface></node>'),
    "org.freedesktop.FileManager1": ("/org/freedesktop/FileManager1",
        '<node><interface name="org.freedesktop.FileManager1"><method name="ShowItems">'
        '<arg type="as" direction="in"/><arg type="s" direction="in"/></method></interface></node>'),
    "org.adaptive.Shelf": ("/org/adaptive/Shelf",
        '<node><interface name="org.adaptive.Shelf"><method name="AddUris">'
        '<arg type="as" direction="in"/></method></interface></node>'),
}
bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
def answer(_c, _s, _p, _i, method, params, invocation):
    log.write(json.dumps([method, params.unpack()]) + "\n")
    invocation.return_value(None)
for name, (path, xml) in SERVICES.items():
    bus.register_object(path, Gio.DBusNodeInfo.new_for_xml(xml).interfaces[0], answer, None, None)
    Gio.bus_own_name_on_connection(bus, name, Gio.BusNameOwnerFlags.NONE, None, None)
GLib.MainLoop().run()
"""


def inner(sandbox, check):
    home = Path.home()
    shots = Path(os.environ["PALETTE_SHOTS"]) if os.environ.get("PALETTE_SHOTS") else None

    # A project with a repository, a branch, a file to search and an inbox.
    project = home / "code" / "alpha"
    project.mkdir(parents=True)
    git = ["git", "-C", str(project), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    subprocess.run(["git", "-C", str(project), "init", "-q", "-b", "main"], check=True)
    (project / "notes.txt").write_text("the quick brown palette-needle jumps\n")
    # A hit deep in a long file, for the preview pane's context.
    deep = project / "deep.txt"
    deep.write_text("".join(f"filler {n}\n" if n != 30 else "the palette-deepneedle is here\n"
                            for n in range(1, 121)))
    subprocess.run(git + ["add", "."], check=True)
    subprocess.run(git + ["commit", "-q", "-m", "first"], check=True)
    subprocess.run(git + ["branch", "feature/login"], check=True)
    (project / "dirty.txt").write_text("x")

    # What the preview pane is shown: code with a very long line and a very long
    # name (neither may widen the window), a hit deep in a file, a folder, a picture.
    sample = home / "code" / "palette-preview-sample-with-a-name-long-enough-to-overflow-any-column-it-is-put-in.py"
    sample.write_text("".join(f"value_{n} = {n}  # line {n}\n" for n in range(1, 61))
                      + "wide = '" + "x" * 400 + "'\n")
    shelf_dir = home / "palette-preview-folder"
    shelf_dir.mkdir()
    for n in range(20):
        (shelf_dir / f"entry-{n:02d}.txt").write_text("x")
    (shelf_dir / "zz-subfolder").mkdir()
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf as Pixbuf
    picture = home / "palette-preview-picture.png"
    big = Pixbuf.Pixbuf.new(Pixbuf.Colorspace.RGB, False, 8, 1600, 1000)
    big.fill(0x3478f6ff)
    big.savev(str(picture), "png", [], [])
    small = home / "palette-preview-small.png"
    little = Pixbuf.Pixbuf.new(Pixbuf.Colorspace.RGB, False, 8, 64, 48)
    little.fill(0x2fb37dff)
    little.savev(str(small), "png", [], [])

    # The shell's glass picture, as windowGlass.js leaves it: a smooth ramp, so a picture out of
    # line by a few pixels shows as the wrong colour.
    from PIL import Image
    glass_dir = home / ".cache" / "adaptive-desktop"
    glass_dir.mkdir(parents=True, exist_ok=True)
    glass_picture = glass_dir / "glass-shell-verify.png"
    ramp = Image.new("RGB", (640, 450))
    ramp.putdata([(x * 255 // 639, y * 255 // 449, 96) for y in range(450) for x in range(640)])
    ramp.save(glass_picture)

    calls = sandbox / "stand-in-calls.jsonl"
    calls.write_text("")
    stand_ins = subprocess.Popen([sys.executable, "-c", STAND_INS, str(calls)],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    service = subprocess.Popen([sys.executable, str(REPO / "services/project-context/main.py")],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def call(method, *args):
        return subprocess.run(
            ["gdbus", "call", "--session", "-d", "org.adaptive.ProjectContext",
             "-o", "/org/adaptive/ProjectContext", "-m", f"org.adaptive.ProjectContext.{method}", *args],
            capture_output=True, text=True).stdout.strip()

    for _ in range(50):
        if call("ListProjects"):
            break
        time.sleep(0.1)
    pid = call("AddProject", str(project), "Alpha").strip("(),'")
    call("SetActiveProject", pid)

    inbox = home / ".local/share/adaptive-desktop/notes/Alpha/Inbox.md"
    inbox.parent.mkdir(parents=True)
    inbox.write_text("# Alpha inbox\n\n- 2026-10-01 09:00  ship the palette\n")
    commands = home / ".config/adaptive-desktop/commands"
    commands.mkdir(parents=True)
    marker = sandbox / "command-ran"
    script = commands / "touch-marker.sh"
    script.write_text(f"#!/bin/sh\n# title: Touch the marker\ntouch {marker}\n")
    script.chmod(0o700)

    # The project CLI against the same sandboxed service: it is what the
    # palette's "new" mode and the shell's resume call.
    def cli(*args):
        done = subprocess.run([sys.executable, str(REPO / "scripts/project-cli.py"), *args],
                              capture_output=True, text=True, timeout=30)
        return done.returncode, done.stdout + done.stderr

    code, out = cli("startup", "list")
    check(code == 0 and "runs nothing on resume" in out, "cli: startup list on a project with none")
    code, out = cli("startup", "add", "--background", "touch", str(sandbox / "cli-startup"))
    check(code == 0 and "1 command(s)" in out, "cli: startup add")
    code, out = cli("startup", "list")
    check("[background] touch" in out, "cli: startup list shows it")
    cli("startup", "run")
    for _ in range(40):
        if (sandbox / "cli-startup").exists():
            break
        time.sleep(0.1)
    check((sandbox / "cli-startup").exists(), "cli: startup run runs it")
    code, out = cli("startup", "add", "--", "npm", "run", "dev", "--host")
    check(code == 0 and "npm run dev --host" in cli("startup", "list")[1],
          "cli: a command with options of its own goes after --")
    code, out = cli("startup", "clear")
    check(code == 0 and "runs nothing" in cli("startup", "list")[1], "cli: startup clear")
    code, out = cli("git")
    check(code == 0 and "Alpha" in out and "main ±1" in out, "cli: git overview")
    code, out = cli("time")
    check(code == 0, "cli: time report")
    code, out = cli("tasks")
    check(code == 0 and "ship the palette" in out, "cli: tasks lists the inbox")
    code, out = cli("new", str(home / "code" / "beta"), "--template", "python")
    registry = json.loads((home / ".config/adaptive-desktop/projects.json").read_text())["projects"]
    beta = next((v for v in registry.values() if v["name"] == "beta"), None)
    check(code == 0 and (home / "code/beta/src").is_dir() and (home / "code/beta/.git").is_dir(),
          "cli: new creates the folder from the template")
    check(beta is not None and beta["pinned_dirs"] == [str(home / "code/beta/src"), str(home / "code/beta/tests")]
          and beta["metadata"].get("startup"), "cli: new registers it with the template's settings")
    code, out = cli("new", str(home / "code" / "gamma"), "--template", "nope")
    check(code == 1 and not (home / "code/gamma").exists(), "cli: an unknown template creates nothing")

    import gi
    gi.require_version("Gtk", "4.0")
    from gi.repository import GLib

    sys.path.insert(0, str(REPO / "apps/adaptive-command"))
    import main as palette

    app = palette.CommandApp()
    state = {"window": None}

    def rows():
        return [(r.group, r.title) for r in state["window"].results]

    def titles(group):
        return [title for g, title in rows() if g == group]

    def ask(query, wait_ms=700):
        """Type query and let the debounce and the worker thread finish."""
        window = state["window"]
        window.entry.set_text(query)
        loop = GLib.MainLoop()
        GLib.timeout_add(wait_ms, loop.quit)
        loop.run()

    def enter():
        state["window"]._activate_selected()

    def script_body():
        try:
            run_checks()
        except Exception as error:  # noqa: BLE001 - report it as a failed check
            import traceback
            check(False, f"the check script raised {error!r}: {traceback.format_exc(limit=3)}")
        app.quit()
        return GLib.SOURCE_REMOVE

    def glass_checks(window):
        import tempfile
        with tempfile.TemporaryDirectory() as empty:
            check(palette.shell_glass_picture(Path(empty)) is None, "glass: no picture, no glass")
        check(palette.shell_glass_picture(glass_dir) == glass_picture, "glass: the palette finds the shell's picture")
        css = window._glass_css
        xid = window.get_surface().get_xid()
        geometry = subprocess.run(["xdotool", "getwindowgeometry", "--shell", str(xid)],
                                  capture_output=True, text=True, timeout=10).stdout
        where = dict(line.split("=", 1) for line in geometry.split() if "=" in line)
        wx, wy = int(where.get("X", -1)), int(where.get("Y", -1))
        check(glass_picture.as_uri() in css and f"background-position: {-wx}px {-wy}px;" in css
              and "background-size: 1280px 900px;" in css,
              f"glass: the palette wears it lined up with where it is on the screen ({wx}, {wy}: {css[-120:]})")
        shot = sandbox / "palette-glass.png"
        subprocess.run(["import", "-window", "root", str(shot)], capture_output=True, timeout=20)
        screen = Image.open(shot).convert("RGB")
        width = window.get_width()
        off = []
        # In the band above the query field, where nothing but the panel is drawn.
        for px, py in ((wx + 8, wy + 12), (wx + width // 3, wy + 6), (wx + width // 2, wy + 9), (wx + width - 10, wy + 12)):
            want = ramp.getpixel((min(639, px // 2), min(449, py // 2)))
            got = screen.getpixel((px, py))
            if max(abs(a - b) for a, b in zip(want, got)) > 8:
                off.append(((px, py), want, got))
        check(not off, f"glass: on the screen the palette shows the picture where it is ({off})")
        if shots is not None:
            shots.mkdir(parents=True, exist_ok=True)
            screen.crop((max(0, wx - 40), max(0, wy - 40), min(screen.width, wx + width + 40),
                         min(screen.height, wy + window.get_height() + 40))).save(shots / "palette-glass.png")

    def run_checks():
        window = state["window"]
        check(window is not None and window.is_visible(), "the palette window opens")
        glass_checks(window)

        ask("")
        check("Open Files" in titles("Actions") and "Alpha" in titles("Projects"),
              "empty field lists actions and projects")
        check("Touch the marker" in titles("Actions"), "your own command is listed as an action")

        ask("12*(3+4)")
        check(rows()[0] == ("Calculator", "= 84"), "a sum is answered first")

        ask("snip")
        check(rows()[0] == ("Snippets", "No snippets yet"), "snip mode: empty state")
        palette.M.add_snippet("Signature", "Regards, K")
        ask("snip sig")
        check(rows()[0] == ("Snippets", "Signature"), "snip mode: finds a saved snippet")

        ask("todo")
        check(rows()[0] == ("Tasks", "ship the palette"), "todo mode: the inbox's open task")
        enter_target = state["window"].results[0]
        enter_target.action()
        check("- [x] 2026-10-01 09:00  ship the palette" in inbox.read_text(), "todo mode: Enter ticks it in the file")
        ask("todo ")
        check(rows()[0] == ("Tasks", "No open tasks"), "todo mode: a ticked task is gone")

        ask("git", 1500)
        check(("Git", "Alpha") in rows(), "git mode: the project is listed (worker thread)")
        git_row = next(r for r in state["window"].results if r.group == "Git" and r.title == "Alpha")
        check(git_row.subtitle.startswith("main ±1"), f"git mode: live status ({git_row.subtitle.split('  ')[0]})")

        ask("/palette-needle", 1500)
        found = [r for r in state["window"].results if r.group == "In Files"]
        check(bool(found) and found[0].subtitle == "notes.txt:1", "grep mode: finds the line in the project")

        ask("branch")
        check(("Branches", "Switch to feature/login") in rows(), "branch mode: the other branch is offered")
        check(("Branches", "Switch to main") not in rows(), "branch mode: the current branch is not")

        ask("time")
        check(rows()[0][0] == "Time", "time mode: answers from the service")

        ask("timer 10m tea")
        check(rows()[0] == ("Timer", "Start a 10 min timer: tea"), "timer mode: parsed")

        ask("keys")
        check(rows()[0][0] == "Shortcuts", "keys mode: lists shortcuts")

        ask("kill zzzz-no-such-process")
        check(rows()[0] == ("Processes", "No process of yours matches"), "kill mode: nothing matching, nothing offered")

        ask("new")
        check("new python <folder>" in titles("New Project"), "new mode: shipped templates listed")

        ask("github")
        check(not any(g == "Git" for g, _ in rows()), "a word that merely starts with a mode is an ordinary search")

        ask("snippets")
        mode_row = next((r for r in state["window"].results if r.title == "Snippets"), None)
        check(mode_row is not None and mode_row.fill == "snip ", "a mode is offered by name")
        if mode_row:
            state["window"]._activate(mode_row)
            check(state["window"].entry.get_text() == "snip " and state["window"].is_visible(),
                  "choosing a mode types its word and keeps the palette open")

        ask("touch the marker")
        command_row = next((r for r in state["window"].results if r.title == "Touch the marker"), None)
        if command_row:
            command_row.action()
        for _ in range(40):
            if marker.exists():
                break
            time.sleep(0.1)
        check(marker.exists(), "Enter on your own command runs it")

        preview_checks()

    # ------------------------------------------------------------- preview

    def pump(ms):
        loop = GLib.MainLoop()
        GLib.timeout_add(ms, loop.quit)
        loop.run()

    def select(predicate):
        window = state["window"]
        for index, result in enumerate(window.results):
            if predicate(result):
                window.selected = index
                window._paint_selection()
                pump(900)   # the pane's pause, the worker, the drawing
                return result
        return None

    def pane_labels(css=None):
        """Every label in the preview pane, in order, optionally only those with a class."""
        found = []

        def walk(widget):
            child = widget.get_first_child()
            while child is not None:
                if isinstance(child, palette.Gtk.Label) and (css is None or child.has_css_class(css)):
                    found.append(child)
                walk(child)
                child = child.get_next_sibling()

        walk(state["window"].preview_box)
        return found

    def pane_has(kind):
        stack = [state["window"].preview_box]
        while stack:
            widget = stack.pop()
            if isinstance(widget, kind):
                return widget
            child = widget.get_first_child()
            while child is not None:
                stack.append(child)
                child = child.get_next_sibling()
        return None

    def width_ok(what):
        window = state["window"]
        base = state["width"]
        check(window.get_width() == base and abs(base - palette.PALETTE_WIDTH) <= 4,
              f"the window keeps its width with {what} selected ({window.get_width()} px, {base} px with a card)")

    def shoot(name):
        if shots is None:
            return
        xid = state["window"].get_surface().get_xid()
        shots.mkdir(parents=True, exist_ok=True)
        subprocess.run(["import", "-window", str(xid), str(shots / f"palette-{name}.png")],
                       capture_output=True, timeout=20)

    def hints_shown():
        return [h.get_label() for h in state["window"].file_hints if h.get_visible()]

    def key(keyval, state_mask=0):
        return state["window"]._on_key(None, keyval, 0, palette.Gdk.ModifierType(state_mask))

    def stand_in_calls():
        return [json.loads(line) for line in calls.read_text().splitlines() if line.strip()]

    def preview_checks():
        Gdk = palette.Gdk
        window = state["window"]
        check(window._shelf, "the Shelf is seen on the bus, so its key is offered")

        ask("12*(3+4)")
        pump(500)
        titles_now = [label.get_label() for label in pane_labels("preview-title")]
        check(titles_now == ["= 84"], f"a row that is not a file gets a card ({titles_now})")
        check(hints_shown() == [], "the file keys are not offered on a row that is not a file")
        check(key(Gdk.KEY_y, Gdk.ModifierType.CONTROL_MASK) is False,
              "Ctrl+Y on a row that is not a file goes on to the field")
        state["width"] = window.get_width()
        shoot("answer")

        ask("palette-preview-sample", 1800)
        chosen = select(lambda r: r.path == str(sample))
        check(chosen is not None, "a file result carries its path")
        title = [label.get_label() for label in pane_labels("preview-title")]
        check(title == [sample.name], "the pane names the selected file")
        numbers = [label.get_label() for label in pane_labels("preview-gutter")]
        check(numbers[:1] == ["1"] and len(numbers) == 40, f"the pane shows its first 40 lines ({len(numbers)})")
        facts = " ".join(label.get_label() for label in pane_labels("preview-facts"))
        check("~/code" in facts and "edited" in facts, f"the pane says where and when ({facts})")
        check(hints_shown() == ["Ctrl+Y Quick Look", "Ctrl+Shift+S Shelf", "Alt+↵ show in Files"],
              f"the file keys are offered on a file ({hints_shown()})")
        width_ok("a long-named file with a 400-character line")
        shoot("code")

        check(key(Gdk.KEY_space) is False, "Space still types into the field")

        ask("/palette-deepneedle", 1800)
        hit = select(lambda r: r.group == "In Files")
        check(hit is not None and hit.path == str(deep) and hit.line == 30,
              "an In Files hit carries its file and line")
        marked = [label.get_label() for label in pane_labels("mark")]
        check(marked[:1] == ["30"] and "palette-deepneedle" in "".join(marked),
              f"the pane marks the line that was found ({marked[:2]})")
        numbers = [label.get_label() for label in pane_labels("preview-gutter")]
        check(numbers[:1] == ["24"], f"with a few lines above it for context (from {numbers[:1]})")
        shoot("in-files")

        ask("palette-preview-folder", 1800)
        select(lambda r: r.path == str(shelf_dir))
        entries = [label.get_label() for label in pane_labels("preview-entry")]
        check(entries[:1] == ["zz-subfolder"] and len(entries) == 14,
              f"a folder shows its first entries, folders first ({entries[:2]})")
        more = [label.get_label() for label in pane_labels("preview-facts")]
        check("and 7 more" in more, f"and how many more ({more[-1:]})")
        width_ok("a folder")
        shoot("folder")

        ask("palette-preview-picture", 1800)
        select(lambda r: r.path == str(picture))
        shown = pane_has(palette.Gtk.Picture)
        paintable = shown.get_paintable() if shown else None
        check(paintable is not None and paintable.get_intrinsic_width() <= 480
              and paintable.get_intrinsic_height() <= 300,
              "a picture is shown, scaled down to the pane")
        check(shown is not None and shown.get_width() == paintable.get_intrinsic_width(),
              f"at its scaled size, not stretched to the pane ({shown.get_width() if shown else 0} px)")
        width_ok("a 1600 px picture")
        shoot("picture")

        ask("palette-preview-small", 1800)
        select(lambda r: r.path == str(small))
        shown = pane_has(palette.Gtk.Picture)
        check(shown is not None and shown.get_width() == 64 and shown.get_height() == 48,
              f"a small picture keeps its own size ({shown.get_width() if shown else 0} px)")

        # Holding an arrow: only where it stops is read.
        ask("palette-preview", 1800)
        before = window._preview_serial
        for _ in range(6):
            window._move(1)
        pump(900)
        check(window._preview_serial - before == 1, "moving quickly reads only the row it stops on")

        # The file keys, answered by the stand-ins.
        ask("palette-preview-sample", 1800)
        select(lambda r: r.path == str(sample))
        check(key(Gdk.KEY_S, Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK) is True,
              "Ctrl+Shift+S is taken on a file")
        pump(600)
        check(["AddUris", [[sample.as_uri()]]] in stand_in_calls(), "Ctrl+Shift+S puts the file on the Shelf")
        check(window.is_visible() and "on the Shelf" in window.alt_label.get_label(),
              "and keeps the palette open, saying so")

        check(key(Gdk.KEY_Return, Gdk.ModifierType.ALT_MASK) is True, "Alt+Enter is taken on a file")
        pump(800)
        check(["ShowItems", [[sample.as_uri()], ""]] in stand_in_calls(), "Alt+Enter shows the file in Files")
        check(not window.is_visible(), "and closes the palette")

        app.activate()
        pump(600)
        state["window"] = app.props.active_window
        ask("palette-preview-sample", 1800)
        select(lambda r: r.path == str(sample))
        check(key(Gdk.KEY_y, Gdk.ModifierType.CONTROL_MASK) is True, "Ctrl+Y is taken on a file")
        pump(800)
        check(["ShowFile", [sample.as_uri(), "", False]] in stand_in_calls(), "Ctrl+Y opens it in Quick Look")

    def wait_for_window():
        state["window"] = app.props.active_window
        if state["window"] is None:
            return GLib.SOURCE_CONTINUE
        GLib.timeout_add(600, script_body)
        return GLib.SOURCE_REMOVE

    GLib.timeout_add(100, wait_for_window)
    GLib.timeout_add_seconds(120, app.quit)
    try:
        app.run([])
    finally:
        service.terminate()
        stand_ins.terminate()


if __name__ == "__main__":
    if "--shots" in sys.argv:
        os.environ["PALETTE_SHOTS"] = str(Path(sys.argv[sys.argv.index("--shots") + 1]).resolve())
    sys.exit(sandbox_display.run(__file__, inner, "Palette window"))
