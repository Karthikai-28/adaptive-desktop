#!/usr/bin/env bash
# Sourced by verify-shell-nested.sh --extra; runs only in its isolated desktop.
#
# Glass behind Files (windowGlass.js): the backdrop is a picture of the wallpaper blurred once,
# never a live blur. Checked with a stand-in window that carries Files' application id:
# the picture is made from the wallpaper, the window gets its three bands, nothing on the window
# blurs live, the picture stays put on the screen when the window moves, and a new wallpaper
# makes a new picture. The shell's own surfaces (dock, island card, Control Center) carry a tinted
# copy of the picture, lined up with the screen; checked in place and in a screenshot
# (ADAPTIVE_GLASS_SHOT=FILE keeps it).
glass_probe() { probe "return (async () => { $1 })();"; }

glass_wall() {  # glass_wall <file> <left colour> <right colour> [where they meet, of 640]
    /usr/bin/python3 - "$@" <<'PY'
import sys
from PIL import Image
split = int(sys.argv[4]) if len(sys.argv) > 4 else 320
image = Image.new("RGB", (640, 400), sys.argv[2])
image.paste(Image.new("RGB", (640 - split, 400), sys.argv[3]), (split, 0))
image.save(sys.argv[1])
PY
}
glass_set_wall() {
    gsettings set org.gnome.desktop.background picture-uri "file://$1"
    gsettings set org.gnome.desktop.background picture-uri-dark "file://$1"
}
GLASS_FILE="$(glass_probe 'return adaptive.windowGlass.glassPath();' | tr -d '"')"
GLASS_WINDOW='global.get_window_actors().map(a => a.meta_window).find(w => w.get_wm_class() === "org.gnome.Nautilus" && w.get_window_type() === imports.gi.Meta.WindowType.NORMAL)'
GLASS_BANDS='(actor => actor.get_children().filter(c => c.style_class === "adaptive-window-glass"))'

if /usr/bin/python3 -c 'import PIL' 2>/dev/null; then
    glass_wall "$SANDBOX/wall-a.png" red blue
    glass_set_wall "$SANDBOX/wall-a.png"
    wait_for 15 test -s "$GLASS_FILE"; check $? "glass: the backdrop is made from the wallpaper"
    first_sum="$(md5sum < "$GLASS_FILE")"
    [ "$(/usr/bin/python3 -c 'import sys; from PIL import Image; i = Image.open(sys.argv[1]); print(i.size[0], i.size[0] > i.size[1])' "$GLASS_FILE")" = "640 True" ]
    check $? "glass: it is a small picture in the screen's shape"

    WAYLAND_DISPLAY=wayland-0 GDK_BACKEND=wayland /usr/bin/python3 - >"$SANDBOX/glass-window.log" 2>&1 <<'PY' &
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gio, GLib
GLib.set_prgname("org.gnome.Nautilus")   # on Wayland the window's class is the program name
app = Gtk.Application(application_id="org.gnome.Nautilus", flags=Gio.ApplicationFlags.NON_UNIQUE)
def activate(app):
    window = Gtk.ApplicationWindow(application=app, title="Glass stand-in")
    window.set_default_size(700, 480)
    window.show_all()
