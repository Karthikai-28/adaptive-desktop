#!/usr/bin/env bash
# Sourced only inside verify-shell-nested.sh's isolated desktop:
#   scripts/verify-shell-nested.sh --extra scripts/verify-glance-nested.sh
#
# Glance (shell/adaptive-shell@local/glance.js) in a real shell: Run glance opens
# it under the island with the day from a stand-in Mario hub (its port is the
# sandbox's mario.json, so the real hub is never read), Escape and a click
# outside close it, a card does what it says, nothing modal is left behind, and
# Run glance again toggles it. ADAPTIVE_GLANCE_SHOT=<file.png> keeps a picture.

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
    seen="$(glance "await until(() => panel()); const p = panel(); const inside = find(p, x => x.get_text && x.get_text() === 'AI limits'); const [x, y] = inside.get_transformed_position(); click(x + 4, y + 4); await sleep(600); return !!panel() ? true : 'closed';")"
    [ "$seen" = true ]; check $? "glance: a click inside a card with no action leaves it open$([ "$seen" = true ] || echo " ($seen)")"
    call Run glance >/dev/null
    seen="$(glance "const ok = await until(() => !panel()); return ok && Main.modalCount === 0 ? true : 'still open';")"
    [ "$seen" = true ]; check $? "glance: Run glance again closes it$([ "$seen" = true ] || echo " ($seen)")"

    call Run glance >/dev/null
    seen="$(glance "await until(() => panel()); const card = find(panel(), x => x.has_style_class_name && x.has_style_class_name('clickable') && texts(x).includes('This computer'));
        const [x, y] = card.get_transformed_position(); click(x + card.width / 2, y + card.height - 10);
        const ok = await until(() => !panel() && Main.panel.statusArea['adaptive-system'] && Main.panel.statusArea['adaptive-system'].menu.isOpen);
        const menu = Main.panel.statusArea['adaptive-system']; if (menu) menu.menu.close();
        return ok ? true : JSON.stringify({open: !!panel(), menu: menu ? menu.menu.isOpen : 'none'});")"
    [ "$seen" = true ]; check $? "glance: This computer opens the system panel$([ "$seen" = true ] || echo " ($seen)")"

    kill "$GLANCE_HUB_PID" 2>/dev/null
    wait "$GLANCE_HUB_PID" 2>/dev/null
    call Run glance >/dev/null
    seen="$(glance "const ok = await until(() => panel() && texts(panel()).includes('Mario is not running')); key(Clutter.KEY_Escape); await until(() => !panel()); return ok ? true : texts(panel() || global.stage).join('|').slice(0, 200);")"
    [ "$seen" = true ]; check $? "glance: with the hub gone the cards say so$([ "$seen" = true ] || echo " ($seen)")"
    rm -f "$HOME/.config/adaptive-desktop/mario.json"
fi
