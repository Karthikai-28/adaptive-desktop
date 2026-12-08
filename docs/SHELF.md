# Shelf

A place to put things down for a moment. Drag a file up to the clock in the middle of the
top bar (the island) and the Shelf opens under it; drop the file, go to where it is needed,
and drag it out of the Shelf into that window. Words and pictures can be dropped as well.

## Using it

| To | Do |
| --- | --- |
| Put a file down | Drag it up to the island, then onto the Shelf that opens under it |
| | Files: right-click ▸ Put on Shelf |
| | Command palette: select a file, Ctrl+Shift+S |
| | Quick Look: the Shelf button (or Ctrl+Shift+S) |
| Open the Shelf | Super+Ctrl+S (again hides it) |
| Take one out | Drag its tile into any window that takes files |
| Take everything out | Drag the copy handle in the Shelf's header |
| Act on one | Right-click: Open, Quick Look, Show in Files, Copy path, Send to phone, Play on the TV, Zip into Downloads, Take off the Shelf |
| Keys (when opened with Super+Ctrl+S) | Enter opens, Space is Quick Look, Delete takes it off, Ctrl+C copies the path, Esc hides |
| Clear it | The eraser button, twice (the second click within three seconds) |

A Shelf that opened for a drag, or to show something just added, hides itself 1.6 s after
the pointer last left it. Opened with Super+Ctrl+S it stays until Esc, the close button or
Super+Ctrl+S again.

## What it keeps, and what it never does

- A file or folder on the Shelf is only a reference. The Shelf never moves, copies or deletes
  it: a drop is always taken as a copy (the source app is never asked to delete), and taking
  it off the Shelf or Clear leave the file where it is. A file that has gone since shows dimmed.
- Words and pictures have no file of their own, so the Shelf writes one into
  `~/.local/share/adaptive-desktop/shelf/`. Those, and only files in that folder, are deleted
  when taken off. A web link dropped on it becomes a note with the link.
- The list is `~/.local/state/adaptive-desktop/shelf.json`, written atomically; it survives a
  restart. At most 200 items.
- Zip writes one archive into Downloads (named after the one item, or `Shelf <time>.zip`),
  folders whole, symbolic links left out, and puts the archive on the Shelf.

## How it works

- `apps/adaptive-shelf/shelf.py` (GTK 3) answers `org.adaptive.Shelf` on the session bus and
  is started by D-Bus when first asked (service file from `./install.sh --only shelf`). It
  quits after ten minutes hidden; what is on it is already saved. Methods: `AddUris(as)`,
  `AddText(s)`, `Show`, `Hide`, `Toggle`, `ShowForDrag(ii)`, `DragEnd`, `List() -> s` (JSON),
  `Remove(s)`, `Clear`; properties `Count`, `Visible` (with PropertiesChanged).
- `apps/adaptive-shelf/store.py` is the pure part: the list, notes and pictures, Zip's names
  and members, the rule that only the Shelf's own files are ever deleted.
- The shell (`shell/adaptive-shell@local/shelfDrop.js`): GNOME 42's shell cannot take a drop
  from another app, so it only watches. `Main.xdndHandler` feeds a drag over the shell's chrome
  to the drag monitors; when the drag is within 220 px of the island's centre and above its
  bottom, the shell calls `ShowForDrag(x, y)` with the island's bottom centre, once per drag,
  and `DragEnd` when the drag leaves the chrome or ends. With no Shelf running or installable
  nothing is called.
- The tiles are dragged out by hand from the flow box (GTK's flow box takes a pressed pointer
  for its own selection otherwise); one tile at a time, or everything with the header handle.

## Checks

- `scripts/verify-shelf.py --pure`: the rules (in `verify-all.sh --quick`).
- `scripts/verify-shelf.py [--shots DIR]`: the Shelf on its own Xvfb, bus and HOME, started by
  D-Bus activation; methods and properties, peeks, a file dragged in from another app offered
  as copy or move (it stays where it was), words dragged in, a tile and everything dragged out
  into another app, Remove and Clear, Files' Put on Shelf against it.
- `scripts/verify-shell-nested.sh --extra scripts/verify-shelf-nested.sh`: the shell half in a
  nested GNOME Shell, against a stand-in Shelf.
- Live only (X11): a real drag from Files to the island on this desktop.
