"""What a file is, for Quick Look - pure, so it can be checked without a display.

Quick Look shows one file large. Which view it gets (picture, PDF pages, text with
highlighting, a player, an archive's list, a folder's list, a 3D scan's figures, or
just the facts) is decided here from the name, the MIME type GIO reports and the
first bytes of the file, never from the whole file.
"""

import os
import re
import stat
import tarfile
import time
import zipfile
from pathlib import Path

# The largest text read for a preview. A preview is a look, not an editor: past this
# the view says how much more there is.
TEXT_LIMIT = 256 * 1024
# Lines shown of a long text file.
TEXT_LINES = 4000
# Entries listed for a folder or an archive.
LIST_LIMIT = 500

IMAGE_TYPES = {
    "image/png", "image/jpeg", "image/gif", "image/webp", "image/bmp", "image/tiff",
    "image/x-icon", "image/vnd.microsoft.icon", "image/svg+xml", "image/x-portable-pixmap",
    "image/x-portable-graymap", "image/x-portable-bitmap", "image/x-tga", "image/avif", "image/heif",
}
ARCHIVE_TYPES = {
    "application/zip", "application/x-tar", "application/x-compressed-tar",
    "application/x-bzip-compressed-tar", "application/x-xz-compressed-tar",
    "application/gzip", "application/java-archive", "application/vnd.android.package-archive",
    "application/x-zstd-compressed-tar",
}
ARCHIVE_SUFFIXES = (".zip", ".jar", ".apk", ".whl", ".tar", ".tar.gz", ".tgz", ".tar.bz2",
                    ".tbz2", ".tar.xz", ".txz")
# Text that GIO calls something else.
TEXT_TYPES = {
    "application/json", "application/xml", "application/x-yaml", "application/toml",
    "application/javascript", "application/x-shellscript", "application/x-python",
    "application/x-perl", "application/x-ruby", "application/sql", "application/x-desktop",
    "application/x-sh", "application/x-csh", "application/x-zerosize", "application/x-subrip",
    "application/x-ipynb+json", "application/ld+json", "application/x-trash",
    "application/x-wine-extension-ini", "application/x-ros-launch", "application/pgp-keys",
}
TEXT_SUFFIXES = {
    ".txt", ".md", ".markdown", ".rst", ".py", ".js", ".mjs", ".ts", ".tsx", ".jsx", ".json",
    ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".sh", ".bash", ".zsh", ".c", ".h", ".cc",
    ".cpp", ".hpp", ".rs", ".go", ".java", ".kt", ".kts", ".gradle", ".css", ".scss", ".html",
    ".htm", ".xml", ".urdf", ".xacro", ".sdf", ".launch", ".msg", ".srv", ".action", ".csv",
    ".tsv", ".log", ".sql", ".lua", ".rb", ".pl", ".cmake", ".mk", ".service", ".timer",
    ".desktop", ".gitignore", ".env.example", ".patch", ".diff", ".tex", ".bib", ".ino", ".vue",
    ".svelte", ".dart", ".swift", ".m", ".r", ".jl", ".proto", ".dockerfile", ".srt", ".vtt",
}
TEXT_NAMES = {"Makefile", "Dockerfile", "CMakeLists.txt", "LICENSE", "README", "AUTHORS",
              "Containerfile", "Vagrantfile", "Gemfile", "Procfile", "COPYING"}
# GtkSourceView language ids for names its own guess gets wrong or misses.
LANGUAGE_BY_SUFFIX = {
    ".launch": "xml", ".urdf": "xml", ".xacro": "xml", ".sdf": "xml", ".msg": "c",
    ".srv": "c", ".action": "c", ".ino": "cpp", ".service": "ini", ".timer": "ini",
    ".kts": "kotlin", ".gradle": "groovy", ".tsx": "typescript", ".mjs": "js",
}
MARKDOWN_SUFFIXES = {".md", ".markdown"}


