#!/usr/bin/env python3
"""Check Adaptive Quick Look: the pure rules always, the real previewer on a display.

    python3 scripts/verify-quicklook.py [--shots DIR]
    python3 scripts/verify-quicklook.py --pure      the rules only, no window (verify-all --quick)

It starts the previewer on a virtual display and a session bus of its own (never the
desktop's screen or bus, whatever DISPLAY says),
calls ShowFile the way Files does for a picture, a PDF, code, Markdown, a folder, an
archive, a 3D scan, audio, a video and an unknown file, and checks each time that the
window is up and drew something; then that arrow keys send SelectionEvent, that Space
closes it and Visible follows, that ShowFile with close_if_already_visible toggles,
and that it exits by itself in one-file mode. With --shots it keeps a screenshot of
every view.
"""

import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import wave
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
APP = REPO / "apps" / "adaptive-quicklook"
sys.path.insert(0, str(APP))
import kinds as K  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f" ({detail})" if detail and not ok else ""))
    if not ok:
        FAILED.append(name)


# ---- pure rules ------------------------------------------------------------------------------
def pure():
    check("folder", K.kind_of("/x", "inode/directory") == "folder")
    check("png", K.kind_of("a.png", "image/png") == "image")
    check("svg is a picture", K.kind_of("a.svg", "image/svg+xml") == "image")
    check("pdf by type", K.kind_of("a", "application/pdf") == "pdf")
    check("pdf by name", K.kind_of("a.PDF", "") == "pdf")
    check("python is text", K.kind_of("a.py", "text/x-python") == "text")
    check("json is text", K.kind_of("a.json", "application/json") == "text")
    check("launch file is text", K.kind_of("x.launch", "application/xml") == "text")
    check("markdown", K.kind_of("README.md", "text/markdown") == "markdown")
    check("Makefile by name", K.kind_of("Makefile", "", b"all:\n\techo") == "text")
    check("zip", K.kind_of("a.zip", "application/zip") == "archive")
    check("tar.gz", K.kind_of("a.tar.gz", "application/x-compressed-tar") == "archive")
    check("ply before anything", K.kind_of("scan.ply", "application/octet-stream") == "model")
    check("video", K.kind_of("a.mp4", "video/mp4") == "video")
    check("audio", K.kind_of("a.wav", "audio/x-wav") == "audio")
    check("unknown text sniffed", K.kind_of("notes", "application/octet-stream", b"hello\nworld\n") == "text")
    check("binary is other", K.kind_of("blob.bin", "application/octet-stream", b"\x00\x01\x02") == "other")
    check("empty head is not text", not K.looks_like_text(b""))
    check("cut UTF-8 still text", K.looks_like_text("é".encode() * 10 + "é".encode()[:1]))
    check("Latin-1 is not text", not K.looks_like_text(b"caf\xe9 au lait and more words here" * 3))
    check("language for urdf", K.language_for("robot.urdf") == "xml")
    check("language for CMakeLists", K.language_for("CMakeLists.txt") == "cmake")
    check("no language forced for .py", K.language_for("a.py") is None)
    check("bytes", K.human_size(999) == "999 bytes")
    check("one byte", K.human_size(1) == "1 byte")
    check("KB", K.human_size(1536) == "1.5 KB")
    check("MB", K.human_size(38_000_000) == "38.0 MB")
    check("GB rounds", K.human_size(512_000_000_000) == "512 GB")
    now = time.mktime((2026, 12, 8, 18, 0, 0, 0, 0, -1))
    check("age just now", K.age(now - 5, now) == "just now")
    check("age minutes", K.age(now - 600, now) == "10 min ago")
    check("age today", K.age(now - 3 * 3600, now) == "today 15:00")
    check("age yesterday", K.age(now - 20 * 3600, now).startswith("yesterday"))
    check("age this year", K.age(now - 40 * 86400, now) == "29 Oct")
    check("age future is just now", K.age(now + 50, now) == "just now")
    check("pdf pages", K.pdf_pages("Title: x\nPages:          12\n") == 12)
    check("pdf pages missing", K.pdf_pages("") == 0)
    check("pdf title", K.pdf_title("Title:   Lidar survey\nPages: 2") == "Lidar survey")
    check("subtitle", K.subtitle("text", 1536, now - 600, "Python script", now) == "Python script · 1.5 KB · edited 10 min ago")
    check("folder subtitle has no size", "KB" not in K.subtitle("folder", 4096, None, "Folder"))
    check("left moves", K.selection_direction("Left", "text") == 4)
    check("right moves", K.selection_direction("Right", "image") == 5)
    check("down goes to Files even for text (the list view needs it)", K.selection_direction("Down", "text") == 3)
    check("up is GTK_DIR_UP", K.selection_direction("Up", "pdf") == 2)
    check("page keys scroll", K.SCROLL_KEYS["Page_Down"] == ("page", 1) and K.SCROLL_KEYS["Home"] == ("end", -1))
    check("other keys do nothing", K.selection_direction("a", "image") is None)
    check("Space closes", K.closes("space", 900, False))
    check("Escape closes", K.closes("Escape", 900, False))
    check("Space right after opening is ignored", not K.closes("space", 120, False))
    check("a held Space (auto-repeat) is ignored", not K.closes("space", 2000, True))
    check("other keys never close", not K.closes("a", 5000, False))

    md = K.markdown_runs("# Title\n\nSome **bold**, *it*, `code` and [a link](http://x).\n"
                         "- [x] done\n1. one\n> said\n```\nx = 1 **not bold**\n```\n---\nsnake_case_name stays")
    check("markdown heading", md[0] == ("Title\n", ("h1",)), str(md[:2]))
    check("markdown bold/italic/code/link", [r for r in md if r[1] in (("bold",), ("italic",), ("code",), ("link",))]
          == [("bold", ("bold",)), ("it", ("italic",)), ("code", ("code",)), ("a link", ("link",))], str(md))
    check("markdown task list", ("\u2022  \u2611 ", ("bullet",)) in md)
    check("markdown numbered", ("1.  ", ("bullet",)) in md)
    check("markdown quote", ("said\n", ("quote",)) in md)
    check("markdown fence is literal", ("x = 1 **not bold**\n", ("codeblock",)) in md)
    check("markdown rule", any(t == ("rule",) for _, t in md))
    check("underscores inside words stay", md[-1] == ("snake_case_name stays\n", ()), str(md[-1]))
    check("markdown keeps every character of plain text", "".join(r[0] for r in K.markdown_runs("plain line")) == "plain line\n")
    check("unclosed fence does not swallow the error", K.markdown_runs("```\ncode")[-1] == ("code\n", ("codeblock",)))
    check("picture link shows its alt text", ("[logo]", ("link",)) in K.markdown_runs("![logo](a.png)"))

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        big = tmp / "big.txt"
        big.write_text("line\n" * 100_000)
        text, cut = K.text_sample(big)
        check("long text is cut", cut and text.count("\n") <= K.TEXT_LINES)
        small = tmp / "small.txt"
        small.write_text("a\nb\n")
        check("short text whole", K.text_sample(small) == ("a\nb\n", False))
        folder = tmp / "f"
        (folder / "sub").mkdir(parents=True)
        (folder / "b.txt").write_text("x")
        (folder / "A.txt").write_text("yy")
        (folder / ".hidden").write_text("z")
        entries, total = K.folder_listing(folder)
        check("folder: folders first, case-blind, hidden left out",
              [e[0] for e in entries] == ["sub", "A.txt", "b.txt"] and total == 3, str(entries))
        archive = tmp / "a.zip"
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr("dir/", "")
            z.writestr("dir/one.txt", "12345")
        entries, total, unpacked = K.archive_listing(archive)
        check("zip listing", total == 2 and unpacked == 5 and entries[1] == ("dir/one.txt", False, 5), str(entries))
        ply = tmp / "s.ply"
        ply.write_bytes(b"ply\nformat binary_little_endian 1.0\nelement vertex 1234\nproperty float x\n"
                        b"property uchar red\nelement face 10\nend_header\n\x00\x01")
        facts = K.model_facts(ply)
        check("ply facts", facts.get("Points") == "1,234" and facts.get("Faces") == "10"
              and facts.get("Colour") == "per point" and facts.get("Format") == "binary little endian", str(facts))
        stl = tmp / "m.stl"
        stl.write_bytes(b"\x00" * 80 + struct.pack("<I", 42) + b"\x00" * 50)
        check("binary stl", K.model_facts(stl).get("Triangles") == "42")
        notzip = tmp / "x.zip"
        notzip.write_text("nope")
        try:
            K.archive_listing(notzip)
            check("broken archive raises", False)
        except Exception:
            check("broken archive raises", True)


