#!/usr/bin/env python3
"""Adaptive Shelf - a place to put things down for a moment.

Drag a file up to the island in the top bar and the Shelf opens under it; drop the
file there, go where it is needed, and drag it out again. Words and pictures can be
dropped too. The Shelf keeps what is on it across restarts (store.py) and never
moves, copies or deletes a file of yours: it only points at it.

It answers org.adaptive.Shelf on the session bus and is started by D-Bus when first
asked, by the shell (ShowForDrag / DragEnd while something is dragged over the
island), the command palette and Quick Look (AddUris, Ctrl+Shift+S), or Super+Ctrl+S
(Toggle). It quits after IDLE_EXIT_S hidden; the next call starts it again.

GTK 3, like Quick Look: GTK 4 on Ubuntu 22.04 drags and drops through a different
API that this would gain nothing from.
"""

import json
import os
import subprocess
import sys
import threading
import zipfile
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE))
import store as S  # noqa: E402

BUS_NAME = "org.adaptive.Shelf"
OBJECT_PATH = "/org/adaptive/Shelf"
NEARBY_SHARE = REPO / "extension" / "adaptive_files" / "nearby_share.py"
CAST_LAUNCH = REPO / "scripts" / "adaptive-cast-launch.sh"
PREVIEWER = ("org.gnome.NautilusPreviewer", "/org/gnome/NautilusPreviewer", "org.gnome.NautilusPreviewer2")
FILE_MANAGER = ("org.freedesktop.FileManager1", "/org/freedesktop/FileManager1", "org.freedesktop.FileManager1")

IDLE_EXIT_S = 600
WIDTH = 560
TILE = 48
# A Shelf opened by a drag, or to show something just put on it, goes away by
# itself this long after the pointer last left it (a drag over it counts).
PEEK_HIDE_MS = 1600
# Thumbnails are made only from pictures up to this size; past it, an icon.
THUMB_MAX_BYTES = 25 * 1000 * 1000
CONFIRM_MS = 3000

INTERFACE = """
<node>
  <interface name="org.adaptive.Shelf">
    <method name="AddUris"><arg type="as" name="uris" direction="in"/></method>
    <method name="AddText"><arg type="s" name="text" direction="in"/></method>
    <method name="Show"/>
    <method name="Hide"/>
    <method name="Toggle"/>
    <method name="ShowForDrag">
      <arg type="i" name="x" direction="in"/>
      <arg type="i" name="y" direction="in"/>
    </method>
    <method name="DragEnd"/>
    <method name="List"><arg type="s" name="items" direction="out"/></method>
    <method name="Remove"><arg type="s" name="id" direction="in"/></method>
    <method name="Clear"/>
    <property name="Count" type="u" access="read"/>
    <property name="Visible" type="b" access="read"/>
  </interface>
</node>
"""

TARGET_URIS, TARGET_TEXT, TARGET_PNG = 0, 1, 2
DROP_TARGETS = [Gtk.TargetEntry.new("text/uri-list", 0, TARGET_URIS),
                Gtk.TargetEntry.new("image/png", 0, TARGET_PNG),
                Gtk.TargetEntry.new("UTF8_STRING", 0, TARGET_TEXT),
                Gtk.TargetEntry.new("text/plain;charset=utf-8", 0, TARGET_TEXT),
                Gtk.TargetEntry.new("text/plain", 0, TARGET_TEXT)]
DRAG_TARGETS = [Gtk.TargetEntry.new("text/uri-list", 0, TARGET_URIS),
                Gtk.TargetEntry.new("UTF8_STRING", 0, TARGET_TEXT),
                Gtk.TargetEntry.new("text/plain", 0, TARGET_TEXT)]


def load_css():
    provider = Gtk.CssProvider()
    provider.load_from_path(str(HERE / "style.css"))
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def content_type(path):
    try:
        info = Gio.File.new_for_path(path).query_info(
            "standard::content-type,thumbnail::path", Gio.FileQueryInfoFlags.NONE, None)
        return info.get_content_type() or "", info.get_attribute_byte_string("thumbnail::path")
    except GLib.Error:
        return "", None


def thumbnail(path, mime, cached):
    """A small picture of the file, or None to show its icon."""
    source = cached if cached and os.path.exists(cached) else None
    if source is None and mime.startswith("image/"):
        try:
            if os.path.getsize(path) <= THUMB_MAX_BYTES:
                source = path
        except OSError:
            pass
    if source is None:
        return None
    try:
        return GdkPixbuf.Pixbuf.new_from_file_at_scale(source, TILE, TILE, True)
    except GLib.Error:
        return None


