/* exported ShellActions */
'use strict';

// Shell-side actions for touchpad gestures (scripts/adaptive-gestures.py).
//
// GNOME's touchpad gestures only exist on Wayland, and on X11 the gesture
// daemon reads libinput itself. Most of what it triggers it can do from the
// outside (window focus, media keys), but not what only the shell can: the
// app grid, search, the Adaptive Shade and Control Center, and animated
// workspace switching. GNOME 41+ refuses its own ShowApplications and
// FocusSearch to other processes, so this exports one small method of our
// own on the shell's session connection:
//
//   gdbus call --session -d org.gnome.Shell -o /org/adaptive/Shell \
//       -m org.adaptive.Shell.Run app-grid
//
// Only the fixed action names below are accepted; nothing is evaluated.
//
// The same object is the Command palette's way into the shell, for what only
// the shell can do or hold: the open windows, switching workspace, the
// clipboard history (and owning the clipboard after the palette has closed),
// parking and resuming projects, and reading text off the screen. Results
// come back as JSON strings.

const { Gio, GLib, Meta, Shell } = imports.gi;
const Main = imports.ui.main;
const Compat = imports.misc.extensionUtils.getCurrentExtension().imports.compat;

const PATH = '/org/adaptive/Shell';
const XML = `
<node>
  <interface name="org.adaptive.Shell">
    <method name="Run">
      <arg type="s" name="action" direction="in"/>
      <arg type="b" name="handled" direction="out"/>
    </method>
    <method name="FocusTimer">
      <arg type="s" name="action" direction="in"/>
      <arg type="u" name="seconds" direction="in"/>
      <arg type="s" name="json" direction="out"/>
    </method>
    <method name="ListWindows">
      <arg type="s" name="json" direction="out"/>
    </method>
    <method name="ActivateWindow">
      <arg type="u" name="id" direction="in"/>
      <arg type="b" name="handled" direction="out"/>
    </method>
    <method name="WindowAction">
      <arg type="u" name="id" direction="in"/>
      <arg type="s" name="action" direction="in"/>
      <arg type="b" name="handled" direction="out"/>
    </method>
    <method name="ActivateWorkspace">
      <arg type="i" name="index" direction="in"/>
      <arg type="b" name="handled" direction="out"/>
    </method>
    <method name="ClipboardHistory">
      <arg type="s" name="json" direction="out"/>
    </method>
    <method name="ClipboardCopy">
      <arg type="s" name="text" direction="in"/>
      <arg type="b" name="handled" direction="out"/>
    </method>
    <method name="ClipboardClear">
      <arg type="b" name="handled" direction="out"/>
    </method>
    <method name="ClipboardCopyItem">
      <arg type="u" name="id" direction="in"/>
      <arg type="b" name="handled" direction="out"/>
    </method>
    <method name="ClipboardPin">
      <arg type="u" name="id" direction="in"/>
      <arg type="b" name="pinned" direction="in"/>
      <arg type="b" name="handled" direction="out"/>
    </method>
    <method name="ParkProject">
      <arg type="s" name="id" direction="in"/>
      <arg type="s" name="json" direction="out"/>
    </method>
    <method name="ResumeProject">
      <arg type="s" name="id" direction="in"/>
      <arg type="s" name="json" direction="out"/>
    </method>
    <method name="Modes">
      <arg type="s" name="json" direction="out"/>
    </method>
    <method name="CopyScreenText">
      <arg type="b" name="handled" direction="out"/>
    </method>
  </interface>
</node>`;

