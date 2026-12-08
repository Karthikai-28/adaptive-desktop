"""The Shelf's contents - pure, so they can be checked without a display.

The Shelf holds things for a moment between two places: files and folders,
words, and pictures. A file or folder on the Shelf is only a reference: the Shelf
never moves, copies or deletes it. Words and pictures dropped on the Shelf have no
file of their own, so the Shelf writes one into its own folder (DATA); those, and
only those, are deleted when they are taken off.

The list survives a restart: it is kept in STATE as JSON, written atomically.
"""

import json
import os
import re
import time
import uuid
from pathlib import Path
from urllib.parse import unquote, urlparse

STATE = Path.home() / ".local/state/adaptive-desktop/shelf.json"
DATA = Path.home() / ".local/share/adaptive-desktop/shelf"
# More than this and the Shelf has stopped being a shelf.
LIMIT = 200
NOTE_TITLE_CHARS = 48


def path_of_uri(uri):
    """The local path a file:// URI names, or None for anything else."""
    parsed = urlparse(uri.strip())
    if parsed.scheme != "file" or parsed.netloc not in ("", "localhost"):
        return None
    path = unquote(parsed.path)
    return path if path.startswith("/") else None


def uris_from_text(text):
    """A text/uri-list: one URI a line, '#' lines are comments."""
    return [line.strip() for line in (text or "").splitlines()
            if line.strip() and not line.startswith("#")]


def note_title(text):
    """The first words of a note, as its name on the Shelf."""
    first = next((line.strip() for line in text.splitlines() if line.strip()), "")
    first = re.sub(r"\s+", " ", first)
    if len(first) > NOTE_TITLE_CHARS:
        first = first[:NOTE_TITLE_CHARS - 1].rstrip() + "…"
    return first or "Empty note"


