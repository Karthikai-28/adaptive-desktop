#!/usr/bin/env bash
# Sourced only inside verify-shell-nested.sh's isolated desktop:
#   scripts/verify-shell-nested.sh --extra scripts/verify-glance-nested.sh
#
# Glance (shell/adaptive-shell@local/glance.js) in a real shell: Run glance opens
# it under the island with the day from a stand-in Mario hub (its port is the
# sandbox's mario.json, so the real hub is never read), Escape and a click
# outside close it, a card does what it says, nothing modal is left behind, and
# Run glance again toggles it. In the island: a hover opens it, moving away
# closes it, and its tabs and the island card's tabs lead into each other.
# ADAPTIVE_GLANCE_SHOT=<file.png> keeps a picture; ADAPTIVE_GLANCE_SHOTS=<dir>
# keeps the hover, the timer card from its tab, and the mode chip.

if [ "$(probe "return typeof imports !== 'undefined' && !!imports.ui")" != true ]; then
    echo "SKIP glance: this GNOME's probe cannot reach imports.ui"
else
    GLANCE_PORT="$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')"
    mkdir -p "$HOME/.config/adaptive-desktop"
    printf '{"port": %s}\n' "$GLANCE_PORT" >"$HOME/.config/adaptive-desktop/mario.json"
    cat >"$SANDBOX/glance-hub.py" <<'PY'
import json, sys, time
from http.server import BaseHTTPRequestHandler, HTTPServer
port = int(sys.argv[1])
soon = time.localtime(time.time() + 38 * 60)
state = {"cards": {
    "calendar": {"data": {"events": [{"title": "Design review", "all_day": False,
                                     "start": time.strftime("%H:%M", soon), "minutes": 30, "where": "Meet"}]}},
    "weather": {"data": {"place": "Bengaluru", "temp": 24, "sky": "Clear later", "high": 29.6, "low": 17.2, "rain": 10}},
    "agent_office": {"data": {"running": True, "paused": False, "missions": [],
        "board": {"agents": [{"state": "working", "needs_you": 0, "task": {"title": "India AV lidar survey"}},
                             {"state": "working", "needs_you": 0}, {"state": "blocked", "needs_you": 1}]}}},
    "phone": {"data": {"linked": True, "name": "Test phone", "present": True, "problem": ""}},
    "system": {"data": {"cpu": 23.4, "mem": {"used_gb": 9.8, "total_gb": 15.5},
                        "gpu": {"util": 11, "name": "Test GPU"}, "disk": {"used_gb": 138, "total_gb": 301}}},
}}
class Hub(BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps(state).encode()
        self.send_response(200 if self.path == "/api/state" else 404)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, *args):
        pass
HTTPServer(("127.0.0.1", port), Hub).serve_forever()
PY
    python3 "$SANDBOX/glance-hub.py" "$GLANCE_PORT" >/dev/null 2>&1 &
    GLANCE_HUB_PID=$!
    wait_for 10 curl -sf "http://127.0.0.1:$GLANCE_PORT/api/state"

    G='const find = (a, test) => { let hit = null; (function walk(x) { if (hit) return; if (test(x)) { hit = x; return; } x.get_children().forEach(walk); })(a); return hit; };
const panel = () => find(global.stage, x => x.has_style_class_name && x.has_style_class_name("adaptive-glance") && x.visible);
const texts = a => { const out = []; (function walk(x) { if (x.get_text) out.push(x.get_text()); x.get_children().forEach(walk); })(a); return out; };
const sleep = ms => new Promise(r => imports.gi.GLib.timeout_add(0, ms, () => { r(); return false; }));
const until = async (test, tries = 30) => { for (let i = 0; i < tries; i++) { if (test()) return true; await sleep(200); } return false; };
// Open and laid out: a position read before the first layout is the corner of the stage.
const ready = async () => { const ok = await until(() => panel() && panel().width > 0 && panel().get_transformed_position()[1] > 0); await sleep(400); return ok; };
const { Clutter } = imports.gi;
const seat = Clutter.get_default_backend().get_default_seat();
const key = sym => { const d = seat.create_virtual_device(Clutter.InputDeviceType.KEYBOARD_DEVICE); const t = imports.gi.GLib.get_monotonic_time();
    d.notify_keyval(t, sym, Clutter.KeyState.PRESSED); d.notify_keyval(t + 1000, sym, Clutter.KeyState.RELEASED); };
