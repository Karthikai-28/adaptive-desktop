#!/usr/bin/env python3
"""Adaptive Quick Look - Space shows a file at full size without opening an app.

    quicklook.py                 run as the previewer service (D-Bus activated)
    quicklook.py FILE            show one file, then exit when it closes

Files (the fork and stock Nautilus alike) asks for a preview over D-Bus: it calls
ShowFile on org.gnome.NautilusPreviewer2 when Space is pressed, and listens for
SelectionEvent to move to the next file when an arrow key is pressed here. That is
the interface GNOME's own previewer (sushi) offers; this program offers the same one,
drawn with the Adaptive tokens, and adds Put on Shelf and Send to phone. The command
palette and the Shelf call the same ShowFile.

GTK 3 on purpose: on this machine GTK 4 has no media backend and no GtkSourceView,
GTK 3 has both (gtksink, GtkSource 4).

It exits two minutes after the last preview closes, so it costs nothing while unused.
"""

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.parse
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("GtkSource", "4")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, GtkSource, Pango  # noqa: E402

try:
    gi.require_version("GdkX11", "3.0")
    from gi.repository import GdkX11  # noqa: E402
except (ValueError, ImportError):
    GdkX11 = None

try:
    gi.require_version("Gst", "1.0")
    from gi.repository import Gst  # noqa: E402
    Gst.init(None)
except (ValueError, ImportError):
    Gst = None

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "scripts"))
import kinds as K  # noqa: E402
import adaptive_tokens  # noqa: E402

BUS_NAME = "org.gnome.NautilusPreviewer"
OBJECT_PATH = "/org/gnome/NautilusPreviewer"
IDLE_EXIT_S = 120
NEARBY_SHARE = REPO / "extension" / "adaptive_files" / "nearby_share.py"
SHELF_NAME = "org.adaptive.Shelf"
SHELF_PATH = "/org/adaptive/Shelf"
PDF_RENDER_LIMIT = 60

INTERFACES = """
<node>
  <interface name="org.gnome.NautilusPreviewer2">
    <method name="ShowFile">
      <arg type="s" name="uri" direction="in"/>
      <arg type="s" name="window_handle" direction="in"/>
      <arg type="b" name="close_if_already_visible" direction="in"/>
    </method>
    <method name="Close"/>
    <signal name="SelectionEvent">
      <arg type="u" name="direction"/>
    </signal>
    <property name="Visible" type="b" access="read"/>
  </interface>
  <interface name="org.gnome.NautilusPreviewer">
    <method name="ShowFile">
      <arg type="s" name="uri" direction="in"/>
      <arg type="i" name="xid" direction="in"/>
      <arg type="b" name="close_if_already_visible" direction="in"/>
    </method>
    <method name="Close"/>
  </interface>
</node>
"""


def run_dir():
    base = Path(os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()) / "adaptive-quicklook"
    base.mkdir(parents=True, exist_ok=True)
    return base


def code_scheme_dir():
    """A GtkSourceView scheme made from the terminal tokens, so code here is coloured
    the way it is in the terminal, and no colour is written by hand."""
    term = adaptive_tokens.load().terminal()
    tokens = adaptive_tokens.load()
    a = term["ansi"]
    styles = {
        "text": f'foreground="{term["foreground"]}" background="{tokens.hex("surface.ground")}"',
        "current-line": f'background="{tokens.hex("surface.window")}"',
        "line-numbers": f'foreground="{tokens.hex("n7")}" background="{tokens.hex("surface.ground")}"',
        "selection": f'background="{tokens.hex("blue.deep")}" foreground="{tokens.hex("n11")}"',
        "def:comment": f'foreground="{a[8]}" italic="true"',
        "def:string": f'foreground="{a[2]}"',
        "def:special-char": f'foreground="{a[10]}"',
        "def:keyword": f'foreground="{a[12]}" bold="false"',
        "def:statement": f'foreground="{a[12]}"',
        "def:type": f'foreground="{a[6]}"',
        "def:builtin": f'foreground="{a[14]}"',
        "def:function": f'foreground="{a[13]}"',
        "def:number": f'foreground="{a[3]}"',
        "def:floating-point": f'foreground="{a[3]}"',
        "def:boolean": f'foreground="{a[3]}"',
        "def:constant": f'foreground="{a[11]}"',
        "def:preprocessor": f'foreground="{a[5]}"',
        "def:identifier": f'foreground="{term["foreground"]}"',
        "def:heading": f'foreground="{a[15]}" bold="true"',
        "def:emphasis": 'italic="true"',
        "def:strong-emphasis": 'bold="true"',
        "def:link-text": f'foreground="{a[12]}"',
        "def:link-destination": f'foreground="{a[8]}"',
        "def:inline-code": f'foreground="{a[10]}"',
        "def:error": f'foreground="{a[1]}"',
        "diff:added-line": f'foreground="{a[2]}"',
        "diff:removed-line": f'foreground="{a[1]}"',
        "xml:element-name": f'foreground="{a[12]}"',
        "xml:attribute-name": f'foreground="{a[14]}"',
        "bracket-match": f'background="{tokens.hex("surface.raised")}" bold="true"',
    }
    body = "\n".join(f'  <style name="{name}" {attrs}/>' for name, attrs in styles.items())
    folder = run_dir() / "styles"
    folder.mkdir(exist_ok=True)
    (folder / "adaptive.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<style-scheme id="adaptive" name="Adaptive" version="1.0">\n'
        '  <description>Adaptive Desktop terminal colours</description>\n'
        f"{body}\n</style-scheme>\n", encoding="utf-8")
    return folder