def bus_call(target, method, parameters, done=None):
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    except GLib.Error:
        return
    bus.call(target[0], target[1], target[2], method, parameters, None,
             Gio.DBusCallFlags.NONE, 15000, None, done)


class Tile(Gtk.FlowBoxChild):
    def __init__(self, shelf_window, item):
        super().__init__()
        self.item = item
        self.get_style_context().add_class("shelf-tile")
        present = os.path.exists(item["path"])
        if not present:
            self.get_style_context().add_class("missing")

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        mime, cached = content_type(item["path"]) if present else ("", None)
        self.mime = mime
        pixbuf = thumbnail(item["path"], mime, cached) if present else None
        if pixbuf is not None:
            image = Gtk.Image.new_from_pixbuf(pixbuf)
        else:
            if item["kind"] == "note":
                gicon = Gio.ThemedIcon.new("text-x-generic")
            elif mime:
                gicon = Gio.content_type_get_icon(mime)
            else:
                gicon = Gio.ThemedIcon.new("dialog-question-symbolic")
            image = Gtk.Image.new_from_gicon(gicon, Gtk.IconSize.DIALOG)
            image.set_pixel_size(TILE)
        image.set_size_request(TILE, TILE)
        box.pack_start(image, False, False, 0)

        label = Gtk.Label(label=item["name"])
        label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        label.set_max_width_chars(11)
        label.set_width_chars(11)
        label.get_style_context().add_class("shelf-name")
        box.pack_start(label, False, False, 0)
        self.set_tooltip_text(item["path"] if present else f"{item['name']} - no longer there")

        # No event box of its own: one would take the pointer when pressed and,
        # asking for no motion, starve the drag. The flow box finds the tile.
        self.add(box)


