// Modes: Deep Work, Dev, Meeting, Present, Play - one switch for several things.
//
// What each mode changes and how switching puts things back is modesModel.js
// (pure, scripts/verify-modes.js). This file carries it out:
//
//   dnd      GNOME's Do Not Disturb (org.gnome.desktop.notifications show-banners).
//            Saved: what it replaced is written to the state file before it is
//            changed, so a crash in the middle still knows what to put back.
//   power    a power-profiles-daemon hold (HoldProfile): the daemon drops it by
//            itself if the shell stops, and the charger rule is left alone.
//   awake    a session inhibitor (no idle, no suspend), dropped with the shell.
//   dock     the dock kept down until you reach for it.
//   private  the island hides names and figures, as while the screen is shared.
//   hud      the HUD shown or hidden (hud.js); its own switch decides otherwise.
//
// The active mode is in ~/.local/state/adaptive-desktop/mode.json: a shell
// restart picks it up again, and one whose time ran out meanwhile ends.
// Edits to the modes are ~/.config/adaptive-desktop/modes.json (Settings).
'use strict';

const { Gio, GLib } = imports.gi;
const Signals = imports.signals;
const ExtensionUtils = imports.misc.extensionUtils;
const Me = ExtensionUtils.getCurrentExtension();
const Model = Me.imports.modesModel.ModesModel;

const APP_ID = 'adaptive-shell';

function _stateDir() {
    return GLib.build_filenamev([GLib.get_user_state_dir(), 'adaptive-desktop']);
}

function _readJson(path) {
    try {
        const [ok, bytes] = GLib.file_get_contents(path);
        return ok ? JSON.parse(new TextDecoder().decode(bytes)) : null;
    } catch (e) {
        return null;
    }
}

var CONFIG_PATH = GLib.build_filenamev([GLib.get_user_config_dir(), 'adaptive-desktop', 'modes.json']);
var STATE_PATH = GLib.build_filenamev([_stateDir(), 'mode.json']);

// The next meeting's start in ms (0 for none) from Mario's hub, through Glance's
// reader (tools/glance_info.py). Called back once, also when the hub is down.
function nextMeetingFromHub(callback) {
    let done = false;
    const answer = value => {
        if (!done) {
            done = true;
            callback(value);
        }
    };
    try {
        const helper = Me.dir.get_child('tools').get_child('glance_info.py').get_path();
        const proc = Gio.Subprocess.new(['python3', helper], Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE);
        proc.communicate_utf8_async(null, null, (p, result) => {
            try {
                const [, out] = p.communicate_utf8_finish(result);
                const next = JSON.parse(out || '{}').next;
                if (!next || next.now || !Number.isFinite(next.in_min)) {
                    answer(0);
                    return;
                }
                // in_min is whole minutes from now; the start is on the minute.
                const start = new Date(Date.now() + next.in_min * 60000);
                start.setSeconds(0, 0);
                answer(start.getTime());
            } catch (e) {
                answer(0);
            }
        });
    } catch (e) {
        answer(0);
    }
}