def kind_of(path, mime=None, head=b""):
    """The view for a file: folder, image, pdf, video, audio, markdown, text, archive,
    model (a 3D scan or mesh), or other. mime is GIO's content type; head is the first
    few kilobytes, used to tell text from binary when the type says neither."""
    path = Path(path)
    name = path.name
    suffix = path.suffix.lower()
    lower = name.lower()
    mime = (mime or "").lower()
    if mime == "inode/directory":
        return "folder"
    if suffix in (".ply", ".stl", ".obj", ".pcd") or mime in ("application/ply", "model/stl", "model/obj"):
        return "model"
    if suffix == ".pdf" or mime == "application/pdf":
        return "pdf"
    if mime in IMAGE_TYPES or (mime.startswith("image/") and mime not in ("image/x-xcf",)):
        return "image"
    if mime.startswith("video/") or suffix in (".mkv", ".webm", ".mp4", ".mov", ".avi", ".m4v"):
        return "video"
    if mime.startswith("audio/") or suffix in (".mp3", ".ogg", ".oga", ".flac", ".wav", ".m4a", ".opus"):
        return "audio"
    if mime in ARCHIVE_TYPES or lower.endswith(ARCHIVE_SUFFIXES):
        return "archive"
    if suffix in MARKDOWN_SUFFIXES or mime == "text/markdown":
        return "markdown"
    if (mime.startswith("text/") or mime in TEXT_TYPES or suffix in TEXT_SUFFIXES
            or name in TEXT_NAMES or lower.startswith(".") and looks_like_text(head)):
        return "text"
    if looks_like_text(head):
        return "text"
    return "other"


def looks_like_text(head):
    """True when the first bytes read as UTF-8 text with no NUL bytes."""
    if not head:
        return False
    if b"\x00" in head:
        return False
    try:
        head.decode("utf-8")
    except UnicodeDecodeError as error:
        # A multi-byte character cut by the end of the sample is still text.
        if error.start < len(head) - 4:
            return False
    return True


def language_for(path):
    """A GtkSourceView language id when the name decides it, else None (let it guess)."""
    path = Path(path)
    if path.name in ("CMakeLists.txt",):
        return "cmake"
    if path.name in ("Makefile",):
        return "makefile"
    if path.name in ("Dockerfile", "Containerfile"):
        return "docker"
    return LANGUAGE_BY_SUFFIX.get(path.suffix.lower())


def human_size(size):
    """1536 -> '1.5 KB'. Decimal units, as Files shows them."""
    if size < 1000:
        return f"{size} bytes" if size != 1 else "1 byte"
    for unit in ("KB", "MB", "GB", "TB"):
        size /= 1000.0
        if size < 1000 or unit == "TB":
            return f"{size:.1f} {unit}" if size < 100 else f"{size:.0f} {unit}"
    return f"{size:.0f} TB"


def age(mtime, now=None):
    """When a file was last changed, the way a person says it."""
    now = time.time() if now is None else now
    seconds = max(0, int(now - mtime))
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        minutes = seconds // 60
        return f"{minutes} min ago"
    local_then = time.localtime(mtime)
    local_now = time.localtime(now)
    if local_then.tm_yday == local_now.tm_yday and local_then.tm_year == local_now.tm_year:
        return "today " + time.strftime("%H:%M", local_then)
    if seconds < 2 * 86400 and (local_now.tm_yday - local_then.tm_yday) % 366 == 1:
        return "yesterday " + time.strftime("%H:%M", local_then)
    if local_then.tm_year == local_now.tm_year:
        return time.strftime("%d %b", local_then).lstrip("0")
    return time.strftime("%d %b %Y", local_then).lstrip("0")


def text_sample(path, limit=TEXT_LIMIT):
    """(text, truncated): up to limit bytes of the file as text, cut at a line end."""
    with open(path, "rb") as handle:
        data = handle.read(limit + 1)
    truncated = len(data) > limit
    if truncated:
        data = data[:limit]
        cut = data.rfind(b"\n")
        if cut > limit // 2:
            data = data[:cut + 1]
    text = data.decode("utf-8", errors="replace")
    lines = text.split("\n")
    if len(lines) > TEXT_LINES:
        text = "\n".join(lines[:TEXT_LINES]) + "\n"
        truncated = True
    return text, truncated


def folder_listing(path, limit=LIST_LIMIT):
    """(entries, total): entries are (name, is_dir, size) with folders first, then by
    name; hidden entries are left out the way Files leaves them out."""
    entries = []
    total = 0
    with os.scandir(path) as scan:
        for entry in scan:
            if entry.name.startswith("."):
                continue
            total += 1
            try:
                is_dir = entry.is_dir()
                size = 0 if is_dir else entry.stat().st_size
            except OSError:
                is_dir, size = False, 0
            entries.append((entry.name, is_dir, size))
    entries.sort(key=lambda item: (not item[1], item[0].casefold()))
    return entries[:limit], total


