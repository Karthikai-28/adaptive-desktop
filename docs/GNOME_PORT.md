# Running on GNOME 45+ and newer Ubuntu releases

Status: **done for Ubuntu 24.04 (GNOME 46) and 26.04 (GNOME 50)**, checked by
installing each in a virtual machine (`scripts/verify-ubuntu-release.sh`).
Ubuntu 22.04 (GNOME 42) is unchanged and remains the daily machine. The
release table is `config/ubuntu-releases.json`; what a machine gets is
`./bootstrap.sh --platform`.

## One source, two builds

GNOME 45 loads an extension as ES modules and cannot load a legacy one;
GNOME 42 cannot load ES modules. The source in `shell/adaptive-shell@local/`
stays written for GNOME 42 and stays the only place to edit.
`scripts/build-shell-esm.py` writes the GNOME 45+ build from it into
`.local/shell-esm/` - mechanically, no hand-kept second copy:

| GNOME 42 source | GNOME 45+ build |
| --- | --- |
| `const { Gio, St } = imports.gi;` | `import Gio from 'gi://Gio';` ... |
| `const Main = imports.ui.main;` | `import * as Main from 'resource:///org/gnome/shell/ui/main.js';` |
| `Me.imports.shade` | `import * as __m_shade from './shade.js'` |
| top-level `var` / `function` / `class` | the same, `export`ed |
| `ExtensionUtils.getCurrentExtension()` | `Me` from the generated `_esm.js` (dir, path, uuid, metadata) |
| `function enable()` / `disable()` | plus `export default class ... extends Extension` calling them |
| `metadata.json` `"shell-version": ["42"]` | the versions in `config/ubuntu-releases.json` (45-50) |

The build checks itself: every module parses as an ES module, and every name
one module uses from another is something that module exports
(`build-shell-esm.py --check`, part of `verify-all.sh --quick` through
`scripts/verify-platform.py`).

`scripts/sync-shell.sh` installs whichever build the running GNOME loads;
`install.sh --status` and `verify-shell-source.sh` compare the live copy
with that build.

## What GNOME changed, answered once: compat.js

A GNOME API that changed between 42 and 50 is called only through
`shell/adaptive-shell@local/compat.js`, which does exactly what the code did
before on GNOME 42:

| GNOME | Change | Helper |
| --- | --- | --- |
| 43 | The system menu (aggregate menu) became Quick Settings | `systemMenu()`, `systemMenuName()`: the Control Center, USB, ROS and system panels attach to whichever exists; both have `menu.box` and `_indicators` |
| 46 | `add_actor` removed; `St.ScrollView` takes `set_child` | `setScrollChild()`; plain parents use `add_child` (valid on 42 too) |
| 46 | `Shell.BlurEffect` `sigma` became `radius` (twice the value) | `blurProps()` |
| 46 | `MessageTray.Source` / `Notification` take one object; `addNotification` | `notificationSource()`, `showNotification()` |
| 43 | The Bluetooth indicator wraps its client and rfkill (`BtClient`) | `bluetoothClient()`, `bluetoothRfkill()` |
| 46 | A tray source's `icon-updated` is the `icon` property's `notify` | `SOURCE_ICON_CHANGED` |
| 46 | `Calendar.TimeLabel` removed; `NotificationMessage` moved to `messageList` | `notificationMessage()`, `notificationMessageTime()` |
| 46 | A notification's `updated` signal removed (its fields are properties) | `NOTIFICATION_UPDATED` |
| 48 | `St.ScrollView` lost `vscroll` / `hscroll`; the adjustment is a property | `scrollAdjustment()` |
| 49 | `Meta.Window.get_maximized()` and the flags of `maximize()` / `unmaximize()` removed | `maximizeFlags()`, `isMaximized()`, `maximize()`, `unmaximize()` |

`scripts/verify-platform.py` fails if any other module calls one of those
APIs directly, so a new use cannot slip past on 42 and break on 46.

Two rules that are not about one API, both found by a real 26.04 install:

- **Never add a property to `Main`.** On GNOME 45+ `Main` is an ES module
  namespace and read-only, so `Main._x = ...` throws there while working on 42.
  Shared shell state lives on `global` (the dynamic island is
  `global._dynamicIsland`). The platform check refuses the assignment.
