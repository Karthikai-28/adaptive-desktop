// Glance: the day at a glance, in the island.
//
// One panel of cards: what is next on the calendar, what is playing, the
// weather, the AI plan limits, this computer's load, and how the Agent Office
// and the phone are doing - read from what already exists: the island's
// providers (media, quota) and Mario's hub (tools/glance_info.py). Nothing runs
// while it is closed.
//
// Two ways in. A hover over the idle island opens it hanging from the island,
// without taking the keyboard, and moving the pointer away closes it
// (islandUI.js decides when). Super+I opens it to keep: Escape, Super+I again,
// or a click outside closes it. Its tab strip (Glance, Shelf, Timer, Media) is
// the same one the island's own cards carry.
//
// What each card says is glanceModel.js (pure, checked under Node); this file
// only draws it and wires the clicks.
'use strict';

const { Clutter, Gio, GLib, Pango, St, Shell } = imports.gi;
const Main = imports.ui.main;
const ExtensionUtils = imports.misc.extensionUtils;
const Me = ExtensionUtils.getCurrentExtension();
const Model = Me.imports.glanceModel.GlanceModel;
const Quota = Me.imports.islandQuota;
const AdaptivePaths = Me.imports.adaptivePaths;
const Compat = Me.imports.compat;
const Glass = Me.imports.windowGlass;

// The panel's widest; on a narrower monitor it takes the monitor less a margin.
var WIDTH = 880;
const MARGIN = 8;
// The hub's day is read again this often while Glance is open; the island's
// own providers (media, limits) are redrawn more often, as they are in memory.
const INFO_EVERY_S = 20;
const LIVE_EVERY_MS = 2000;
const TAB_ICONS = {
    glance: 'view-grid-symbolic',
    shelf: 'view-dual-symbolic',
    timer: 'alarm-symbolic',
    media: 'audio-x-generic-symbolic',
};