var ShellActions = class ShellActions {
    // services: { clipboard, snapshots, screenText, dropdown }, any of which may be null
    // if it failed to start; its methods then answer as unavailable.
    constructor(services = {}) {
        this._export = null;
        this._focusTimer = services.focusTimer || null;
        this._clipboard = services.clipboard || null;
        this._snapshots = services.snapshots || null;
        this._screenText = services.screenText || null;
        this._dropdown = services.dropdown || null;
        this._glance = services.glance || null;
        this._modes = services.modes || null;      // () => the ModeManager or null
        this._hud = services.hud || null;          // () => the HUD or null
        this._rosNewPackage = services.rosNewPackage || null;
    }

    FocusTimer(action, seconds) {
        return this._focusTimer ? this._focusTimer(action, seconds) : JSON.stringify({error: "Focus timer unavailable"});
    }

    attach() {
        this._export = Gio.DBusExportedObject.wrapJSObject(XML, this);
        this._export.export(Gio.DBus.session, PATH);
    }

    detach() {
        if (this._export) {
            this._export.unexport();
            this._export = null;
        }
    }

    Run(action) {
        const handler = {
            'overview': () => Main.overview.toggle(),
            'app-grid': () => this._appGrid(),
            'search': () => this._search(),
            'notifications': () => this._toggleMenu('dateMenu'),
            'control-center': () => this._toggleMenu(Compat.systemMenuName()),
            'workspace-left': () => this._workspace(Meta.MotionDirection.LEFT, false),
            'workspace-right': () => this._workspace(Meta.MotionDirection.RIGHT, false),
            'window-to-workspace-left': () => this._workspace(Meta.MotionDirection.LEFT, true),
            'window-to-workspace-right': () => this._workspace(Meta.MotionDirection.RIGHT, true),
            'dropdown-terminal': () => this._dropdown && this._dropdown.toggle(),
            'glance': () => this._glance && this._glance(),
            'hud': () => this._hudObject() && this._hudObject().toggle(),
            'mode-off': () => this._modeManager() && this._modeManager().deactivate(),
            'ros-new-package': () => this._rosNewPackage && this._rosNewPackage(),
        }[action] || this._modeAction(action);

        if (!handler)
            return false;

        try {
            handler();
        } catch (e) {
            logError(e, `[Adaptive Shell] gesture action ${action}`);
            return false;
        }
        return true;
    }

    // ------------------------------------------------------ palette bridge

    ListWindows() {
        const tracker = Shell.WindowTracker.get_default();
        const focused = global.display.focus_window;
        const windows = global.display.get_tab_list(Meta.TabList.NORMAL_ALL, null)
            .filter(w => !w.is_skip_taskbar())
            .map(w => {
                const app = tracker.get_window_app(w);
                const workspace = w.get_workspace();
                const index = workspace ? workspace.index() : -1;
                return {
                    id: w.get_stable_sequence(),
                    title: w.get_title() || '',
                    app: app ? app.get_id() : '',
                    appName: app ? app.get_name() : (w.get_wm_class() || ''),
                    workspace: index,
                    workspaceName: index >= 0 ? Meta.prefs_get_workspace_name(index) : '',
                    focused: w === focused,
                    minimized: w.minimized,
                };
            });
        return JSON.stringify(windows);
    }

    // One of a fixed set of things done to a window: the one with this id (ListWindows), or with
    // id 0 the window you are working in (the topmost ordinary window on this desktop; Mario's
    // own layers and the dock are never it). Mario's spoken commands come through here.
    WindowAction(id, action) {
        const time = global.get_current_time();
        const all = global.display.get_tab_list(Meta.TabList.NORMAL_ALL, null);
        const here = global.display.get_tab_list(Meta.TabList.NORMAL, global.workspace_manager.get_active_workspace());
        const w = id ? all.find(x => x.get_stable_sequence() === id)
            : here.find(x => !x.is_skip_taskbar() && !x.minimized);
        if (!w)
            return false;
        const area = Main.layoutManager.getWorkAreaForMonitor(w.get_monitor());
        const half = Math.round(area.width / 2);
        const across = direction => {
            const ws = global.workspace_manager.get_active_workspace().get_neighbor(direction);
            w.change_workspace(ws);
            ws.activate_with_focus(w, time);
        };
        const handler = {
            'focus': () => {
                if (w.minimized)
                    w.unminimize();
                w.activate(time);
            },
            'close': () => w.delete(time),
            'maximize': () => Compat.maximize(w),
            'minimize': () => w.minimize(),
            'fullscreen': () => (w.is_fullscreen() ? w.unmake_fullscreen() : w.make_fullscreen()),
            'tile-left': () => {
                Compat.unmaximize(w);
                w.move_resize_frame(true, area.x, area.y, half, area.height);
            },
            'tile-right': () => {
                Compat.unmaximize(w);
                w.move_resize_frame(true, area.x + half, area.y, area.width - half, area.height);
            },
            'center': () => {
                const r = w.get_frame_rect();
                w.move_frame(true, area.x + Math.round((area.width - r.width) / 2),
                    area.y + Math.round((area.height - r.height) / 2));
            },
            'to-workspace-left': () => across(Meta.MotionDirection.LEFT),
            'to-workspace-right': () => across(Meta.MotionDirection.RIGHT),
        }[action];
        if (!handler)
            return false;
        try {
            handler();
        } catch (e) {
            logError(e, `[Adaptive Shell] window action ${action}`);
            return false;
        }
        return true;
    }

    ActivateWindow(id) {
        const window = global.display.get_tab_list(Meta.TabList.NORMAL_ALL, null)
            .find(w => w.get_stable_sequence() === id);
        if (!window)
            return false;
        Main.activateWindow(window);
        return true;
    }

    ActivateWorkspace(index) {
        const workspace = global.workspace_manager.get_workspace_by_index(index);
        if (!workspace)
            return false;
        workspace.activate(global.get_current_time());
        return true;
    }

    ClipboardHistory() {
        return JSON.stringify(this._clipboard ? this._clipboard.history() : []);
    }

    ClipboardCopy(text) {
        if (this._clipboard)
            return this._clipboard.copy(text);
        return false;
    }

    ClipboardClear() {
        if (!this._clipboard)
            return false;
        this._clipboard.clear();
        return true;
    }

    ClipboardCopyItem(id) {
        return this._clipboard ? this._clipboard.copyItem(id) : false;
    }

    ClipboardPin(id, pinned) {
        return this._clipboard ? this._clipboard.pin(id, pinned) : false;
    }

    ParkProjectAsync([id], invocation) {
        this._snapshotCall(this._snapshots ? this._snapshots.park(id) : null, invocation);
    }

    ResumeProjectAsync([id], invocation) {
        this._snapshotCall(this._snapshots ? this._snapshots.resume(id) : null, invocation);
    }

    _snapshotCall(promise, invocation) {
        const reply = result => invocation.return_value(
            new GLib.Variant('(s)', [JSON.stringify(result)]));
        if (!promise) {
            reply({ ok: false, message: 'Project snapshots are unavailable' });
            return;
        }
        promise.then(reply, e => reply({ ok: false, message: e.message }));
    }

    // 'mode-deep-work' switches Deep Work on, or off when it is already on.
    _modeAction(action) {
        const manager = this._modeManager();
        if (!manager || typeof action !== 'string' || !action.startsWith('mode-'))
            return null;
        const id = action.slice('mode-'.length);
        if (!manager.modes().some(m => m.id === id))
            return null;
        return () => manager.toggle(id);
    }

    _modeManager() {
        try {
            return this._modes ? this._modes() : null;
        } catch (e) {
            return null;
        }
    }

    _hudObject() {
        try {
            return this._hud ? this._hud() : null;
        } catch (e) {
            return null;
        }
    }

    // { active: {id, name, endsAt} | null, modes: [{id, name, key, summary, minutes}], hud }
    Modes() {
        const manager = this._modeManager();
        const hud = this._hudObject();
        return JSON.stringify({
            active: manager ? manager.active() : null,
            modes: manager ? manager.modes(true).map(m => ({ id: m.id, name: m.name, key: m.key, summary: m.summary,
                minutes: m.minutes, endBeforeMeeting: m.endBeforeMeeting, levers: m.levers, actions: m.actions })) : [],
            hud: hud ? hud.isVisible() : false,
        });
    }

    CopyScreenText() {
        return this._screenText ? this._screenText.start() : false;
    }

    // --------------------------------------------------------- gestures

    _closeMenus() {
        Main.panel.statusArea.dateMenu?.menu.close();
        Compat.systemMenu()?.menu.close();
    }

    _toggleMenu(name) {
        const indicator = Main.panel.statusArea[name];
        if (!indicator)
            return;
        if (Main.overview.visible)
            Main.overview.hide();
        const other = name === 'dateMenu' ? Compat.systemMenuName() : 'dateMenu';
        Main.panel.statusArea[other]?.menu.close();
        indicator.menu.toggle();
    }

    _appGrid() {
        this._closeMenus();
        const button = Main.overview.dash?.showAppsButton;
        if (Main.overview.visible && button?.checked) {
            Main.overview.hide();
            return;
        }
        // showApps() returns early when the Overview is already up; from the
        // window picker the page is switched through the dash's toggle, as
        // the dock's Applications button does.
        if (Main.overview.visible && button)
            button.checked = true;
        else
            Main.overview.showApps();
    }

    _search() {
        this._closeMenus();
        if (!Main.overview.visible)
            Main.overview.show();
        // Focus once the overview has taken the keyboard.
        GLib.idle_add(GLib.PRIORITY_DEFAULT, () => {
            Main.overview.searchEntry?.grab_key_focus();
            return GLib.SOURCE_REMOVE;
        });
    }

    _workspace(direction, takeWindow) {
        const manager = global.workspace_manager;
        const current = manager.get_active_workspace();
        const target = current.get_neighbor(direction);
        if (!target || target === current)
            return;

        const time = global.get_current_time();
        const window = takeWindow ? global.display.focus_window : null;
        if (window && !window.is_on_all_workspaces() &&
            window.get_window_type() === Meta.WindowType.NORMAL) {
            window.change_workspace(target);
            target.activate_with_focus(window, time);
        } else {
            target.activate(time);
        }
    }
};