const click = (x, y) => { const d = seat.create_virtual_device(Clutter.InputDeviceType.POINTER_DEVICE); const t = imports.gi.GLib.get_monotonic_time();
    d.notify_absolute_motion(t, x, y); d.notify_button(t + 1000, Clutter.BUTTON_PRIMARY, Clutter.ButtonState.PRESSED);
    d.notify_button(t + 2000, Clutter.BUTTON_PRIMARY, Clutter.ButtonState.RELEASED); };'
    glance() { probe "$G return (async () => { $1 })();"; }

    [ "$(call Run glance)" = "(true,)" ]; check $? "glance: Run glance is a known action"
    seen="$(glance "const ok = await until(() => panel() && texts(panel()).includes('Design review')); return ok ? true : (panel() ? texts(panel()).join('|').slice(0, 400) : 'no panel');")"
    [ "$seen" = true ]; check $? "glance: opens with the day from the hub$([ "$seen" = true ] || echo " ($seen)")"
    seen="$(glance "const t = texts(panel()); const want = ['Next up', 'Now playing', 'Weather', 'AI limits', 'This computer', 'Agent Office', '24°', '2 working', '1 needs you', 'India AV lidar survey', 'Test phone · nearby', 'CPU', 'Memory', '9.8 / 16 GB'];
        const missing = want.filter(w => !t.includes(w)); return missing.length ? missing.join(',') : true;")"
    [ "$seen" = true ]; check $? "glance: every card says what the model says$([ "$seen" = true ] || echo " (missing: $seen)")"
    seen="$(glance "const t = texts(panel()); return t.some(x => /^[0-9][0-9]:[0-9][0-9] · in 3[78] min · Meet$/.test(x)) ? true : t.join('|').slice(0, 300);")"
    [ "$seen" = true ]; check $? "glance: the next meeting says when and where$([ "$seen" = true ] || echo " ($seen)")"
    seen="$(glance "const p = panel(); const [x, y] = p.get_transformed_position(); const a = Main.panel.statusArea.dateMenu.container; const [ax, ay] = a.get_transformed_position(); const [aw, ah] = a.get_transformed_size();
        const centred = Math.abs((x + p.width / 2) - (ax + aw / 2)) <= 2 || x <= 8 || x + p.width >= global.stage.width - 8;
        return centred && y >= ay + ah ? true : JSON.stringify({x, y, w: p.width, ax, aw, ay, ah});")"
    [ "$seen" = true ]; check $? "glance: sits under the island$([ "$seen" = true ] || echo " ($seen)")"

    seen="$(glance "const p = panel(); const [x] = p.get_transformed_position(); const m = Main.layoutManager.primaryMonitor;
        return x >= m.x && x + p.width <= m.x + m.width ? true : JSON.stringify({x, w: p.width, mw: m.width});")"
    [ "$seen" = true ]; check $? "glance: fits on a narrow monitor$([ "$seen" = true ] || echo " ($seen)")"
    seen="$(glance "const rows = []; (function walk(x) { if (x.has_style_class_name && x.has_style_class_name('adaptive-glance-row')) rows.push(x); x.get_children().forEach(walk); })(panel());
        const widths = rows.map(r => r.get_children().map(c => Math.round(c.width)));
        return rows.length === 2 && widths.every(w => w.length === 3 && Math.max(...w) - Math.min(...w) <= 1) ? true : JSON.stringify(widths);")"
    [ "$seen" = true ]; check $? "glance: every card in a row is as wide as the others$([ "$seen" = true ] || echo " ($seen)")"

    if [ -n "${ADAPTIVE_GLANCE_SHOT:-}" ]; then
        probe "const { Gio, Shell } = imports.gi; return new Promise(resolve => {
            const stream = Gio.File.new_for_path('$ADAPTIVE_GLANCE_SHOT').replace(null, false, Gio.FileCreateFlags.NONE, null);
            new Shell.Screenshot().screenshot(false, stream, (shot, result) => {
                shot.screenshot_finish(result); stream.close(null); resolve(true); }); });" >/dev/null
    fi

    seen="$(glance "key(Clutter.KEY_Escape); const ok = await until(() => !panel()); return ok && Main.modalCount === 0 ? true : JSON.stringify({open: !!panel(), modal: Main.modalCount});")"
    [ "$seen" = true ]; check $? "glance: Escape closes it and leaves nothing modal$([ "$seen" = true ] || echo " ($seen)")"

    call Run glance >/dev/null
    seen="$(glance "await until(() => panel()); click(6, global.stage.height - 6); const ok = await until(() => !panel()); return ok && Main.modalCount === 0 ? true : JSON.stringify({open: !!panel(), modal: Main.modalCount});")"
    [ "$seen" = true ]; check $? "glance: a click outside closes it$([ "$seen" = true ] || echo " ($seen)")"

    call Run glance >/dev/null
    seen="$(glance "await ready(); const p = panel(); const inside = find(p, x => x.get_text && x.get_text() === 'AI limits'); const [x, y] = inside.get_transformed_position(); click(x + 4, y + 4); await sleep(600); return !!panel() ? true : 'closed';")"
    [ "$seen" = true ]; check $? "glance: a click inside a card with no action leaves it open$([ "$seen" = true ] || echo " ($seen)")"
    # Each check below starts from a known state, so one failure does not
    # turn the next toggle into the opposite of what it checks.
    glance "if (!panel()) adaptive.extension._shell._glance.open(); return await ready();" >/dev/null
    call Run glance >/dev/null
    seen="$(glance "const ok = await until(() => !panel()); return ok && Main.modalCount === 0 ? true : 'still open';")"
    [ "$seen" = true ]; check $? "glance: Run glance again closes it$([ "$seen" = true ] || echo " ($seen)")"

    glance "adaptive.extension._shell._glance.close(); return true;" >/dev/null
    call Run glance >/dev/null
    seen="$(glance "if (!await ready()) return 'did not open'; const card = find(panel(), x => x.has_style_class_name && x.has_style_class_name('clickable') && texts(x).includes('This computer')); if (!card) return 'no This computer card';
        const [x, y] = card.get_transformed_position(); click(x + card.width / 2, y + card.height - 10);
        const ok = await until(() => !panel() && Main.panel.statusArea['adaptive-system'] && Main.panel.statusArea['adaptive-system'].menu.isOpen);
        const menu = Main.panel.statusArea['adaptive-system']; if (menu) menu.menu.close();
        return ok ? true : JSON.stringify({open: !!panel(), menu: menu ? menu.menu.isOpen : 'none'});")"
    [ "$seen" = true ]; check $? "glance: This computer opens the system panel$([ "$seen" = true ] || echo " ($seen)")"

    # ------------------------------------------------ Glance in the island
    # A hover over the idle island opens Glance hanging from it, without the
    # keyboard; moving away closes it; its tabs and the island card's tabs lead
    # into each other; a live activity keeps its own card.
    I='const ext = adaptive.extension._shell, island = ext._dynamicIsland;
