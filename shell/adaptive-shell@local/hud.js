// The HUD (Super+Alt+D; on in Dev mode): four lines at the top right while you
// code - load, git, the last check you ran, the tightest AI limit.
//
// It takes no input: the pointer goes straight through to the window under it,
// and it hides itself over a full-screen window (a game, a video). Load is read
// every second and the rest every ten, and only while it is shown; hidden, it
// costs nothing but a file monitor on the terminal hook's record, which also
// sends a failed check to the island. What the lines say is hudModel.js.
'use strict';

const { Clutter, Gio, GLib, St } = imports.gi;
const Main = imports.ui.main;
const ExtensionUtils = imports.misc.extensionUtils;
const Me = ExtensionUtils.getCurrentExtension();
const Model = Me.imports.hudModel.HudModel;
const Quota = Me.imports.islandQuota;
const Compat = Me.imports.compat;

const MARGIN = 12;
const SLOW_EVERY_S = 10;

function _runtimeFile() {
    return GLib.build_filenamev([GLib.get_user_runtime_dir(), 'adaptive-last-check.json']);
}

function _stateFile() {
    return GLib.build_filenamev([GLib.get_user_state_dir(), 'adaptive-desktop', 'hud.json']);
}

function _read(path) {
    try {
        const [ok, bytes] = GLib.file_get_contents(path);
        return ok ? new TextDecoder().decode(bytes) : null;
    } catch (e) {
        return null;
    }
}