class ShelfWindow(Gtk.Window):
    def __init__(self, service):
        super().__init__(title="Shelf")
        self.service = service
        self.shelf = service.shelf
        self.peek = False           # opened by a drag or to show an addition
        self.hovered = False
        self.hide_source = 0
        self.confirm_source = 0
        self.dragging_out = []
        self.anchor = None          # (x, y): the island's bottom centre, when the shell said

        self.set_role("adaptive-shelf")
        self.set_wmclass("adaptive-shelf", "Adaptive Shelf")
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        self.stick()
        self.set_default_size(WIDTH, -1)
        self.get_style_context().add_class("adaptive-shelf")
        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual is not None and screen.is_composited():
            self.set_visual(visual)
            self.set_app_paintable(True)

        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        panel.get_style_context().add_class("shelf-panel")
        self.add(panel)

        head = Gtk.Box(spacing=8)
        icon = Gtk.Image.new_from_icon_name("view-dual-symbolic", Gtk.IconSize.MENU)
        head.pack_start(icon, False, False, 0)
        title = Gtk.Label(label="Shelf", xalign=0)
        title.get_style_context().add_class("shelf-title")
        head.pack_start(title, False, False, 0)
        self.summary = Gtk.Label(xalign=0)
        self.summary.get_style_context().add_class("shelf-summary")
        self.summary.set_ellipsize(Pango.EllipsizeMode.END)
        head.pack_start(self.summary, True, True, 0)
        self.zip_button = self._button("package-x-generic-symbolic", "Zip into Downloads", self.zip_chosen)
        self.clear_button = self._button("edit-clear-all-symbolic", "Clear the Shelf", self.clear_clicked)
        close = self._button("window-close-symbolic", "Hide (Esc)", lambda *_: self.service.hide())
        # A handle that drags everything on the Shelf out at once.
        self.all_handle = Gtk.EventBox()
        self.all_handle.set_tooltip_text("Drag everything out")
        self.all_handle.get_style_context().add_class("shelf-handle")
        self.all_handle.add(Gtk.Image.new_from_icon_name("edit-copy-symbolic", Gtk.IconSize.MENU))
        self.all_handle.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, DRAG_TARGETS, Gdk.DragAction.COPY)
        self.all_handle.connect("drag-begin", self.on_drag_all_begin)
        self.all_handle.connect("drag-data-get", self.on_drag_data_get)
        self.all_handle.connect("drag-end", self.on_drag_out_end)
        head.pack_start(self.all_handle, False, False, 0)
        for button in (self.zip_button, self.clear_button, close):
            head.pack_start(button, False, False, 0)
        panel.pack_start(head, False, False, 0)

        self.empty = Gtk.Label(label="Drop files, words or pictures here")
        self.empty.get_style_context().add_class("shelf-empty")
        panel.pack_start(self.empty, False, False, 0)

        self.flow = Gtk.FlowBox()
        self.flow.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.flow.set_activate_on_single_click(False)
        self.flow.set_homogeneous(True)
        self.flow.set_max_children_per_line(6)
        self.flow.set_min_children_per_line(6)
        self.flow.set_row_spacing(4)
        self.flow.set_column_spacing(4)
        self.flow.connect("child-activated", lambda _f, tile: self.open_items([tile.item]))
        # Dragging a tile out is started by hand: with several tiles selectable
        # the flow box takes a pressed pointer's motion for rubber-band selection,
        # so a drag source on it or on a tile never sees the pointer move. Its
        # "event" signal comes before that, and starts the drag past GTK's
        # threshold.
        self.pressed = None
        self.press_at = None
        self.flow.connect("button-press-event", self.on_flow_button)
        self.flow.connect("event", self.on_flow_event)
        self.connect("drag-begin", self.on_drag_out_begin)
        self.connect("drag-data-get", self.on_drag_data_get)
        self.connect("drag-end", self.on_drag_out_end)
        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroll.set_propagate_natural_height(True)
        self.scroll.set_max_content_height(2 * (TILE + 52))
        # Kinetic scrolling takes every press to see whether it starts a swipe,
        # and a tile pressed to be dragged out would never start its drag.
        self.scroll.set_kinetic_scrolling(False)
        self.scroll.set_capture_button_press(False)
        self.scroll.add(self.flow)
        # The flow box scrolls the list itself while something is dragged over
        # it; without the scroller's adjustments it has nothing to scroll.
        self.flow.set_vadjustment(self.scroll.get_vadjustment())
        self.flow.set_hadjustment(self.scroll.get_hadjustment())
        panel.pack_start(self.scroll, False, False, 0)

        self.drag_dest_set(Gtk.DestDefaults.MOTION | Gtk.DestDefaults.HIGHLIGHT,
                           DROP_TARGETS, Gdk.DragAction.COPY)
        self.connect("drag-motion", self.on_drag_motion)
        self.connect("drag-leave", self.on_drag_leave)
        self.connect("drag-drop", self.on_drag_drop)
        self.connect("drag-data-received", self.on_drag_data_received)
        self.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.connect("enter-notify-event", self.on_enter)
        self.connect("leave-notify-event", self.on_leave)
        self.connect("key-press-event", self.on_key)
        self.connect("delete-event", lambda *_: self.service.hide() or True)

        panel.show_all()
        self.refresh()

    def _button(self, icon, tip, handler):
        button = Gtk.Button.new_from_icon_name(icon, Gtk.IconSize.MENU)
        button.set_tooltip_text(tip)
        button.set_relief(Gtk.ReliefStyle.NONE)
        button.get_style_context().add_class("shelf-button")
        button.connect("clicked", handler)
        return button

    # -------------------------------------------------------------- contents

    def refresh(self):
        chosen = {tile.item["id"] for tile in self.flow.get_selected_children()}
        for child in self.flow.get_children():
            self.flow.remove(child)
        for item in self.shelf.items:
            tile = Tile(self, item)
            self.flow.add(tile)
            tile.show_all()
            if item["id"] in chosen:
                self.flow.select_child(tile)
        empty = not self.shelf.items
        self.empty.set_visible(empty)
        self.scroll.set_visible(not empty)
        self.summary.set_text("" if empty else self.shelf.summary())
        self.zip_button.set_sensitive(bool(self.shelf.paths()))
        self.all_handle.set_visible(len(self.shelf.paths()) > 1)
        self.clear_button.set_sensitive(not empty)
        self.place()

    def chosen(self):
        """The selected items, or all of them when none is selected."""
        selected = [tile.item for tile in self.flow.get_selected_children()]
        return selected or list(self.shelf.items)

    def place(self):
        """Under the island: centred on the shell's anchor, or on the work area's top."""
        display = Gdk.Display.get_default()
        monitor = display.get_primary_monitor() or display.get_monitor(0)
        area = monitor.get_workarea()
        width, _ = self.get_size()
        width = max(width, WIDTH)
        if self.anchor:
            x, y = self.anchor
            x -= width // 2
            y += 6
        else:
            x = area.x + (area.width - width) // 2
            y = area.y + 6
        x = max(area.x, min(x, area.x + area.width - width))
        self.move(x, max(area.y, y))

    # ------------------------------------------------------------ peek/hide

    def cancel_hide(self):
        if self.hide_source:
            GLib.source_remove(self.hide_source)
            self.hide_source = 0

    def hide_later(self, ms=PEEK_HIDE_MS):
        """A peek goes away by itself once the pointer has left it for ms."""
        self.cancel_hide()
        if self.peek and not self.hovered:
            self.hide_source = GLib.timeout_add(ms, self._hide_now)

    def _hide_now(self):
        self.hide_source = 0
        if self.peek and not self.hovered and not self.dragging_out:
            self.service.hide()
        return GLib.SOURCE_REMOVE

    def on_enter(self, _window, event):
        if event.detail != Gdk.NotifyType.INFERIOR:
            self.hovered = True
            self.cancel_hide()
        return False

    def on_leave(self, _window, event):
        if event.detail != Gdk.NotifyType.INFERIOR:
            self.hovered = False
            self.hide_later()
        return False

    # -------------------------------------------------------------- drop in

    def on_drag_motion(self, _widget, context, _x, _y, time):
        self.hovered = True
        self.cancel_hide()
        self.get_style_context().add_class("drop-over")
        return False   # DestDefaults.MOTION answers the source

    def on_drag_leave(self, _widget, _context, _time):
        self.hovered = False
        self.get_style_context().remove_class("drop-over")
        self.hide_later()

    def on_drag_drop(self, widget, context, _x, _y, time):
        """Pick what to ask the source for: its files first, then a picture, then words."""
        if Gtk.drag_get_source_widget(context) is not None:
            # One of the Shelf's own tiles let go over the Shelf: nothing to add.
            Gtk.drag_finish(context, False, False, time)
            return True
        offered = [target.name() for target in context.list_targets()]
        for wanted in ("text/uri-list", "image/png", "UTF8_STRING", "text/plain;charset=utf-8", "text/plain"):
            if wanted in offered:
                widget.drag_get_data(context, Gdk.Atom.intern(wanted, False), time)
                return True
        Gtk.drag_finish(context, False, False, time)
        return True

    def on_drag_data_received(self, _widget, context, _x, _y, data, info, time):
        added = []
        name = data.get_target().name() if data.get_target() else ""
        if name == "text/uri-list":
            uris = data.get_uris() or S.uris_from_text(data.get_text() or "")
            added = self.shelf.add_uris(uris)
        elif name == "image/png":
            raw = data.get_data()
            item = self.shelf.add_image(bytes(raw) if raw else b"")
            added = [item] if item else []
        else:
            item = self.shelf.add_text(data.get_text() or "")
            added = [item] if item else []
        # Never delete at the source: the Shelf only points at what it is given.
        Gtk.drag_finish(context, bool(added), False, time)
        self.get_style_context().remove_class("drop-over")
        if added:
            self.service.changed()
            self.flash(added)

    def flash(self, items):
        ids = {item["id"] for item in items}
        for tile in self.flow.get_children():
            if tile.item["id"] in ids:
                tile.get_style_context().add_class("just-added")
                GLib.timeout_add(900, lambda t=tile: t.get_style_context().remove_class("just-added") or False)

    # ------------------------------------------------------------- drag out

    def on_flow_button(self, flow, event):
        tile = flow.get_child_at_pos(int(event.x), int(event.y))
        self.pressed = tile
        self.press_at = (event.x_root, event.y_root) if event.button == 1 else None
        if tile is not None and event.button == 3 and event.type == Gdk.EventType.BUTTON_PRESS:
            if not tile.is_selected():
                self.flow.unselect_all()
                self.flow.select_child(tile)
            self.menu_for(event)
            return True
        return False

    def on_flow_event(self, _flow, event):
        if event.type == Gdk.EventType.MOTION_NOTIFY:
            return self.on_motion(event)
        if event.type == Gdk.EventType.BUTTON_RELEASE:
            self.press_at = None
        return False

    def on_motion(self, event):
        if self.pressed is None or self.press_at is None or self.dragging_out:
            return False
        if not os.path.exists(self.pressed.item["path"]):
            return False    # nothing to give: the file went
        if not event.state & Gdk.ModifierType.BUTTON1_MASK:
            self.press_at = None
            return False
        if not self.drag_check_threshold(int(self.press_at[0]), int(self.press_at[1]),
                                         int(event.x_root), int(event.y_root)):
            return False
        self.press_at = None
        targets = Gtk.TargetList.new(DRAG_TARGETS)
        self.drag_begin_with_coordinates(targets, Gdk.DragAction.COPY, 1, event, -1, -1)
        return True

    def on_drag_out_begin(self, _widget, context):
        """One tile, the one pressed (the flow box selects one at a time)."""
        tile = self.pressed
        self.dragging_out = [tile.item] if tile is not None and os.path.exists(tile.item["path"]) else []
        pixbuf = None
        if tile is not None:
            pixbuf = thumbnail(tile.item["path"], tile.mime, None)
        if pixbuf is not None:
            Gtk.drag_set_icon_pixbuf(context, pixbuf, pixbuf.get_width() // 2, pixbuf.get_height() // 2)
        else:
            Gtk.drag_set_icon_name(context, "text-x-generic" if tile and tile.item["kind"] == "note"
                                   else "document-send-symbolic", 0, 0)

    def on_drag_all_begin(self, _widget, context):
        self.dragging_out = [item for item in self.shelf.items if os.path.exists(item["path"])]
        Gtk.drag_set_icon_name(context, "edit-copy-symbolic", 0, 0)

    def on_drag_data_get(self, _widget, _context, data, info, _time):
        items = self.dragging_out
        if not items:
            return
        if info == TARGET_TEXT:
            if len(items) == 1 and items[0]["kind"] == "note":
                try:
                    data.set_text(Path(items[0]["path"]).read_text(encoding="utf-8"), -1)
                    return
                except OSError:
                    pass
            data.set_text("\n".join(item["path"] for item in items), -1)
            return
        data.set_uris([Path(item["path"]).as_uri() for item in items])

    def on_drag_out_end(self, *_):
        self.dragging_out = []
        self.pressed = None
        self.hide_later()

    # -------------------------------------------------------------- actions

    def menu_for(self, event):
        items = self.chosen()
        present = [item for item in items if os.path.exists(item["path"])]
        menu = Gtk.Menu()
        menu.get_style_context().add_class("shelf-menu")
        media = [i for i in present if (content_type(i["path"])[0].split("/")[0] in ("video", "audio", "image"))]

        def entry(label, handler, sensitive=True):
            menu_item = Gtk.MenuItem(label=label)
            menu_item.set_sensitive(sensitive)
            menu_item.connect("activate", lambda *_: handler())
            menu.append(menu_item)

        entry("Open", lambda: self.open_items(present), bool(present))
        entry("Quick Look", lambda: self.quick_look(present[0]), len(present) == 1)
        entry("Show in Files", lambda: self.show_in_files(present), bool(present))
        entry("Copy path", lambda: self.copy_paths(present), bool(present))
        menu.append(Gtk.SeparatorMenuItem())
        entry("Send to phone", lambda: self.send_to_phone(present), bool(present) and NEARBY_SHARE.exists())
        entry("Play on the TV", lambda: self.play_on_tv(media[0]),
              len(present) == 1 and len(media) == 1 and os.access(CAST_LAUNCH, os.X_OK))
        entry("Zip into Downloads", lambda: self.zip_items(present), bool(present))
        menu.append(Gtk.SeparatorMenuItem())
        entry("Take off the Shelf", lambda: self.remove_items(items))
        menu.show_all()
        menu.attach_to_widget(self, None)
        menu.popup_at_pointer(event)

    def open_items(self, items):
        for item in items:
            if os.path.exists(item["path"]):
                try:
                    Gio.AppInfo.launch_default_for_uri(Path(item["path"]).as_uri(), None)
                except GLib.Error as error:
                    self.say(error.message)

    def quick_look(self, item):
        bus_call(PREVIEWER, "ShowFile", GLib.Variant("(ssb)", (Path(item["path"]).as_uri(), "", False)))

    def show_in_files(self, items):
        uris = [Path(item["path"]).as_uri() for item in items]
        bus_call(FILE_MANAGER, "ShowItems", GLib.Variant("(ass)", (uris, "")))

    def copy_paths(self, items):
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clipboard.set_text("\n".join(item["path"] for item in items), -1)
        clipboard.store()
        self.say("Path copied" if len(items) == 1 else f"{len(items)} paths copied")

    def send_to_phone(self, items):
        subprocess.Popen(["/usr/bin/python3", str(NEARBY_SHARE), *[item["path"] for item in items]],
                         start_new_session=True)

    def play_on_tv(self, item):
        subprocess.Popen([str(CAST_LAUNCH), "--play", item["path"]], start_new_session=True)

    def remove_items(self, items):
        for item in items:
            self.shelf.remove(item["id"])
        self.service.changed()

    def clear_clicked(self, _button):
        """Clear asks once: it also throws away the words and pictures kept only here."""
        if not self.confirm_source:
            self.clear_button.get_style_context().add_class("confirm")
            self.clear_button.set_tooltip_text("Click again to clear everything")
            self.say("Click Clear again to take everything off")
            self.confirm_source = GLib.timeout_add(CONFIRM_MS, self._unconfirm)
            return
        self._unconfirm()
        self.shelf.clear()
        self.service.changed()

    def _unconfirm(self):
        if self.confirm_source:
            GLib.source_remove(self.confirm_source)
        self.confirm_source = 0
        self.clear_button.get_style_context().remove_class("confirm")
        self.clear_button.set_tooltip_text("Clear the Shelf")
        self.summary.set_text(self.shelf.summary() if self.shelf.items else "")
        return GLib.SOURCE_REMOVE

    def zip_chosen(self, _button):
        self.zip_items([item for item in self.chosen() if os.path.exists(item["path"])])

    def zip_items(self, items):
        """One archive in Downloads with every chosen item; it goes on the Shelf too."""
        paths = [item["path"] for item in items]
        if not paths:
            return
        folder = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD) or str(Path.home())
        target = S.unique_target(folder, S.zip_name(paths))
        self.say(f"Zipping into {target.name}…")

        def work():
            error = None
            try:
                Path(folder).mkdir(parents=True, exist_ok=True)
                with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
                    for disk, name in S.zip_members(paths):
                        archive.write(disk, name)
            except (OSError, zipfile.BadZipFile) as exc:
                error = str(exc)
                try:
                    target.unlink()
                except OSError:
                    pass
            GLib.idle_add(self._zipped, target, error)

        threading.Thread(target=work, daemon=True).start()

    def _zipped(self, target, error):
        if error:
            self.say(f"Zip failed: {error}")
        else:
            self.shelf.add_paths([str(target)])
            self.service.changed()
            self.say(f"{target.name} in Downloads")
        return GLib.SOURCE_REMOVE

    def say(self, text):
        self.summary.set_text(text)

    # ------------------------------------------------------------- keyboard

    def on_key(self, _window, event):
        key = Gdk.keyval_name(event.keyval)
        control = event.state & Gdk.ModifierType.CONTROL_MASK
        chosen = [tile.item for tile in self.flow.get_selected_children()]
        if key == "Escape":
            self.service.hide()
            return True
        if key in ("Delete", "BackSpace") and chosen:
            self.remove_items(chosen)
            return True
        if key in ("Return", "KP_Enter") and chosen:
            self.open_items(chosen)
            return True
        if key == "space" and len(chosen) == 1:
            self.quick_look(chosen[0])
            return True
        if control and key in ("c", "C") and chosen:
            self.copy_paths(chosen)
            return True
        return False