var ModeManager = class ModeManager {
    // options:
    //   backend    () => the island's backend (setMode, setModePrivate, timers) or null
    //   dock       hidden => void
    //   hud        () => the HUD (setModeWants) or null
    //   snapshots  () => project snapshots (resume) or null
    //   nextMeeting (callback) => calls back with the next meeting's start in ms, or 0
    constructor(options = {}) {
        this._options = options;
        this._modes = Model.normalize(null);
        this._state = null;          // { mode, startedAt, endsAt, held }
        this._overrides = {};        // owned levers you changed by hand during this mode
        this._powerCookie = 0;
        this._powerProfile = null;
        this._awakeCookie = 0;
        this._endTimer = 0;
        this._tickTimer = 0;
        this._settings = null;
        try {
            this._settings = new Gio.Settings({ schema_id: 'org.gnome.desktop.notifications' });
        } catch (e) {
            logError(e, '[Adaptive Modes] notification settings');
        }
    }

    enable() {
        this._loadModes();
        const saved = _readJson(STATE_PATH);
        const what = Model.recover(saved, this._modes, Date.now());
        if (what === 'resume') {
            this._state = saved;
            this._applyOwned();
            this._armEnd();
        } else if (what === 'end') {
            this._state = saved;
            this._switch(null);
        }
        this.emit('changed');
    }

    // The shell is stopping (or locking down the extension): the owned levers go
    // with it, the saved ones and the state file stay so enable() picks them up.
    disable() {
        this._disarmEnd();
        this._releasePower();
        this._releaseAwake();
        this._call('dock', null);
        this._island(null);
        const hud = this._hud();
        if (hud)
            hud.setModeWants(null);
    }

    destroy() {
        this.disable();
    }

    // fresh: read modes.json again first (Settings may just have changed it).
    modes(fresh = false) {
        if (fresh)
            this._loadModes();
        return this._modes;
    }

    // { id, name, icon, endsAt } of the mode on, or null.
    active() {
        if (!this._state)
            return null;
        const mode = Model.find(this._modes, this._state.mode);
        return mode ? { id: mode.id, name: mode.name, icon: mode.icon, endsAt: this._state.endsAt || 0 } : null;
    }

    activate(id) {
        this._loadModes();
        const mode = Model.find(this._modes, id);
        if (!mode)
            return false;
        this._switch(mode);
        return true;
    }

    deactivate() {
        if (!this._state)
            return false;
        this._switch(null);
        return true;
    }

    // The same mode again turns it off.
    toggle(id) {
        if (this._state && this._state.mode === id)
            return this.deactivate();
        return this.activate(id);
    }

    // You switched the HUD yourself while a mode had a say: yours, until the mode ends.
    overrideOwned(lever, value) {
        if (!this._state || !Model.OWNED.includes(lever))
            return;
        this._overrides[lever] = value;
        this._save();
    }

    // ----------------------------------------------------------- switching

    _switch(mode) {
        const held = this._state ? this._state.held || {} : {};
        const plan = Model.switchPlan(held, mode, this._currentSaved());
        const now = Date.now();
        const sameMode = mode && this._state && this._state.mode === mode.id;
        this._overrides = sameMode ? this._overrides : {};

        // Write first, change second: the file always knows what to put back.
        this._state = mode ? {
            mode: mode.id,
            startedAt: now,
            endsAt: Model.endsAt(mode, now, 0),
            held: plan.held,
            overrides: this._overrides,
        } : null;
        this._save();

        // Restoring (not set by the new mode): a focus session may take it over.
        this._applySaved(plan.set, !mode || !mode.levers || mode.levers.dnd === undefined);
        this._applyOwned();
        this._armEnd();
        if (mode && !sameMode)
            this._runActions(mode);
        if (mode && mode.endBeforeMeeting && mode.minutes)
            this._shortenForMeeting(mode.id, now);
        this.emit('changed');
    }

    _currentSaved() {
        return { dnd: this._settings ? !this._settings.get_boolean('show-banners') : undefined };
    }

    _applySaved(set, restoring) {
        if (!this._settings || !Object.prototype.hasOwnProperty.call(set, 'dnd'))
            return;
        // A focus session running when the mode gives Do Not Disturb back (it
        // ends, or the next mode leaves it alone) keeps it: the session takes
        // over the mode's original and puts that back when it ends.
        if (restoring && set.dnd === false) {
            const backend = this._backend();
            const timers = backend && backend.timers;
            if (timers && timers.adoptDndBaseline && timers.adoptDndBaseline(false))
                return;
        }
        try {
            this._settings.set_boolean('show-banners', !set.dnd);
        } catch (e) {
            logError(e, '[Adaptive Modes] Do Not Disturb');
        }
    }

    _applyOwned() {
        const mode = this._state ? Model.find(this._modes, this._state.mode) : null;
        if (this._state && this._state.overrides)
            this._overrides = this._state.overrides;
        const want = Model.owned(mode, this._overrides);
        this._holdPower(want.power);
        if (want.awake)
            this._holdAwake(mode ? mode.name : '');
        else
            this._releaseAwake();
        this._call('dock', want.dock === 'hidden');
        const hud = this._hud();
        if (hud)
            hud.setModeWants(want.hud);
        this._island(want.private);
    }

    _island(isPrivate) {
        const backend = this._backend();
        if (!backend)
            return;
        try {
            if (backend.setModePrivate)
                backend.setModePrivate(!!isPrivate);
            if (backend.setMode)
                backend.setMode(isPrivate === null ? null : this.active());
        } catch (e) {
            logError(e, '[Adaptive Modes] island');
        }
    }

    _runActions(mode) {
        if ((mode.actions || []).includes('resume-project')) {
            const snapshots = this._options.snapshots ? this._options.snapshots() : null;
            if (snapshots)
                snapshots.resume('').catch(() => {});    // nothing parked: nothing to do
        }
    }

    // A meeting before the mode's end ends it two minutes early. Asked after the
    // switch, so the mode is on at once; the end only ever moves earlier.
    _shortenForMeeting(id, startedAt) {
        if (!this._options.nextMeeting)
            return;
        this._options.nextMeeting(meetingAt => {
            if (!this._state || this._state.mode !== id || this._state.startedAt !== startedAt)
                return;
            const mode = Model.find(this._modes, id);
            const end = Model.endsAt(mode, startedAt, meetingAt || 0);
            if (end && (!this._state.endsAt || end < this._state.endsAt)) {
                this._state.endsAt = end;
                this._save();
                this._armEnd();
                this._island(Model.owned(mode, this._overrides).private);
                this.emit('changed');
            }
        });
    }

    _armEnd() {
        this._disarmEnd();
        if (!this._state || !this._state.endsAt)
            return;
        const seconds = Math.max(1, Math.ceil((this._state.endsAt - Date.now()) / 1000));
        // The island's minutes left: sent again every half minute while it counts down.
        this._tickTimer = GLib.timeout_add_seconds(GLib.PRIORITY_LOW, 30, () => {
            const backend = this._backend();
            if (backend && backend.setMode && this._state)
                backend.setMode(this.active());
            return GLib.SOURCE_CONTINUE;
        });
        this._endTimer = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, seconds, () => {
            this._endTimer = 0;
            if (this._state && this._state.endsAt && this._state.endsAt <= Date.now() + 1000)
                this._switch(null);
            else
                this._armEnd();
            return GLib.SOURCE_REMOVE;
        });
    }

    _disarmEnd() {
        if (this._endTimer) {
            GLib.source_remove(this._endTimer);
            this._endTimer = 0;
        }
        if (this._tickTimer) {
            GLib.source_remove(this._tickTimer);
            this._tickTimer = 0;
        }
    }

    // ------------------------------------------------------------ levers

    _holdPower(profile) {
        if (profile === this._powerProfile)
            return;
        this._releasePower();
        if (!profile)
            return;
        this._powerProfile = profile;
        // The verifier's nested shell shares the real system bus: it records the
        // hold it would take and leaves this laptop's power profile alone.
        if (GLib.getenv('ADAPTIVE_NESTED_SANDBOX'))
            return;
        Gio.DBus.system.call('net.hadess.PowerProfiles', '/net/hadess/PowerProfiles', 'net.hadess.PowerProfiles',
            'HoldProfile', new GLib.Variant('(sss)', [profile, 'Adaptive mode', APP_ID]), new GLib.VariantType('(u)'),
            Gio.DBusCallFlags.NONE, -1, null, (bus, result) => {
                try {
                    const [cookie] = bus.call_finish(result).deepUnpack();
                    if (this._powerProfile === profile)
                        this._powerCookie = cookie;
                    else
                        this._releaseCookie(cookie);
                } catch (e) {
                    log(`[Adaptive Modes] power profile hold refused: ${e.message}`);
                    if (this._powerProfile === profile)
                        this._powerProfile = null;
                }
            });
    }

    _releasePower() {
        this._powerProfile = null;
        if (this._powerCookie) {
            this._releaseCookie(this._powerCookie);
            this._powerCookie = 0;
        }
    }

    _releaseCookie(cookie) {
        Gio.DBus.system.call('net.hadess.PowerProfiles', '/net/hadess/PowerProfiles', 'net.hadess.PowerProfiles',
            'ReleaseProfile', new GLib.Variant('(u)', [cookie]), null, Gio.DBusCallFlags.NONE, -1, null,
            (bus, result) => {
                try {
                    bus.call_finish(result);
                } catch (e) {}
            });
    }

    _holdAwake(reason) {
        if (this._awakeCookie || this._awakePending)
            return;
        this._awakePending = true;
        // 4 = suspend, 8 = idle
        Gio.DBus.session.call('org.gnome.SessionManager', '/org/gnome/SessionManager', 'org.gnome.SessionManager',
            'Inhibit', new GLib.Variant('(susu)', [APP_ID, 0, `${reason} mode`, 4 | 8]), new GLib.VariantType('(u)'),
            Gio.DBusCallFlags.NONE, -1, null, (bus, result) => {
                this._awakePending = false;
                try {
                    const [cookie] = bus.call_finish(result).deepUnpack();
                    const still = Model.owned(this._state ? Model.find(this._modes, this._state.mode) : null, this._overrides).awake;
                    if (still)
                        this._awakeCookie = cookie;
                    else
                        this._uninhibit(cookie);
                } catch (e) {
                    log(`[Adaptive Modes] stay-awake refused: ${e.message}`);
                }
            });
    }

    _releaseAwake() {
        if (this._awakeCookie) {
            this._uninhibit(this._awakeCookie);
            this._awakeCookie = 0;
        }
    }

    _uninhibit(cookie) {
        Gio.DBus.session.call('org.gnome.SessionManager', '/org/gnome/SessionManager', 'org.gnome.SessionManager',
            'Uninhibit', new GLib.Variant('(u)', [cookie]), null, Gio.DBusCallFlags.NONE, -1, null,
            (bus, result) => {
                try {
                    bus.call_finish(result);
                } catch (e) {}
            });
    }

    // ------------------------------------------------------------ helpers

    _loadModes() {
        this._modes = Model.normalize(_readJson(CONFIG_PATH));
    }

    _save() {
        try {
            GLib.mkdir_with_parents(_stateDir(), 0o700);
            if (this._state) {
                this._state.overrides = this._overrides;
                GLib.file_set_contents(STATE_PATH, JSON.stringify(this._state));
            } else if (GLib.file_test(STATE_PATH, GLib.FileTest.EXISTS)) {
                Gio.File.new_for_path(STATE_PATH).delete(null);
            }
        } catch (e) {
            logError(e, '[Adaptive Modes] saving the mode');
        }
    }

    _backend() {
        try {
            return this._options.backend ? this._options.backend() : null;
        } catch (e) {
            return null;
        }
    }

    _hud() {
        try {
            return this._options.hud ? this._options.hud() : null;
        } catch (e) {
            return null;
        }
    }

    _call(name, value) {
        try {
            if (this._options[name])
                this._options[name](value);
        } catch (e) {
            logError(e, `[Adaptive Modes] ${name}`);
        }
    }
};
Signals.addSignalMethods(ModeManager.prototype);