var Hud = class Hud {
    // options:
    //   project   () => the project indicator ({ _project, _git }) or null
    //   backend   () => the island's backend (quota, emitEvent) or null
    //   override  (lever, value) => a mode's say over the HUD was changed by hand
    constructor(options = {}) {
        this._options = options;
        this._actor = null;
        this._lines = {};
        this._telemetry = null;
        this._slowTimer = 0;
        this._modeWants = null;
        this._userVisible = false;
        this._startedAt = Date.now() / 1000;
        this._lastFailureShown = 0;
        this._check = null;
        this._monitor = null;
        try {
            const saved = JSON.parse(_read(_stateFile()) || '{}');
            this._userVisible = saved.visible === true;
        } catch (e) {}
    }

    enable() {
        this._watchChecks();
        this._sync();
    }

    destroy() {
        this._hide();
        if (this._monitor) {
            this._monitor.cancel();
            this._monitor = null;
        }
    }

    isVisible() {
        return this._actor !== null;
    }

    // From modes.js: true / false while a mode has a say, null to give it back.
    setModeWants(wants) {
        this._modeWants = wants === null || wants === undefined ? null : !!wants;
        this._sync();
    }

    // Super+Alt+D. During a mode that has a say, the change is yours until it ends.
    toggle() {
        const next = !this._wanted();
        if (this._modeWants !== null) {
            this._modeWants = next;
            if (this._options.override)
                this._options.override('hud', next);
        } else {
            this._userVisible = next;
            this._save();
        }
        this._sync();
        return next;
    }

    _wanted() {
        return this._modeWants !== null ? this._modeWants : this._userVisible;
    }

    _sync() {
        if (this._wanted())
            this._show();
        else
            this._hide();
    }

    _save() {
        try {
            GLib.mkdir_with_parents(GLib.path_get_dirname(_stateFile()), 0o700);
            GLib.file_set_contents(_stateFile(), JSON.stringify({ visible: this._userVisible }));
        } catch (e) {
            logError(e, '[Adaptive HUD] saving');
        }
    }

    // ------------------------------------------------------------- showing

    _show() {
        if (this._actor)
            return;
        const monitor = Main.layoutManager.primaryMonitor;
        if (!monitor)
            return;
        this._actor = new St.BoxLayout({ style_class: 'adaptive-hud', vertical: true, reactive: false, can_focus: false });
        for (const name of ['load', 'git', 'check', 'limit']) {
            const label = new St.Label({ style_class: 'adaptive-hud-line', text: '' });
            label.clutter_text.ellipsize = 3;   // Pango.EllipsizeMode.END
            this._lines[name] = label;
            this._actor.add_child(label);
        }
        // No input region: clicks and scrolls reach the window under it.
        Main.layoutManager.addChrome(this._actor,
            Compat.chromeParams({ affectsInputRegion: false, affectsStruts: false, trackFullscreen: true }));
        this._actor.connect('notify::width', () => this._place());
        this._place();

        const Telemetry = Me.imports.telemetry.Telemetry;
        try {
            this._telemetry = new Telemetry();
            this._telemetry.setDetailed(false);
            this._telemetry.connect(snapshot => this._setLine('load', { text: Model.loadLine(snapshot), level: 'normal' }));
            this._telemetry.start();
        } catch (e) {
            logError(e, '[Adaptive HUD] telemetry');
            this._telemetry = null;
        }
        this._setLine('load', { text: Model.loadLine(null), level: 'muted' });
        this._readCheck();
        this._slow();
        this._slowTimer = GLib.timeout_add_seconds(GLib.PRIORITY_LOW, SLOW_EVERY_S, () => {
            this._slow();
            return GLib.SOURCE_CONTINUE;
        });
    }

    _hide() {
        if (this._slowTimer) {
            GLib.source_remove(this._slowTimer);
            this._slowTimer = 0;
        }
        if (this._telemetry) {
            this._telemetry.destroy();
            this._telemetry = null;
        }
        if (this._actor) {
            Main.layoutManager.removeChrome(this._actor);
            this._actor.destroy();
            this._actor = null;
            this._lines = {};
        }
    }

    _place() {
        if (!this._actor)
            return;
        const monitor = Main.layoutManager.primaryMonitor;
        if (!monitor)
            return;
        const top = monitor.y + (Main.panel && Main.panel.height ? Main.panel.height : 0) + MARGIN;
        this._actor.set_position(Math.round(monitor.x + monitor.width - this._actor.width - MARGIN), Math.round(top));
    }

    _setLine(name, line) {
        const label = this._lines[name];
        if (!label)
            return;
        label.text = line.text;
        for (const level of ['muted', 'ok', 'caution', 'critical', 'normal'])
            label.remove_style_class_name(level);
        label.add_style_class_name(line.level || 'normal');
    }

    _slow() {
        const indicator = this._options.project ? this._options.project() : null;
        this._setLine('git', Model.gitLine(indicator ? indicator._project : null, indicator ? indicator._git : null));
        this._setLine('check', Model.checkLine(this._check, Date.now() / 1000));
        const backend = this._options.backend ? this._options.backend() : null;
        let described = null;
        try {
            if (backend && backend.quota)
                described = Quota.describeUsage(backend.quota.getData(), Date.now() / 1000);
        } catch (e) {}
        this._setLine('limit', Model.limitLine(described));
    }

    // -------------------------------------------------------------- checks

    _watchChecks() {
        if (this._monitor)
            return;
        try {
            this._monitor = Gio.File.new_for_path(_runtimeFile()).monitor_file(Gio.FileMonitorFlags.NONE, null);
            this._monitor.connect('changed', (_m, _file, _other, event) => {
                if (event === Gio.FileMonitorEvent.CHANGES_DONE_HINT || event === Gio.FileMonitorEvent.CREATED ||
                    event === Gio.FileMonitorEvent.MOVED_IN || event === Gio.FileMonitorEvent.RENAMED)
                    this._readCheck(true);
            });
        } catch (e) {
            logError(e, '[Adaptive HUD] watching checks');
        }
        this._readCheck();
    }

    _readCheck(announce = false) {
        const check = Model.parseCheck(_read(_runtimeFile()));
        this._check = check;
        if (this._lines.check)
            this._setLine('check', Model.checkLine(check, Date.now() / 1000));
        if (announce && Model.isNewFailure(check, this._lastFailureShown, this._startedAt)) {
            this._lastFailureShown = check.at;
            const backend = this._options.backend ? this._options.backend() : null;
            if (backend && backend.emitEvent) {
                backend.emitEvent('CHECK_FAILED', {
                    provider: 'checks', priority: 2, dwellMs: 6000,
                    title: 'Check failed', icon: '✗',
                    message: `${Model.commandName(check.command)} failed (exit ${check.code})`,
                    data: { at: check.at },
                });
            }
        }
    }
};