var Glance = class Glance {
    // backend: () => the island's DynamicIslandBackend (or null)
    // island: () => the IslandUI (or null), for the Timer and Media tabs
    constructor(options = {}) {
        this._backend = options.backend || (() => null);
        this._island = options.island || (() => null);
        this._backdrop = null;
        this._hover = false;
        this._onLeave = null;
        this._panel = null;
        this._grab = null;
        this._info = null;
        this._proc = null;
        this._infoTimer = 0;
        this._liveTimer = 0;
        this._cards = {};
        this._shelfCount = null;
    }

    isOpen() {
        return this._panel !== null;
    }

    // Open from a hover: hanging from the island, closed by the island.
    isHoverOpen() {
        return this.isOpen() && this._hover;
    }

    getPanel() {
        return this._panel;
    }

    // Super+I. Over a hover-opened Glance it keeps it open instead (with the keyboard).
    toggle() {
        if (this.isOpen() && !this._hover) {
            this.close();
            return;
        }
        this.close();
        this.open();
    }

    // hover: true opens it without a modal grab; onLeave is called when the
    // pointer leaves the panel (the island then decides whether to close it).
    open(options = {}) {
        if (this.isOpen())
            return;
        const monitor = Main.layoutManager.primaryMonitor;
        if (!monitor)
            return;
        if (options.hover) {
            this._openHover(monitor, options.onLeave || null);
            return;
        }

        this._backdrop = new St.Widget({
            style_class: 'adaptive-glance-backdrop',
            reactive: true, can_focus: true,
            x: monitor.x, y: monitor.y, width: monitor.width, height: monitor.height,
        });
        this._width = Math.min(WIDTH, monitor.width - 2 * MARGIN);
        this._panel = new St.BoxLayout({ style_class: 'adaptive-glance', vertical: true, reactive: true, width: this._width });
        this._backdrop.add_child(this._panel);
        this._build();

        Main.layoutManager.addTopChrome(this._backdrop);
        this._place(monitor);
        this._grab = Main.pushModal(this._backdrop, { actionMode: Shell.ActionMode.POPUP });
        if (this._grab && !Compat.grabHoldsSeat(this._grab)) {
            // Another modal (a menu, the overview) holds the pointer: do not open over it.
            this.close();
            return;
        }
        // Only a press outside the panel is the backdrop's. One inside goes on: GNOME 48+
        // St.Buttons click through a gesture, which a press stopped on its way loses.
        this._backdrop.connect('button-press-event', (_actor, event) => {
            if (this._pressInside(event))
                return Clutter.EVENT_PROPAGATE;
            this.close();
            return Clutter.EVENT_STOP;
        });
        this._backdrop.connect('key-press-event', (_actor, event) => {
            if (event.get_key_symbol() === Clutter.KEY_Escape) {
                this.close();
                return Clutter.EVENT_STOP;
            }
            return Clutter.EVENT_PROPAGATE;
        });
        this._backdrop.grab_key_focus();
        this._start();
    }

    // Was a press on the panel? Asked by where it landed, which every GNOME
    // answers the same way; the actor under it is a second opinion
    // (GNOME 45+ moved it to global.stage.get_event_actor, and on 50 the old
    // event.get_source no longer names the panel's children).
    _pressInside(event) {
        if (!this._panel)
            return false;
        const [x, y] = event.get_coords();
        const [px, py] = this._panel.get_transformed_position();
        const [pw, ph] = this._panel.get_transformed_size();
        if (x >= px && x < px + pw && y >= py && y < py + ph)
            return true;
        const actor = Compat.eventActor(event);
        return !!actor && this._panel.contains(actor);
    }

    _openHover(monitor, onLeave) {
        this._hover = true;
        this._onLeave = onLeave;
        this._width = Math.min(WIDTH, monitor.width - 2 * MARGIN);
        this._panel = new St.BoxLayout({ style_class: 'adaptive-glance hover', vertical: true, reactive: true,
            track_hover: true, width: this._width });
        this._build();
        Main.layoutManager.addTopChrome(this._panel);
        this._place(monitor);
        this._panel.connect('leave-event', () => {
            if (this._onLeave)
                this._onLeave();
            return Clutter.EVENT_PROPAGATE;
        });
        this._start();
    }

    // What runs while it is open, whichever way it opened.
    _start() {
        this._renderLive();
        this._renderInfo();
        this._fetchInfo();
        this._fetchShelfCount();
        this._infoTimer = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, INFO_EVERY_S, () => {
            this._fetchInfo();
            this._fetchShelfCount();
            return GLib.SOURCE_CONTINUE;
        });
        this._liveTimer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, LIVE_EVERY_MS, () => {
            this._renderLive();
            return GLib.SOURCE_CONTINUE;
        });
    }

    close() {
        for (const id of [this._infoTimer, this._liveTimer]) {
            if (id)
                GLib.source_remove(id);
        }
        this._infoTimer = 0;
        this._liveTimer = 0;
        if (this._proc) {
            this._proc.force_exit();
            this._proc = null;
        }
        if (this._grab) {
            Main.popModal(this._grab);
            this._grab = null;
        }
        const top = this._backdrop || this._panel;
        if (top) {
            Main.layoutManager.removeChrome(top);
            top.destroy();
        }
        this._backdrop = null;
        this._panel = null;
        this._hover = false;
        this._onLeave = null;
        this._cards = {};
    }

    destroy() {
        this.close();
    }

    // Under the island: centred on the clock, just below the top bar.
    _place(monitor) {
        const dateMenu = Main.panel.statusArea.dateMenu;
        const anchor = dateMenu ? dateMenu.container || dateMenu : null;
        let cx = monitor.x + monitor.width / 2;
        let bottom = monitor.y + Main.panel.height;
        if (anchor && anchor.get_stage()) {
            const [x, y] = anchor.get_transformed_position();
            const [w, h] = anchor.get_transformed_size();
            cx = x + w / 2;
            bottom = y + h;
        }
        const width = this._width;
        const left = Math.max(monitor.x + MARGIN, Math.min(cx - width / 2, monitor.x + monitor.width - width - MARGIN));
        // In the backdrop the panel is placed within the monitor; on its own, on the stage.
        const [ox, oy] = this._backdrop ? [monitor.x, monitor.y] : [0, 0];
        this._panel.set_position(Math.round(left - ox), Math.round(bottom - oy + 8));
    }

    // ------------------------------------------------------------- build

    _build() {
        const header = new St.BoxLayout({ style_class: 'adaptive-glance-header' });
        const title = new St.Label({ text: 'Glance', style_class: 'adaptive-glance-title', y_align: Clutter.ActorAlign.CENTER });
        header.add_child(title);
        // The mode on, if any: 'Deep Work · 42 min left'.
        this._modeChip = new St.Label({ style_class: 'adaptive-glance-mode', y_align: Clutter.ActorAlign.CENTER, visible: false });
        header.add_child(this._modeChip);
        header.add_child(new St.Widget({ x_expand: true }));
        this._date = new St.Label({ style_class: 'adaptive-glance-date', y_align: Clutter.ActorAlign.CENTER });
        header.add_child(this._date);
        // Home is the full board (Super+H); Glance is the look at it.
        const home = new St.Button({ style_class: 'adaptive-glance-home', can_focus: true, accessible_name: 'Open Home',
            child: new St.Icon({ icon_name: 'go-home-symbolic', style_class: 'adaptive-glance-home-icon' }) });
        home.connect('clicked', () => {
            this.close();
            this._home(null);
        });
        header.add_child(home);
        this._panel.add_child(header);

        // Every card in a row is as wide as the others, whatever it holds.
        const top = new St.BoxLayout({ style_class: 'adaptive-glance-row' });
        const bottom = new St.BoxLayout({ style_class: 'adaptive-glance-row' });
        top.layout_manager.homogeneous = true;
        bottom.layout_manager.homogeneous = true;
        this._panel.add_child(top);
        this._panel.add_child(bottom);

        this._cards.next = this._card(top, 'x-office-calendar-symbolic', 'Next up', () => this._home('calendar'));
        this._cards.media = this._card(top, 'audio-x-generic-symbolic', 'Now playing', null);
        this._cards.weather = this._card(top, 'weather-few-clouds-symbolic', 'Weather', () => this._home(null));
        this._cards.limits = this._card(bottom, 'starred-symbolic', 'AI limits', null);
        this._cards.system = this._card(bottom, 'utilities-system-monitor-symbolic', 'This computer', () => this._openStatus('adaptive-system'));
        this._cards.office = this._card(bottom, 'system-users-symbolic', 'Agent Office', () => this._openOffice());

        // The island's tabs; Glance is the page on screen.
        const footer = new St.BoxLayout({ style_class: 'adaptive-glance-footer', x_align: Clutter.ActorAlign.CENTER });
        const actions = {
            glance: () => {},
            shelf: () => toggleShelf(),
            timer: () => this._islandCard('timer'),
            media: () => this._islandCard('media'),
        };
        for (const tab of Model.tabs('glance', this._shelfCount)) {
            const button = this._footerButton(footer, TAB_ICONS[tab.id], tab.label, actions[tab.id], tab.id !== 'glance');
            if (tab.active)
                button.add_style_class_name('active');
            if (tab.id === 'shelf')
                this._shelfButton = button;
        }
        this._panel.add_child(footer);

        // The island's glass: the wallpaper picture, lined up with the screen.
        if (Glass.Surfaces)
            Glass.Surfaces.add(this._panel);    // forgotten when the panel is destroyed
    }

    // The island's own card for a tab (Timer, Media), in place of Glance.
    _islandCard(feature) {
        const island = this._island();
        if (island && island.showTab)
            island.showTab(feature);
    }

    // A card: a header (icon, title) and a body that render*() fills. With
    // onClick the whole card is a button.
    _card(row, iconName, title, onClick) {
        const box = new St.BoxLayout({ vertical: true, x_expand: true });
        const head = new St.BoxLayout({ style_class: 'adaptive-glance-card-head' });
        head.add_child(new St.Icon({ icon_name: iconName, style_class: 'adaptive-glance-card-icon' }));
        head.add_child(new St.Label({ text: title, style_class: 'adaptive-glance-card-title', y_align: Clutter.ActorAlign.CENTER }));
        box.add_child(head);
        const body = new St.BoxLayout({ vertical: true, style_class: 'adaptive-glance-card-body' });
        box.add_child(body);
        let card;
        if (onClick) {
            card = new St.Button({ style_class: 'adaptive-glance-card clickable', x_expand: true, child: box });
            card.connect('clicked', () => {
                this.close();
                onClick();
            });
        } else {
            card = new St.Bin({ style_class: 'adaptive-glance-card', x_expand: true, child: box });
        }
        row.add_child(card);
        return { card, body };
    }

    _footerButton(footer, iconName, text, onClick, closes = true) {
        const box = new St.BoxLayout({ style_class: 'adaptive-glance-footer-content' });
        box.add_child(new St.Icon({ icon_name: iconName, style_class: 'adaptive-glance-footer-icon' }));
        const label = new St.Label({ text, y_align: Clutter.ActorAlign.CENTER });
        box.add_child(label);
        const button = new St.Button({ style_class: 'adaptive-glance-footer-button', child: box, can_focus: true });
        button.connect('clicked', () => {
            if (closes)
                this.close();
            onClick();
        });
        footer.add_child(button);
        button._label = label;
        return button;
    }

    _clear(body) {
        body.destroy_all_children();
    }

    _label(text, style, parent) {
        const label = new St.Label({ text: text || '', style_class: style });
        label.clutter_text.ellipsize = Pango.EllipsizeMode.END;
        parent.add_child(label);
        return label;
    }

    // A name with a sentence under it, wrapped (a provider whose limits cannot be read).
    _note(parent, label, text) {
        parent.add_child(new St.Label({ text: label, style_class: 'adaptive-glance-bar-label' }));
        const note = new St.Label({ text: text || '', style_class: 'adaptive-glance-sub' });
        note.clutter_text.line_wrap = true;
        note.clutter_text.ellipsize = Pango.EllipsizeMode.NONE;
        parent.add_child(note);
    }

    // A name and its figure on one line, the bar the card's full width under them.
    _bar(parent, label, pct, text, level) {
        const row = new St.BoxLayout({ style_class: 'adaptive-glance-bar-row', vertical: true });
        const line = new St.BoxLayout();
        line.add_child(new St.Label({ text: label, style_class: 'adaptive-glance-bar-label', x_expand: true, y_align: Clutter.ActorAlign.CENTER }));
        line.add_child(new St.Label({ text, style_class: 'adaptive-glance-bar-value', y_align: Clutter.ActorAlign.CENTER }));
        row.add_child(line);
        const track = new St.Widget({ style_class: 'adaptive-glance-bar', x_expand: true });
        if (pct !== null) {
            const share = Math.max(0, Math.min(100, pct)) / 100;
            const fill = new St.Widget({ style_class: `adaptive-glance-bar-fill ${level || 'normal'}` });
            track.add_child(fill);
            // The track's width is known only once laid out: the fill follows it.
            const follow = () => fill.set_width(Math.max(4, Math.round(track.width * share)));
            track.connect('notify::width', follow);
            follow();
        }
        row.add_child(track);
        parent.add_child(row);
    }

    // ------------------------------------------------------------ render

    _renderLive() {
        if (!this._panel)
            return;
        this._date.text = Model.headerDate(new Date());
        const backend = this._backend();
        const mode = Model.modeChip(backend && backend.getMode ? backend.getMode() : null, Date.now());
        this._modeChip.text = mode || '';
        this._modeChip.visible = !!mode;

        const media = Model.mediaCard(backend && backend.media ? backend.media.getCurrentTrack() : null);
        const m = this._cards.media.body;
        this._clear(m);
        this._label(media.title, media.empty ? 'adaptive-glance-muted' : 'adaptive-glance-headline', m);
        if (media.sub)
            this._label(media.sub, 'adaptive-glance-sub', m);
        if (!media.empty) {
            const controls = new St.BoxLayout({ style_class: 'adaptive-glance-media-controls' });
            const control = (icon, action, enabled) => {
                const button = new St.Button({ style_class: 'adaptive-glance-media-button', can_focus: true, reactive: enabled,
                    child: new St.Icon({ icon_name: icon, style_class: 'adaptive-glance-media-icon' }) });
                if (!enabled)
                    button.add_style_class_name('disabled');
                button.connect('clicked', () => {
                    action();
                    GLib.timeout_add(GLib.PRIORITY_DEFAULT, 300, () => {
                        this._renderLive();
                        return GLib.SOURCE_REMOVE;
                    });
                });
                controls.add_child(button);
            };
            control('media-skip-backward-symbolic', () => backend.media.previous(), media.canPrevious);
            control(media.playing ? 'media-playback-pause-symbolic' : 'media-playback-start-symbolic',
                () => backend.media.playPause(), true);
            control('media-skip-forward-symbolic', () => backend.media.next(), media.canNext);
            m.add_child(controls);
            if (media.source)
                this._label(media.source, 'adaptive-glance-muted', m);
        }

        const described = backend && backend.quota ? Quota.describeUsage(backend.quota.getData()) : [];
        const limits = Model.limitRows(described);
        const l = this._cards.limits.body;
        this._clear(l);
        if (!limits.length)
            this._label('Not read yet', 'adaptive-glance-muted', l);
        for (const row of limits) {
            if (row.note)
                this._note(l, row.label, row.text);
            else
                this._bar(l, row.label, row.pct, row.text, row.level);
        }
    }

    _renderInfo() {
        if (!this._panel)
            return;
        const info = this._info;
        const loading = info === null;

        const next = Model.nextCard(loading ? { hub: true, next: null, all_day: 0 } : info);
        const n = this._cards.next.body;
        this._clear(n);
        this._label(loading ? '…' : next.title, next.empty ? 'adaptive-glance-muted-big' : 'adaptive-glance-headline', n);
        this._label(loading ? '' : next.sub, next.soon ? 'adaptive-glance-sub soon' : 'adaptive-glance-sub', n);

        const weather = Model.weatherCard(loading ? { hub: true } : info);
        const w = this._cards.weather.body;
        this._clear(w);
        this._label(loading ? '…' : weather.big, 'adaptive-glance-big', w);
        this._label(loading ? '' : weather.sub, 'adaptive-glance-sub', w);
        if (weather.place)
            this._label(weather.place, 'adaptive-glance-muted', w);

        const s = this._cards.system.body;
        this._clear(s);
        const rows = Model.systemRows(info);
        if (!rows.length)
            this._label(loading ? '…' : 'Mario is not running', 'adaptive-glance-muted', s);
        for (const row of rows)
            this._bar(s, row.label, row.pct, row.text, row.pct >= 90 ? 'critical' : row.pct >= 75 ? 'caution' : 'normal');

        const office = Model.officeCard(loading ? { hub: true, office: { running: true, working: 0, agents: 0 } } : info);
        const o = this._cards.office.body;
        this._clear(o);
        if (loading) {
            this._label('…', 'adaptive-glance-muted', o);
        } else {
            if (office.chips.length) {
                const chips = new St.BoxLayout({ style_class: 'adaptive-glance-chips' });
                for (const chip of office.chips)
                    chips.add_child(new St.Label({ text: chip.text, style_class: `adaptive-glance-chip ${chip.level}` }));
                o.add_child(chips);
            }
            this._label(office.line, 'adaptive-glance-sub', o);
            if (office.phone)
                this._label(office.phone, 'adaptive-glance-muted', o);
        }
    }

    // ------------------------------------------------------------- data

    _fetchInfo() {
        if (this._proc)
            return;
        try {
            const proc = Gio.Subprocess.new(['python3', `${Me.path}/tools/glance_info.py`],
                Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE);
            this._proc = proc;
            proc.communicate_utf8_async(null, null, (source, result) => {
                if (this._proc !== source)
                    return;     // closed meanwhile
                this._proc = null;
                try {
                    const [, output] = source.communicate_utf8_finish(result);
                    this._info = JSON.parse(output);
                } catch (e) {
                    this._info = { hub: false };
                }
                this._renderInfo();
            });
        } catch (e) {
            logError(e, '[Adaptive Glance] reading the day');
            this._info = { hub: false };
            this._renderInfo();
        }
    }

    // How many things are on the Shelf, without starting it.
    _fetchShelfCount() {
        Gio.DBus.session.call('org.adaptive.Shelf', '/org/adaptive/Shelf', 'org.freedesktop.DBus.Properties', 'Get',
            new GLib.Variant('(ss)', ['org.adaptive.Shelf', 'Count']), new GLib.VariantType('(v)'),
            Gio.DBusCallFlags.NO_AUTO_START, 1000, null, (connection, result) => {
                let count = null;
                try {
                    count = connection.call_finish(result).deepUnpack()[0].deepUnpack();
                } catch (e) {
                    count = null;
                }
                this._shelfCount = count;
                if (this._shelfButton && this._shelfButton._label)
                    this._shelfButton._label.text = Model.tabs('glance', count)[1].label;
            });
    }

    // ---------------------------------------------------------- actions

    _spawn(argv) {
        try {
            Gio.Subprocess.new(argv, Gio.SubprocessFlags.NONE);
        } catch (e) {
            logError(e, `[Adaptive Glance] ${argv[0]}`);
        }
    }

    _home(tab) {
        const script = `${AdaptivePaths.adaptiveDir()}/scripts/adaptive-home.sh`;
        this._spawn(tab ? [script, 'show', tab] : [script, 'show']);
    }

    _openOffice() {
        const backend = this._backend();
        if (backend && backend.tasks && backend.tasks.openOffice)
            backend.tasks.openOffice();
    }

    _openStatus(name) {
        const item = Main.panel.statusArea[name];
        if (item && item.menu)
            item.menu.open();
    }

};

// The Shelf window (apps/adaptive-shelf), started by D-Bus if it is not running.
function toggleShelf() {
    Gio.DBus.session.call('org.adaptive.Shelf', '/org/adaptive/Shelf', 'org.adaptive.Shelf', 'Toggle',
        null, null, Gio.DBusCallFlags.NONE, 5000, null, (connection, result) => {
            try {
                connection.call_finish(result);
            } catch (e) {
                log(`[Adaptive Glance] Shelf: ${e.message}`);
            }
        });
}