def archive_listing(path, limit=LIST_LIMIT):
    """(entries, total, unpacked): entries are (name, is_dir, size) in archive order."""
    entries = []
    total = 0
    unpacked = 0
    lower = str(path).lower()
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist():
                total += 1
                unpacked += info.file_size
                if len(entries) < limit:
                    entries.append((info.filename, info.is_dir(), info.file_size))
        return entries, total, unpacked
    if lower.endswith((".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz")) or tarfile.is_tarfile(path):
        with tarfile.open(path) as archive:
            for member in archive:
                total += 1
                unpacked += member.size
                if len(entries) < limit:
                    entries.append((member.name, member.isdir(), member.size))
        return entries, total, unpacked
    raise ValueError("not an archive Quick Look can read")


_PLY_ELEMENT = re.compile(r"^element\s+(\w+)\s+(\d+)", re.M)


def model_facts(path):
    """Figures from a 3D file's header: for PLY the element counts and format; for STL
    and OBJ what can be counted cheaply. A dict of label -> text."""
    path = Path(path)
    suffix = path.suffix.lower()
    facts = {}
    with open(path, "rb") as handle:
        head = handle.read(64 * 1024)
    if suffix == ".ply":
        end = head.find(b"end_header")
        header = head[:end if end >= 0 else len(head)].decode("ascii", errors="replace")
        match = re.search(r"^format\s+(\S+)", header, re.M)
        if match:
            facts["Format"] = match.group(1).replace("_", " ")
        for element, count in _PLY_ELEMENT.findall(header):
            label = {"vertex": "Points", "face": "Faces", "edge": "Edges"}.get(element, element.title())
            facts[label] = f"{int(count):,}"
        if re.search(r"^property\s+\w+\s+(red|r)\b", header, re.M):
            facts["Colour"] = "per point"
    elif suffix == ".stl":
        if head[:5].lower() == b"solid" and b"facet" in head:
            facts["Format"] = "ASCII STL"
        elif len(head) >= 84:
            triangles = int.from_bytes(head[80:84], "little")
            facts["Format"] = "binary STL"
            facts["Triangles"] = f"{triangles:,}"
    elif suffix == ".obj":
        text = head.decode("utf-8", errors="replace")
        facts["Format"] = "Wavefront OBJ"
        facts["Points (first 64 KB)"] = f"{len(re.findall(r'^v ', text, re.M)):,}"
    elif suffix == ".pcd":
        text = head.decode("ascii", errors="replace")
        match = re.search(r"^POINTS\s+(\d+)", text, re.M)
        if match:
            facts["Points"] = f"{int(match.group(1)):,}"
        match = re.search(r"^DATA\s+(\w+)", text, re.M)
        if match:
            facts["Format"] = f"PCD {match.group(1)}"
    return facts


def pdf_pages(pdfinfo_output):
    """Page count from pdfinfo's output, or 0 when it is missing."""
    match = re.search(r"^Pages:\s+(\d+)", pdfinfo_output or "", re.M)
    return int(match.group(1)) if match else 0


def pdf_title(pdfinfo_output):
    match = re.search(r"^Title:\s+(.+)$", pdfinfo_output or "", re.M)
    return match.group(1).strip() if match else ""


def subtitle(kind, size=None, mtime=None, extra="", now=None):
    """The grey line under the name: what it is, how big, when it changed."""
    parts = []
    if extra:
        parts.append(extra)
    if size is not None and kind != "folder":
        parts.append(human_size(size))
    if mtime is not None:
        parts.append("edited " + age(mtime, now))
    return " · ".join(parts)


def is_regular(path):
    try:
        return stat.S_ISREG(os.stat(path).st_mode)
    except OSError:
        return False


# GtkDirectionType values Files expects in SelectionEvent (gtk/gtkenums.h).
DIRECTION = {"Left": 4, "Right": 5, "Up": 2, "Down": 3, "Tab": 0, "ISO_Left_Tab": 1}


def selection_direction(keyname, view_kind=None):
    """The SelectionEvent direction for an arrow key in the previewer, or None.

    Every arrow goes to Files, whatever is shown: Files decides what it means, and its
    two views differ (the grid moves four ways, the list only up and down), which the
    previewer cannot see. Long text and PDFs scroll with Page Up/Down, Home/End and
    the wheel instead - the way GNOME's own previewer behaves."""
    return DIRECTION.get(keyname) if keyname in ("Left", "Right", "Up", "Down") else None