_XLIB = {}


def held_keys():
    """Keycodes held down right now (XQueryKeymap). A key already down when the window
    appears is the tail of a press meant for another window, so its repeats are ignored
    until it is released. Empty when this is not an X display."""
    try:
        if "display" not in _XLIB:
            import ctypes
            lib = ctypes.CDLL("libX11.so.6")
            lib.XOpenDisplay.restype = ctypes.c_void_p
            lib.XOpenDisplay.argtypes = [ctypes.c_char_p]
            lib.XQueryKeymap.argtypes = [ctypes.c_void_p, ctypes.c_char * 32]
            _XLIB["lib"] = lib
            _XLIB["display"] = lib.XOpenDisplay(None)
        if not _XLIB["display"]:
            return set()
        import ctypes
        keys = (ctypes.c_char * 32)()
        _XLIB["lib"].XQueryKeymap(_XLIB["display"], keys)
        return {byte * 8 + bit for byte in range(32) for bit in range(8) if keys.raw[byte] >> bit & 1}
    except OSError:
        return set()


def load_css():
    provider = Gtk.CssProvider()
    provider.load_from_path(str(HERE / "style.css"))
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def shelf_available():
    """True when the Shelf runs or can be started on the session bus."""
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        for method in ("ListNames", "ListActivatableNames"):
            names = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus",
                                  "org.freedesktop.DBus", method, None,
                                  GLib.VariantType("(as)"), Gio.DBusCallFlags.NONE, 500, None)
            if SHELF_NAME in names.unpack()[0]:
                return True
    except GLib.Error:
        pass
    return False


def put_on_shelf(uris):
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    def done(connection, result):
        try:
            connection.call_finish(result)
        except GLib.Error as error:
            print(f"adaptive-quicklook: Put on Shelf: {error.message}", file=sys.stderr)

    # A reply handler keeps the call (and its connection) until it is answered.
    bus.call(SHELF_NAME, SHELF_PATH, "org.adaptive.Shelf", "AddUris",
             GLib.Variant("(as)", (list(uris),)), None, Gio.DBusCallFlags.NONE, 3000, None, done)


