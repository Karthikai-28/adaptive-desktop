#!/usr/bin/env bash
# Sourced only inside verify-shell-nested.sh's isolated desktop:
#   scripts/verify-shell-nested.sh --extra scripts/verify-modes-nested.sh
#
# Modes (modes.js) and the HUD (hud.js) in a real shell: each mode sets what it
# says and ending it puts back exactly what it changed; a change by hand wins; a
# focus session keeps Do Not Disturb past the mode; a mode ends on time; a mode
# found after a restart resumes or ends; the Control Center row; the island pill;
# the HUD takes no input and hides over full screen; a failed check reaches the
# island. The power-profile lever records its hold without asking the real
# daemon (the system bus is this laptop's). ADAPTIVE_MODES_SHOT=<file.png> keeps
# a picture of the Control Center and HUD with Dev on.

if [ "$(probe "return typeof imports !== 'undefined' && !!imports.ui")" != true ]; then
    echo "SKIP modes: this GNOME's probe cannot reach imports.ui"
else
    # The real Mario hub must not decide when Deep Work ends: point at nothing.
    mkdir -p "$HOME/.config/adaptive-desktop"
    printf '{"port": 9}\n' >"$HOME/.config/adaptive-desktop/mario.json"
    rm -f "$HOME/.config/adaptive-desktop/modes.json"

    MP='const ext = adaptive.extension._shell;