- **Every GObject library the shell imports must be installed by
  `bootstrap.sh`**, or be part of GNOME Shell itself. One missing typelib
  stops the whole extension from loading (26.04's desktop no longer pulls in
  GUdev). The platform check compares the imports with the package list.

GNOME 48 replaced the flat notification section the shade swaps for its
per-app groups with a message view that groups by application itself. There
the shade keeps GNOME's list (it logs "staying stock"): the groups are
GNOME's, and the Focus timer's digest has no notification count.

What changed under the Python services rather than in GNOME, also found by
the VM installs: from Python 3.12 `asyncio.wait_for` no longer yields, so a
loop over audio that is already waiting starves every other task unless it
yields itself (Mario's listening loop does, once a frame); and aiohttp 3.9+
(24.04 on) cancels a WebSocket handler when the client goes, so cleanup that
waits for something first must still release what it holds (`asyncio.shield`
around the release, as Adaptive Link's phone audio and session capture do).

On Python 3.13+ (Ubuntu 25.04 on) Air and Kinect Motion are reported
"skipped": MediaPipe's `solutions` API, which they use, was last built for
Python 3.12.

## The session

| Release | Session | Why |
| --- | --- | --- |
| 22.04 | X11 | as before |
| 24.04 | X11 (`ubuntu-xorg`) | Ubuntu still ships it, and the desktop's window tools (`xdotool`, `wmctrl`) are X11 tools |
| 26.04 | Wayland | Ubuntu removed the X11 session |

`scripts/install-adaptive-session.sh` copies Ubuntu's own entry of that kind
under another name, and removes the other kind - which is what a release
upgrade from 24.04 to 26.04 needs.

## Files

The Nautilus fork is Nautilus 42.6 with the GTK 3 extension API (the
inspector is a `LocationWidgetProvider`). Nautilus 43+ is GTK 4 and removed
that API, so on 24.04 and 26.04 the `files-fork` stage is skipped and Files is
Ubuntu's own, without the inspector. Carrying the inspector forward means a
Open on GNOME 49+ (found in the 26.04 VM, not yet answered): Air's virtual
pointer gets the right button and the wheel through, but not a held primary
press (the pinch click), and its virtual keyboard's Ctrl does not reach the
wheel (the zoom). Air is not offered on 26.04 yet (Python 3.14), so no one
meets it there; `verify-air-nested.sh` reports both as a known gap.

GTK 4 rewrite of `extension/adaptive_files/` against the Nautilus 4 extension
API; it is not started.

## Wayland (26.04)

Inside the shell nothing depends on X11. Outside it, on a Wayland session:

| Component | On Wayland |
| --- | --- |
| Command palette | runs; `xdotool` placement and focus reach only X11 windows, so GNOME places it |
| `scripts/window-cli.py` (tiling from outside) | reaches only X11 apps; the shell's own tiling (`shellActions.js`) works for every window |
| `scripts/adaptive-gestures.py` | not needed: GNOME's own touchpad gestures work on Wayland |
| `scripts/adaptive-display-guard.py` | `xrandr` sees only Xwayland outputs; the guard does nothing there |

## Upgrading Ubuntu under it

After `do-release-upgrade` the new GNOME refuses the old build. At the next
login, `scripts/adaptive-platform-check.sh` (autostart, every session)
notices the new release, puts the new GNOME's build in place, and asks for
`adaptive-desktop upgrade`, which repeats every stage built for the old
release and verifies (docs/NEW_MACHINE.md, *After an Ubuntu release upgrade*).

## Checking it

```sh
scripts/verify-platform.py                 # seconds: decisions, build, guard
scripts/verify-ubuntu-release.sh 24.04     # a VM: get.sh install or upgrade, the
scripts/verify-ubuntu-release.sh 26.04     #   shell headless, a real GDM login
```

`scripts/verify-shell-nested.sh` runs on either: nested on Xvfb on GNOME
42, and on GNOME 45+ a headless gnome-shell with a virtual monitor (GNOME 49
removed nested mode), with the ES module build of the extension and probe.

A GNOME newer than the table (a future Ubuntu) gets the build with its
version added and is reported *untested*; GNOME's own safety net applies
(an extension that throws on enable is turned off, and the Adaptive watchdog
stands the desktop down after repeated crashes).
