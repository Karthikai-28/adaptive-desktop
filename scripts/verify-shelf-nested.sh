#!/usr/bin/env bash
# Sourced only inside verify-shell-nested.sh's isolated desktop:
#   scripts/verify-shell-nested.sh --extra scripts/verify-shelf-nested.sh
#
# The shell's half of the Shelf (shell/adaptive-shell@local/shelfDrop.js): a
# drag from another app that reaches the island asks the Shelf to open under
# it, once, and the drag's end is said too. A stand-in Shelf on the sandbox bus
# writes down what it is asked. The drag itself is fed to the shell's drag
# monitors the way Main.xdndHandler feeds them (a real drag across apps is a
# live check on X11). With no Shelf there nothing is called.

if [ "$(probe "return typeof imports !== 'undefined' && !!imports.ui && !!imports.ui.dnd")" != true ]; then
    echo "SKIP shelf drop: this GNOME's probe cannot reach imports.ui.dnd"
else
    SHELF_LOG="$SANDBOX/shelf-calls.log"
    : >"$SHELF_LOG"
    cat >"$SANDBOX/shelf-standin.py" <<'PY'
import json, sys
from gi.repository import Gio, GLib
log = open(sys.argv[1], "a", buffering=1)
XML = ('<node><interface name="org.adaptive.Shelf">'
       '<method name="ShowForDrag"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>'
       '<method name="DragEnd"/></interface></node>')
bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
def answer(_c, _s, _p, _i, method, params, invocation):
    log.write(json.dumps([method, list(params.unpack())]) + "\n")
    invocation.return_value(None)
bus.register_object("/org/adaptive/Shelf", Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0], answer, None, None)
Gio.bus_own_name_on_connection(bus, "org.adaptive.Shelf", Gio.BusNameOwnerFlags.NONE, None, None)
GLib.MainLoop().run()
PY
    # Started here, not by D-Bus activation: the sandbox's bus reads service files
    # from the real home folder, not the sandbox's. A running Shelf counts as there.
    python3 "$SANDBOX/shelf-standin.py" "$SHELF_LOG" >/dev/null 2>&1 &
    STANDIN_PID=$!
    wait_for 10 gdbus call --session -d org.freedesktop.DBus -o /org/freedesktop/DBus \
        -m org.freedesktop.DBus.GetNameOwner org.adaptive.Shelf

    ANCHOR="$(probe "const a = Main.panel.statusArea.dateMenu.container; const [x, y] = a.get_transformed_position(); const [w, h] = a.get_transformed_size(); return JSON.stringify([Math.round(x + w / 2), Math.round(y + h)]);" | tr -d '"')"
    # drag_at <dx from the island's centre> <dy from its bottom>: one motion of a drag
    # from another app, through every drag monitor, as Main.xdndHandler does it.
    drag_at() {
        probe "const DND = imports.ui.dnd; const [cx, b] = $ANCHOR; const e = { x: cx + ($1), y: b + ($2), source: Main.xdndHandler, dragActor: null, targetActor: null }; for (const m of DND.dragMonitors.slice()) if (m.dragMotion) m.dragMotion(e); return true;" >/dev/null
    }
    begin_drag() { probe "Main.xdndHandler.emit('drag-begin', 0); return true;" >/dev/null; sleep 0.6; }
    end_drag() { probe "Main.xdndHandler.emit('drag-end'); return true;" >/dev/null; sleep 0.6; }
    calls() { grep -c "\"$1\"" "$SHELF_LOG"; }

    begin_drag
    drag_at 600 -5
    drag_at 0 200
    sleep 1
    [ "$(calls ShowForDrag)" = 0 ]; check $? "shelf drop: a drag away from the island does not open the Shelf"
    drag_at 40 -8
    wait_for 8 grep -q ShowForDrag "$SHELF_LOG"
    check $? "shelf drop: a drag reaching the island opens the Shelf"
    expected="[\"ShowForDrag\", $(echo "$ANCHOR" | sed 's/,/, /')]"
    [ "$(grep ShowForDrag "$SHELF_LOG" | head -1)" = "$expected" ]
    check $? "shelf drop: under the island's bottom centre ($(head -1 "$SHELF_LOG") vs $expected)"
    drag_at 0 -4
    drag_at -30 -2
    sleep 0.5
    [ "$(calls ShowForDrag)" = 1 ]; check $? "shelf drop: asked once per drag, not on every motion"
    end_drag
    wait_for 5 grep -q DragEnd "$SHELF_LOG"
    check $? "shelf drop: the drag's end is said"
    end_drag
    [ "$(calls DragEnd)" = 1 ]; check $? "shelf drop: an end with nothing asked says nothing"

    begin_drag
    drag_at 0 -4
    wait_for 5 sh -c "[ \"\$(grep -c ShowForDrag '$SHELF_LOG')\" = 2 ]"
    check $? "shelf drop: the next drag opens it again"
    end_drag

    kill "$STANDIN_PID" 2>/dev/null
    wait "$STANDIN_PID" 2>/dev/null
    before="$(calls ShowForDrag)"
    begin_drag
    drag_at 0 -4
    sleep 1
    end_drag
    [ "$(calls ShowForDrag)" = "$before" ]; check $? "shelf drop: with no Shelf there, nothing is called"
fi