# ---- the real previewer --------------------------------------------------------------------
def make_pdf(path, pages=2):
    """A small valid PDF with a line of text on each page."""
    objects = ["<< /Type /Catalog /Pages 2 0 R >>",
               "<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join(f"{3 + 2 * i} 0 R" for i in range(pages)), pages)]
    for i in range(pages):
        stream = f"BT /F1 28 Tf 72 700 Td (Quick Look page {i + 1}) Tj ET".encode()
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {4 + 2 * i} 0 R "
                       f"/Resources << /Font << /F1 {3 + 2 * pages} 0 R >> >> >>")
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream.decode()}\nendstream")
    objects.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    path.write_bytes(bytes(out))


def fixtures(root):
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
    files = {}
    pixbuf = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 640, 400)
    pixbuf.fill(0x0A84FFFF)
    files["image"] = root / "camera_rig.png"
    pixbuf.savev(str(files["image"]), "png", [], [])
    files["pdf"] = root / "lidar_survey.pdf"
    make_pdf(files["pdf"], 3)
    files["text"] = root / "planner_node.py"
    files["text"].write_text("import rclpy\nfrom rclpy.node import Node\n\n\nclass Planner(Node):\n"
                             "    def __init__(self):\n        super().__init__('planner')\n"
                             "        self.declare_parameter('lane_width', 3.5)  # metres\n")
    files["markdown"] = root / "NOTES.md"
    files["markdown"].write_text("# Planner notes\n\nLane width is **3.5 m** on the ring road.\n\n- one\n- two\n")
    files["folder"] = root / "bags"
    files["folder"].mkdir()
    for name in ("run_01.db3", "run_02.db3", "metadata.yaml"):
        (files["folder"] / name).write_text("x" * 100)
    files["archive"] = root / "dataset.zip"
    with zipfile.ZipFile(files["archive"], "w") as z:
        z.writestr("dataset/a.csv", "1,2,3\n")
        z.writestr("dataset/b.csv", "4,5,6\n")
    files["model"] = root / "arm_scan.ply"
    files["model"].write_bytes(b"ply\nformat ascii 1.0\nelement vertex 3\nproperty float x\nproperty float y\n"
                               b"property float z\nend_header\n0 0 0\n1 0 0\n0 1 0\n")
    files["audio"] = root / "tone.wav"
    with wave.open(str(files["audio"]), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\x00\x10" * 8000)
    video = root / "clip.mp4"
    if subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=duration=2:size=320x240:rate=10",
                       "-pix_fmt", "yuv420p", str(video)], capture_output=True).returncode == 0:
        files["video"] = video
    files["other"] = root / "blob.bin"
    files["other"].write_bytes(bytes(range(256)) * 4)
    return files