const modes = ext._modes, hud = ext._hud, backend = ext._dynamicIsland.backend;
const { GLib, Gio, Clutter } = imports.gi;
const notif = new Gio.Settings({ schema_id: "org.gnome.desktop.notifications" });
const dnd = () => !notif.get_boolean("show-banners");
const setDnd = on => notif.set_boolean("show-banners", !on);
const statePath = GLib.build_filenamev([GLib.get_user_state_dir(), "adaptive-desktop", "mode.json"]);
const saved = () => GLib.file_test(statePath, GLib.FileTest.EXISTS) ? JSON.parse(new TextDecoder().decode(GLib.file_get_contents(statePath)[1])) : null;
const slot = () => { const s = backend.getMultiActivitySlots(); return [s.primary, s.secondary].find(x => x && x.type === "mode") || null; };
const sleep = ms => new Promise(r => GLib.timeout_add(0, ms, () => { r(); return false; }));
const until = async (test, tries = 30) => { for (let i = 0; i < tries; i++) { if (test()) return true; await sleep(200); } return false; };
const run = a => ext._shellActions.Run(a);
const owned = () => ({ power: modes._powerProfile, dock: !!ext._dockModeHidden, private: !!backend._isScreenSharing, hud: hud.isVisible() });'
    modes() { probe "$MP return (async () => { $1 })();"; }

    [ -n "$(modes "return modes && hud ? true : 'missing';" | grep -x true)" ]; check $? "modes: the mode manager and the HUD are installed"

    seen="$(modes "const j = JSON.parse(ext._shellActions.Modes()); return j.modes.map(m => m.id + ':' + m.key).join(',') + '|' + JSON.stringify(j.active);")"
    [ "$seen" = '"deep-work:1,dev:2,meeting:3,present:4,play:5|null"' ]; check $? "modes: Modes() lists the five with their keys, none on ($seen)"

    seen="$(modes "setDnd(false); run('mode-deep-work'); const s = saved(); const o = owned();
        return dnd() && s && s.mode === 'deep-work' && s.held.dnd.original === false && s.endsAt > Date.now() + 80 * 60000
            && slot() && slot().title === 'Deep Work' && /^(89|90) min$/.test(slot().formatted) && o.hud === false && o.power === null
            ? true : JSON.stringify({ dnd: dnd(), s, o, slot: slot() });")"
    [ "$seen" = true ]; check $? "modes: Deep Work holds Do Not Disturb, says 90 min in the island, writes what to restore$([ "$seen" = true ] || echo " ($seen)")"

    seen="$(modes "run('mode-dev'); const o = owned(); const s = saved();
        return !dnd() && o.hud && o.power === 'performance' && !o.dock && !o.private && s.mode === 'dev' && !s.held.dnd && s.endsAt === 0
            && slot() && slot().formatted === '' ? true : JSON.stringify({ dnd: dnd(), o, s });")"
    [ "$seen" = true ]; check $? "modes: straight to Dev gives Do Not Disturb back, shows the HUD, holds performance$([ "$seen" = true ] || echo " ($seen)")"

    seen="$(modes "const a = hud._actor; const tracked = Main.layoutManager._trackedActors.find(t => t.actor === a);
        const [x, y] = a.get_transformed_position(); const m = Main.layoutManager.primaryMonitor;
        const picked = global.stage.get_actor_at_pos(Clutter.PickMode.REACTIVE, Math.round(x + a.width / 2), Math.round(y + a.height / 2));
        let inside = false; for (let p = picked; p; p = p.get_parent()) if (p === a) inside = true;
        const text = a.get_children().map(c => c.text);
        return tracked && tracked.affectsInputRegion === false && tracked.trackFullscreen === true && !a.reactive && !inside
            && x + a.width <= m.x + m.width && y >= Main.panel.height && /^CPU/.test(text[0]) && text.length === 4
            ? true : JSON.stringify({ tracked: tracked && { i: tracked.affectsInputRegion, f: tracked.trackFullscreen }, reactive: a.reactive, inside, x, y, w: a.width, text });")"
    [ "$seen" = true ]; check $? "modes: the HUD takes no input, hides over full screen, sits top right with its four lines$([ "$seen" = true ] || echo " ($seen)")"

    seen="$(modes "await until(() => /CPU [0-9]+%/.test(hud._lines.load.text)); return hud._lines.load.text;")"
    [[ "$seen" =~ ^\"CPU\ [0-9]+% ]]; check $? "modes: the HUD reads the load ($seen)"

    if [ -n "${ADAPTIVE_MODES_SHOT:-}" ]; then
        probe "const { Gio, Shell } = imports.gi; return new Promise(resolve => {
            const stream = Gio.File.new_for_path('${ADAPTIVE_MODES_SHOT%.png}-hud.png').replace(null, false, Gio.FileCreateFlags.NONE, null);
            new Shell.Screenshot().screenshot(false, stream, (shot, result) => {
                shot.screenshot_finish(result); stream.close(null); resolve(true); }); });" >/dev/null
        modes "const agg = imports.ui.main.panel.statusArea.aggregateMenu || imports.ui.main.panel.statusArea.quickSettings; agg.menu.open(); await sleep(800); return true;" >/dev/null
        probe "const { Gio, Shell } = imports.gi; return new Promise(resolve => {
            const stream = Gio.File.new_for_path('$ADAPTIVE_MODES_SHOT').replace(null, false, Gio.FileCreateFlags.NONE, null);
            new Shell.Screenshot().screenshot(false, stream, (shot, result) => {
                shot.screenshot_finish(result); stream.close(null); resolve(true); }); });" >/dev/null
    fi

    # The Control Center row, with a real click on Present.
    seen="$(modes "const agg = Main.panel.statusArea.aggregateMenu || Main.panel.statusArea.quickSettings; agg.menu.open(); await sleep(500);
        const cc = ext._controlCenter; const row = cc._modesRow; const buttons = row.get_children()[1].get_children();
        const lit = buttons.map(b => b.has_style_class_name('active'));
        const present = buttons[3]; const [x, y] = present.get_transformed_position();
        const seat = Clutter.get_default_backend().get_default_seat(); const d = seat.create_virtual_device(Clutter.InputDeviceType.POINTER_DEVICE);
        const t = GLib.get_monotonic_time(); d.notify_absolute_motion(t, x + present.width / 2, y + present.height / 2);
        d.notify_button(t + 1000, Clutter.BUTTON_PRIMARY, Clutter.ButtonState.PRESSED); d.notify_button(t + 2000, Clutter.BUTTON_PRIMARY, Clutter.ButtonState.RELEASED);
        const ok = await until(() => modes.active() && modes.active().id === 'present');
        const after = ext._controlCenter._modesRow.get_children()[1].get_children().map(b => b.has_style_class_name('active'));
        agg.menu.close();
        return row.visible && buttons.length === 5 && JSON.stringify(lit) === '[false,true,false,false,false]' && ok
            && JSON.stringify(after) === '[false,false,false,true,false]' ? true : JSON.stringify({ lit, after, active: modes.active() });")"
    [ "$seen" = true ]; check $? "modes: the Control Center row lights the mode on, and a click on Present switches to it$([ "$seen" = true ] || echo " ($seen)")"

    seen="$(modes "const o = owned(); return dnd() && o.private && o.dock && !o.hud && o.power === null && backend.getState().isScreenSharing
        ? true : JSON.stringify({ dnd: dnd(), o });")"
    [ "$seen" = true ]; check $? "modes: Present holds Do Not Disturb, makes the island private, keeps the dock down, HUD off$([ "$seen" = true ] || echo " ($seen)")"

    seen="$(modes "run('mode-present'); const o = owned();
        return !dnd() && !o.private && !o.dock && !o.hud && o.power === null && saved() === null && !slot() && modes.active() === null
            ? true : JSON.stringify({ dnd: dnd(), o, s: saved() });")"
    [ "$seen" = true ]; check $? "modes: Present again ends it and everything is as it was$([ "$seen" = true ] || echo " ($seen)")"

    seen="$(modes "setDnd(true); run('mode-meeting'); setDnd(false); run('mode-off'); const a = dnd();
        setDnd(false); run('mode-deep-work'); setDnd(false); run('mode-meeting'); const held = saved().held.dnd.original; run('mode-off');
        return a === false && held === false && dnd() === false ? true : JSON.stringify({ a, held, now: dnd() });")"
    [ "$seen" = true ]; check $? "modes: Do Not Disturb changed by hand during a mode stays as you left it$([ "$seen" = true ] || echo " ($seen)")"

    seen="$(modes "setDnd(false); run('mode-deep-work'); backend.timers.start(1500, 'Focus Timer'); run('mode-off');
        const during = dnd(); backend.timers.reset(); const after = dnd();
        return during === true && after === false ? true : JSON.stringify({ during, after });")"
    [ "$seen" = true ]; check $? "modes: a focus session started during the mode keeps Do Not Disturb until it ends$([ "$seen" = true ] || echo " ($seen)")"

    seen="$(modes "setDnd(false); run('mode-deep-work'); backend.timers.start(1500, 'Focus Timer'); run('mode-dev');
        const during = dnd(); run('mode-off'); const still = dnd(); backend.timers.reset(); const after = dnd();
        return during && still && !after ? true : JSON.stringify({ during, still, after });")"
    [ "$seen" = true ]; check $? "modes: straight to a mode that leaves notifications alone, a focus session still keeps them held$([ "$seen" = true ] || echo " ($seen)")"

    seen="$(call Modes | python3 -c 'import ast, json, sys; d = json.loads(ast.literal_eval(sys.stdin.read().strip())[0]); print(len(d["modes"]), d["modes"][0]["levers"]["dnd"], d["active"])')"
    [ "$seen" = "5 True None" ]; check $? "modes: Modes() answers over D-Bus as the palette and Mario call it ($seen)"

    seen="$(modes "setDnd(false); run('mode-deep-work'); modes._state.endsAt = Date.now() + 1200; modes._armEnd();
        const ended = await until(() => modes.active() === null, 25);
        return ended && !dnd() && saved() === null ? true : JSON.stringify({ active: modes.active(), dnd: dnd() });")"
    [ "$seen" = true ]; check $? "modes: a mode ends on time and puts things back$([ "$seen" = true ] || echo " ($seen)")"

    seen="$(modes "setDnd(true); modes.disable(); modes._state = null;
        GLib.file_set_contents(statePath, JSON.stringify({ mode: 'deep-work', startedAt: Date.now() - 7200000, endsAt: Date.now() - 60000,
            held: { dnd: { original: false, applied: true } } }));
        modes.enable(); const ended = modes.active() === null && !dnd() && saved() === null;
        GLib.file_set_contents(statePath, JSON.stringify({ mode: 'dev', startedAt: Date.now() - 60000, endsAt: 0, held: {} }));
        modes.disable(); modes._state = null; modes.enable();
        const resumed = modes.active() && modes.active().id === 'dev' && hud.isVisible() && owned().power === 'performance';
        run('mode-off');
        return ended && resumed && !hud.isVisible() ? true : JSON.stringify({ ended, resumed, hud: hud.isVisible() });")"
    [ "$seen" = true ]; check $? "modes: after a restart a mode past its time ends and one still on resumes$([ "$seen" = true ] || echo " ($seen)")"

    seen="$(modes "run('hud'); const a = hud.isVisible(); run('mode-dev'); run('hud'); const b = hud.isVisible(); run('mode-off'); const c = hud.isVisible();
        run('hud'); const d = hud.isVisible();
        return a && !b && c && !d ? true : JSON.stringify({ a, b, c, d });")"
    [ "$seen" = true ]; check $? "modes: Super+Alt+D shows and hides the HUD; during Dev your choice holds until Dev ends$([ "$seen" = true ] || echo " ($seen)")"

    seen="$(modes "const path = GLib.build_filenamev([GLib.get_user_runtime_dir(), 'adaptive-last-check.json']);
        const seen = []; const id = backend.onEventSurfaced(e => seen.push(e)); hud._startedAt = 0;
        GLib.file_set_contents(path + '.tmp', JSON.stringify({ command: './scripts/verify-x.sh --quick', code: 3, at: Date.now() / 1000, seconds: 2, cwd: '/' }));
        Gio.File.new_for_path(path + '.tmp').move(Gio.File.new_for_path(path), Gio.FileCopyFlags.OVERWRITE, null, null);
        const ok = await until(() => hud._check && hud._check.code === 3, 25);
        const shown = await until(() => seen.some(e => e.type === 'CHECK_FAILED') || backend._queue.some(e => e.type === 'CHECK_FAILED')
            || (backend._surfacedEvent && backend._surfacedEvent.type === 'CHECK_FAILED'), 15);
        return ok && shown ? true : JSON.stringify({ check: hud._check, surfaced: backend._surfacedEvent && backend._surfacedEvent.type });")"
    [ "$seen" = true ]; check $? "modes: a failed check from the terminal reaches the island$([ "$seen" = true ] || echo " ($seen)")"

    printf '{"modes": [{"id": "dev", "levers": {"hud": true}}, {"id": "deep-work", "minutes": 30}]}\n' >"$HOME/.config/adaptive-desktop/modes.json"
    seen="$(modes "run('mode-dev'); const p = owned().power; run('mode-deep-work'); const end = saved().endsAt - Date.now(); run('mode-off');
        return p === null && end > 28 * 60000 && end <= 30 * 60000 ? true : JSON.stringify({ p, end });")"
    [ "$seen" = true ]; check $? "modes: modes.json edits are used at the next switch$([ "$seen" = true ] || echo " ($seen)")"
    rm -f "$HOME/.config/adaptive-desktop/modes.json" "$HOME/.config/adaptive-desktop/mario.json"
    modes "setDnd(false); return true;" >/dev/null
fi