const anchor = () => island._anchor.getActor();
const move = (x, y) => { const d = seat.create_virtual_device(Clutter.InputDeviceType.POINTER_DEVICE); d.notify_absolute_motion(imports.gi.GLib.get_monotonic_time(), x, y); };
const centre = a => { const [x, y] = a.get_transformed_position(); return [x + a.width / 2, y + a.height / 2]; };
const away = async () => { move(6, global.stage.height - 6); await sleep(500); };
const tabsIn = root => { const out = []; (function walk(x) { if (x.has_style_class_name && (x.has_style_class_name("adaptive-glance-footer-button") || x.has_style_class_name("adaptive-island-tab")) && x.visible) out.push(x); x.get_children().forEach(walk); })(root); return out; };
const tabText = b => b.label || texts(b)[0] || "";
const tab = (root, name) => tabsIn(root).find(b => tabText(b).startsWith(name));
const hovered = () => panel() && panel().has_style_class_name("hover");
const hoverOpen = async () => { await away(); island.contract(); const [x, y] = centre(anchor()); move(x, y); await until(() => hovered()); return ready(); };'
    island() { probe "$G $I return (async () => { $1 })();"; }
    # From nothing open, whatever the checks above left.
    glance "adaptive.extension._shell._glance.close(); const m = Main.panel.statusArea['adaptive-system']; if (m) m.menu.close(); return true;" >/dev/null

    seen="$(island "const ok = await hoverOpen(); if (!ok) return 'not opened: ' + JSON.stringify({ open: ext._glance.isOpen(), state: island.backend.getState().multiActivity });
        const p = panel(); const [, py] = p.get_transformed_position(); const [, ay] = anchor().get_transformed_position();
        return Main.modalCount === 0 && py >= ay + anchor().height ? true : JSON.stringify({ modal: Main.modalCount, py, ay, ah: anchor().height });")"
    [ "$seen" = true ]; check $? "glance: a hover over the idle island opens it under the island, keyboard left alone$([ "$seen" = true ] || echo " ($seen)")"
    seen="$(island "await until(() => hovered()); const t = tabsIn(panel()); const names = t.map(tabText);
        const active = t.filter(b => b.has_style_class_name('active')).map(tabText);
        return names.length === 4 && names[0] === 'Glance' && names[1].startsWith('Shelf') && names[2] === 'Timer' && names[3] === 'Media' && active.join() === 'Glance'
            ? true : JSON.stringify({ names, active });")"
    [ "$seen" = true ]; check $? "glance: its tab strip reads Glance, Shelf, Timer, Media with Glance on$([ "$seen" = true ] || echo " ($seen)")"
    seen="$(island "const [x, y] = centre(find(panel(), x => x.get_text && x.get_text() === 'AI limits')); move(x, y); await sleep(700); return hovered() ? true : 'closed on the way in';")"
    [ "$seen" = true ]; check $? "glance: the pointer can go from the island onto the cards$([ "$seen" = true ] || echo " ($seen)")"
    seen="$(island "await away(); const ok = await until(() => !panel()); return ok && Main.modalCount === 0 ? true : JSON.stringify({ open: !!panel(), modal: Main.modalCount });")"
    [ "$seen" = true ]; check $? "glance: moving the pointer away closes it$([ "$seen" = true ] || echo " ($seen)")"

    seen="$(island "if (!(await hoverOpen())) return 'not opened'; const t = tab(panel(), 'Timer'); const [x, y] = centre(t); move(x, y); await sleep(300); click(x, y);
        const ok = await until(() => !panel() && island.isExpanded() && island._overlay._activeCardType === 'timer');
        await sleep(700);
        const card = island._overlay.getActor(); const on = tabsIn(card).filter(b => b.has_style_class_name('active')).map(tabText);
        return ok && island.isExpanded() && on.join() === 'Timer' ? true : JSON.stringify({ ok, still: island.isExpanded(), card: island._overlay._activeCardType, on });")"
    [ "$seen" = true ]; check $? "glance: its Timer tab shows the island's timer card, which stays until the pointer has been on it$([ "$seen" = true ] || echo " ($seen)")"
    seen="$(island "const g = tab(island._overlay.getActor(), 'Glance'); if (!g) return 'no Glance tab on the card'; const [x, y] = centre(g); click(x, y);
        const ok = await until(() => panel() && !hovered() && !island.isExpanded()); const modal = Main.modalCount;
        key(Clutter.KEY_Escape); const closed = await until(() => !panel());
        return ok && modal > 0 && closed && Main.modalCount === 0 ? true : JSON.stringify({ ok, modal, closed, after: Main.modalCount });")"
    [ "$seen" = true ]; check $? "glance: the island card's Glance tab brings Glance back to keep, and Escape closes it$([ "$seen" = true ] || echo " ($seen)")"

    if [ -n "${ADAPTIVE_GLANCE_SHOTS:-}" ]; then
        mkdir -p "$ADAPTIVE_GLANCE_SHOTS"
        shoot() { probe "const { Gio, Shell } = imports.gi; return new Promise(resolve => {
            const stream = Gio.File.new_for_path('$ADAPTIVE_GLANCE_SHOTS/$1.png').replace(null, false, Gio.FileCreateFlags.NONE, null);
            new Shell.Screenshot().screenshot(false, stream, (shot, result) => { shot.screenshot_finish(result); stream.close(null); resolve(true); }); });" >/dev/null; }
        island "await hoverOpen(); await sleep(1500); return true;" >/dev/null; shoot hover
        island "const [x, y] = centre(tab(panel(), 'Timer')); move(x, y); await sleep(200); click(x, y); await until(() => island.isExpanded()); await sleep(600); return true;" >/dev/null; shoot timer-card
        island "island.contract(); await away(); island.backend.setMode({ id: 'deep', name: 'Deep Work', endsAt: Date.now() + 41.5 * 60000 }); return true;" >/dev/null
        call Run glance >/dev/null; sleep 2; shoot mode
        island "key(Clutter.KEY_Escape); await until(() => !panel()); island.backend.setMode(null); return true;" >/dev/null
    fi

    seen="$(island "island.contract(); await away(); island.backend.setMode({ id: 'deep', name: 'Deep Work', endsAt: Date.now() + 41.5 * 60000 });
        ext._glance.open(); await until(() => panel()); const chip = find(panel(), x => x.has_style_class_name && x.has_style_class_name('adaptive-glance-mode'));
        const text = chip && chip.visible ? chip.text : null; ext._glance.close(); island.backend.setMode(null);
        return text === 'Deep Work · 42 min left' ? true : JSON.stringify(text);")"
    [ "$seen" = true ]; check $? "glance: the mode on is beside the title with the minutes left$([ "$seen" = true ] || echo " ($seen)")"

    seen="$(island "await away(); island.backend.timers.startBreak(5); const [x, y] = centre(anchor()); move(x, y);
        const ok = await until(() => island.isExpanded() && island._overlay._activeCardType === 'timer'); const glance = !!panel();
        island.backend.timers.reset(); island.contract(); await away();
        return ok && !glance ? true : JSON.stringify({ ok, glance, card: island._overlay._activeCardType });")"
    [ "$seen" = true ]; check $? "glance: with a timer running a hover shows the timer's own card instead$([ "$seen" = true ] || echo " ($seen)")"

    kill "$GLANCE_HUB_PID" 2>/dev/null
    wait "$GLANCE_HUB_PID" 2>/dev/null
    call Run glance >/dev/null
    seen="$(glance "const ok = await until(() => panel() && texts(panel()).includes('Mario is not running')); key(Clutter.KEY_Escape); await until(() => !panel()); return ok ? true : texts(panel() || global.stage).join('|').slice(0, 200);")"
    [ "$seen" = true ]; check $? "glance: with the hub gone the cards say so$([ "$seen" = true ] || echo " ($seen)")"
    rm -f "$HOME/.config/adaptive-desktop/mario.json"
fi