def gdbus_call(method, *args):
    return subprocess.run(["gdbus", "call", "--session", "--dest", "org.gnome.NautilusPreviewer",
                           "--object-path", "/org/gnome/NautilusPreviewer",
                           "--method", f"org.gnome.NautilusPreviewer2.{method}", *args],
                          capture_output=True, text=True, timeout=10)


def visible():
    out = subprocess.run(["gdbus", "call", "--session", "--dest", "org.gnome.NautilusPreviewer",
                          "--object-path", "/org/gnome/NautilusPreviewer",
                          "--method", "org.freedesktop.DBus.Properties.Get",
                          "org.gnome.NautilusPreviewer2", "Visible"], capture_output=True, text=True, timeout=10)
    return "true" in out.stdout


def has_owner():
    """Is the name taken? Asked of the bus itself, so it never starts a previewer."""
    out = subprocess.run(["gdbus", "call", "--session", "--dest", "org.freedesktop.DBus", "--object-path",
                          "/org/freedesktop/DBus", "--method", "org.freedesktop.DBus.NameHasOwner",
                          "org.gnome.NautilusPreviewer"], capture_output=True, text=True, timeout=10)
    return "true" in out.stdout


def until(predicate, seconds=6.0):
    end = time.time() + seconds
    while time.time() < end:
        if predicate():
            return True
        time.sleep(0.1)
    return predicate()