class Service:
    def __init__(self, loop, shelf=None):
        self.loop = loop
        self.shelf = shelf or S.Shelf()
        self.connection = None
        self.window = None
        self.visible = False
        self.exit_source = 0
        self.schedule_exit()

    def ensure_window(self):
        if self.window is None:
            self.window = ShelfWindow(self)
        return self.window

    # ---------------------------------------------------------- show / hide

    def show(self, peek=False, anchor=None):
        window = self.ensure_window()
        if anchor is not None:
            window.anchor = anchor
        if not self.visible:
            window.peek = peek
            window.hovered = False
        elif not peek:
            window.peek = False      # asked for outright: it stays
        window.refresh()
        window.set_accept_focus(not window.peek)
        window.set_focus_on_map(not window.peek)
        window.show()
        window.place()
        if not window.peek:
            window.present_with_time(Gtk.get_current_event_time() or GLib.get_monotonic_time() // 1000)
        self.set_visible(True)
        self.cancel_exit()

    def hide(self):
        if self.window is not None:
            self.window.cancel_hide()
            self.window.hide()
        self.set_visible(False)
        self.schedule_exit()

    def toggle(self):
        if self.visible:
            self.hide()
        else:
            self.show()

    def set_visible(self, visible):
        if visible != self.visible:
            self.visible = visible
            self.emit_properties()

    def changed(self):
        if self.window is not None:
            self.window.refresh()
        self.emit_properties()

    # ---------------------------------------------------------------- D-Bus

    def on_call(self, _connection, _sender, _path, _interface, method, params, invocation):
        args = params.unpack()
        if method == "AddUris":
            added = self.shelf.add_uris(list(args[0]))
            if added:
                self.changed()
                self.show(peek=True)
                self.window.flash(added)
                self.window.hide_later(PEEK_HIDE_MS * 2)
            invocation.return_value(None)
        elif method == "AddText":
            item = self.shelf.add_text(args[0])
            if item:
                self.changed()
                self.show(peek=True)
                self.window.hide_later(PEEK_HIDE_MS * 2)
            invocation.return_value(None)
        elif method == "Show":
            self.show()
            invocation.return_value(None)
        elif method == "Hide":
            self.hide()
            invocation.return_value(None)
        elif method == "Toggle":
            self.toggle()
            invocation.return_value(None)
        elif method == "ShowForDrag":
            self.show(peek=True, anchor=(int(args[0]), int(args[1])))
            self.window.cancel_hide()
            invocation.return_value(None)
        elif method == "DragEnd":
            if self.window is not None and self.visible:
                self.window.hide_later()
            invocation.return_value(None)
        elif method == "List":
            items = [dict(item, present=self.shelf.present(item)) for item in self.shelf.items]
            invocation.return_value(GLib.Variant("(s)", (json.dumps(items),)))
        elif method == "Remove":
            removed = self.shelf.remove(args[0])
            if removed:
                self.changed()
            invocation.return_value(None)
        elif method == "Clear":
            self.shelf.clear()
            self.changed()
            invocation.return_value(None)
        else:
            invocation.return_dbus_error("org.freedesktop.DBus.Error.UnknownMethod", method)

    def on_get(self, _connection, _sender, _path, _interface, prop):
        if prop == "Count":
            return GLib.Variant("u", len(self.shelf.items))
        if prop == "Visible":
            return GLib.Variant("b", self.visible)
        return None

    def emit_properties(self):
        if self.connection is None:
            return
        changed = {"Count": GLib.Variant("u", len(self.shelf.items)),
                   "Visible": GLib.Variant("b", self.visible)}
        self.connection.emit_signal(None, OBJECT_PATH, "org.freedesktop.DBus.Properties",
                                    "PropertiesChanged",
                                    GLib.Variant("(sa{sv}as)", (BUS_NAME, changed, [])))

    def register(self, connection):
        self.connection = connection
        node = Gio.DBusNodeInfo.new_for_xml(INTERFACE)
        connection.register_object(OBJECT_PATH, node.interfaces[0], self.on_call, self.on_get, None)

    # ----------------------------------------------------------------- exit

    def cancel_exit(self):
        if self.exit_source:
            GLib.source_remove(self.exit_source)
            self.exit_source = 0

    def schedule_exit(self):
        """Hidden for IDLE_EXIT_S, it quits; what is on it is already saved."""
        self.cancel_exit()
        self.exit_source = GLib.timeout_add_seconds(IDLE_EXIT_S, self._quit)

    def _quit(self):
        self.exit_source = 0
        if not self.visible:
            self.loop.quit()
        return GLib.SOURCE_REMOVE


def main(argv):
    GLib.set_prgname("adaptive-shelf")
    GLib.set_application_name("Shelf")
    Gtk.init(argv)
    load_css()
    loop = GLib.MainLoop()
    service = Service(loop)

    def lost(_connection, _name):
        # Another Shelf has the name: this one has nothing to do.
        loop.quit()

    Gio.bus_own_name(Gio.BusType.SESSION, BUS_NAME, Gio.BusNameOwnerFlags.NONE,
                     lambda connection, _name: service.register(connection), None, lost)
    if "--show" in argv:
        GLib.idle_add(lambda: service.show() or False)
    loop.run()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