app.connect("activate", activate)
app.run([])
PY
    GLASS_PID=$!
    glass_ready() { [ "$(glass_probe "const w = $GLASS_WINDOW; return !!w && $GLASS_BANDS(w.get_compositor_private()).length === 3;")" = true ]; }
    wait_for 20 glass_ready; check $? "glass: a Files window gets its three bands"

    [ "$(glass_probe "const a = ($GLASS_WINDOW).get_compositor_private(); const bands = $GLASS_BANDS(a);
        return bands.every((b, i) => a.get_child_at_index(i) === b && b.picture && b.picture.get_content() !== null);")" = true ]
    check $? "glass: the bands sit under the window's content and carry the picture"

    [ "$(glass_probe "const a = ($GLASS_WINDOW).get_compositor_private();
        const blurs = actor => actor.get_effects().some(e => e instanceof imports.gi.Shell.BlurEffect);
        const walk = actor => blurs(actor) || actor.get_children().some(walk);
        return !walk(a);")" = true ]
    check $? "glass: nothing on the window blurs live"

    GLASS_ALIGNED="const w = $GLASS_WINDOW, a = w.get_compositor_private(), buffer = w.get_buffer_rect();
        const monitor = global.display.get_monitor_geometry(w.get_monitor());
        const ok = $GLASS_BANDS(a).every(b => Math.abs(buffer.x + b.x + b.picture.x - monitor.x) < 1 &&
            Math.abs(buffer.y + b.y + b.picture.y - monitor.y) < 1 &&
            b.picture.width === monitor.width && b.picture.height === monitor.height);"
    [ "$(glass_probe "$GLASS_ALIGNED return ok;")" = true ]
    check $? "glass: the picture covers the monitor and lines up with it"

    [ "$(glass_probe "$SLEEP const moved = $GLASS_WINDOW; const f = moved.get_frame_rect();
        moved.move_frame(true, f.x + 90, f.y + 70); await sleep(400);
        const g = moved.get_frame_rect(); $GLASS_ALIGNED return ok && (g.x !== f.x || g.y !== f.y);")" = true ]
    check $? "glass: the picture stays put on the screen when the window moves"

    # The second wallpaper's colours meet under the dock's middle, wherever the dock sits (how
    # wide it is depends on the apps installed), so the dock's row below crosses where they meet.
    split="$(glass_probe "const r = adaptive.extension._shell._docks[0].rail, m = Main.layoutManager.primaryMonitor;
        const [x] = r.get_transformed_position(); return Math.round((x + r.width / 2 - m.x) * 640 / m.width);")"
    case "$split" in ''|*[!0-9]*) split=320 ;; esac
    { [ "$split" -lt 80 ] || [ "$split" -gt 560 ]; } && split=320
    # Black and blue: the tint stays light over them, so where they meet is a strong edge on the
    # dock (green and yellow came out so faint that a few pixels out of line could not be told).
    glass_wall "$SANDBOX/wall-b.png" black blue "$split"
    glass_set_wall "$SANDBOX/wall-b.png"
    glass_changed() { [ "$(md5sum < "$GLASS_FILE")" != "$first_sum" ]; }
    wait_for 15 glass_changed; check $? "glass: a new wallpaper makes a new backdrop"

    # ---- the shell's surfaces: dock, island card, Control Center (Surfaces) ----------------
    GS='const G = adaptive.windowGlass.Surfaces, W = adaptive.windowGlass, GLib = imports.gi.GLib;
        const ext = adaptive.extension._shell;
        const expected = actor => { const [x, y] = W.restingPosition(actor);
            const cx = x + actor.width / 2, cy = y + actor.height / 2;
            const m = Main.layoutManager.monitors.find(m => cx >= m.x && cx < m.x + m.width && cy >= m.y && cy < m.y + m.height);
            return `background-image: url("${G.picture()}"); background-size: ${m.width}px ${m.height}px; background-position: ${Math.round(m.x - x)}px ${Math.round(m.y - y)}px;`; };
        const glassy = actor => G.has(actor) && actor.has_style_class_name("adaptive-glass") && actor.get_style() === expected(actor);'
    GLASS_DIR="$(dirname "$GLASS_FILE")"
    SHELL_GLASS="$(glass_probe "$GS const m = Main.layoutManager.primaryMonitor;
        return W.shellGlassPath(W.shellGlassKey('$SANDBOX/wall-b.png', m.width, m.height));" | tr -d '"')"
    shell_glass_one() { [ "$(ls "$GLASS_DIR"/glass-shell-*.png 2>/dev/null)" = "$SHELL_GLASS" ] &&
        [ "$(glass_probe "$GS return G.picture() === imports.gi.Gio.File.new_for_path('$SHELL_GLASS').get_uri();")" = true ]; }
    wait_for 15 shell_glass_one
    check $? "glass: the shell's tinted picture is made for the new wallpaper, the old one deleted"

    seen="$(/usr/bin/python3 - "$GLASS_FILE" "$SHELL_GLASS" "$REPO" <<'PY'