def window_id():
    out = subprocess.run(["xdotool", "search", "--classname", "adaptive-quicklook"], capture_output=True, text=True).stdout.split()
    for wid in out:
        info = subprocess.run(["xwininfo", "-id", wid], capture_output=True, text=True).stdout
        if "IsViewable" in info and "Width: 1\n" not in info:
            return wid
    return None


def colours_in_window(wid, shot):
    """How many distinct colours the window shows - a blank window has a handful."""
    subprocess.run(["import", "-window", wid, str(shot)], capture_output=True, timeout=20)
    if not shot.exists():
        return 0
    out = subprocess.run(["identify", "-format", "%k", str(shot)], capture_output=True, text=True).stdout.strip()
    return int(out or 0)


def live(shots):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        files = fixtures(root)
        service = subprocess.Popen([sys.executable, str(APP / "quicklook.py")],
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        try:
            owned = until(has_owner, 10)
            check("service owns org.gnome.NautilusPreviewer", owned)
            check("it is the copy this check started", service.poll() is None)
            if not owned:
                return
            check("hidden at start", not visible())
            # Expected minimum colours per view: a pale-blue picture, text with highlighting, etc.
            for kind, path in files.items():
                uri = path.as_uri()
                result = gdbus_call("ShowFile", uri, "", "false")
                check(f"{kind}: ShowFile answered", result.returncode == 0, result.stderr.strip())
                check(f"{kind}: Visible", until(visible))
                time.sleep(2.5 if kind in ("pdf", "video", "audio") else 1.0)
                wid = window_id()
                check(f"{kind}: window is up", wid is not None)
                if wid:
                    shot = (shots or root) / f"quicklook-{kind}.png"
                    count = colours_in_window(wid, shot)
                    check(f"{kind}: window drew its content", count > 40, f"{count} colours")
            # Toggle: Space in Files sends close_if_already_visible=true while it is shown.
            gdbus_call("ShowFile", files["image"].as_uri(), "", "true")
            check("ShowFile with close_if_already_visible closes it", until(lambda: not visible()))
            gdbus_call("ShowFile", files["image"].as_uri(), "", "false")
            check("shown again", until(visible))
            # Arrow keys: SelectionEvent with GtkDirectionType RIGHT (5).
            monitor = subprocess.Popen(["gdbus", "monitor", "--session", "--dest", "org.gnome.NautilusPreviewer"],
                                       stdout=subprocess.PIPE, text=True)
            time.sleep(0.6)
            wid = window_id()
            subprocess.run(["xdotool", "windowactivate", "--sync", wid], capture_output=True)
            subprocess.run(["xdotool", "windowfocus", "--sync", wid], capture_output=True)
            subprocess.run(["xdotool", "key", "--window", wid, "Right"], capture_output=True)
            time.sleep(0.8)
            subprocess.run(["xdotool", "key", "--window", wid, "space"], capture_output=True)
            check("Space closes it", until(lambda: not visible()))
            monitor.terminate()
            seen = monitor.communicate(timeout=5)[0]
            check("Right sends SelectionEvent(5)", "SelectionEvent (uint32 5,)" in seen, seen[-300:])
            check("Visible change announced", "'Visible': <false>" in seen)
            gdbus_call("ShowFile", files["text"].as_uri(), "", "false")
            until(visible)
            gdbus_call("Close")
            check("Close hides it", until(lambda: not visible()))
            missing = gdbus_call("ShowFile", (root / "gone.txt").as_uri(), "", "false")
            check("a missing file is answered, not a crash", missing.returncode == 0 and until(visible) and service.poll() is None)
            gdbus_call("Close")
        finally:
            service.terminate()
            try:
                service.wait(5)
            except subprocess.TimeoutExpired:
                service.kill()
        log = service.stdout.read() if service.stdout else ""
        check("no Python errors in the previewer", "Traceback" not in log, log[-800:])

        one = subprocess.Popen([sys.executable, str(APP / "quicklook.py"), str(files["text"])])
        time.sleep(2.0)
        wid = window_id()
        if wid:
            subprocess.run(["xdotool", "windowfocus", "--sync", wid], capture_output=True)
            subprocess.run(["xdotool", "key", "--window", wid, "Escape"], capture_output=True)
        try:
            code = one.wait(8)
        except subprocess.TimeoutExpired:
            one.kill()
            code = None
        check("one-file mode exits when closed", code == 0, str(code))

        # D-Bus activation: with nothing running, ShowFile starts the previewer from the
        # service file, exactly as Files' first Space press does.
        if os.environ.get("XDG_DATA_HOME"):
            check("nothing runs before activation", until(lambda: not has_owner(), 10))
            started = gdbus_call("ShowFile", files["image"].as_uri(), "", "false")
            check("activated from the service file", started.returncode == 0 and until(visible, 15), started.stderr.strip())
            gdbus_call("Close")
            check("activated copy hides on Close", until(lambda: not visible()))


def main(argv):
    shots = None
    if "--shots" in argv:
        shots = Path(argv[argv.index("--shots") + 1])
        shots.mkdir(parents=True, exist_ok=True)
    if "--live-only" not in argv:
        pure()
    if "--pure" in argv:
        pass
    elif os.environ.get("ADAPTIVE_QL_PRIVATE_BUS") != "1":
        # The previewer always runs on a display and a session bus of its own: never on
        # the desktop's screen (it opens windows and presses keys in them) and never on
        # the desktop's bus (a real previewer may be running there). DISPLAY in the
        # environment is ignored on purpose; a terminal inside the session has one.
        if not shutil.which("xvfb-run") or not shutil.which("dbus-run-session"):
            print("skip: xvfb-run or dbus-run-session missing; the previewer itself was not checked")
        else:
            data = Path(tempfile.mkdtemp(prefix="ql-data-"))
            services = data / "dbus-1" / "services"
            services.mkdir(parents=True)
            template = (APP / "org.gnome.NautilusPreviewer.service").read_text()
            (services / "org.gnome.NautilusPreviewer.service").write_text(template.replace("@ADAPTIVE_REPO@", str(REPO)))
            env = dict(os.environ, ADAPTIVE_QL_PRIVATE_BUS="1", XDG_DATA_HOME=str(data))
            env.pop("DBUS_SESSION_BUS_ADDRESS", None)
            try:
                code = subprocess.run(["xvfb-run", "-a", "-s", "-screen 0 1920x1200x24", "dbus-run-session", "--",
                                       sys.executable, __file__, "--live-only", *argv[1:]], env=env).returncode
            finally:
                shutil.rmtree(data, ignore_errors=True)
            if code:
                FAILED.append("previewer on its own display and bus")
    if "--live-only" in argv:
        if os.environ.get("ADAPTIVE_QL_PRIVATE_BUS") != "1":
            print("refusing --live-only outside the private display and bus")
            return 2
        FAILED.clear()
        live(shots)
    if FAILED:
        print(f"\n{len(FAILED)} failed: " + ", ".join(FAILED))
        return 1
    print("\nQuick Look: all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