# Keys that scroll the view: (which end or how far, sign).
SCROLL_KEYS = {"Page_Up": ("page", -1), "Page_Down": ("page", 1), "KP_Page_Up": ("page", -1),
               "KP_Page_Down": ("page", 1), "Home": ("end", -1), "End": ("end", 1)}


# ---- Markdown, drawn as text with styles ---------------------------------------------------
_INLINE = re.compile(r"(`[^`\n]+`)|(\*\*[^*\n]+\*\*|__[^_\n]+__)|(\*[^*\s][^*\n]*\*|(?<!\w)_[^_\s][^_\n]*_(?!\w))"
                     r"|(!?\[[^\]\n]*\]\([^)\s]*\))")
_LINK = re.compile(r"(!?)\[([^\]\n]*)\]\(([^)\s]*)\)")


def _inline(text, base=()):
    """Runs (text, tags) for one line's inline marks: `code`, **bold**, *italic*, links."""
    runs = []
    position = 0
    for match in _INLINE.finditer(text):
        if match.start() > position:
            runs.append((text[position:match.start()], tuple(base)))
        token = match.group(0)
        if match.group(1):
            runs.append((token[1:-1], tuple(base) + ("code",)))
        elif match.group(2):
            runs.append((token[2:-2], tuple(base) + ("bold",)))
        elif match.group(3):
            runs.append((token[1:-1], tuple(base) + ("italic",)))
        else:
            link = _LINK.match(token)
            image, label, _target = link.groups()
            runs.append((f"[{label or 'picture'}]" if image else (label or _target), tuple(base) + ("link",)))
        position = match.end()
    if position < len(text):
        runs.append((text[position:], tuple(base)))
    return runs


def markdown_runs(text):
    """Markdown as a list of (text, tags) runs, newlines included. Tags: h1 h2 h3 bold
    italic code codeblock quote bullet link rule. Enough to read a README or notes the
    way they are meant to look; nothing is fetched and no HTML is interpreted."""
    runs = []
    fence = None
    for line in text.split("\n"):
        stripped = line.strip()
        if fence is not None:
            if stripped.startswith(fence):
                fence = None
                continue
            runs.append((line + "\n", ("codeblock",)))
            continue
        if stripped.startswith(("```", "~~~")):
            fence = stripped[:3]
            continue
        heading = re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", line)
        if heading:
            level = "h" + str(min(len(heading.group(1)), 3))
            runs.extend(_inline(heading.group(2), (level,)))
            runs.append(("\n", (level,)))
            continue
        if re.match(r"^\s*([-*_])(\s*\1){2,}\s*$", line):
            runs.append(("—" * 3 + "\n", ("rule",)))
            continue
        quote = re.match(r"^\s*>\s?(.*)$", line)
        if quote:
            runs.extend(_inline(quote.group(1), ("quote",)))
            runs.append(("\n", ("quote",)))
            continue
        bullet = re.match(r"^(\s*)[-*+]\s+(?:\[( |x|X)\]\s+)?(.*)$", line)
        if bullet:
            indent = "    " * (len(bullet.group(1).expandtabs(4)) // 2)
            box = {" ": "☐ ", "x": "☑ ", "X": "☑ "}.get(bullet.group(2) or "", "")
            runs.append((indent + "•  " + box, ("bullet",)))
            runs.extend(_inline(bullet.group(3)))
            runs.append(("\n", ()))
            continue
        numbered = re.match(r"^(\s*)(\d+)[.)]\s+(.*)$", line)
        if numbered:
            indent = "    " * (len(numbered.group(1).expandtabs(4)) // 2)
            runs.append((f"{indent}{numbered.group(2)}.  ", ("bullet",)))
            runs.extend(_inline(numbered.group(3)))
            runs.append(("\n", ()))
            continue
        runs.extend(_inline(line))
        runs.append(("\n", ()))
    merged = []
    for chunk, tags in runs:
        if merged and merged[-1][1] == tags:
            merged[-1] = (merged[-1][0] + chunk, tags)
        elif chunk:
            merged.append((chunk, tags))
    return merged


# A Space or Escape that reaches the window this soon after it appeared was not meant
# for it: the tail of the Space that opened it in Files, or typing elsewhere when the
# window took focus.
CLOSE_GRACE_MS = 300


def closes(keyname, since_shown_ms, repeat):
    """Does this key press close the preview? Space and Escape do, unless they come
    within CLOSE_GRACE_MS of the window appearing or are auto-repeats of a held key."""
    if keyname not in ("space", "Escape"):
        return False
    return not repeat and since_shown_ms >= CLOSE_GRACE_MS