import sys
sys.path.insert(0, sys.argv[3] + "/shell/adaptive-shell@local/tools")
sys.path.insert(0, sys.argv[3] + "/scripts")
from PIL import Image, ImageStat
import glass_wallpaper as gw, adaptive_tokens
tokens = adaptive_tokens.load()
plain, tinted = Image.open(sys.argv[1]).convert("RGB"), Image.open(sys.argv[2]).convert("RGB")
text = gw.hex_rgb(tokens.colors["text.secondary"][0])
worst = min(gw.contrast(text, c) for c in gw.lightest(tinted, 256))
darker = sum(ImageStat.Stat(tinted).mean) < sum(ImageStat.Stat(plain).mean)
print("ok" if plain.size == tinted.size and darker and worst >= 4.5 else f"size {plain.size} {tinted.size} darker {darker} worst {worst:.2f}")
PY
)"
    [ "$seen" = ok ]; check $? "glass: the shell's picture is the backdrop tinted, secondary text at 4.5:1 or better on it ($seen)"

    seen="$(glass_probe "$GS const rails = ext._docks.map(d => d.rail);
        await new Promise(r => GLib.timeout_add(0, 300, () => { r(); return false; }));
        return rails.length > 0 && rails.every(glassy) ? true : JSON.stringify(rails.map(r => [r.get_style(), expected(r)]));")"
    [ "$seen" = true ]; check $? "glass: every dock carries the picture where it sits on the screen$([ "$seen" = true ] || echo " ($seen)")"

    seen="$(glass_probe "$GS const island = global._dynamicIsland || Main._dynamicIsland; if (!island) return 'no island';
        const card = island._overlay.getActor(); island.expand();
        await new Promise(r => GLib.timeout_add(0, 600, () => { r(); return false; }));
        const blurs = actor => actor.get_effects().some(e => e instanceof imports.gi.Shell.BlurEffect) || actor.get_children().some(blurs);
        const ok = card.visible && glassy(card) && !blurs(card);
        const out = ok ? true : JSON.stringify({ v: card.visible, s: card.get_style(), e: expected(card), b: blurs(card) });
        island.contract(); return out;")"
    [ "$seen" = true ]; check $? "glass: the island's card carries the picture and blurs nothing live$([ "$seen" = true ] || echo " ($seen)")"

    seen="$(glass_probe "$GS const menu = (Main.panel.statusArea.aggregateMenu || Main.panel.statusArea.quickSettings).menu;
        menu.open(); await new Promise(r => GLib.timeout_add(0, 700, () => { r(); return false; }));
        const siblings = ['adaptive-network', 'adaptive-tasks', 'adaptive-ros'].map(n => Main.panel.statusArea[n]);
        const ok = glassy(menu.box) && siblings.every(b => b && G.has(b.menu.box));
        const out = ok ? true : JSON.stringify({ s: menu.box.get_style(), e: expected(menu.box), siblings: siblings.map(b => !!b && G.has(b.menu.box)) });
        menu.close(); return out;")"
    [ "$seen" = true ]; check $? "glass: the Control Center and its sibling menus carry the picture$([ "$seen" = true ] || echo " ($seen)")"

    # What is on the screen: along the dock's middle row, with its icons hidden for the picture,
    # every pixel is the tinted picture's own, across where the wallpaper's two colours meet, so a
    # picture out of line by a few pixels shows.
    rm -f "$SANDBOX/glass-shot.png"
    points="$(glass_probe "$GS const rail = ext._docks[0].rail;
        ext._dock26ShowDock(ext._docks[0], false);      // the dock hides itself in the sandbox
        const kids = rail.get_children(); kids.forEach(k => { k.opacity = 0; });
        await new Promise(r => GLib.timeout_add(0, 150, () => { r(); return false; }));
        const [x, y] = rail.get_transformed_position();
        const m = Main.layoutManager.primaryMonitor, row = Math.round(y + rail.height / 2);
        const pts = []; for (let px = Math.round(x + 20); px < x + rail.width - 20; px += 4) pts.push([px, row]);
        await new Promise(resolve => { const stream = imports.gi.Gio.File.new_for_path('$SANDBOX/glass-shot.png').replace(null, false, 0, null);
            new imports.gi.Shell.Screenshot().screenshot(false, stream, (shot, res) => { shot.screenshot_finish(res); stream.close(null); resolve(); }); });
        kids.forEach(k => { k.opacity = 255; });
        return JSON.stringify({ pts, m: [m.x, m.y, m.width, m.height], rail: [Math.round(x), Math.round(rail.width)], shown: rail.translation_y === 0 && rail.visible && rail.opacity === 255 });" )"
    seen="$(/usr/bin/python3 - "$points" "$SANDBOX/glass-shot.png" "$SHELL_GLASS" 2>&1 <<'PY'
