// The Shelf (apps/adaptive-shelf) opens under the island while a file is
// dragged up to it.
//
// GNOME 42's shell cannot take a drop from another app itself (see
// shellDockDnd.js), so the Shelf is a window of its own. Main.xdndHandler
// reports a drag from another app moving over the shell's chrome; when it
// reaches the island (the clock in the middle of the top bar) the Shelf is
// asked to open under it, and when the drag leaves the chrome or ends, that is
// said too. The Shelf then hides itself again unless something was dropped on
// it or the pointer is over it. Nothing here starts the Shelf unless a drag
// reaches the island; with the Shelf not installed, nothing happens at all.
'use strict';

const { Gio, GLib } = imports.gi;
const Main = imports.ui.main;
const DND = imports.ui.dnd;

const BUS_NAME = 'org.adaptive.Shelf';
const OBJECT_PATH = '/org/adaptive/Shelf';
const INTERFACE = 'org.adaptive.Shelf';

// How far either side of the island's centre a drag counts as over it.
var REACH = 220;

// Pure: is a drag at (x, y) over the island whose bottom centre is anchor?
function overIsland(x, y, anchor, reach = REACH) {
    if (!anchor)
        return false;
    const [cx, bottom] = anchor;
    return y <= bottom && Math.abs(x - cx) <= reach;
}

var ShelfDrop = class ShelfDrop {
    constructor() {
        this._monitor = null;
        this._ids = [];
        this._asked = false;
        this._available = false;
    }

    attach() {
        if (!Main.xdndHandler)
            return;
        this._monitor = { dragMotion: event => this._motion(event) };
        DND.addDragMonitor(this._monitor);
        // Whether the Shelf is there is asked again at every drag, so one
        // installed later works without restarting the shell.
        this._ids.push(Main.xdndHandler.connect('drag-begin', () => this._checkAvailable()));
        this._ids.push(Main.xdndHandler.connect('drag-end', () => this._end()));
        this._checkAvailable();
    }

    detach() {
        if (this._monitor) {
            DND.removeDragMonitor(this._monitor);
            this._monitor = null;
        }
        for (const id of this._ids)
            Main.xdndHandler.disconnect(id);
        this._ids = [];
        this._asked = false;
    }

    // The island's bottom centre on the stage: the clock button it lives in.
    anchor() {
        const dateMenu = Main.panel && Main.panel.statusArea.dateMenu;
        const actor = dateMenu ? dateMenu.container || dateMenu : null;
        if (!actor || !actor.get_stage())
            return null;
        const [x, y] = actor.get_transformed_position();
        const [width, height] = actor.get_transformed_size();
        return [Math.round(x + width / 2), Math.round(y + height)];
    }

    _motion(event) {
        if (event.source === Main.xdndHandler && !this._asked && this._available) {
            const anchor = this.anchor();
            if (overIsland(event.x, event.y, anchor)) {
                this._asked = true;
                this._call('ShowForDrag', new GLib.Variant('(ii)', anchor));
            }
        }
        return DND.DragMotionResult.CONTINUE;
    }

    _end() {
        if (!this._asked)
            return;
        this._asked = false;
        this._call('DragEnd', null);
    }

    _call(method, parameters) {
        Gio.DBus.session.call(BUS_NAME, OBJECT_PATH, INTERFACE, method, parameters, null,
            Gio.DBusCallFlags.NONE, 5000, null, (connection, result) => {
                try {
                    connection.call_finish(result);
                } catch (e) {
                    log(`[Adaptive Shell] Shelf ${method}: ${e.message}`);
                }
            });
    }

    // Available: running now, or startable by D-Bus from its service file.
    _checkAvailable() {
        const bus = Gio.DBus.session;
        bus.call('org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus',
            'NameHasOwner', new GLib.Variant('(s)', [BUS_NAME]), new GLib.VariantType('(b)'),
            Gio.DBusCallFlags.NONE, 2000, null, (connection, result) => {
                let running = false;
                try {
                    [running] = connection.call_finish(result).deepUnpack();
                } catch (e) {
                    running = false;
                }
                if (running) {
                    this._available = true;
                    return;
                }
                bus.call('org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus',
                    'ListActivatableNames', null, new GLib.VariantType('(as)'), Gio.DBusCallFlags.NONE,
                    2000, null, (c, r) => {
                        try {
                            const [names] = c.call_finish(r).deepUnpack();
                            this._available = names.includes(BUS_NAME);
                        } catch (e) {
                            this._available = false;
                        }
                    });
            });
    }
};
