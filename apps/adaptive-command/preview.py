"""What the palette's preview pane shows for a result's file or folder.

The pane beside the results is a glance, not Quick Look: the first lines of a text
file (around the matching line for an "In Files" hit), the first entries of a
folder or archive, a picture or a PDF's first page, and always the facts - kind,
size, when it changed. Which view a file gets is Quick Look's own rule
(apps/adaptive-quicklook/kinds.py), so the two never disagree.

describe() runs on a worker thread: it touches the disk and may run pdftoppm, but
never GTK. It reads at most READ_LIMIT bytes of any file.
"""

import hashlib
import os
import subprocess
import sys
import tarfile
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "adaptive-quicklook"))
import kinds as K  # noqa: E402

# Small on purpose: the pane shows about forty lines.
READ_LIMIT = 64 * 1024
TEXT_LINES = 40
LINE_CHARS = 160
# Lines shown above an "In Files" hit, so the match sits near the top with context.
CONTEXT_ABOVE = 6
LIST_ENTRIES = 14
CACHE = Path.home() / ".cache/adaptive-desktop/palette-previews"
CACHE_KEEP = 40

KIND_WORDS = {
    "folder": "Folder", "image": "Picture", "pdf": "PDF document", "video": "Video",
    "audio": "Audio", "markdown": "Markdown", "text": "Text", "archive": "Archive",
    "model": "3D model", "other": "File",
}


def home_relative(path):
    text = str(path)
    home = str(Path.home())
    if text == home:
        return "~"
    if text.startswith(home + os.sep):
        return "~" + text[len(home):]
    return text


def text_window(text, line=0, count=TEXT_LINES):
    """[(number, text)]: count lines of text, starting a little above line (1-based)
    when one is given. Tabs become four spaces and long lines are cut."""
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    start = max(1, line - CONTEXT_ABOVE) if line else 1
    start = min(start, max(1, len(lines) - count + 1)) if line else start
    out = []
    for number in range(start, min(len(lines), start + count - 1) + 1):
        body = lines[number - 1].replace("\t", "    ").rstrip("\r")
        if len(body) > LINE_CHARS:
            body = body[:LINE_CHARS - 1] + "…"
        out.append((number, body))
    return out


def read_head(path, limit=READ_LIMIT):
    """The first limit bytes, cut back to the last whole line when there is more."""
    with open(path, "rb") as handle:
        data = handle.read(limit + 1)
    if len(data) > limit:
        data = data[:limit]
        cut = data.rfind(b"\n")
        if cut > 0:
            data = data[:cut + 1]
    return data


def archive_head(path, count=LIST_ENTRIES):
    """(entries, total): the first count entries of a zip or tar as (name, is_dir).
    A tar is read only as far as it needs to be, so its total is a lower bound
    (None when there is more than was read)."""
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            infos = archive.infolist()
            return [(i.filename, i.is_dir()) for i in infos[:count]], len(infos)
    with tarfile.open(path) as archive:
        entries = []
        for member in archive:
            if len(entries) == count:
                return entries, None
            entries.append((member.name, member.isdir()))
        return entries, len(entries)


def _content_type(path):
    """(mime, description) as Files would say them, or empty strings."""
    try:
        from gi.repository import Gio
        info = Gio.File.new_for_path(str(path)).query_info(
            "standard::content-type", Gio.FileQueryInfoFlags.NONE, None)
        mime = info.get_content_type() or ""
        return mime, (Gio.content_type_get_description(mime) if mime else "")
    except Exception:  # noqa: BLE001 - GIO missing or the file went away
        return "", ""


def pdf_thumbnail(path, stat_result, cache=None):
    """A PNG of the PDF's first page, cached by path, size and time; None on failure."""
    cache = Path(cache or CACHE)
    key = hashlib.sha1(f"{path}\0{stat_result.st_size}\0{stat_result.st_mtime_ns}".encode()).hexdigest()
    target = cache / f"{key}.png"
    if target.exists():
        return str(target)
    cache.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(["pdftoppm", "-png", "-r", "48", "-f", "1", "-l", "1", "-singlefile",
                        str(path), str(target.with_suffix(""))],
                       capture_output=True, timeout=6, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    prune(cache)
    return str(target) if target.exists() else None


def prune(cache=None, keep=CACHE_KEEP):
    cache = Path(cache or CACHE)
    try:
        files = sorted(cache.glob("*.png"), key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return
    for old in files[keep:]:
        try:
            old.unlink()
        except OSError:
            pass


def describe(path, line=0, now=None, cache=None):
    """Everything the pane draws for path, as plain data:

    name, where, kind, facts (the grey line) and, depending on the kind,
    lines [(number, text)] with mark (the hit's line), entries [(name, is_dir)]
    with total, or image (a file to load at pane size).
    """
    path = Path(path)
    out = {"name": path.name or str(path), "where": home_relative(path.parent),
           "kind": "missing", "facts": "", "lines": [], "mark": 0,
           "entries": [], "total": 0, "image": None}
    try:
        st = path.stat()
    except OSError:
        out["facts"] = "No longer there"
        return out

    mime, described = _content_type(path)
    head = b""
    if not path.is_dir():
        try:
            with open(path, "rb") as handle:
                head = handle.read(4096)
        except OSError:
            out["kind"] = "other"
            out["facts"] = "Cannot be read"
            return out
    kind = K.kind_of(path, mime, head)
    out["kind"] = kind
    word = KIND_WORDS.get(kind, "File")
    if described and kind not in ("folder", "pdf"):
        word = described[:1].upper() + described[1:]
    extra = ""

    try:
        if kind == "folder":
            entries, total = K.folder_listing(path, LIST_ENTRIES)
            out["entries"] = [(name, is_dir) for name, is_dir, _ in entries]
            out["total"] = total
            extra = f"{total} item" + ("" if total == 1 else "s")
        elif kind in ("text", "markdown"):
            text = read_head(path).decode("utf-8", errors="replace")
            out["lines"] = text_window(text, line)
            out["mark"] = line
            extra = word
        elif kind == "archive":
            entries, total = archive_head(path)
            out["entries"] = entries
            out["total"] = total
            extra = word if total is None else f"{word} · {total} item" + ("" if total == 1 else "s")
        elif kind == "image":
            out["image"] = str(path)
            extra = word
        elif kind == "pdf":
            info = ""
            try:
                info = subprocess.run(["pdfinfo", str(path)], capture_output=True,
                                      text=True, timeout=4).stdout
            except (OSError, subprocess.SubprocessError):
                pass
            pages = K.pdf_pages(info)
            extra = f"PDF · {pages} page" + ("" if pages == 1 else "s") if pages else "PDF document"
            out["image"] = pdf_thumbnail(path, st, cache)
        else:
            extra = word
    except (OSError, ValueError, tarfile.TarError, zipfile.BadZipFile, EOFError):
        extra = word

    out["facts"] = K.subtitle(kind, None if kind == "folder" else st.st_size,
                              st.st_mtime, extra, now if now is not None else time.time())
    return out