class Preview(Gtk.Window):
    """The one Quick Look window. A new file replaces what it shows."""

    def __init__(self, service):
        super().__init__(title="Quick Look")
        self.service = service
        self.kind = None
        self.path = None
        self.uri = None
        self.player = None
        self.pdf_job = 0
        self.image_source = None
        self.set_role("adaptive-quicklook")
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        self.set_skip_taskbar_hint(True)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.get_style_context().add_class("adaptive-quicklook")
        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual is not None and screen.is_composited():
            self.set_visual(visual)
        self.toggle_media = None

        header = Gtk.HeaderBar()
        header.get_style_context().add_class("ql-header")
        header.set_show_close_button(False)
        self.title = Gtk.Label(xalign=0)
        self.title.get_style_context().add_class("ql-title")
        self.title.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        self.title.set_max_width_chars(48)
        self.sub = Gtk.Label(xalign=0)
        self.sub.get_style_context().add_class("ql-sub")
        self.sub.set_ellipsize(Pango.EllipsizeMode.END)
        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0, valign=Gtk.Align.CENTER)
        titles.pack_start(self.title, False, False, 0)
        titles.pack_start(self.sub, False, False, 0)
        self.icon = Gtk.Image()
        self.icon.set_pixel_size(22)
        lead = Gtk.Box(spacing=10)
        lead.pack_start(self.icon, False, False, 0)
        lead.pack_start(titles, False, False, 0)
        header.set_custom_title(Gtk.Box())
        header.pack_start(lead)

        self.close_button = self._icon_button("window-close-symbolic", "Close (Space)", self.hide_preview)
        self.open_button = Gtk.Button(label="Open")
        self.open_button.get_style_context().add_class("ql-primary")
        self.open_button.connect("clicked", lambda *_: self.open_default())
        self.phone_button = self._icon_button("phone-symbolic", "Send to phone (a QR code to scan)", self.send_to_phone)
        self.shelf_button = self._icon_button("view-dual-symbolic", "Put on Shelf (Ctrl+Shift+S)", self.to_shelf)
        for optional in (self.phone_button, self.shelf_button):
            optional.set_no_show_all(True)
        header.pack_end(self.close_button)
        header.pack_end(self.open_button)
        header.pack_end(self.phone_button)
        header.pack_end(self.shelf_button)
        self.set_titlebar(header)

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(120)
        self.stack.get_style_context().add_class("ql-body")
        self.add(self.stack)

        self.shown_at = 0
        self.keys_down = set()
        self.connect("key-press-event", self.on_key)
        self.connect("key-release-event", self.on_key_release)
        self.connect("focus-out-event", lambda *_: self.keys_down.clear())
        self.connect("delete-event", lambda *_: self.hide_preview() or True)
        self.connect("map", lambda *_: self.service.set_visible(True))
        self.connect("unmap", lambda *_: self.service.set_visible(False))

    def _icon_button(self, icon, tip, action):
        button = Gtk.Button.new_from_icon_name(icon, Gtk.IconSize.BUTTON)
        button.set_tooltip_text(tip)
        button.get_style_context().add_class("ql-icon")
        button.connect("clicked", lambda *_: action())
        return button

    # ---- showing --------------------------------------------------------------------------
    def show_uri(self, uri, handle=""):
        gfile = Gio.File.new_for_uri(uri)
        path = gfile.get_path()
        self.stop_media()
        self.pdf_job += 1
        self.uri = uri
        self.path = path
        for child in self.stack.get_children():
            self.stack.remove(child)
            child.destroy()
        try:
            info = gfile.query_info("standard::*,time::modified", Gio.FileQueryInfoFlags.NONE, None)
        except GLib.Error as error:
            self._show_message(Path(path or uri).name or uri, "Can't read this file", error.message, "dialog-error-symbolic")
            self._present(handle)
            return
        mime = info.get_content_type() or ""
        name = info.get_display_name()
        size = info.get_size()
        modified = info.get_modification_date_time()
        mtime = modified.to_unix() if modified else None
        head = b""
        if path and info.get_file_type() == Gio.FileType.REGULAR:
            try:
                with open(path, "rb") as handle_:
                    head = handle_.read(8192)
            except OSError:
                head = b""
        kind = K.kind_of(path or name, mime, head) if info.get_file_type() != Gio.FileType.DIRECTORY else "folder"
        self.kind = kind
        self.title.set_text(name)
        self.set_title(f"{name} \u2014 Quick Look")
        gicon = info.get_symbolic_icon() or info.get_icon()
        if gicon is not None:
            self.icon.set_from_gicon(gicon, Gtk.IconSize.LARGE_TOOLBAR)
        description = Gio.content_type_get_description(mime) if mime else ""
        self.sub.set_text(K.subtitle(kind, size, mtime, description))
        self._set_open_label(gfile, mime)
        self.shelf_button.set_visible(bool(path) and shelf_available())
        self.phone_button.set_visible(bool(path) and NEARBY_SHARE.exists())

        if not path:
            self._show_message(name, "Not on this computer", "Quick Look shows local files.", "network-server-symbolic")
        else:
            builder = getattr(self, "_view_" + kind, self._view_other)
            try:
                builder(path, info, mime)
            except Exception as error:  # a broken file must not take the previewer down
                self._show_message(name, "Can't preview this file", str(error), "dialog-warning-symbolic")
        self._present(handle)

    def _present(self, handle):
        self._size_for_kind()
        if not self.get_visible():
            self.shown_at = GLib.get_monotonic_time()
            self.keys_down = held_keys()
        self.show_all()
        self._transient_for(handle)
        self.present_with_time(Gtk.get_current_event_time() or GLib.get_monotonic_time() // 1000)

    def _transient_for(self, handle):
        """Stay above the Files window that asked, and go back to it on close."""
        if GdkX11 is None or not handle or not handle.startswith("x11:"):
            return
        try:
            xid = int(handle[4:], 16)
        except ValueError:
            return
        if not xid:
            return
        display = Gdk.Display.get_default()
        if not isinstance(display, GdkX11.X11Display):
            return
        try:
            parent = GdkX11.X11Window.foreign_new_for_display(display, xid)
        except Exception:
            parent = None
        own = self.get_window()
        if parent is not None and own is not None:
            own.set_transient_for(parent)

    def _size_for_kind(self):
        display = Gdk.Display.get_default()
        monitor = display.get_monitor_at_point(0, 0)
        pointer = display.get_default_seat().get_pointer() if display.get_default_seat() else None
        if pointer is not None:
            _screen, x, y = pointer.get_position()
            monitor = display.get_monitor_at_point(x, y)
        area = monitor.get_workarea()
        width = min(1100, int(area.width * 0.62))
        height = min(860, int(area.height * 0.78))
        if self.kind in ("audio", "other", "model"):
            width, height = min(620, width), min(420, height)
        elif self.kind in ("folder", "archive"):
            width, height = min(720, width), min(640, height)
        self.resize(width, height)

    def _set_open_label(self, gfile, mime):
        app = Gio.AppInfo.get_default_for_type(mime, False) if mime else None
        if self.kind == "folder":
            self.open_button.set_label("Open")
        elif app is not None:
            self.open_button.set_label(f"Open with {app.get_name()}")
        else:
            self.open_button.set_label("Open")
        self.open_button.set_sensitive(app is not None or self.kind == "folder")

    # ---- views ----------------------------------------------------------------------------
    def _scroller(self, child, hscroll=Gtk.PolicyType.AUTOMATIC):
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(hscroll, Gtk.PolicyType.AUTOMATIC)
        scroll.add(child)
        return scroll

    def _show_message(self, name, headline, detail, icon_name):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
        image = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.DIALOG)
        image.set_pixel_size(64)
        image.get_style_context().add_class("ql-big-icon")
        head = Gtk.Label(label=headline)
        head.get_style_context().add_class("ql-headline")
        body = Gtk.Label(label=detail)
        body.set_line_wrap(True)
        body.set_max_width_chars(60)
        body.get_style_context().add_class("ql-muted")
        for widget in (image, head, body):
            box.pack_start(widget, False, False, 0)
        self.title.set_text(name)
        self.stack.add_named(box, "message")

    def _view_image(self, path, info, mime):
        area = Gtk.DrawingArea()
        area.get_style_context().add_class("ql-canvas")
        try:
            animation = GdkPixbuf.PixbufAnimation.new_from_file(path)
        except GLib.Error as error:
            raise RuntimeError(error.message)
        if animation.is_static_image():
            pixbuf = animation.get_static_image()
            pixbuf = pixbuf.apply_embedded_orientation() or pixbuf
            self.image_source = ("static", pixbuf)
            facts = f"{pixbuf.get_width()} × {pixbuf.get_height()}"
        else:
            iterator = animation.get_iter(None)
            self.image_source = ("animation", iterator)
            facts = f"{animation.get_width()} × {animation.get_height()} · animated"
            def tick():
                if self.image_source is None or self.image_source[1] is not iterator or not area.get_mapped():
                    return False
                if iterator.advance(None):
                    area.queue_draw()
                return True
            GLib.timeout_add(max(20, iterator.get_delay_time() if iterator.get_delay_time() > 0 else 100), tick)
        self.sub.set_text(facts + " · " + self.sub.get_text())
        area.connect("draw", self._draw_image)
        self.stack.add_named(area, "image")

    def _draw_image(self, area, cr):
        if not self.image_source:
            return
        kind, source = self.image_source
        pixbuf = source if kind == "static" else source.get_pixbuf()
        width, height = area.get_allocated_width(), area.get_allocated_height()
        pad = 18
        scale = min((width - 2 * pad) / pixbuf.get_width(), (height - 2 * pad) / pixbuf.get_height(), 1.0)
        if scale <= 0:
            return
        draw_w, draw_h = pixbuf.get_width() * scale, pixbuf.get_height() * scale
        cr.translate((width - draw_w) / 2, (height - draw_h) / 2)
        cr.scale(scale, scale)
        Gdk.cairo_set_source_pixbuf(cr, pixbuf, 0, 0)
        cr.paint()

    def _view_text(self, path, info, mime, markdown=False):
        text, truncated = K.text_sample(path)
        manager = GtkSource.LanguageManager.get_default()
        language = None
        lang_id = "markdown" if markdown else K.language_for(path)
        if lang_id:
            language = manager.get_language(lang_id)
        if language is None:
            language = manager.guess_language(os.path.basename(path), mime or None)
        buffer = GtkSource.Buffer()
        if language is not None:
            buffer.set_language(language)
        buffer.set_style_scheme(self.service.scheme)
        buffer.set_highlight_matching_brackets(False)
        buffer.set_text(text)
        view = GtkSource.View(buffer=buffer)
        view.set_editable(False)
        view.set_cursor_visible(False)
        view.set_monospace(not markdown)
        view.set_show_line_numbers(not markdown and language is not None)
        view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR if markdown or language is None else Gtk.WrapMode.NONE)
        view.set_left_margin(18)
        view.set_right_margin(18)
        view.set_top_margin(14)
        view.set_bottom_margin(14)
        view.get_style_context().add_class("ql-text")
        if markdown:
            view.get_style_context().add_class("ql-prose")
        lines = text.count("\n") + (0 if text.endswith("\n") or not text else 1)
        extra = f"{lines:,} lines" + (" shown, more in the file" if truncated else "")
        self.sub.set_text(extra + " · " + self.sub.get_text())
        self.stack.add_named(self._scroller(view), "text")

    def _view_markdown(self, path, info, mime):
        text, truncated = K.text_sample(path)
        tokens = adaptive_tokens.load()
        mono = "JetBrains Mono, DejaVu Sans Mono, monospace"
        buffer = Gtk.TextBuffer()
        styles = {
            "h1": {"scale": 1.7, "weight": Pango.Weight.BOLD, "foreground": tokens.hex("text.primary"), "pixels-above-lines": 10, "pixels-below-lines": 6},
            "h2": {"scale": 1.35, "weight": Pango.Weight.BOLD, "foreground": tokens.hex("text.primary"), "pixels-above-lines": 8, "pixels-below-lines": 4},
            "h3": {"scale": 1.12, "weight": Pango.Weight.BOLD, "foreground": tokens.hex("text.primary"), "pixels-above-lines": 6},
            "bold": {"weight": Pango.Weight.BOLD, "foreground": tokens.hex("text.primary")},
            "italic": {"style": Pango.Style.ITALIC},
            "code": {"family": mono, "foreground": tokens.hex("blue.pale"), "background": tokens.hex("surface.card")},
            "codeblock": {"family": mono, "foreground": tokens.hex("text.secondary"), "paragraph-background": tokens.hex("surface.pane"), "left-margin": 30},
            "quote": {"style": Pango.Style.ITALIC, "foreground": tokens.hex("text.tertiary"), "left-margin": 34},
            "bullet": {"foreground": tokens.hex("accent")},
            "link": {"foreground": tokens.hex("blue.light"), "underline": Pango.Underline.SINGLE},
            "rule": {"foreground": tokens.hex("n6"), "justification": Gtk.Justification.CENTER},
        }
        for name, props in styles.items():
            tag = buffer.create_tag(name)
            for key, value in props.items():
                tag.set_property(key, value)
        for chunk, tags in K.markdown_runs(text):
            buffer.insert_with_tags_by_name(buffer.get_end_iter(), chunk, *tags)
        view = Gtk.TextView(buffer=buffer)
        view.set_editable(False)
        view.set_cursor_visible(False)
        view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        for setter, value in (("left", 26), ("right", 26), ("top", 18), ("bottom", 18)):
            getattr(view, f"set_{setter}_margin")(value)
        view.set_pixels_below_lines(3)
        view.get_style_context().add_class("ql-text")
        view.get_style_context().add_class("ql-prose")
        if truncated:
            self.sub.set_text("first part shown · " + self.sub.get_text())
        self.stack.add_named(self._scroller(view), "markdown")

    def _view_pdf(self, path, info, mime):
        try:
            out = subprocess.run(["pdfinfo", path], capture_output=True, text=True, timeout=10).stdout
        except (OSError, subprocess.TimeoutExpired):
            out = ""
        pages = K.pdf_pages(out)
        title = K.pdf_title(out)
        if pages:
            self.sub.set_text(f"{pages} page{'s' if pages != 1 else ''} · " + self.sub.get_text())
        if title and title.lower() not in ("untitled", Path(path).stem.lower()):
            self.sub.set_tooltip_text(title)
        column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16, halign=Gtk.Align.CENTER)
        column.get_style_context().add_class("ql-pages")
        thumbs = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        thumbs.get_style_context().add_class("ql-thumbs")
        paned = Gtk.Box(spacing=0)
        thumb_scroll = self._scroller(thumbs, Gtk.PolicyType.NEVER)
        thumb_scroll.set_size_request(118, -1)
        thumb_scroll.get_style_context().add_class("ql-thumb-scroll")
        page_scroll = self._scroller(column)
        page_scroll.set_hexpand(True)
        if pages > 1:
            paned.pack_start(thumb_scroll, False, False, 0)
        paned.pack_start(page_scroll, True, True, 0)
        self.stack.add_named(paned, "pdf")
        self.page_scroll = page_scroll
        spinner = Gtk.Spinner(active=True)
        spinner.set_size_request(32, 32)
        column.pack_start(spinner, False, False, 40)
        job = self.pdf_job
        folder = run_dir() / ("pdf-" + hashlib.sha1(f"{path}:{info.get_size()}".encode()).hexdigest()[:16])
        folder.mkdir(exist_ok=True)
        limit = min(pages or 1, PDF_RENDER_LIMIT)

        def render():
            for number in range(1, limit + 1):
                if job != self.pdf_job:
                    return
                png = folder / f"p-{number:04d}.png"
                if not png.exists():
                    prefix = folder / "tmp"
                    try:
                        subprocess.run(["pdftoppm", "-png", "-r", "110", "-f", str(number), "-l", str(number),
                                        "-singlefile", path, str(prefix)], capture_output=True, timeout=60)
                        produced = folder / "tmp.png"
                        if produced.exists():
                            produced.replace(png)
                    except (OSError, subprocess.TimeoutExpired):
                        pass
                GLib.idle_add(add_page, number, png)
            GLib.idle_add(done)

        def add_page(number, png):
            if job != self.pdf_job:
                return False
            if spinner.get_parent() is not None:
                column.remove(spinner)
            if not png.exists():
                label = Gtk.Label(label=f"Page {number} could not be drawn")
                label.get_style_context().add_class("ql-muted")
                column.pack_start(label, False, False, 0)
                label.show()
                return False
            pixbuf = GdkPixbuf.Pixbuf.new_from_file(str(png))
            width = min(pixbuf.get_width(), 820)
            scaled = pixbuf.scale_simple(width, int(pixbuf.get_height() * width / pixbuf.get_width()), GdkPixbuf.InterpType.BILINEAR)
            page = Gtk.Image.new_from_pixbuf(scaled)
            page.get_style_context().add_class("ql-page")
            column.pack_start(page, False, False, 0)
            page.show()
            if pages > 1:
                small = pixbuf.scale_simple(86, int(pixbuf.get_height() * 86 / pixbuf.get_width()), GdkPixbuf.InterpType.BILINEAR)
                button = Gtk.Button()
                button.set_image(Gtk.Image.new_from_pixbuf(small))
                button.set_tooltip_text(f"Page {number}")
                button.get_style_context().add_class("ql-thumb")
                button.connect("clicked", lambda *_: self._scroll_to(page))
                thumbs.pack_start(button, False, False, 0)
                button.show_all()
            return False

        def done():
            if job == self.pdf_job and pages > limit:
                label = Gtk.Label(label=f"The first {limit} of {pages} pages. Open the file for the rest.")
                label.get_style_context().add_class("ql-muted")
                column.pack_start(label, False, False, 8)
                label.show()
            return False

        threading.Thread(target=render, daemon=True).start()

    def _scroll_to(self, widget):
        allocation = widget.get_allocation()
        adjustment = self.page_scroll.get_vadjustment()
        adjustment.set_value(max(0, allocation.y - 12))

    def _view_folder(self, path, info, mime):
        entries, total = K.folder_listing(path)
        self.sub.set_text(f"{total:,} item{'s' if total != 1 else ''} · " + self.sub.get_text())
        self._list_view(entries, total, "folder")

    def _view_archive(self, path, info, mime):
        entries, total, unpacked = K.archive_listing(path)
        self.sub.set_text(f"{total:,} item{'s' if total != 1 else ''} · {K.human_size(unpacked)} unpacked · " + self.sub.get_text())
        self._list_view(entries, total, "archive")

    def _list_view(self, entries, total, kind):
        store = Gtk.ListStore(str, str, str)
        for name, is_dir, size in entries:
            icon = "folder-symbolic" if is_dir else "text-x-generic-symbolic"
            store.append([icon, name, "" if is_dir else K.human_size(size)])
        view = Gtk.TreeView(model=store)
        view.set_headers_visible(False)
        view.get_style_context().add_class("ql-list")
        icon_cell = Gtk.CellRendererPixbuf()
        name_cell = Gtk.CellRendererText(ellipsize=Pango.EllipsizeMode.MIDDLE)
        size_cell = Gtk.CellRendererText(xalign=1.0)
        column = Gtk.TreeViewColumn("Name")
        column.pack_start(icon_cell, False)
        column.pack_start(name_cell, True)
        column.add_attribute(icon_cell, "icon-name", 0)
        column.add_attribute(name_cell, "text", 1)
        column.set_expand(True)
        view.append_column(column)
        view.append_column(Gtk.TreeViewColumn("Size", size_cell, text=2))
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        if not entries:
            label = Gtk.Label(label="Empty" if kind == "folder" else "No entries")
            label.get_style_context().add_class("ql-muted")
            label.set_vexpand(True)
            box.pack_start(label, True, True, 0)
        else:
            box.pack_start(self._scroller(view), True, True, 0)
        if total > len(entries):
            more = Gtk.Label(label=f"{total - len(entries):,} more not shown")
            more.get_style_context().add_class("ql-muted")
            box.pack_start(more, False, False, 8)
        self.stack.add_named(box, "list")

    def _view_model(self, path, info, mime):
        facts = K.model_facts(path)
        grid = Gtk.Grid(column_spacing=24, row_spacing=10, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        image = Gtk.Image.new_from_icon_name("applications-graphics-symbolic", Gtk.IconSize.DIALOG)
        image.set_pixel_size(64)
        image.get_style_context().add_class("ql-big-icon")
        grid.attach(image, 0, 0, 2, 1)
        for row, (label, value) in enumerate(facts.items() or [("Format", "3D model")], start=1):
            key = Gtk.Label(label=label, xalign=1)
            key.get_style_context().add_class("ql-muted")
            val = Gtk.Label(label=value, xalign=0)
            val.get_style_context().add_class("ql-fact")
            grid.attach(key, 0, row, 1, 1)
            grid.attach(val, 1, row, 1, 1)
        self.stack.add_named(grid, "model")

    def _view_other(self, path, info, mime):
        gicon = info.get_icon()
        image = Gtk.Image.new_from_gicon(gicon, Gtk.IconSize.DIALOG) if gicon else Gtk.Image()
        image.set_pixel_size(96)
        grid = Gtk.Grid(column_spacing=24, row_spacing=10, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        grid.attach(image, 0, 0, 2, 1)
        rows = [("Kind", Gio.content_type_get_description(mime) if mime else "Unknown"),
                ("Size", K.human_size(info.get_size())),
                ("Where", str(Path(path).parent).replace(str(Path.home()), "~", 1))]
        for row, (label, value) in enumerate(rows, start=1):
            key = Gtk.Label(label=label, xalign=1)
            key.get_style_context().add_class("ql-muted")
            val = Gtk.Label(label=value, xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE, max_width_chars=40)
            val.get_style_context().add_class("ql-fact")
            grid.attach(key, 0, row, 1, 1)
            grid.attach(val, 1, row, 1, 1)
        self.stack.add_named(grid, "other")

    def _view_video(self, path, info, mime):
        self._media(path, video=True)

    def _view_audio(self, path, info, mime):
        self._media(path, video=False)

    def _media(self, path, video):
        if Gst is None or Gst.ElementFactory.find("gtksink") is None:
            return self._view_other(path, Gio.File.new_for_path(path).query_info("standard::*", 0, None), "")
        playbin = Gst.ElementFactory.make("playbin", None)
        sink = Gst.ElementFactory.make("gtksink", None)
        playbin.set_property("uri", Gio.File.new_for_path(path).get_uri())
        if video:
            # gtksink takes only BGRx/BGRA; without a converter of its own some
            # decoders hand it YUV and the frame comes out as grey bands.
            chain = Gst.Bin.new("ql-video")
            convert = Gst.ElementFactory.make("videoconvert", None)
            chain.add(convert)
            chain.add(sink)
            convert.link(sink)
            chain.add_pad(Gst.GhostPad.new("sink", convert.get_static_pad("sink")))
            playbin.set_property("video-sink", chain)
        else:
            fake = Gst.ElementFactory.make("fakesink", None)
            playbin.set_property("video-sink", fake)
        self.player = playbin
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        if video:
            widget = sink.props.widget
            widget.set_vexpand(True)
            widget.get_style_context().add_class("ql-canvas")
            box.pack_start(widget, True, True, 0)
        else:
            image = Gtk.Image.new_from_icon_name("audio-x-generic-symbolic", Gtk.IconSize.DIALOG)
            image.set_pixel_size(96)
            image.set_vexpand(True)
            image.get_style_context().add_class("ql-big-icon")
            box.pack_start(image, True, True, 0)
        controls = Gtk.Box(spacing=10)
        controls.get_style_context().add_class("ql-controls")
        play = Gtk.Button.new_from_icon_name("media-playback-pause-symbolic", Gtk.IconSize.BUTTON)
        play.get_style_context().add_class("ql-icon")
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 1, 0.1)
        scale.set_draw_value(False)
        scale.set_hexpand(True)
        clock = Gtk.Label(label="0:00 / 0:00")
        clock.get_style_context().add_class("ql-muted")
        controls.pack_start(play, False, False, 0)
        controls.pack_start(scale, True, True, 0)
        controls.pack_start(clock, False, False, 0)
        box.pack_start(controls, False, False, 0)
        self.stack.add_named(box, "media")
        state = {"seeking": False}

        def fmt(ns):
            seconds = max(0, int(ns // Gst.SECOND))
            return f"{seconds // 60}:{seconds % 60:02d}" if seconds < 3600 else f"{seconds // 3600}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"

        def toggle(*_):
            _, current, _ = playbin.get_state(0)
            if current == Gst.State.PLAYING:
                playbin.set_state(Gst.State.PAUSED)
                play.set_image(Gtk.Image.new_from_icon_name("media-playback-start-symbolic", Gtk.IconSize.BUTTON))
            else:
                playbin.set_state(Gst.State.PLAYING)
                play.set_image(Gtk.Image.new_from_icon_name("media-playback-pause-symbolic", Gtk.IconSize.BUTTON))

        def update():
            if self.player is not playbin:
                return False
            ok_d, duration = playbin.query_duration(Gst.Format.TIME)
            ok_p, position = playbin.query_position(Gst.Format.TIME)
            if ok_d and duration > 0:
                state["seeking"] = True
                scale.set_range(0, duration / Gst.SECOND)
                if ok_p:
                    scale.set_value(position / Gst.SECOND)
                state["seeking"] = False
                clock.set_text(f"{fmt(position if ok_p else 0)} / {fmt(duration)}")
            return True

        def seek(widget):
            if not state["seeking"]:
                playbin.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH | Gst.SeekFlags.KEY_UNIT,
                                    int(widget.get_value() * Gst.SECOND))

        play.connect("clicked", toggle)
        scale.connect("value-changed", seek)
        self.toggle_media = toggle
        GLib.timeout_add(250, update)
        playbin.set_state(Gst.State.PLAYING)

    def stop_media(self):
        if self.player is not None:
            self.player.set_state(Gst.State.NULL)
            self.player = None
        self.toggle_media = None
        self.image_source = None

    # ---- actions --------------------------------------------------------------------------
    def hide_preview(self):
        self.stop_media()
        self.pdf_job += 1
        self.hide()
        self.service.schedule_exit()

    def open_default(self):
        if not self.uri:
            return
        try:
            Gio.AppInfo.launch_default_for_uri(self.uri, None)
        except GLib.Error as error:
            self.sub.set_text(error.message)
            return
        self.hide_preview()

    def send_to_phone(self):
        if self.path:
            subprocess.Popen(["/usr/bin/python3", str(NEARBY_SHARE), self.path], start_new_session=True)

    def to_shelf(self):
        if self.uri:
            try:
                put_on_shelf([self.uri])
                self.shelf_button.set_tooltip_text("On the Shelf")
            except GLib.Error as error:
                self.sub.set_text(error.message)

    def _scroll(self, how, sign):
        """Page Up/Down and Home/End on whatever scrolls in the view shown."""
        def scrollers(widget):
            if isinstance(widget, Gtk.ScrolledWindow):
                yield widget
            elif isinstance(widget, Gtk.Container):
                for child in widget.get_children():
                    yield from scrollers(child)
        current = self.stack.get_visible_child()
        found = list(scrollers(current)) if current is not None else []
        if not found:
            return False
        # A PDF has two: the thumbnails and the pages, which expand.
        scroller = next((each for each in found if each.get_hexpand()), found[0])
        adjustment = scroller.get_vadjustment()
        if how == "end":
            adjustment.set_value(adjustment.get_lower() if sign < 0 else adjustment.get_upper())
        else:
            adjustment.set_value(adjustment.get_value() + sign * adjustment.get_page_increment())
        return True

    def on_key_release(self, _widget, event):
        self.keys_down.discard(event.hardware_keycode)
        return False

    def on_key(self, _widget, event):
        name = Gdk.keyval_name(event.keyval) or ""
        ctrl = bool(event.state & Gdk.ModifierType.CONTROL_MASK)
        shift = bool(event.state & Gdk.ModifierType.SHIFT_MASK)
        repeat = event.hardware_keycode in self.keys_down
        self.keys_down.add(event.hardware_keycode)
        if name in ("Escape", "space") and not ctrl:
            since = (GLib.get_monotonic_time() - self.shown_at) // 1000
            if K.closes(name, since, repeat):
                self.hide_preview()
            return True
        if name in ("Return", "KP_Enter"):
            self.open_default()
            return True
        if ctrl and shift and name.lower() == "s":
            self.to_shelf()
            return True
        if name in ("k", "p") and getattr(self, "toggle_media", None):
            self.toggle_media()
            return True
        if name in K.SCROLL_KEYS and self._scroll(*K.SCROLL_KEYS[name]):
            return True
        direction = K.selection_direction(name, self.kind)
        if direction is not None:
            self.service.emit_selection(direction)
            return True
        return False


class Service:
    """The D-Bus side: ShowFile, Close, Visible and SelectionEvent."""

    def __init__(self, loop, keep_running):
        self.loop = loop
        self.keep_running = keep_running
        self.connection = None
        self.visible = False
        self.exit_source = 0
        self.window = None
        search = GtkSource.StyleSchemeManager.get_default()
        search.prepend_search_path(str(code_scheme_dir()))
        self.scheme = search.get_scheme("adaptive")

    def window_(self):
        if self.window is None:
            self.window = Preview(self)
        return self.window

    def show(self, uri, handle, close_if_visible):
        if self.exit_source:
            GLib.source_remove(self.exit_source)
            self.exit_source = 0
        if self.visible and close_if_visible:
            self.window_().hide_preview()
            return
        self.window_().show_uri(uri, handle)

    def close(self):
        if self.window is not None and self.visible:
            self.window.hide_preview()

    def set_visible(self, visible):
        if visible == self.visible:
            return
        self.visible = visible
        if self.connection is not None:
            self.connection.emit_signal(
                None, OBJECT_PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                GLib.Variant("(sa{sv}as)", ("org.gnome.NautilusPreviewer2", {"Visible": GLib.Variant("b", visible)}, [])))

    def emit_selection(self, direction):
        if self.connection is not None:
            self.connection.emit_signal(None, OBJECT_PATH, "org.gnome.NautilusPreviewer2",
                                        "SelectionEvent", GLib.Variant("(u)", (direction,)))

    def schedule_exit(self):
        if self.keep_running is False and self.exit_source == 0:
            self.exit_source = GLib.timeout_add_seconds(1, self._quit)
        elif self.keep_running is None and self.exit_source == 0:
            self.exit_source = GLib.timeout_add_seconds(IDLE_EXIT_S, self._quit)

    def _quit(self):
        self.exit_source = 0
        if not self.visible:
            self.loop.quit()
        return False

    # D-Bus
    def on_call(self, connection, sender, path, interface, method, params, invocation):
        if method == "ShowFile":
            uri, handle_or_xid, close_if = params.unpack()
            handle = handle_or_xid if isinstance(handle_or_xid, str) else (f"x11:{handle_or_xid:x}" if handle_or_xid else "")
            invocation.return_value(None)
            GLib.idle_add(self._idle, self.show, uri, handle, close_if)
        elif method == "Close":
            invocation.return_value(None)
            GLib.idle_add(self._idle, self.close)
        else:
            invocation.return_dbus_error("org.freedesktop.DBus.Error.UnknownMethod", method)

    @staticmethod
    def _idle(function, *args):
        function(*args)
        return False

    def on_get(self, connection, sender, path, interface, prop):
        if prop == "Visible":
            return GLib.Variant("b", self.visible)
        return None

    def register(self, connection):
        self.connection = connection
        node = Gio.DBusNodeInfo.new_for_xml(INTERFACES)
        for iface in node.interfaces:
            connection.register_object(OBJECT_PATH, iface, self.on_call,
                                       self.on_get if iface.name.endswith("2") else None, None)


def main(argv):
    GLib.set_prgname("adaptive-quicklook")
    GLib.set_application_name("Quick Look")
    loop = GLib.MainLoop()
    Gtk.init(None)
    load_css()
    one_file = argv[1] if len(argv) > 1 and not argv[1].startswith("-") else None
    service = Service(loop, keep_running=False if one_file else None)
    if one_file:
        uri = one_file if "://" in one_file else Gio.File.new_for_path(os.path.abspath(one_file)).get_uri()
        service.show(uri, "", False)
        try:
            loop.run()
        finally:
            clean_cache()
        return 0

    state = {"owned": False}

    def acquired(connection, name):
        state["owned"] = True
        service.schedule_exit()

    def lost(connection, name):
        if not state["owned"]:
            print("Another previewer already owns org.gnome.NautilusPreviewer", file=sys.stderr)
        loop.quit()

    Gio.bus_own_name(Gio.BusType.SESSION, BUS_NAME, Gio.BusNameOwnerFlags.NONE,
                     lambda connection, name: service.register(connection), acquired, lost)
    try:
        loop.run()
    finally:
        clean_cache()
    return 0


def clean_cache():
    """Pages drawn for PDFs are only for this run."""
    for folder in run_dir().glob("pdf-*"):
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