import json, sys
from PIL import Image
try:
    info = json.loads(json.loads(sys.argv[1]))
except ValueError:
    print(f"probe: {sys.argv[1][:200]}"); sys.exit()
if not info["shown"]:
    print("dock hidden"); sys.exit()
shot, glass = Image.open(sys.argv[2]).convert("RGB"), Image.open(sys.argv[3]).convert("RGB")
mx, my, mw, mh = info["m"]
def want(x, y):
    return glass.getpixel((max(0, min(glass.width - 1, int((x - mx) * glass.width / mw))),
                           max(0, min(glass.height - 1, int((y - my) * glass.height / mh)))))
def off(a, b):
    return max(abs(p - q) for p, q in zip(a, b))
pts = info["pts"]
worst = max(off(want(x, y), shot.getpixel((x, y))) for x, y in pts)
# Where the picture changes colour a misplaced picture shows: score each shift there.
edge = [(x, y) for x, y in pts if off(want(x - 4, y), want(x + 4, y)) >= 6]
score = {s: sum(off(want(x + s, y), shot.getpixel((x, y))) for x, y in edge) / max(1, len(edge)) for s in range(-8, 9)}
best = min(score, key=score.get)
sharp = min(score[-4], score[4]) >= score[best] + 2
print("ok" if worst <= 6 and len(edge) >= 4 and abs(best) <= 1 and sharp else
      f"worst {worst}, {len(edge)} edge points, best shift {best}, scores {score[best]:.1f} / {score[-4]:.1f} {score[4]:.1f}, "
      f"dock at x {info['rail'][0]} width {info['rail'][1]}")
PY
)"
    [ "$seen" = ok ]; check $? "glass: on the screen the dock shows the picture lined up with the wallpaper ($seen)"
    [ -n "${ADAPTIVE_GLASS_SHOT:-}" ] && cp "$SANDBOX/glass-shot.png" "$ADAPTIVE_GLASS_SHOT"

    # A surface that moves, inside a parent that moves (a menu in its popup), and one destroyed.
    seen="$(glass_probe "$GS const wait = ms => new Promise(r => GLib.timeout_add(0, ms, () => { r(); return false; }));
        const St = imports.gi.St; const outer = new St.Widget({ x: 100, y: 60, width: 300, height: 200 });
        const inner = new St.Widget({ x: 20, y: 30, width: 120, height: 80 }); outer.add_child(inner);
        Main.layoutManager.uiGroup.add_child(outer); G.add(inner); await wait(200);
        const first = glassy(inner) && inner.get_style().includes('background-position: -120px -90px;');
        outer.set_position(400, 260); await wait(200);
        const moved = glassy(inner) && inner.get_style().includes('background-position: -420px -290px;');
        outer.destroy(); await wait(50);
        return first && moved && !G.has(inner) ? true : JSON.stringify({ first, moved, kept: G.has(inner) });")"
    [ "$seen" = true ]; check $? "glass: a surface keeps the picture lined up when its parent moves, and is forgotten when destroyed$([ "$seen" = true ] || echo " ($seen)")"

    # No picture (the extension being disabled): every surface goes back to its own colour.
    seen="$(glass_probe "$GS const rail = ext._docks[0].rail, keep = G.picture(); G.setPicture(null);
        await new Promise(r => GLib.timeout_add(0, 200, () => { r(); return false; }));
        const plain = rail.get_style() === null && !rail.has_style_class_name('adaptive-glass');
        G.setPicture(imports.gi.Gio.File.new_for_uri(keep).get_path());
        await new Promise(r => GLib.timeout_add(0, 200, () => { r(); return false; }));
        return plain && glassy(rail);")"
    [ "$seen" = true ]; check $? "glass: without a picture the surfaces fall back to their colour, and take it again"

    kill "$GLASS_PID" 2>/dev/null
    glass_gone() { [ "$(glass_probe "return !($GLASS_WINDOW);")" = true ]; }
    wait_for 10 glass_gone; check $? "glass: closing the window leaves nothing behind"
else
    echo "SKIP glass: Pillow is not installed for /usr/bin/python3"
fi
