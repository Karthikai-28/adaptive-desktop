#!/usr/bin/env python3
"""Adaptive Settings ▸ Modes on a virtual display (scripts/sandbox_display.py).

A stand-in shell answers org.adaptive.Shell.Modes() the way the real one does:
it runs shell/.../modesModel.js over the sandbox's modes.json on every call. The
real Settings window then shows the five modes, and its own widgets are changed:
a dropdown, a switch, Reset. What lands in modes.json is what the shell would
read at the next switch. With no shell answering, the page says so.

    ADAPTIVE_SETTINGS_MODES_SHOT=FILE.png verify-settings-modes.py   (keeps a picture)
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

MODEL = REPO / "shell" / "adaptive-shell@local" / "modesModel.js"

STAND_IN = r'''
import json, subprocess, sys
from pathlib import Path
from gi.repository import Gio, GLib
model, config = sys.argv[1], Path(sys.argv[2])
XML = """<node><interface name="org.adaptive.Shell"><method name="Modes"><arg type="s" direction="out"/></method></interface></node>"""
JS = """const M = require(process.argv[1]); let c = null; try { c = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8')); } catch (e) {}
console.log(JSON.stringify({ active: null, hud: false, modes: M.normalize(c).map(m => ({ id: m.id, name: m.name, key: m.key,
  summary: m.summary, minutes: m.minutes, endBeforeMeeting: m.endBeforeMeeting, levers: m.levers, actions: m.actions })) }));"""
def call(conn, sender, path, iface, method, params, invocation):
    out = subprocess.run(["node", "-e", JS, model, str(config)], capture_output=True, text=True).stdout
    invocation.return_value(GLib.Variant("(s)", (out.strip(),)))
def acquired(conn, name):
    conn.register_object("/org/adaptive/Shell", Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0], call, None, None)
    print("ready", flush=True)
Gio.bus_own_name(Gio.BusType.SESSION, "org.gnome.Shell", Gio.BusNameOwnerFlags.NONE, acquired, None, None)
GLib.MainLoop().run()
'''


def inner(sandbox, check):
    import gi
    gi.require_version("Gtk", "4.0")
    from gi.repository import GLib, Gtk

    config = Path(os.environ["HOME"]) / ".config" / "adaptive-desktop" / "modes.json"
    shot = os.environ.get("ADAPTIVE_SETTINGS_MODES_SHOT")

    sys.path.insert(0, str(REPO / "apps" / "adaptive-settings"))
    import main as S  # noqa: E402

    def pump(seconds):
        end = time.monotonic() + seconds
        ctx = GLib.MainContext.default()
        while time.monotonic() < end:
            ctx.iteration(False)
            time.sleep(0.01)

    def walk(widget):
        yield widget
        child = widget.get_first_child()
        while child is not None:
            yield from walk(child)
            child = child.get_next_sibling()

    app = Gtk.Application(application_id="com.karthi.AdaptiveSettingsCheck")
    app.register(None)

    def open_window():
        window = S.SettingsWindow(app)
        window.show_section("modes")
        window.present()
        pump(1.5)
        return window

    # No shell answering first.
    window = open_window()
    texts = [w.get_text() for w in walk(window) if isinstance(w, Gtk.Label)]
    check("Modes need the Adaptive shell" in texts, "settings modes: with no shell answering, the page says so")
    window.destroy()

    stand_in = subprocess.Popen([sys.executable, "-c", STAND_IN, str(MODEL), str(config)], stdout=subprocess.PIPE, text=True)
    try:
        check(stand_in.stdout.readline().strip() == "ready", "settings modes: the stand-in shell is on the bus")
        window = open_window()
        cards = [c for c in window._modes_cards if hasattr(c, "mode")]
        check([c.mode["id"] for c in cards] == ["deep-work", "dev", "meeting", "present", "play"],
              "settings modes: the five modes, as the shell has them")
        deep = cards[0]
        subtitle = deep.subtitle.get_text()
        check(subtitle.startswith("Notifications held · HUD hidden") and "90 min, ends before a meeting" in subtitle,
              f"settings modes: each mode says what it does ({subtitle})")
        if shot:
            pump(0.5)
            subprocess.run(["import", "-window", "root", shot], check=False)

        switches = [w for w in walk(deep) if isinstance(w, Gtk.Switch)]
        drops = [w for w in walk(deep) if isinstance(w, Gtk.DropDown)]
        # Switches in order: ends before meeting, awake, dock, private, parked project.
        check(len(switches) == 5 and len(drops) == 4, f"settings modes: a card has its four choices and five switches "
                                                       f"({len(drops)}, {len(switches)})")
        switches[1].set_active(True)          # keep the screen awake
        pump(0.3)
        saved = json.loads(config.read_text())
        entry = saved["modes"][0]
        check(entry["id"] == "deep-work" and entry["levers"] == {"dnd": True, "hud": False, "awake": True}
              and entry["minutes"] == 90 and entry["actions"] == ["resume-project"],
              "settings modes: a switch writes the whole mode to modes.json")
        drops[2].set_selected(1)              # power: performance
        drops[0].set_selected(0)              # length: until you end it
        pump(0.3)
        entry = json.loads(config.read_text())["modes"][0]
        check(entry["levers"].get("power") == "performance" and entry["minutes"] == 0 and entry["levers"].get("awake") is True,
              "settings modes: each change builds on the last")
        check(not switches[0].get_sensitive(), "settings modes: with no length, ending before a meeting cannot be chosen")
        check("performance" in deep.subtitle.get_text() and "Until you end it" in deep.subtitle.get_text(),
              f"settings modes: the card's description follows ({deep.subtitle.get_text()})")
        out = subprocess.run(["node", "-e", "const M = require(process.argv[1]); const c = JSON.parse(require('fs').readFileSync(process.argv[2]));"
                              "const m = M.find(M.normalize(c), 'deep-work'); console.log(JSON.stringify([m.minutes, m.levers]));",
                              str(MODEL), str(config)], capture_output=True, text=True).stdout
        check(json.loads(out) == [0, {"dnd": True, "hud": False, "awake": True, "power": "performance"}],
              "settings modes: the shell's own model reads the file as Settings meant it")

        window._mode_reset("deep-work")
        pump(0.5)
        check(json.loads(config.read_text())["modes"] == [], "settings modes: Reset this mode removes its edits")
        cards = [c for c in window._modes_cards if hasattr(c, "mode")]
        check(len(cards) == 5 and "90 min" in cards[0].subtitle.get_text(), "settings modes: the page is rebuilt as shipped")
        window.destroy()
    finally:
        stand_in.terminate()
        stand_in.wait(timeout=5)


if __name__ == "__main__":
    sys.exit(sandbox_display.run(__file__, inner, "Settings ▸ Modes"))