class Shelf:
    def __init__(self, state=STATE, data=DATA, now=time.time):
        self.state = Path(state)
        self.data = Path(data)
        self.now = now
        self.items = self._load()

    # ------------------------------------------------------------- storage

    def _load(self):
        try:
            raw = json.loads(self.state.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        items = []
        for item in raw.get("items", []) if isinstance(raw, dict) else []:
            if (isinstance(item, dict) and item.get("kind") in ("file", "note", "image")
                    and isinstance(item.get("path"), str) and isinstance(item.get("id"), str)):
                items.append(item)
        return items[:LIMIT]

    def save(self):
        self.state.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.state.with_name(self.state.name + ".tmp")
        temporary.write_text(json.dumps({"version": 1, "items": self.items}, indent=1), encoding="utf-8")
        os.replace(temporary, self.state)

    def owns(self, path):
        """True for a file the Shelf wrote itself (a note or a picture), which it may delete."""
        try:
            return Path(path).resolve().parent == self.data.resolve()
        except OSError:
            return False

    # ------------------------------------------------------------- changes

    def _room(self):
        return LIMIT - len(self.items)

    def add_paths(self, paths):
        """Files and folders, by path. One already on the Shelf moves to the end
        instead of appearing twice. Returns the items added or moved."""
        added = []
        for path in paths:
            path = os.path.normpath(str(path))
            if not os.path.isabs(path):
                continue
            existing = next((i for i in self.items if i["kind"] == "file" and i["path"] == path), None)
            if existing is not None:
                self.items.remove(existing)
                self.items.append(existing)
                added.append(existing)
                continue
            if self._room() <= 0:
                break
            item = {"id": uuid.uuid4().hex[:12], "kind": "file", "path": path,
                    "name": os.path.basename(path) or path, "added": self.now()}
            self.items.append(item)
            added.append(item)
        if added:
            self.save()
        return added

    def add_uris(self, uris):
        """file:// URIs; anything else (a web link) becomes a note with the link."""
        paths, links = [], []
        for uri in uris:
            path = path_of_uri(uri)
            if path:
                paths.append(path)
            elif uri.strip():
                links.append(uri.strip())
        added = self.add_paths(paths)
        for link in links:
            item = self.add_text(link)
            if item:
                added.append(item)
        return added

    def add_text(self, text):
        """Words: kept in a note file of the Shelf's own."""
        if not text or not text.strip() or self._room() <= 0:
            return None
        self.data.mkdir(parents=True, exist_ok=True)
        ident = uuid.uuid4().hex[:12]
        target = self.data / f"note-{ident}.txt"
        target.write_text(text, encoding="utf-8")
        item = {"id": ident, "kind": "note", "path": str(target), "name": note_title(text),
                "added": self.now()}
        self.items.append(item)
        self.save()
        return item

    def add_image(self, png_bytes, name="Picture"):
        """A picture with no file (from the clipboard or a screenshot): kept as PNG."""
        if not png_bytes or self._room() <= 0:
            return None
        self.data.mkdir(parents=True, exist_ok=True)
        ident = uuid.uuid4().hex[:12]
        stamp = time.strftime("%Y-%m-%d %H.%M.%S", time.localtime(self.now()))
        target = self.data / f"{name} {stamp} {ident[:4]}.png"
        target.write_bytes(png_bytes)
        item = {"id": ident, "kind": "image", "path": str(target), "name": target.name,
                "added": self.now()}
        self.items.append(item)
        self.save()
        return item

    def remove(self, ident):
        """Take one item off. Only a file the Shelf wrote is deleted with it."""
        item = self.find(ident)
        if item is None:
            return False
        self.items.remove(item)
        if item["kind"] in ("note", "image") and self.owns(item["path"]):
            try:
                os.unlink(item["path"])
            except OSError:
                pass
        self.save()
        return True

    def clear(self):
        for item in list(self.items):
            self.remove(item["id"])
        self.items = []
        self.save()

    # ------------------------------------------------------------- reading

    def find(self, ident):
        return next((i for i in self.items if i["id"] == ident), None)

    def present(self, item):
        return os.path.exists(item["path"])

    def paths(self, idents=None):
        """The paths of the chosen items (all when idents is None) that still exist."""
        chosen = self.items if idents is None else [i for i in self.items if i["id"] in set(idents)]
        return [i["path"] for i in chosen if self.present(i)]

    def summary(self):
        """'3 items · 1 missing' - what the Shelf says about itself."""
        count = len(self.items)
        if not count:
            return "Drop files, words or pictures here"
        text = f"{count} item" + ("" if count == 1 else "s")
        missing = sum(1 for i in self.items if not self.present(i))
        if missing:
            text += f" · {missing} no longer there"
        return text


def zip_name(paths, now=None):
    """The archive Zip writes: named after the one item, or 'Shelf' and the time."""
    now = time.time() if now is None else now
    if len(paths) == 1:
        base = Path(paths[0]).name
        stem = base[:-len(Path(base).suffix)] if Path(base).suffix and not Path(paths[0]).is_dir() else base
        return f"{stem}.zip"
    return time.strftime("Shelf %Y-%m-%d %H.%M.zip", time.localtime(now))


def zip_members(paths):
    """(file on disk, name in the archive) for every file under the paths, each
    item under its own name; folders are walked, symbolic links are not followed."""
    members = []
    for path in paths:
        root = Path(path)
        if root.is_dir() and not root.is_symlink():
            for folder, dirs, files in os.walk(root):
                dirs.sort()
                for name in sorted(files):
                    full = Path(folder) / name
                    if full.is_symlink():
                        continue
                    members.append((str(full), str(Path(root.name) / full.relative_to(root))))
        elif root.is_file():
            members.append((str(root), root.name))
    return members


def unique_target(folder, name):
    """folder/name, or 'name 2', 'name 3' ... when that is taken."""
    folder = Path(folder)
    target = folder / name
    stem, suffix = Path(name).stem, Path(name).suffix
    number = 2
    while target.exists():
        target = folder / f"{stem} {number}{suffix}"
        number += 1
    return target
