# Product Backlog

Status:

- ✅ Done
- 🟡 In progress / partial
- ⬜ Not started
- 🔬 Needs verification
- ⚠️ Safety-critical

## Milestone 0 — Baseline and recovery

### Done

- ✅ Captured Ubuntu baseline.
- ✅ Confirmed Ubuntu 22.04.5 LTS.
- ✅ Confirmed GNOME Shell 42 and GDM.
- ✅ Confirmed Intel iGPU and 16 GB RAM.
- ✅ Freed disk space to approximately 41 GB.
- ✅ Created `~/adaptive-desktop`.
- ✅ Initialized Git repository.
- ✅ Backed up initial GNOME/dconf state.
- ✅ Defined normal Ubuntu as mandatory fallback.

### Remaining

- ✅ Add dedicated recovery runbook.
- ✅ Add environment verification script.
- ✅ Add stable Git checkpoint tags.
- 🔬 Test recovery from TTY.

## Milestone 1 — Separate Adaptive session

### Done

- ✅ Created `Adaptive Desktop` GDM entry.
- ✅ Adaptive Desktop appears in the gear menu.
- ✅ Successfully logged into Adaptive Desktop.
- ✅ Wrapper reuses Ubuntu's existing GNOME session.
- ✅ Created isolated dconf profile.
- ✅ Normal Ubuntu remains available.

### Remaining

- ✅ Verify normal Ubuntu never inherits Adaptive settings.
- ✅ Add automatic session validation script.
- ✅ Add uninstall/recovery documentation.

## Milestone 2 — Shell

### Done

- ✅ Created `adaptive-shell@local`.
- ✅ Added repo-to-live sync script.
- ✅ Added Adaptive top-bar identity.
- ✅ Added `PROJECT · NONE` placeholder.
- ✅ Added navigation rail.
- ✅ Replaced letter placeholders with symbolic icons.
- ✅ Added Projects overlay.
- ✅ Added Workspaces overlay.
- ✅ Added Command overlay.
- ✅ Added System Center overlay.
- ✅ Hidden stock GNOME left panel content.
- ✅ Hidden stock GNOME date menu.
- ✅ Disabled Ubuntu Dock only in Adaptive Desktop.

### In progress

- ✅ Replace the left rail with a centered bottom application dock.
- ✅ Dock shows GNOME favorites plus running non-favorite applications.
- ✅ One icon per application; running-window count is shown with dots.
- ✅ Right-click supports Keep in Dock / Remove from Dock and window actions.
- ✅ Hover magnification animates the active icon and its nearest neighbors.
- ✅ Home, Workspaces, Command and System controls are not permanent dock items.
- ✅ Command remains available from the global keyboard shortcut.
- ✅ Keep stock top-right controls until System Center is functional.

### Acceptance criteria

- dock centered on the bottom edge;
- favorites persist through the normal GNOME favorites backend;
- running apps appear once even with multiple windows;
- Files uses one dock icon with per-window indicators;
- maximized/tiled windows do not overlap the dock;
- hover magnification is smooth and restrained;
- Applications button opens the full app grid.

## Milestone 3 — Project Context Service

- ✅ Define project registry schema.
- ✅ Persistent registry.
- ✅ Add folder as project.
- ✅ Remove project.
- ✅ Rename project display name.
- ✅ Active project state.
- ✅ Recent projects.
- ✅ Pinned folders.
- ✅ Project actions.
- ✅ Optional accent.
- ✅ Update top bar dynamically.
- ✅ Make Projects overlay data-driven.
- ✅ No-project state.
- ✅ Verify service autostart inside Adaptive Desktop.
- ✅ Verify shell DBus updates after extension reload.

## Milestone 4 — Workspaces

- ✅ Read GNOME workspace state.
- ✅ Workspace switch UI.
- ✅ Project-to-workspace mapping.
- ✅ Restore project workspace.
- ✅ Remember window placement where safe.
- 🔬 Workspace overview redesign.
- ✅ Keyboard shortcuts.
- 🔬 Multi-monitor behavior.
- ✅ Reduced-motion behavior.

## Milestone 5 — Universal Command

One surface: the palette app. Alt+Space opens it; the permanent dock no longer
contains a Command icon. Search lives in the app process, never in the shell.

- ✅ Palette redesigned to the Command screen in the design system.
- ✅ Searches apps, files, folders, projects, settings and desktop actions.
- ⬜ Space Grotesk is not installed on this machine, so the palette falls back
  to Ubuntu. `sudo apt install fonts-space-grotesk` if it should match the
  design typeface exactly.
- 🔬 plocate's index is rebuilt daily and was two days stale when tested. A
  live home walk covers recent files; `sudo updatedb` refreshes the rest.
- ✅ Global shortcut.
- ✅ Application search.
- ✅ File/folder search.
- ✅ Project switching.
- ✅ Desktop actions.
- ✅ Settings search.
- ✅ Recent actions.
- ✅ Keyboard navigation.
- ✅ Extensible provider model.
- ✅ Permission/safety model.

## Milestone 6 — System Center

### Current

- ✅ First functional shell menu exists with volume, settings, lock, suspend, logout, and power actions.
- ✅ Read-only status rows refresh on open for network, Bluetooth, power, and audio output.
- 🔬 Audio output selection submenu exists and needs live device verification.
- 🔬 Restart and shut down entries use GNOME-native confirmation actions where available.
- ✅ Performance row shows load and memory summary.

### Required

- ✅ Network status.
- ✅ Bluetooth status.
- 🔬 Audio device selection.
- ✅ Audio output status.
- ✅ Volume.
- ✅ Battery/power status.
- ✅ Performance summary.
- ✅ Notifications/focus.
- ✅ Settings launcher.
- ✅ Lock.
- ✅ Logout.
- ✅ Suspend.
- 🔬 Reboot/shutdown confirmation.
- ✅ Return to Ubuntu.

⚠️ Do not remove GNOME top-right controls until these replacements work reliably.

## Milestone 7 — File Explorer

### Defined

- ✅ Ubuntu Files structure used as behavioral reference.
- ✅ Project-aware explorer concept defined.
- ✅ Full state list defined.

### Remaining

- ✅ Home/Recents.
- ✅ Project Files.
- ✅ Folder browse.
- ✅ Grid/list.
- ✅ Search/filters.
- ✅ Preview/Inspector.
- ✅ Split view.
- ✅ Multi-select.
- ✅ Transfers.
- ✅ Conflict resolution.
- ✅ Trash/recovery.
- ✅ Devices/network.
- ✅ Empty/error states.
- ✅ Linux permissions/hidden files.
- ✅ Decide Nautilus integration vs separate frontend.

### Current

- ✅ Forked Nautilus is the Adaptive session's file manager, activated the way
  Ubuntu activates its own. One instance, windows reused, no stock Nautilus
  being killed.
- ✅ Standalone GTK4 Adaptive Files app retired in favour of the fork.
- ✅ Nautilus native preview/inspector layer exists.
- ✅ Project registry format is understood by Adaptive Files.
- 🔬 Nautilus preview has a Project tab backed by Project Context Service.
- ✅ Files redesigned on the shared skin: Finder-style sidebar, path bar and
  selection; the inspector is one 260px column - preview and details for a
  selection, and for the current folder a kind breakdown, largest items,
  14-day activity, its project and a one-line disk bar.
- ⬜ Files window skinned to the Figma frames.
- 🔬 Liquid glass Files (2026-10-29). The window is a graphite tint over the
  desktop and the shell blurs what is behind it (`windowGlass.js`); the
  sidebar and the inspector float on it as rounded panes. Icon set redrawn
  by `scripts/build-file-icons.py`: blue glass folders with the place
  engraved, frosted pages with a glyph and extension per type, matching
  sidebar glyphs. A per-user MIME package (`icons/adaptive-files-mime.xml`)
  names the types Ubuntu did not know - ROS launch/URDF/msg/bag/MCAP, CUDA,
  Arduino, TypeScript, TOML, Dockerfile, `.env`, lock files, model weights,
  NumPy, Parquet, SQLite, meshes - and undoes foxglove-studio's package,
  which gave every zip and unknown binary the document icon. Passed in the
  nested shell (blur stays inside the rounded frame, header included) and
  the Files sandbox; not yet verified live.

## Milestone 8 — Settings

- ✅ Fingerprint hardware detection and multiple-finger enrollment in Adaptive
  Settings → Updates & Recovery, with animated scan/progress feedback and a
  recognition test. Uses fprintd and Ubuntu's PAM profile; password fallback
  stays available. `docs/FINGERPRINT.md`.
- ✅ Cause of the VFS7552 recognition failure found (2026-11-16): the sensor's
  images are good, but a 6 mm image holds ~12 minutiae, too few for libfprint's
  bozorth3 (1/14 of the operator's scans matched, offline, exactly as live).
  `fingerprint/libfprint-vfs7552-pattern.patch` adds a ridge-pattern matcher
  for this reader (SIFT + one-placement RANSAC), a settled-frame capture,
  streak-free images and 12-touch enrollment. On 62 recorded scans of 7 fingers:
  29/30 genuine single touches accepted, 0/1932 wrong-finger pairs at the
  threshold (highest 5 against 15). Build + 11 libfprint tests pass from the
  official tarball (`fingerprint/build-driver.sh`). `docs/FINGERPRINT.md`.
- ⏳ Install it (`scripts/install-fingerprint-driver.sh`, administrator dialog),
  re-enroll right index and right middle in Settings (12 touches), then the
  physical checks: recognition, wrong-finger rejection, lock-screen unlock,
  login after reboot, `sudo -k true` by finger and by password fallback. Record
  them with `scripts/record-live-verification.py` (`fingerprint_unlock`,
  `fingerprint_sudo`). Passed offline/in tests is not verified live.
- Superseded: the 2026-11-14 trial of the latest official libfprint 1.94.100 +
  fprintd 1.94.5 (`docs/FINGERPRINT_DRIVER_TRIAL.md`) failed for the same
  reason - upstream has no matcher for small sensors (issue 373 still open).

Settings is `gnome-control-center` under our skin, not a reimplementation.
It is GTK3 on Ubuntu 22.04 (41.7), so the session GTK theme is what makes it
ours. The previous ✅ marks here described an 18-section launcher menu whose
sections mostly ran `gnome-control-center <panel>`; that app has been retired,
so the marks are restated against what is actually true.

- ✅ 18-section information architecture defined.
- ✅ Panels reachable from the rail and Command menu.
- ⬜ Settings skinned to the Figma frames.
- ✅ Adaptive-only sections have a home: **Adaptive Settings**
  (`apps/adaptive-settings`, installed by `install-adaptive-settings.sh`).
  `gnome-control-center` has no panel for them, so they sit beside it, not in
  it. Like the Shade it reimplements nothing; every control is a view onto a
  backend that already exists:
  - *Projects & Workspaces*: the registry over the Project Context Service's
    D-Bus API (add, rename, remove, make active, workspace, focus profile),
    plus mutter's workspace count/dynamic/primary-only keys and Focus now.
  - *Search & Commands*: the `adaptive-*` shortcuts from
    `install-keybindings.sh`, editable, refusing any accelerator a
    window-manager or shell keybinding already grabs (the "Failed to grab
    accelerator" trap below); plocate index age with a rebuild; the overview's
    project search provider on/off.
  - *Updates & Recovery*: this checkout's branch and a fast-forward-only update
    that refuses a dirty or diverged tree; Ubuntu's pending update count;
    session facts from `session-cli.py`, Return to Ubuntu, the TTY recovery
    steps; the clamshell opt-in `adaptive-lid-watch.sh` reads; and the
    `record-live-verification.py` checks, recordable from a dropdown.
  - The Command palette lists all three sections.
    `verify-adaptive-settings.py` (in the stability suite) covers what needs
    no display; the window was exercised end to end under Xvfb against the real
    service. 🔬 Still to be clicked through in the live session.

## Milestone 9 — Notifications and Focus

- ✅ Notification center.
- ✅ Critical/normal policy.
- ✅ Focus profiles.
- ✅ Project focus profile. The preference was stored but nothing applied it;
  the Project Context Service now applies `metadata.focus` on every switch
  (same key as `focus-cli.py`), and a project with no preference leaves a
  hand-started focus session alone.
- ✅ Focus timer.
- ✅ Quiet/fullscreen behavior.
- ✅ Adaptive Shade. The notification center is now an Adaptive surface rather
  than restyled GNOME chrome: header, brightness/volume sliders, an eight-tile
  quick-toggle grid, and live system telemetry, stacked above GNOME's own
  message list. This is the `Notification Service` and `System Center` layers in
  `config/architecture.md` finally landing - and unlike the System Center that
  was removed at Milestone 6, it reimplements nothing: every tile and slider is
  a view onto a backend GNOME already owns. See `docs/NOTIFICATION_FOCUS_POLICY.md`.
- ✅ System telemetry. CPU load/frequency/package temperature, Intel GPU busy and
  clock, memory and swap, filesystem usage, every thermal sensor, battery and
  network throughput. Sourced from procfs and sysfs directly; polling runs only
  while the shade is open.
- ✅ Shade v2 — information center. Every control was removed: the tile grid,
  both sliders and the header's session buttons are gone and `tiles.js` is
  deleted. GNOME's aggregate menu already owned network, bluetooth, audio,
  brightness and power, and a second place to change them was a second thing to
  keep in sync. `verify-live-readiness.sh` now fails if a control reappears.
- ✅ Notifications grouped per application, Android-style, with a count badge and
  collapse past three. Cards are still `Calendar.NotificationMessage` over
  `MessageTray.Notification`, so only arrangement changed. Two fallbacks to
  GNOME's flat list: `~/.config/adaptive-desktop/shade.json`
  `{"notificationGrouping": false}`, and an automatic catch if the grouped
  section fails to build.
- ⬜ Calendar: an Adaptive month/agenda/week view was built over the date menu's
  existing event source and then **removed** — the stock GNOME calendar is what
  was wanted. `verify-live-readiness.sh` now fails if anything in the shell
  reaches into the event source, so this stays deliberate rather than drifting
  back. The constraint if it is ever revisited is recorded in the gotchas below.
- ✅ Show more/less on the system block. Summary — CPU, GPU, memory, disk,
  battery — always shows; core bars, load, swap, disk I/O, network,
  temperatures and processes fold away. Defaults to expanded and the choice is
  saved to `~/.config/adaptive-desktop/shade.json`. Collapsing also stops the
  `/proc` walk and the hidden-widget updates: 4.98 → 1.89 ms/s amortised, worst
  tick 19.7 → 2.9 ms.
- ✅ The shade scrolls instead of overflowing. The system block is sized against
  the monitor when the popup opens; only that block scrolls, because GNOME's
  message list already scrolls itself and nesting the two sizes neither.
- ✅ Typography. Inter installed to `~/.local/share/fonts`, and nothing in the
  shade is below 11px — v1.7 had fifteen rules at 8–9px on a 96 DPI screen with
  no scaling, which was the whole of the clarity problem.
- ✅ More metrics: top processes aggregated by command name, load average,
  uptime, disk read/write throughput, and per-interface network.

### Shade v3.1 — finish and harden (2026-10-20)

Telemetry moved to the System panel next to ROS 2; the Shade now holds the
Activity Center (the Dynamic Island's cards) above the grouped notifications.
The rule changed from "no controls" to "no duplicated system controls". All of
the items below pass in the nested-shell sandbox and the headless suites (now
part of `verify-all.sh --quick`). **None is verified live yet.**

- ✅ Notification order. Inside a group, urgent first and then newest first, so
  a collapsed group can no longer hide the message that just arrived behind
  three older ones. Groups move up when their app speaks again. The rule is in
  `notificationOrder.js`; `scripts/verify-notification-order.js` tests it.
- ✅ Per-app triage: Clear for one app, Expand all / Collapse all, a red dot on
  any group holding a critical notification, and a link to Settings →
  Notifications (GNOME 42 cannot open one app's page directly).
- ✅ Tasks card shows every running Agent Office task with its agent, step and
  age, the selected task's last four office events, and Cancel. The old card
  showed hard-coded sample output and a Pause button that did nothing; Agent
  Office has no per-task pause, so that button is gone. Cancel used GET and
  sent no `X-Office` header; Agent Office rejects both, so it now POSTs through
  curl with the header.
- ✅ Music card: cover art, elapsed and length, a scrubber sized to its track,
  click or ←/→ to seek, and a player switcher when more than one MPRIS player is
  open. It also fixes a live-only bug. GLib hands over MPRIS properties as
  variants and signals come from a player's unique bus name, so in the real
  shell the play state and title never updated (the headless mock passed plain
  values and hid this).
- ✅ Focus timer counts down to a wall-clock deadline that is saved to
  `~/.local/state/adaptive-desktop/focus-timer.json`, so suspend and a shell
  restart no longer lose or stretch a session. A focus session (not a break)
  turns Do Not Disturb on through `show-banners`, the key the Control Center
  tile and `focus-cli.py` use, and gives back the previous value afterwards
  unless the user changed it meanwhile. +5m and Stop redraw at once.
- ✅ Focus digest: when a session ends, "N notifications from M apps" that
  arrived during it, on the expiry alert and the Focus card.
- ✅ Overview tab (tightest AI limit, running tasks, current track, focus time
  left) and live tab badges (task count, ▶, countdown, ! on a tight limit).
- ✅ Accessibility: every card control takes keyboard focus and shows a focus
  ring, and icon buttons have accessible names. Nothing in the Shade or island
  blocks is below 11px; the readiness check now actually covers both blocks.
  Its old range began at a "Shade v2" heading that no longer existed, so it
  matched nothing and always passed.
- ✅ Less background work: the Shade clock ticks at the next second (or minute,
  when seconds are hidden) and reads uptime once a minute. The Activity Center
  is re-measured only when it changes size or the monitors change, not every
  second. Cards draw only while on screen, AI-usage rows rebuild only when they
  change, and the music scrubber's 1 s redraw runs only while it is visible and
  playing.
- ✅ The island mounts its cards with `Shade.mountActivityCenter()` /
  `unmountActivityCenter()` instead of writing into the Shade's private
  `_systemSection`.
- ⬜ Live check: notifications from two apps plus one critical; cancel a real
  Agent Office task; Spotify/Firefox art, seek and switch; a focus session
  across suspend and across `--restart-shell`. Record each one with
  `scripts/record-live-verification.py`.

### Shade v3.3 — the notification column laid out properly (2026-11-15)

- 🔬 The heading row fits: it read "Notificati…" because the title was the one
  part of the row allowed to give way. "Expand all" shows only while some group
  is folded (more than three notifications); before, it sat there doing nothing.
- 🔬 Cards end before the overlay scrollbar. With enough notifications to
  scroll, the bar was drawn over every card's right border and corners.
- 🔬 A notification's time shares its title's baseline instead of hanging below
  it, and the clock lines up with the cards' contents.
- Checked in the nested shell (`verify-shell-nested.sh`, two layout checks that
  measure the row, the cards and the scrollbar) and by eye at 1440x900 there.
  Live: the stylesheet is in place; the "Expand all" rule is JavaScript and
  arrives with the next shell restart or login.

### Shade v3.2 — correctness and idle-work pass (2026-10-20)

- ✅ Focus summaries now use a bounded durable arrival ledger, so withdrawn
  notifications still count and the marker survives a Shell restart. The file
  stores hashes rather than notification text. Restored sessions that expired
  while Shell was down also retain their digest.
- ✅ Recorder privacy is live rather than a test-only backend switch. Starting
  GNOME's recorder immediately projects already-surfaced and queued events,
  tasks, AI usage and media through redacted views; stopping restores the
  original state. GNOME cannot reliably observe arbitrary X11 application
  capture, so that remains outside the automatic guarantee.
- ✅ Tasks request `status=running` directly and render every result. Agent
  Office's WebSocket supplies task and log changes immediately; non-overlapping
  polling remains as fallback and consistency check. The Events API accepts a
  task ID so the card no longer downloads a task's full 400-event history for
  four lines. Visible ages and logs keep moving even when a task's step count
  is quiet.
- ✅ One-second timer ticks update state directly instead of occupying the
  eight-entry event queue. Start, pause, resume, digest and expiry remain real
  surfaced events.
- ✅ AI usage refreshes as soon as its card opens and watches Claude's local
  usage cache for changes. Claude windows missing from that cache are filled
  from Agent Office's live usage report, including the five-hour window.
  Visible fallback polling is 15 seconds for Gemini and missed file events,
  then switches to five minutes while the card and alert are hidden.
  A fresh lower reading automatically clears a previously sticky critical or
  caution alert, so the pill cannot keep displaying an obsolete percentage.
  Antigravity transcript monitoring is debounced, parses only appended records
  on the Shell thread and selects the newest transcript.
- ✅ Island attachment is transactional: a failure restores the clock, actors,
  providers and signal handlers before the extension drops the object.
- ✅ A notification whose urgency changes after creation is re-sorted and its
  application's critical marker is refreshed.
- ✅ Activity Center height uses the monitor work area and measured visible
  chrome instead of a fixed 260px reservation.
- ⬜ Live check the v3.1 list above plus start/stop GNOME screen recording while
  a task, quota alert and track title are visible.

## Milestone 10 — Window management

- ✅ Smart tiling.
- ✅ Split presets.
- ✅ Snapping.
- ✅ Project-aware placement.
- ✅ Visible open-window switching from the dock.
- ✅ Restore.
- ✅ Fullscreen behavior.
- ✅ Multi-monitor behavior.
- ✅ Overview integration.

## Milestone 11 — Lock/Login/Session

- 🔬 Adaptive lock treatment.
- 🔬 Login compatibility.
- ✅ Session status.
- ✅ Return to Ubuntu.
- ✅ Session save behavior.
- ✅ Failed-session recovery.

## Milestone 12 — Visual system completion

- ✅ Core palette defined.
- ✅ Initial shell CSS implemented.
- ✅ Tokenize colors/spacing.
- ✅ Final icon family.
- ✅ Typography scale.
- ✅ Motion tokens.
- ✅ Reduced-motion mode.
- ✅ High-contrast mode.
- ✅ Light-theme decision.
- ✅ Component/state inventory.

## Milestone 13 — Stability

- ✅ Shell smoke tests.
- ✅ No-extension fallback test.
- 🔬 GDM fallback test.
- ✅ Reboot test.
- 🔬 Suspend/resume test.
- 🔬 External monitor test.
- ✅ File transfer stress test.
- 🔬 Long-running shell memory test.
- ✅ Update compatibility check.
- ✅ Backup/restore test.

## Milestone 14 — One visual system over Ubuntu's apps

Direction: keep Ubuntu's engine and behaviour, own the appearance. Applies to
Files, Settings, and the top-right system panel alike.

- ✅ Forked Nautilus wired in as the session file manager.
- ✅ Bespoke Files and Settings apps retired.
- ✅ `theme/Adaptive` GTK3 theme importing Yaru-dark, then overriding it with
  `tokens/adaptive.tokens.json`, generated by `scripts/build-adaptive-theme.py`
  and applied through the Adaptive dconf profile only.
- ✅ `AdaptiveFilesIcons` inherits Yaru before Adwaita. Confirmed by testing:
  Yaru ships concrete folder, drive, pdf, image, text and home icons where
  Adwaita 42 does not.
- ✅ Settings carries the Adaptive palette — `gnome-control-center` renders
  90.8% `bg.canvas` with `surface.2` chrome, no CSS parse errors.
- ✅ Files window under the session theme. The separate AdaptiveFiles GTK
  theme is gone; Files uses theme/Adaptive plus extension/preview.css.
- ✅ theme/Adaptive imports Yaru-blue-dark through a gtk.gresource symlink,
  so widgets without an Adaptive rule look like Yaru, not raw GTK.
- ✅ Session font is Inter, the shell's typeface.
- ✅ Top-right panel restyled in shell CSS: the aggregate menu is the Adaptive
  Control Center (`controlCenter.js`, `.adaptive-cc*`), and the rail with its
  System button was replaced by the bottom dock, which has none - system
  controls live in one place.
- ⬜ Session wrapper reinstall (needs sudo) to pick up `XDG_DATA_DIRS`.
- ⬜ Frame-exact match to the Figma screens.

The token-driven baseline is built and applied. Exact frame matching is blocked
on `design/figma-exports/`, which still contains only its README — see §12 of
the handoff: do not mark the Figma-skin items complete without the exports.

## Milestone 15 — Daily-use features

Code complete and checked here without a display (`verify-shell-helpers.js`,
`verify-feature-logic.py`, `verify-adaptive-settings.py`, all in the stability
suite). The GTK parts (palette, quick note, Settings) were also driven under
Xvfb, and the palette against a stand-in that exports the shell's exact D-Bus
interface.

When this milestone was written GNOME Shell 42 could not be run where it was
built, so every shell-side item was marked 🔬. That has since changed:
`scripts/verify-shell-nested.sh` (Milestone 16) loads the extension into a
real nested GNOME Shell and exercises these items. Where an item below says
**runs in a real shell**, that is what it means: the code has run, on a
virtual display, in a sandbox. It is not the same as you using it in the live
session, so the 🔬 stays until the matching check in
`record-live-verification.py` is recorded.

The first nested run found that the top-bar project menu **could never
open**: `PopupMenu.open()` returns early on an empty menu, and the menu was
only filled as it opened. Fixed in `projectIndicator.js` (the menu is kept
filled). It had never run before, which is the point of the paragraph above.

- 🔬 **Shell bridge.** `org.adaptive.Shell` (shellActions.js), which already
  served the gesture daemon, now also lists and activates windows, switches
  workspace, serves and sets the clipboard history, parks and resumes
  projects, and starts screen text. Results are JSON; nothing passed in is
  evaluated. Runs in a real shell: every method, including refusing unknown
  actions, windows and workspaces.
- 🔬 **Clipboard history** (`clipboardHistory.js`). Text only, newest first,
  50 entries, memory only: never written to disk, gone at logout. Skips what
  password managers mark secret and anything copied while locked. Palette:
  type `clip` or `clip <text>`; "Clear Clipboard History" forgets it. Runs in
  a real shell.
- 🔬 **Project park / resume** (`projectSnapshots.js`). Parks every window on
  the project's workspace to `~/.config/adaptive-desktop/snapshots/<id>.json`
  and closes them politely. Windows with no app to relaunch are left open, never
  lost. Resume relaunches terminals in the project folder, Files and editors
  on the folder, everything else plain, and puts each window back. From the
  top-bar project menu or the palette. Runs in a real shell: a real window is
  parked, closed, relaunched and the snapshot cleared.
- 🔬 **Project in the top bar** (`projectIndicator.js`). The active project
  with live git status (`main ±3 ↑1 ↓2`), and a menu: terminal, Files, quick
  note, all projects, park/resume, project settings. The backlog's old
  `PROJECT · NONE` label no longer existed in code; this replaces it. Runs in
  a real shell, against a real repository, after the menu fix above.
- ✅ **Quick note** (`scripts/adaptive-quick-note.py`, Super+Alt+N). One line
  into `notes/<project>/Inbox.md`, the Projects app's notes folder.
- ✅ **Palette answers** (`apps/adaptive-command/providers.py`). Calculator
  (parsed, never `eval`'d, exponents bounded), unit conversion, `:emoji`,
  open windows by title, named workspaces, plus actions for park/resume,
  quick note, screen text and clearing the clipboard.
- ✅ **Named workspaces.** The Project Context Service names a project's
  workspace after it; a name you type (Settings → Workspace names) is never
  replaced, and a slot is emptied only if it still holds the service's name.
- 🔬 **Battery health** in the Control Center's power dropdown: wear %,
  cycles, and the charge limit if the firmware sets one.
- 🔬 **Copy text from screen** (`screenText.js`): area select, the shell's
  own screenshot, `tesseract` locally. Needs `sudo apt install tesseract-ocr`.
- 🔬 **Phones** in the Network panel (`tools/phone_info.py`): KDE Connect or
  GSConnect devices, battery (KDE Connect), Ring and Send file.
- 🔬 **Crash watchdog** (`watchdog.js`). Three desktop starts in ten minutes
  without five minutes of uptime and the extension stands down to stock GNOME
  with a notification. Clean disables and `reload-adaptive-shell.sh` restarts
  never count. Settings → Updates & Recovery shows it and re-arms it. Runs in
  a real shell: a clean disable clears the record, a tripped state leaves
  stock GNOME in place, and re-arming brings the desktop back.
- ✅ **Physical checks in the Shade.** A status line, not a control:
  "N of M physical checks done", hidden once all pass.
- ✅ Per-app volume was proposed but already existed (Control Center → Sound
  → Apps); nothing was added.
- ✅ `verify-live-readiness.sh`'s "the shade holds no controls" check scanned
  every module, so it had failed since the Control Center landed. It now
  scans the shade's own modules, which is what it protects.

## Milestone 16 — Verification you can run, structure, and the next daily-use features

### Verification

- ✅ **The extension in a real GNOME Shell** (`scripts/verify-shell-nested.sh`).
  A nested `gnome-shell` on a virtual X display with its own session bus,
  HOME, runtime directory and dconf, so it cannot reach the session you are
  in. It enables the extension, opens every panel menu and every Control
  Center dropdown, drives the bridge, the clipboard, the project indicator,
  park and resume with a real window, the drop-down terminal, lock and unlock,
  and the watchdog, disables and re-enables it, and fails on any JS error in
  the shell's log. A sandbox-only probe extension (`scripts/nested-probe/`)
  lets the check look inside the shell; it refuses to start anywhere else.
- ✅ **The palette and Annotate windows** on a virtual display
  (`verify-palette.py`, `verify-annotate.py`): the real GTK windows, typed
  into and read back, against the Project Context Service on a private bus.
- ✅ **Files with the inspector** (`verify-files-inspector.py`): the real
  Nautilus fork, the inspector loaded from the repository, the selection
  walked across one file of each kind. Its first run found the Share and Tags
  context menu **failed entirely on any machine without Slack**:
  `Gio.DesktopAppInfo.new()` raises for a missing app in Python rather than
  returning None. Fixed in `adaptive_files/share.py`.
- ✅ **Static checks for what a GJS module cannot tell you until it runs**:
  `verify-shell-methods.py --class` (a method called across the files of one
  class), `verify-shell-imports.py` (a helper taken from another module that
  no longer exports it - which is what moving a function breaks, and no
  linter sees), and ESLint `no-undef` (`config/eslint-shell.json`).
- ✅ **One command**: `scripts/verify-all.sh` (`--quick` skips the
  sandboxes). `.github/workflows/checks.yml` runs it on every push.
  🔬 The workflow has not run on GitHub yet; the script it calls passes here.
- ⬜ What still needs a person at the machine is unchanged and is listed by
  `record-live-verification.py status`: TTY recovery, GDM fallback, reboot,
  suspend/resume, external monitor, audio output switching, a paired phone,
  and screen text (needs `tesseract-ocr`).

### Structure

No behaviour changed in these; each was a move of whole methods, checked by
comparing the set of methods before and after and by the sandboxes above.

- ✅ `extension.js` (4,557 lines, one class) is now `extension.js` (the
  object and its lifecycle) plus `shellLock.js`, `shellDock.js`,
  `shellDockFeatures.js`, `shellDockDnd.js`, `shellDockAutohide.js` and
  `shellDisplays.js`. Their methods are copied onto the one class, so `this`
  is the same object everywhere.
- ✅ `controlCenter.js` (4,138 lines) is now `controlCenter.js` plus
  `ccNetwork.js`, `ccBluetooth.js`, `ccMedia.js`, `ccSystem.js`, with the
  shared helpers in `ccUtil.js`. Three panels were taking `makeRow` and
  `makeHeading` from `controlCenter.js`; the nested shell caught that when
  their menus opened, and `verify-shell-imports.py` exists because of it.
- ✅ `adaptive_preview.py` (4,566 lines) is now the extension classes and the
  controller's lifecycle, with its methods in
  `adaptive_files/inspector_{host,folder,file,info,widgets}.py` as mixins and
  the shared pieces in `adaptive_files/common.py`.
- ✅ `./install.sh` runs the per-part installers in order; `--status` says
  what is installed and what is out of date, changing nothing. `./uninstall.sh`
  is the other direction (`--dry-run` first) and leaves your data alone.
- ✅ Repository: bytecode and the `.before-*` backup copies are no longer
  tracked; `scripts/adaptive-backup.py dconf-snapshot` makes a full dconf dump
  with accounts, calendars, contacts and any value holding an address removed,
  for `backups/`.
- ⬜ The two KTERM installers under `terminal/` differ by three lines but are
  self-contained on purpose (each is run on its own on a new machine), so
  they were left as they are.

### Projects

- ✅ **Git status of every project.** `project-cli.py git`, and `git` in the
  palette: work to commit, push or pull first.
- 🔬 **Time per project.** The Project Context Service counts a minute
  towards the active project while you are at the machine (not idle five
  minutes, not locked). `project-cli.py time`, `time` in the palette. Needs
  the service restarted to start counting.
- ✅ **Startup commands.** `project-cli.py startup add [--background] <cmd>`;
  run when the project is resumed, or from its menu. Runs in a real shell.
- ✅ **Inbox as tasks.** Every quick note is a task; `todo` in the palette
  lists the open ones and Enter ticks one (`- [x]` in the same file).
  `project-cli.py tasks`.
- ✅ **Templates.** `project-cli.py new <folder> --template python|web|writing`
  or `new` in the palette; your own go in
  `~/.config/adaptive-desktop/project-templates/`. Nothing existing is
  overwritten and nothing is created outside the folder.

### Command palette

- ✅ **Modes** (`apps/adaptive-command/modes.py`): `snip`, `todo`, `git`,
  `time`, `/text` or `grep`, `kill`, `ssh`, `branch`, `timer`, `keys`, `new`.
  A mode word has to stand alone, so `github` is still an ordinary search.
  Each is also offered by name ("Snippets", "Keyboard Shortcuts").
- ✅ **Your own commands**: executables in
  `~/.config/adaptive-desktop/commands/` (see `COMMAND_PERMISSION_MODEL.md`).
- ✅ **Fresh file search.** `scripts/adaptive-index.sh` keeps a private
  plocate database of your home folder, rebuilt every fifteen minutes by a
  user timer (`install-file-index.sh`); the palette searches it as well as
  the system one. Not installed until you run the installer.
- 🔬 **Clipboard pins and images.** Ctrl+P pins the selected entry: it is kept
  when the history fills up and when it is cleared. The last five copied
  images are kept and copied back by id. Still memory only. Runs in a real
  shell; pasting an image into another app is the live part.

### Desktop

- 🔬 **Drop-down terminal** (`dropdownTerminal.js`, Super+Return). Terminator
  if installed, otherwise GNOME Terminal, in the active project's folder.
  Runs in a real shell with GNOME Terminal on Wayland; Terminator on X11, and
  finding the window again by role after a shell restart, are the live part.
- 🔬 **Annotate a screenshot** (`apps/adaptive-annotate`, Super+Shift+S).
  Arrow, box, pen, highlight, redact, text; copy or save. The window is
  driven in a sandbox; the area capture (`gnome-screenshot --area`) is live.
- ✅ **Keyboard shortcuts** (`keys` in the palette, Super+/), read from
  gsettings so an edited shortcut shows as it is.
- 🔬 **Power profile follows the charger** (`adaptive-power-auto.py`). Off
  until `--enable`. Touches no suspend, lid or blanking setting. Not run
  through a plug/unplug.
- 🔬 **Send clipboard to phone** (Network panel, palette). Needs a paired
  phone to try.
- ✅ **Settings export / import** (`adaptive-backup.py export|import|show`).
  A named list of files and GNOME keys, not a dump; import keeps what it
  replaces.
- ✅ **AMD sensors** in the Shade: `k10temp`/`zenpower` CPU temperature,
  `amdgpu` busy percentage and temperature. 🔬 Untested: this machine is
  Intel. An NVIDIA-only machine still shows no GPU row (it needs
  `nvidia-smi`).

### Looked at and not built

- **Display profiles.** Mutter already remembers a layout per set of
  connected monitors (`~/.config/monitors.xml`) and Super+P switches mirror /
  extend / single. A second copy would be a second thing to keep in sync.
- **Battery charge limit control.** This machine's firmware exposes no
  `charge_control_end_threshold`, so there is nothing to set. The Control
  Center still shows a limit where the firmware has one.
- **Continuous clipboard sync and notification mirroring to a phone.** Both
  are settings of KDE Connect and GSConnect themselves.
- **GNOME 45+ and Wayland.** Moved to built: see *Ubuntu 24.04 / 26.04, one-command install and upgrade* below.

### Ubuntu 24.04 / 26.04, one-command install and upgrade (2026-12-08)

- ✅ GNOME 45+ shell build generated from the GNOME 42 source (`scripts/build-shell-esm.py`); API
  differences 43-50 only in `compat.js`, guarded by `scripts/verify-platform.py`. GNOME 42 nested check unchanged and passing.
- ✅ Release table `config/ubuntu-releases.json` + `scripts/adaptive_platform.py`: tested / untested / refused; X11 session on
  22.04 and 24.04, Wayland on 26.04; per-release package resolution; Files fork only on 22.04.
- ✅ `get.sh` one-liner (clone + `bootstrap.sh`, or upgrade), `bootstrap.sh` `verify` stage and `--upgrade` (fast-forward,
  re-exec, redo what changed, verify, roll back), `adaptive-desktop` command, release-upgrade notice at login.
- 🔬 `scripts/verify-ubuntu-release.sh 24.04` / `26.04` (KVM guests: get.sh install, headless shell, real GDM login).
  What the 26.04 guest found and fixed so far: the shell did not load (no GUdev typelib; `gir1.2-gudev-1.0` now installed,
  and `verify-platform.py` checks every typelib the shell imports); the dynamic island did not install (it wrote onto `Main`,
  read-only as an ES module: now `global._dynamicIsland`, and assignments onto `Main` are refused by the check); copying a
  clipboard image back crashed gnome-shell 50 (borrowed bytes: now copied); Mario Hub did not start (`audioop` left
  Python 3.13); the phone display's library is `libevdi1`; a stalled .NET SDK download hung the install (now resumed);
  the verify stage read shortcuts from the wrong dconf profile; Air's build tools were not installed. The harness itself:
  install runs detached (a dropped ssh link killed 24.04's run), 6 GB guests (4 GB ran gnome-shell out of memory).
- ⬜ Air and Kinect Motion on Python 3.13+ (Ubuntu 25.04 on): `mediapipe.solutions` (hands, pose) was last built for
  Python 3.12. Port `air.py` and `kinect_hub.py` to the MediaPipe Tasks API; until then both are reported "skipped" there.
- ⬜ Files inspector on Nautilus 46+ (GTK 4 rewrite of `extension/adaptive_files/`).
- ⬜ On Wayland, `window-cli.py` and the palette's placement reach only X11 windows; route them through the shell bridge.
- 🔬 Not yet on real hardware with 24.04 or 26.04 (no second machine); only in VMs.

## Milestone 17 — Adaptive Link: the computer from your phone

- ✅ Desk Panel and Claude bridge implemented: ordered laptop-owned tiles, charging
  entry, OLED care, focus bridge, session notices, exact tmux attachment and signed
  per-device permission answers. Pure and real Unix/HTTP hook checks pass; full Link checks, exact-session
  launcher tests and nested-shell focus controls pass. Android builds and its
  emulator verifies charging/unplug, card rendering and all three answers. See `docs/ADAPTIVE_LINK.md` for commands and checks.
- 🔬 Desk Panel live acceptance: OnePlus charging/unplug, reconnect, lock/PIN,
  overnight display, real Claude terminal-vs-phone race and session rule reuse.
  Emulator results are recorded separately from these physical checks.

- 🔬 **Launcher Home (2026-10-30):** pins and All Apps share one grid sized from
  the screen and text size, the dock stays on screen and shrinks together, laptop
  icons arrive at 192 px and fill tiles evenly. Checked on the emulator at phone,
  fold, large-text and Moto Edge 50 Pro resolutions; not yet seen on the real phone.

- 🔬 **Phone appearance + Dynamic Island (2026-10-29):** adaptive linked-device
  launcher mark, shared dark/blue typography and shapes, grouped Control Center,
  rounded navigation, pairing artwork, and expandable connection activity. Optional
  Android-wide overlay uses notification access for media, notification actions and
  ongoing activity, plus charging; setup includes permission links, preview privacy
  and vertical offset. Build/unit validation is recorded in `docs/ADAPTIVE_LINK.md`;
  physical Moto Edge 50 Pro placement/background behavior remains unverified.

Everything about it, and its security model, is in `docs/ADAPTIVE_LINK.md`.

- ✅ **Daemon** (`services/adaptive-link/`). Mutual TLS to one paired phone;
  nothing listens until one is paired. Screen as JPEG frames, pointer and
  keyboard, commands, files, clipboard, media (MPRIS), volume, power, phone
  notifications, phone camera into a v4l2loopback device. Private addresses
  only. An audit log. `scripts/link-cli.py`.
- ✅ **Pairing**: a QR code for two minutes, six digits compared on both
  screens, the owner's confirmation on the computer.
- ✅ **Android app** (`apps/adaptive-link-android/`, Kotlin and Compose). Key
  in the hardware keystore, the computer's certificate pinned, locked behind
  fingerprint or screen lock. Screen, Trackpad, Media, Presenter, Run, Files,
  Webcam, More.
- ✅ **Checked without a phone**: `verify-link.py` (the daemon against a
  phone and three intruders) and `verify-link-android.py` (the app on an
  emulator: keystore, pairing, mutual TLS, every screen opened, a command
  typed on the phone).
- 🔬 **Your own phone on Wi-Fi.** Not yet installed on a real device.
- 🔬 **Your own Google project.** Sign-in and away access need a free
  Firebase project (`docs/ADAPTIVE_LINK.md`, *Your Google project*) and its
  five values given to `link-cli.py setup` and the app's `cloud.properties`.
- 🔬 **Phone camera as webcam.** Written, never run: the virtual camera needs
  `scripts/install-link-camera.sh` (sudo), and the emulator's camera is not a
  test of a real one. Phone notifications on the computer are in the same
  state: the request is checked, the listener service needs a real phone.
- ✅ **Sign in with Google instead of pairing.** The computer signs in by a
  code entered at google.com/device (`link-cli.py signin`), the phone with
  Android's account picker. Both meet in a database in the owner's project
  that only that account can read; the phone asks from there with no pairing
  code, and the owner approves once on the computer (or automatically with
  `allow auto-approve on`). The account lets a device ask; the phone's
  hardware key is still what the computer trusts.
- ✅ **Away, directly.** With no address of the computer answering, the phone
  and the computer open a direct connection to each other (WebRTC, set up
  through the account) and the link runs inside it unchanged. No open port,
  no relay, and only the link's port is reachable through it. A private
  network between the devices (Tailscale) was tried first and removed: run
  without root it handed every allowed port to the computer's loopback, so
  services bound to localhost became reachable from the other devices.
  Checked against a stand-in for Google in `verify-link.py`, and with the
  app's own code and screens on an emulator. Google's real sign-in works on the
  owner's phone. 🔬 A direct connection from mobile data: the first live tries
  (2026-10-22, Jio mobile to Jio Fiber) reached the computer through the
  account but no check arrived over IPv4 or IPv6. The computer now answers a
  phone's check at once instead of at its next backed-off try, and both sides
  log how the checks went (`tunnel-state`, `tunnel-phone` in link.log) for the
  next try.
- ✅ **The machine itself, from the phone.** Tasks (processes, priority,
  battery, temperatures, power profile), Devices (USB on and off, drives
  mounted, unmounted and safely removed), Network (Wi-Fi, joining, VPNs),
  Bluetooth, Display and sound devices, Services, Windows, and the desktop's
  own features. A change that could cut the phone off is undone unless the
  phone comes back to keep it. Checked against stand-ins for NetworkManager,
  UDisks, BlueZ, PulseAudio, systemd and the power profiles
  (`scripts/fake_system_tools.py`). 🔬 The real ones.
- ✅ **The screen as video, with sound.** H.264 or VP8 and Opus over a media
  connection set up through the link (`media.py`), with JPEG frames as the
  fallback. Checked with a second WebRTC peer in `verify-link.py`, with the
  app's own decoder on an emulator, and by hand against this machine's real
  screen and sound. 🔬 Sound on a real phone.
- ✅ **Without being asked.** The computer's alerts (disk, memory, battery,
  heat, devices, failed services, a finished command) and its notifications
  on the phone; share to the computer from any app; a home-screen widget and
  quick-settings tiles for lock, media and focus; commands kept as buttons.
  🔬 The widget and tiles on a real home screen.
- ✅ **Several devices**, up to five, each of which can be allowed less than
  the others (`link-cli.py phone NAME deny exec`).
- ✅ **Waking it** (`link-cli.py wake on`, wake-on-LAN, its own network only)
  and **a relay of your own** (`link-cli.py relay`, a TURN server) for
  networks that forbid direct connections. 🔬 Both written and checked only
  as far as their settings go: neither a sleeping computer nor a relay was
  available to try.
- ✅ **The phone and the computer together** (`companion.py`): the clipboard
  both ways, the computer locking when the phone leaves and unlocking on its
  fingerprint, sudo approved by the phone (a signature root checks for
  itself, `scripts/link-approve.py`), calls and texts on the computer and a
  text sent from it, making the phone ring, its battery and signal, new
  photos copied over. 🔬 sudo through PAM and the proximity lock on a real
  network.
- ✅ **One continuous device.** Home now merges every live laptop window under
  Continue, private Xvfb apps under Phone workspace, and installed/native apps
  under Apps. Opening a live window mirrors the exact existing window without
  moving it; Move to phone and Return to laptop are explicit, reversible
  operations, while Open phone copy starts an independent phone-sized session.
  Stable reconnect descriptors survive rotation/process recreation and never
  silently replace a closed window. Navigation Compose supplies a saved real
  back stack, launcher/notification resume, and root predictive Back. Ordinary
  app switching resumes immediately; only an Android device-lock transition
  requires one new biometric/device-credential confirmation. The foreground
  connection uses one shared client, network-triggered bounded reconnect and
  boot/package recovery without duplicate sockets.
- 🔬 **Reconnect after an ended session.** The foreground listener now
  validates its route on every retry instead of repeatedly using a stale
  address, handles server closes and setup exceptions, and serializes socket
  replacement. Network handoffs clear direct routes and tunnels under the
  connection lock. APK build and 41 Android unit tests pass, including
  repeated-session, outage, and cancellation regressions. Physical phone
  installation and Wi-Fi/mobile/background recovery checks remain pending;
  restrictive networks still require an owner-controlled public TURN relay.
  The repeated-handoff instrumentation test is added but not verified: the
  local emulator run stalled in instrumentation startup with missing shared
  storage and was stopped; it is not recorded as a pass.
- ✅ **Protected clipboard v2.** Text, links, PNG and JPEG travel both ways by
  content hash, with a one-time migration enabling sync, persistent opt-out,
  20,000-character and 8 MiB/64-megapixel limits, sensitive-target filtering,
  private read-only Android image URIs and bounded 24-hour cache cleanup. The
  legacy JSON text contract remains available. Authenticated binary endpoints
  validate permission, MIME, declared/streamed size, dimensions, identifier and
  SHA-256 before changing either clipboard; clipboard content never reaches the
  audit log. Android's foreground-only read rule is handled on focus plus a
  **Send clipboard now** notification action.
- ✅ **More of the phone used**: persistent meeting audio exposes its
  microphone and speaker as selectable laptop devices while the app and phone
  screen are closed (foreground notification, reconnect, echo cancellation),
  plus a document scanner, the phone aimed as a pointer, dictation, NFC
  tags that press the owner's own buttons, a game pad, a page of the owner's
  own controls, several computers, a two-pane layout on tablets, one display
  or the phone as another. 🔬 Real screen-off meeting audio and everything an
  emulator has no hardware for still need a physical-device check.
- ✅ **One way in, and what comes after features** (`docs/SUPERPOWERS.md`):
  asking in ordinary words from the phone, `link-cli.py ask` and the palette;
  undo; chains; scenes; plug-in actions; `link-cli.py doctor`; state pushed
  to open screens; pairing by being near; an outbox on the phone.
- ✅ **Both ways with the screen.** The phone's screen in a window on the
  computer and used from it (`phone_screen.py`), and the phone as another
  display through a display made for it (`virtual_display.py`). 🔬 The
  second needs `scripts/install-link-display.sh` (sudo) and has not run: the
  laptop's own driver will not light an empty output, which was tried.
- ✅ **Four home-screen widgets**: quick actions, status, media, the owner's
  own buttons.
- ✅ **Every app from the phone, with buttons of your own**
  (`app_workspace.py`, `control_profiles.py`, the app's Apps screen). The app
  grid on the phone; an app opened into a workspace of its own, moved to the
  phone's display where there is one and a crop that follows its window where
  there is not; several named layouts per app and a global set, kept on the
  computer and each phone, edits from two phones never lost; buttons of up to
  30 steps that stop on the first failure, can be stopped, and are never
  replayed; starter layouts and extra screens for browsers, Files, terminal,
  editors, media players and Impress. One phone types at a time. Checked by
  `verify_link_workspace.py`, the real routes in `verify-link.py`, and the
  Apps and layout screens on an emulator. 🔬 The three `link_app_workspaces`,
  `link_layouts_sync` and `link_macro_cancel` checks on a real phone and
  desktop.
- ✅ **Laptop apps in the phone's form factor** (`phone_form.py`,
  `LaptopApps.kt`, `Motion.kt`; ADAPTIVE_LINK.md, *Apps in the phone's form
  factor*). The phone session's display is the phone's dp size times a whole
  scale, and GTK, Qt, Chromium/Electron, Firefox and X11 apps are each told
  it; browsers get a phone's user agent and serve mobile sites. Frameless
  windows, dialogs as bottom sheets. Phone, Compact and Desktop layouts per
  app, Compact learned on a first window that does not fit; native Files
  instead of the desktop file manager. On the phone: a Layout menu per app,
  sharpness, opt-in Material You colours, a launch animation and spring
  motion, *Add to phone home screen*, launcher shortcuts and a Laptop apps
  widget, all guarded by a per-install token. Checked in a sandbox by
  `verify_link_mobile.py` (scale, environment, frameless fit, relayout,
  rotation) and the app's build, unit tests and emulator suite; tried by
  hand on a virtual display with Calculator, Chrome, Firefox, Antigravity,
  System Monitor, VLC and LibreOffice at 412 x 915 dp. 🔬 On a real phone:
  the widget and shortcuts on a real launcher, and the picture at 2x over a
  real connection. Qt Linguist and Evince still need about 1000 px in
  Compact and are panned.
- ✅ **One computer, one profile** (`secrets_bridge.py`, `mobile_launch.holders`;
  ADAPTIVE_LINK.md, *A session of its own, on one computer* and *One copy at
  a time*). Phone-session apps use the laptop's `~/.config`, app profiles
  and keyring (the Secret Service only, bridged onto the phone's bus), so
  Antigravity, VS Code and Chrome open signed in. The phone's own settings
  go to a dconf database stacked over the laptop's and to GTK settings below
  the owner's. An app already open on the laptop is offered *Move here* or
  its laptop window, never opened twice; *Move to laptop* goes back; a
  profile of the phone's own stays available per app. Checked in a sandbox
  by `verify_link_mobile.py` (shared launch arguments, holders on the laptop
  and another phone, held / move here / move to laptop, stacked dconf, the
  keyring name answering on the phone's bus) and the bridge against a
  stand-in keyring. 🔬 On the real phone: Antigravity moved here and back,
  signed in.
- 🔬 **Continuous-device checks on a real phone.** Image paste into another
  Android app; foreground-only phone clipboard reads; lock/unlock and ordinary
  app switching; background/network reconnection; launcher resume and
  predictive Back; and mirror/move/return against real laptop windows remain
  for `record-live-verification.py`.
- ✅ **agy and Claude Code as apps** (`terminal/agent.py`,
  `adaptive-agent`): one tmux session per agent, shared by the laptop
  terminal and the phone session, always in the laptop's environment.
  Checked by `verify-agent-apps.py` and in a sandbox phone session (Claude
  Code at 66 columns, laptop display and bus). 🔬 On the real phone.
- 🔬 **The whole phone, and each phone app, in a window here** (`Phone`,
  `apps/adaptive-phone`, scrcpy 4.1 over adb, `install.sh --only phone`):
  real touch and a hardware keyboard, the phone's sound, the clipboard both
  ways, an app on a display of its own (`adaptive-phone app NAME`, palette
  `phone NAME`); Wi-Fi port found again by mDNS; Adaptive Link's
  accessibility window where adb cannot reach. A locked phone is unlocked
  with its password from the login keyring (asked once), kept dark while in
  use and locked again on close. Files from the phone without touching it:
  a picker of recent ones, and search by name in the palette (MediaStore).
  Logic checked with stand-ins by
  `verify-phone.py`; lock detection read from the real phone; not yet run
  against it end to end.
- ✅ **Cast: this laptop on the TV** (`apps/adaptive-cast/`, `castStatus.js`;
  `docs/CAST.md`). Miracast over Wi-Fi Direct with the home Wi-Fi kept up;
  whole screen, one window or half the screen; Sharp/Smooth/Light/Game
  presets; fit, fill or safe margins; cursor ring or spotlight, clock, badge,
  caption; Freeze, Curtain and blacked-out private windows; quiet banners and
  no sleep while casting; sound on the TV, the laptop or both; recording; a
  live preview with stats. The paired LG is woken, put on Screen Share and
  put back afterwards; volume, remote, toasts, YouTube in its own app, files
  and a wall page (clock, weather, vitals) through its browser. Reached from
  `Super+K`, the Control Center tile, the Dynamic Island card, the palette's
  `cast` mode, Files and Adaptive Link actions. Checked by `verify-cast.py`,
  the island and palette suites; tried live on 2026-10-27 against the
  UQ7500PSF: casting with sound, source and quality changes mid-cast,
  freeze, curtain, `Super+K` on and off, player play/pause/stop, YouTube
  launch, wall page, sound and banners restored after. 🔬 Not yet seen: the
  island card and tile in the live shell (needs a shell restart), the
  picture as it looks on the TV, Files' menu item, the phone actions from a
  real phone. Not done: extended desktop, the TV remote driving the laptop
  (UIBC), LPCM-only TVs.
- ⬜ Not there: a watch app of its own (the notification's buttons reach a
  watch), browsing the phone's files from the desktop's file manager, the
  phone's battery in the panel (it is in `link-cli.py status`), Wayland, iOS,
  and finding each other with no network at all (Apple's Bluetooth and
  peer-to-peer Wi-Fi).

## Milestone 18 — ROS 2 in the top bar

`rosPanel.js` and `tools/ros_info.py`; `docs/ROS2_PANEL.md`.

- ✅ **ROS 2 dropdown** just left of Network, with the ROS logo. Follows
  `~/.bashrc` (distro, `ROS_DOMAIN_ID`, `ROS_LOCALHOST_ONLY`,
  `RMW_IMPLEMENTATION`, a sourced workspace); domain, discovery, middleware
  and workspace can be changed in the panel. Checked in the nested shell
  against real demo nodes (`verify-ros-nested.sh`) and the helper on its own
  (`verify-ros-panel.py`).
- ✅ **Live graph**: nodes, topics, services, actions; expanding a node shows
  its topics with types, peers and QoS, services and clients, actions,
  parameters, lifecycle state; any type opens its definition; Hz measures a
  topic for two seconds.
- ✅ **Launch** RViz2 (and recent `.rviz` configs), rqt, rqt_graph, a terminal
  on the same setup, the demo talker and listener; Show and Stop for running
  ones. RViz2 opened and stopped on a virtual display.
- ✅ **Hardening (v2 audit)**: Stop ends only process groups the panel
  started; a failed attach is rolled back; settings are written atomically
  under a lock; a half-started demo is stopped; hidden namespaces and topics
  only hidden nodes use are left out; ros2_control polling always cleans up;
  the "elsewhere" hint compares the middleware too; details are read again
  after the watcher restarts; the watcher scans every 10 s while closed.
- ✅ **Panel v2** (`verify-ros-panel.py` against real nodes, 80+ checks;
  `verify-ros-nested.sh` in the nested shell): search; Health (no publisher,
  no server, duplicate names, QoS mismatches, `/diagnostics` merged with
  stale detection, TF warnings); favourites; previews with image thumbnails
  and message age; the TF tree with rates and stale frames; confirmed writes:
  typed parameters, lifecycle transitions, service calls, action goals,
  one-off messages; launch files with arguments, saved launches, supervised
  runs with exit codes, crashes with Log and Restart; rosbag record and play
  with summaries and free space; saved setups; following Project Context's
  workspace; Dynamic Island alerts (crash, diagnostics, starred node lost,
  recording) and a red icon while recording; the palette's `ros` mode. The
  list is rebuilt per block, only where its inputs changed, forty rows a page.
- 🔬 **Live in the session**: needs `sync-shell.sh` and a shell restart.
- 🔬 **Gazebo**: installed now (`ros_gz_sim`, so the panel starts
  `ros2 launch ros_gz_sim gz_sim.launch.py`); opening a world from the panel
  has not been tried live.
- ✅ **Controller service operations**: Load / Configure / Activate / Deactivate /
  Unload and rejection handling pass against real Humble message types with an
  isolated fixture manager (`verify-ros-controllers.py`, domain 89). No hardware
  controller plugins have been exercised. `controller_manager_msgs` remains
  absent from the system installation; live use needs it in the selected setup.
- ✅ **ROS panel cleanup**: searchable inline dropdowns replace wrapping file
  chips; workspace selection includes None, discovered workspaces and a custom
  path. Package selection scopes launch files and installed executable nodes.
  Names-first parameters fetch one value on demand, paged forty at a time.
  Calls/goals/messages have typed per-field editors; arrays use JSON inputs.
  Folding a row cancels active Hz/Preview subscriptions. Recording has a
  persistent island activity with screen-sharing privacy.
- ✅ **New package dialog** (sandbox-verified, not yet live): `ros2 pkg create`
  as a four-step wizard (template, configure, two-column dependencies, review)
  that only writes under `~/ros2_ws/src`. `verify-ros-package-create.py` makes
  one package from each of the eight templates, builds them all with colcon and
  runs the nodes, component, interfaces and launch file; `verify-ros-nested.sh`
  clicks through the dialog in a real GNOME Shell; `ros new` in the palette
  opens it.
- ✅ **Workflow: build → launch → inspect → stop** (`verify-ros-panel.py`, a
  real colcon build included; `verify-ros-nested.sh` drives each in the panel):
  workspace build of all or one package the way it was built last (a
  `.build/<distro>` tree's sources from its colcon log), with progress and
  environment checks; launch argument forms (descriptions, defaults, choices,
  required); one run manager with in-panel logs filtered by severity and text,
  pause, restart and stop; parameter profiles compared before a confirmed
  restore; robot profiles (setup, package, favourites, saved launches); rosbag
  topic ticks, playback speed, loop, `/clock` and pause through rosbag2's
  service; a live numeric plot with rqt_plot for the larger view; TF lookup
  between two frames; action feedback and Cancel goal; lifecycle groups with
  each node's outcome; a focused graph view; palette `ros build`, robot
  profiles. Recording cannot pause on Humble (no recorder service).
- 🔬 **Physical session**: source changes pass helper checks and ROS interaction
  checks in a nested shell; appearance and hardware behavior still need live
  verification after the next shell restart. The wider nested desktop check
  also reported an unrelated project-indicator git-status failure.

## Milestone 19 — Mission Control and reproducible engineering work

- ✅ **Outcome-based missions.** Agent Office launches a mission with an objective,
  measurable acceptance criteria, a project and one writable repository. Mission
  state follows its linked work; cancelling a mission stops every active task.
- ✅ **Evidence contract.** The mission prompt requires PASS/FAIL evidence for every
  criterion and preserves the completed task reports as the mission evidence report.
- ✅ **Mission Control UI and CLI.** Missions can be launched, inspected and cancelled
  in the Office UI or with `office mission`.
- ✅ **Reproducible work capsules.** A mission can save a readable JSON manifest with
  the git revision and dirty files, dependency-lock fingerprints, runtime, command,
  launch arguments, parameters, dataset references and result artifacts. Capsules are
  available through the UI, API and `office capsule`.
- ✅ **Isolated verification.** The throwaway Office integration test covers mission
  validation, cancellation, persistence, capsule creation and capsule path guards.
- ✅ **Local project evidence search.** Mission Control searches the mission contract,
  task reports, work capsules, Office project artifacts and the explicitly scoped
  repository. It returns source references (including file lines), skips secret-shaped
  files and does not send indexed content to a model.
- ✅ **ROS failure-investigation mission template.** The Mission Control **ROS failure**
  flow captures the current ROS setup, recording reference and a work capsule, then
  requires reproduction, correlated diagnostics, cited root-cause evidence, a repeatable
  regression check and an uncertainty-aware engineering report. It now compares rosbag2
  metadata against a baseline (topics, types and message counts), flags regressions, and stores
  the exact simulation or replay command in the mission and its capsule for bounded execution.
- ✅ **Phone Mission Control.** Adaptive Link's native Office now receives live mission
  state, launches bounded missions, shows their criteria/tasks/reports, searches their
  evidence and cancels active work through the existing mutually authenticated Office
  gateway. The APK builds; physical-device verification is still required.
- ✅ **Team workflows and permissions.** Missions can be saved as parameterized workflow
  contracts with role allowlists, risk classes and repository boundaries. Read-only workflows
  cannot grant writes, saved repository scope cannot be widened at run time, and hardware or
  external workflows require one-run approval in both the UI and CLI.
- ✅ **Portable audit exports and retention.** A mission exports its contract, linked tasks,
  events, policy and work capsules as one readable JSON bundle. Dry-run-first retention can
  list and remove old capsule/export JSON without touching task history or project source.
- ✅ **Private deployment boundary.** The Office remains loopback-only with Host/Origin/write
  guards; phone use stays behind Adaptive Link's paired gateway and Commands permission. A
  health endpoint reports this local-only state. The integration suite verifies these guards.

## Milestone 20 — Mario: the assistant layer

Design: https://claude.ai/artifact/3JCCG6J8ZT3XTXFGEAFGPy · plan and phases: `docs/MARIO.md`.

### Done (sandbox)

- ✅ **Mario Hub** (`services/mario-hub/`, 127.0.0.1:8791): collectors for builds, Thinking Space,
  Saved Reels, Agent Office, AI usage, system/GPU/Ollama, phone; changed cards pushed over `/ws`;
  loopback Host and Origin guards; action whitelist.
- ✅ **Ask**: instant answers from state, LOOM locally (Ollama fallback), Claude Code plans held
  until Run, with folder-only edits and no push/send.
- ✅ **Home as "Your day"** (`apps/mario-home/static/`; the tiles as first built, reworked 2026-11-15, see Milestone 21 Phase 3): Mail (IMAP, read-only), Today (iCal), Tasks
  (Quick Note inboxes, tick and add), both half-width alongside Focus and Next step, then a four-column
  block: Projects, Recent files, Quick note one column each, Thinking Space two, This week, and News
  (RSS, rolling every 30 s) down the last column; side column with weather, downloads, AI assistants,
  phone; live tiles turning on their own (paused under the pointer), AI usage for Claude and Gemini only;
  checked in headless Chrome against a live hub, with the panel, plan card and presence marks.
- ✅ Manual tile slides: previous/next, arrow keys, swipe, pause/play; no stale animation on rapid clicks.
- ✅ Voice-first Home and panel: bounded local microphone capture, local English recognition,
  direct task/note/launch commands, existing answer routing, local spoken replies; cancellation and
  disconnect cleanup. Installed model also checked against a synthetic spoken phrase.
- ✅ `scripts/verify-mario.py`, `verify-mario-voice.py` and `verify-mario-wake.py` in `verify-all.sh --quick`;
  `verify-mario-ui.py` exercises the page in isolated Chrome without paid model calls.

### Live, not yet tried

- 🔬 Real spoken command and audible reply using the operator’s selected microphone/speakers.
- 🔬 `host.py` as the desktop layer under GNOME 42 X11 (desktop hint, work area, all workspaces).
- 🔬 `host.py --panel` toggle on Super+J after `install-keybindings.sh`.
- 🔬 Against the real LOOM backend, Ollama on the GTX 1050, and `claude -p` in a repo.

### Next

- Phase 2: Google Sheet and Calendar read directly. Phase 3: “Hey Mario” in the operator's voice is built (Milestone 21 Phase 3); to be trained and tuned by them. Phase 4: notes into board Inboxes, island and phone. Phase 5: council, nightly
  review, routines.

## Milestone 21 — Finish and freeze

Plan: https://claude.ai/artifact/JEaW4VGY713c6Pf6i2q1WA (2026-11-14). Five phases, then no new
features: ideas go to a Later list and are built only if their absence has stopped real work twice.

### Phase 1 — one colour system

- ✅ `tokens/adaptive.tokens.json` as ramp → alpha scale → roles; `scripts/build-tokens.py` writes
  every `*.src.css` output and `theme/Adaptive`; `--check` in `verify-all.sh --quick`.
- ✅ Shell, Files, Mario Home, Agent Office, TV page, palette, Settings, Cast, Projects, Gestures
  compiled from tokens. Mario Home recoloured from navy and five accents to graphite and one blue
  (live). Shell stylesheet passed the nested shell; synced, live after the next shell restart.
- ✅ `docs/DESIGN_SYSTEM.md` rewritten; its palette tables are generated.
- ✅ Terminal: the Terminator profile, both Starship prompts, the shell's fzf and suggestion
  colours and the editor's terminal use the `terminal` scheme from the tokens instead of Catppuccin
  (`scripts/install-terminal.py --apply`; live for new terminals).
- ✅ Code that draws takes its colours from generated modules: `designTokens.js` for the shell
  (system monitor charts, temperature states, ROS plots, animation durations) and
  `design_tokens.py` for the Files extension (charts, Nearby Share, the embedded terminal).
- ✅ Quick Note, the pairing window, Annotate and Projects resolve their embedded stylesheets from
  the tokens when they start; Projects' charts no longer draw in the replaced palette.
- ⬜ `tokens/handwritten-colours.json` to empty: 291 values in 19 files. 249 are the phone app's
  Kotlin (needs a generated colour file and an APK build); 42 are the Cast pages shown on the TV,
  the TV launcher's tile colours and Agent Office's provider brand colours.
- ✅ Agent Office restyled onto the system: graphite surfaces, the blue accent, Inter, dark native
  controls; its usage charts take the chart series and the page's line and label colours. The
  office map stays pixel art with its own palette. Checked in Chrome and by its own checks.

### Phase 2 — Files

- 🔬 Glass without live blur (`windowGlass.js`): the wallpaper is blurred once into
  `~/.cache/adaptive-desktop/glass.png` (`tools/glass_wallpaper.py`) and each Files window sits on
  that picture. The live `Shell.BlurEffect` behind the window is gone: it re-read the screen on
  every partial repaint, which is where hover and rubber-band drags smeared, and the sandbox could
  not show it because a nested shell repaints whole frames. Passed in the nested shell
  (`scripts/verify-window-glass-nested.sh`, part of the full check); live after a shell restart.
  The drag itself still has to be tried live: the cause was reasoned, not reproduced.
- ✅ Inspector: four Largest Items rows, so the Activity chart is no longer cut off at 1080 high.
  The floating status pill does not overlap the inspector (it was misread from a screenshot).

### Phase 3 — Home as a space

- ✅ Direction changed by the operator on 2026-11-14: Home keeps its cards (and the voice work from
  the parallel session) rather than the six-card Today of the plan. Focus and Downloads removed;
  Thinking Space is one column; Quick note runs down two rows.
- ✅ One screen, never a scrolling page: the hidden panel section no longer takes a screen of
  space, the narrow-screen page scroll is gone, and long lists scroll inside their own tile.
- ✅ Talking to Mario is drawn: strands at the microphone's level while it listens, a running line
  while it works; the Super+J panel fades and slides in. Checked in Chrome
  (`verify-mario-ui.py`); 🔬 not yet tried with a real voice.
- ✅ Mario answers with `claude-sonnet-5-5` by default (confirmed with a real question).

- 🔬 Home is a layer you summon, not the desktop (`host.py`, `scripts/adaptive-home.sh`): Super+H
  and a dock button show and hide it over the work area; Escape or opening something sends it away;
  double Ctrl leaves the bare wallpaper. Tried live through the command (19 ms, keyboard on Home,
  hides cleanly); the Super+H key itself and double Ctrl still need pressing by hand.
- 🔬 Tabs: Today plus the sites in `"tabs"` (`mario.json`), default Mail and Calendar, each in its
  own view with a profile of its own. Gmail's sign-in page loads inside Home; signing in is the
  operator's to do once.
- 🔬 Signing in to a tab stays in Home (2026-11-15). It did not: signed out, Calendar landed on
  Google's advert for the product, whose "Sign in" link asks for a new window, and every new window
  went to the browser, so the sign-in happened in Chrome's profile and Home stayed signed out.
  `site_rules.py` now keeps sign-in pages in the tab's view, skips the advert for the sign-in form,
  and loads the other tabs again once one is signed in (they share the profile). Sandbox: both tabs
  reach Google's form in the view and a real click on "Sign in" stays there, nothing sent to the
  browser. Not tried: a real account's password and 2-Step steps, which only the operator can do;
  if Google answers "this browser or app may not be secure" there, that is Google refusing the
  embedded WebKit view and needs a separate decision.
- ✅ Home's ground is the blurred wallpaper under a graphite tint (`/glass.png` from the hub).
- 🔬 **Home's tiles reworked on the operator's word (2026-11-15).** Out: Mail (it is a tab), Next
  step, Quick note, Recent files. In: **Watch next** (today's and tomorrow's pick from the movie
  tracker's mirror, a watched mark per title), **Sticky note** (scribble; "Tidy with Mario" or
  "tidy my sticky note" rewrites it and files it on today's page of `~/Documents/Mario Notes`;
  spoken notes are filed there too), **Storage** (disk ring, what can be cleared, largest folders,
  Clear with a second click), **Photos** (a shared Google Photos album turning in a loop; back,
  pause, full screen with a strip to pick from), **Spotify** (the desktop app over MPRIS).
  AI assistants and Storage have a refresh button (`/api/refresh`). Every tile moves: lift under
  the pointer, a sweep of light on new data, and the weather tile's sky does what the weather does
  (rain, drizzle, snow, fog, storm, cloud, sun, stars). Motion stops while Home is hidden and under
  reduced motion. Hub side in `services/mario-hub/tiles.py`, page side in `static/tiles.js`.
  Sandbox: `verify-mario.py` (tiles, endpoints, page), `verify-mario-ui.py` (headless Chrome).
  Live: the hub runs the new code and returns this machine's real movies, disk and weather; the
  page was drawn from it in a WebKitGTK view. Not tried by hand: a real album of the operator's
  (the tile is waiting for its link), Spotify actually playing, Clear on a real cache.
  Known limit: the watched mark stays on the laptop; the Sheet is not written (phase 2).
- 🔬 **Accounts (2026-11-15).** One chip per account beside the Google tabs switches that tab to
  that account inside Home (Google's account chooser, kept in the tab by `site_rules.belongs`);
  the Accounts sheet adds and removes accounts, picks the main one, turns Mail and Calendar sync on
  or off per account and takes the app password / secret iCal address into the keyring
  (`/api/accounts`). Today merges every synced account's calendar. Sandbox: a chip takes the tab to
  Google's sign-in for that address and nothing goes to the browser. Not tried: signing a second
  real account in, which only the operator can do.
- 🔬 **The orb (2026-11-15).** The Super+J panel draws Mario as a circle: rings at rest, a ring
  that swells with the microphone's level while it listens, waves running round and outward while
  the reply is spoken (presence `speaking`; drawn for the length of the speech, since Speech
  Dispatcher reports no level). Checked in headless Chrome and drawn once in WebKitGTK; not yet
  seen with a real voice on Super+J.

- 🔬 **Mario over your work, live words, Hey Mario (2026-11-15).** Super+J is no longer a window at
  the edge: the orb appears at the centre of the screen with nothing around or behind it, listening
  at once; everything else stays visible and keeps running, and a click beside it goes through
  (`host.py --panel`: a see-through dock-type window, the page cut to the outlines `layer.js`
  reports, because WebKitGTK 2.50 leaves trails on a see-through page). The words appear under
  the orb as they are said (`voice.py` asks the recogniser again about every half second), then
  the answer. Pause detection is measured against the room, not a fixed loudness (this laptop's
  room is twice the old threshold, so a pause never ended a request). **Hey Mario**: off until
  trained (the phrase four times, under the orb); then a speech detector, the speaker model and
  Whisper, in that order, on this laptop; the session starts on the same microphone with the
  breath that held the phrase; Mario comes up without the keyboard and leaves by itself
  (`wake.py`, `voice_worker.py`, `voice_rules.py`; models by `install-mario-voice.sh`). Sandbox:
  `verify-mario-voice.py`, `verify-mario-wake.py` (also `--real` with made-up voices: trained
  voice about 9 in 10, another voice about 1 in 14, other words never), `verify-mario-ui.py`.
  Seen live: the layer and its outlines over real windows, the microphone feeding both paths.
  Not tried, only the operator can: a spoken request end to end, training with their voice, and
  how strict the voice match should be after a few days.

### Phase 4 — motion

- ✅ Home fades in over your work and its cards settle in; it fades out on leaving. The Super+J
  panel fades and slides in. Talking to Mario is drawn from the microphone's level.
- ✅ The shell's own animations read their durations from the tokens (`designTokens.js`): dock
  hover and bounce, the island's card, the genie minimise. Passed the nested shell; live after a
  shell restart.
- ⬜ Not done, on purpose: a custom window open/close animation in the style of the web desktop
  the operator saw (Nebula OS). It means replacing the shell's own window manager hooks; GNOME's
  open and close stay, with the genie minimise.

### Phase 5 — purpose pass and freeze

- ✅ Removed: `fix-bottom-dock-v2.sh`, `rollback-bottom-dock.sh` and `adaptive-dock-customize.sh`
  (they patched `stylesheet.css` in place, which is generated now) and the numbered checks
  `verify-01/03/04/05-*.sh` that nothing ran. From Home: the Apps grid, Focus and Downloads.
- ⬜ For the operator to decide (nothing refers to them): `scripts/audit-nautilus.sh`,
  `integrate-files-with-shell.py`, `preview-lock-screen.py`, `run-nautilus-fork.sh`,
  `test-nested-island.sh`.
- ⬜ One line of purpose per feature in `AGENTS.md`, or the feature is removed (list agreed first).
- ⬜ Close this backlog.

## Milestone 22 — Air: the desktop in your hands (Kinect)

Plan, gestures and gotchas: `docs/AIR.md`.

### Done (sandbox)

- ✅ Kinect v1 (model 1414) found on USB; libfreenect 0.7.5 built checksum-pinned into `.local/`
  with no root; the motor, LED and accelerometer driven over libusb (works on USB power alone;
  LED cycled and accelerometer read on the real device, 2026-11-17).
- ✅ `services/adaptive-air/`: colour + registered depth through ctypes, MediaPipe Hands in a
  private venv, the webcam as stand-in until the Kinect has power (and back to the Kinect when
  it does), frames on `org.adaptive.Air`.
- ✅ Pure gesture engine: engage on a held palm, palm-driven pointer with a One Euro filter,
  pinch click/drag with hysteresis and a freeze, right-click (thumb on the middle finger),
  V-sign scroll and push/pull zoom, air push from depth, fist grab and throw, swipes with a
  clutch; two hands: pinch zoom, two-fist resize, open-palm spread/collapse; checks on synthetic hands, the probe
  and the frame protocol (`scripts/verify-air.py`, in `verify-all.sh --quick`).
- ✅ Shell HUD `air.js`: reticle, holographic hands, brackets and scan sweep, status chip,
  toasts, click ripples, camera indicator with Stop; pointer through Clutter's virtual device.
  End to end in a nested GNOME Shell (`verify-air-nested.sh`, 19 checks): the pointer moves, a
  pinch clicks and a middle pinch right-clicks a real GTK button, the V sign scrolls and zooms
  it (Ctrl + wheel), a second fist grows the held window, a throw tiles it, swipes change desktop, spread and
  collapse open and close the overview, everything is let go when the service stops.
- ✅ `scripts/install-air.sh` (`./install.sh --only air`), Super+G, `scripts/adaptive-air.sh`
  (`--demo` shows every gesture with no camera).

- ✅ Kinect hub (`kinect_hub.py`, `adaptive-kinect.service`): the one owner of the Kinect, frames
  in shared memory for Air, stops itself when unused. Live on the real Kinect 1414 (2026-11-17):
  30 fps colour + registered depth, infrared, accelerometer and tilt; Air reads through it.
- ✅ Kinect Studio (`apps/kinect-studio`, page `services/adaptive-air/studio/`): colour/IR, depth,
  WebGL point cloud, motion sensor, tilt, LED, depth stats, PLY export; seen live with the
  real Kinect in headless Chrome.

- ✅ For the Kinect on the TV (~1.92 m, you 2-4 m away): hands found through the body first
  (Pose, then wrist crops), gestures scaled to hand size; wave up/down to scroll (either hand),
  an L to zoom, a carried window to the screen edge moves desktop; nested-shell checked.
- ✅ "How tall am I": `measure.py` (accelerometer up, floor from depth or the mount height,
  person region from the Pose torso); within 3 cm on rendered rooms; live endpoint answers.
- ✅ Everyone in view (`people.py`, 2026-11-17): how many people, posture (standing, sitting,
  crouching, kneeling, bending, lying), "stand up straight" checks, height in cm per person once
  they stand straight and still for a second; floor as a fitted plane (RANSAC; a moved Kinect or
  a 5-degree-off accelerometer still within 3 cm); people found top-down (EfficientDet person
  detector + one Pose Landmarker follower per person, pinned models in `.local/air-models`);
  people on the TV rejected (size for distance, flatness). Studio draws silhouettes, skeletons,
  floor rings, a measuring scan, rulers and heights live (`/api/people`); Mario: "how tall are
  we", "how many people are there". Checked on rendered rooms and on group photos (3/3, 3/4, 5/6
  people found); live hub answers with the room empty.
- ✅ Mario commands (`commands.py`, `control.py`): apps, windows, desktops, TV (cast and remote),
  Kinect, Air, sound, media, web; cheat sheet at `/commands` and docs/MARIO_COMMANDS.md;
  `verify-mario-commands.py`; window commands nested-shell checked.
- ✅ Sensor fusion for 8-9 ft (`fusion.py`, 2026-11-17): colour + depth while lit, infrared +
  depth in the dark (`"video": "auto"`, hub switches by the light; IR depth now in the IR
  camera's geometry); hands followed in their own crops (two threads, ~30 ms a frame on live
  frames); the pointer follows the palm from depth (simulated jitter at 2.7 m 15.7 px -> 2.7 px);
  a 45 cm arm sweep for the screen at any distance; finger shapes and distance smoothed; hands
  and Pose people checked against their distance (a person on a screen is rejected, seen live);
  depth-only hands held out toward the TV (pointer, push, swipe, wave). `verify-air.py` checks it
  against a synthetic living room; the depth finder saw no false hands in the real room.

### Live, not yet tried

- 🔬 Room-distance hand finding and height with a person actually standing 2-4 m away.
- 🔬 Several real people in front of the Kinect: count, postures, straightness hints and heights
  against a tape measure; Studio's overlay frame rate with 3-4 people.
- 🔬 The Kinect mounted on the TV: tilt and `mount_height` set, gestures tuned from the sofa.
- 🔬 Mario's TV commands against the real LG TV (`--tv on/off/volume`).
- 🔬 The "Kinect Camera" webcam in a meeting app: needs `scripts/install-virtual-cameras.sh` (sudo).
- 🔬 The HUD and pointer in the live X11 session (needs a shell restart after `sync-shell.sh`).
- 🔬 Tuning on real hands: `box_width`, swipe speed, push distance, pinch thresholds.
- 🔬 The fusion from the couch (2.4-2.7 m): pointer steadiness, MediaPipe on the cleaned infrared
  picture with the lights off, the depth-only hand, the light switch's 0.04 / 0.07 levels.

### Next

- Voice + hands: "Hey Mario, move this there" with the pointing hand as the target.
- A Control Center tile and an island activity while engaged; per-app gesture maps.
- A gesture trainer: record your own examples of each gesture and choose what each one does.

## Milestone 23 — Kinect Motion: fitness, body games, room events (2026-11-18)

From the research in `kinect/` (checked first: docs/KINECT_RESEARCH_VERIFICATION.md). Guide:
docs/KINECT_MOTION.md.

### Done

- ✅ Depth-fused 3D joints in the hub (`people.py` `joints3d`): 33 joints per person in a floor
  room frame, each tracked / inferred / missing; capture timestamps for latency.
- ✅ Kinect Motion service (`services/kinect-motion`, :8793): 14 exercises with form cues and an
  "insufficient evidence" state, whole-body gestures, players 1-4 with re-identification and a
  play area, MET calories (estimate), trusted load, volume, progression, workouts, the fitness
  check, SQLite history (results only), room events + webhook/MQTT, Kinect Pad (uinput).
- ✅ Kinect Fitness, Kinect Arcade (Wall Dodge, Pose Match, Body Racer), Kinect Room (floor map,
  zones, coverage map, events) in the app grid; `./install.sh --only motion`.
- ✅ `scripts/verify-kinect-motion.py` (89 checks, in `verify-all.sh --quick`).
- ✅ The research's Ubuntu scanner runs from the checkout (`scripts/kinect-scan.sh`), through the
  hub or `.local/libfreenect`; its Open3D 0.20 reconstruction failure fixed (39/39 tests); live
  snapshot measured on the Kinect.

### Live, not yet tried

- 🔬 Repetition counts and cues against real people, every exercise (hand count vs app count).
- 🔬 Two to four people: pose-follower frame rate, identity swaps when crossing.
- 🔬 Coverage map and floor exercises at the final TV mount (Kinect was 0.79 m up on 2026-11-18).
- 🔬 Kinect Pad in a real game and through chiaki-ng to the PS5.
- 🔬 Latency with people in view (with nobody: median 86 ms, p95 292 ms camera to engine).
- 🔬 Scanner: a known reference object for accuracy; rotation and turntable scans; self-scan.

### Next

- Mario: "start a squat workout", "how many reps did I do this week".
- The 582-line fitness chapter and v0.2.0 code from ChatGPT never arrived (sandbox links): compare
  once downloaded.

## Milestone 24 — Kinect: one app, tracking repairs, guided 3D scanning (2026-11-18)

Guide: docs/KINECT_MOTION.md (its "Acceptance" section is the live protocol). **Not ready**:
darkness is a release gate, and nothing below marked 🔬 has been tried with people yet.

### Done (software, checked)

- ✅ Baseline measured first (`scripts/kinect-baseline.py`, nobody in view, Kinect 0.80 m up):
  11.3 skeleton updates/s, camera to Motion p50 79 / p95 259 ms → after the repairs 28.9/s,
  21 / 38 ms. Saved in `~/.local/share/adaptive-desktop/kinect-baseline/`.
- ✅ Hub: picture/depth pairs within two frames by device clock (first pair after a switch measured
  31-38 M ticks apart; the switch itself ~0.83 s), one snapshot with mode, lens, times and epoch;
  person detector off the frame path, warmed pose models, infrared cleaned for bodies, depth-masked
  crops, phantom followers let go; `activity` (no colour checks during play) and `lease` (scan).
- ✅ Identity: global assignment on predicted position, depth and body signature; unsure crossings
  resolved by bodies or retired, never guessed; hidden people listed apart without joints.
- ✅ Motion: repeated/late frames dropped; a watchdog independent of frames (lost players, paused
  clocks from the last sighting, pad release); repetitions only from a seen rest; speed and bone
  checks; games decided server-side on the same evidence; lean on the person's own sides;
  calibration from the camera's geometry with reasons and a tilt suggestion (2 m of floor default).
- ✅ One app, one launcher (`apps/kinect/kinect.py`): Home, Fitness, Games, Camera, Room, Scan,
  History; old commands and Mario open its sections; 3D figures, demonstrations, tutorials, sounds,
  hand cursor, keyboard, full screen; tracking quality and game scores in History; history
  migrated in place, deletable per workout / person / everyone.
- ✅ Guided scanning: object, turning object (12 held turns), person (8 held turns); hub lease, a
  supervised worker, Cancel, temporary captures deleted when the build ends, coverage and failed
  turns named, STL/OBJ/PLY with explicit units, Save to `~/Kinect Scans`. Synthetic accuracy: face
  within 6 mm; turned object within 4 mm in height, +8..+37 mm in width/depth; person height
  within 30 mm. The scanner's ICP no longer runs away on flat views (39/39 of its tests).
- ✅ Checks: `verify-kinect-motion.py` (136, quick), `verify-air.py` (pairing, lease, crops,
  identity), `verify-kinect-scan.py` and `verify-kinect-app.py` (the real window on a 1920x1200
  virtual display: every section, old commands, full screen, workout, games, reconnecting) in the
  full `verify-all.sh`. Kinect Motion now stops within the unit's 5 s with pages open.
- ✅ Live, without people: framing a scan on the real Kinect (lease into infrared and back, the
  preview, guidance, a refused capture with its files deleted).

### Live, not yet tried

- 🔬 Tracking figures with one and two people, lights on and off (targets: 15/s one, 12/s two,
  p95 < 200 ms, ids stable through repeated crossings).
- 🔬 **Darkness (release gate)**: full workouts and every game in infrared with people.
- 🔬 Repetition counts against hand counts for every exercise that fits (≥95%, ≤1 error per 20,
  zero from stale frames), in light and dark.
- 🔬 Render rate full screen on this laptop's GPU (60 aimed, 30 sustained required; 21-22 on a
  virtual display is software rendering, not the measurement).
- 🔬 Scanning a known-size object, a failed alignment, an incomplete turn, a person; export units
  in a slicer; measured error recorded.
- 🔬 The hand cursor and Kinect Pad with a real person; the space report against where people
  really fit (2026-11-18: 13 of 17 activities fit at 0.80 m and 2 m of floor; tilt up 9° for all).

## Milestone 25 — Agent Office: events, Action Inbox, phone alerts (2026-11-19)

Guide: docs/AGENT_OFFICE.md, "Notifications and the Action Inbox". Milestone 1 of the Agent Office
upgrade (reports and the new views are the next two).

### Done (software, checked)

- ✅ Append-only event journal (`event_log`, SQLite triggers refuse UPDATE/DELETE), written in the same
  transaction as each task/mission status change; gap-free `seq`, UTC times, dedup keys, credential and
  operator-key redaction; crash catch-up limited to work finished after the migration.
- ✅ Action Inbox: one item per problem, NEEDS_ATTENTION → IN_PROGRESS → RESOLVED and reopen; resolve
  refused while the problem is live, dismiss of a live problem needs the operator key; recovered and
  cancelled work closes its item; quota/limit items close by themselves.
- ✅ Approval requests kept from refused hardware/external runs; approve only with the operator key,
  through the same checks, once; acknowledging approves nothing.
- ✅ Numbered notifications with per-device delivery positions and read status; long-poll feed; push
  channel interface with retry/backoff; WhatsApp present and off, without a sender.
- ✅ Adaptive Link nudges the phone (kind `office`, commands switch); the phone catches up from the
  office's list in order and confirms; Acknowledge on the notification; Inbox screens on the Office page.
- ✅ Checks: `verify-agent-office.sh` (rules, journal on SQLite across a restart, the real scheduler with
  fake runs, the HTTP inbox/approval/journal/notification API, the existing suite and the page),
  `verify-link.py` (live push, catch-up, attribution, switch), the app's unit tests and APK build.

### Still to do

- 🔬 Live on the paired phone: install the new APK, fail a task, and see the alert, the Acknowledge
  button, the catch-up after being out of reach, and the Inbox screen. Not yet done.
- The desktop page shows the inbox only through the API and toasts; its own Inbox view comes with the
  Command Center (milestone 3 of the upgrade).

## Milestone 26 — Agent Office: activity tracking and daily reports (2026-11-19)

Guide: docs/AGENT_OFFICE.md, "Agent activity and the daily reports". Milestone 2 of the Agent Office upgrade.

### Done (software, checked)

- ✅ Work time from the event journal: run, queue and approval intervals per task; active time as the
  union of an agent's runs (overlaps once), idle as the rest; per-agent contributions to missions;
  older work estimated from its own start/finish and marked so.
- ✅ Morning standup (10:00) and evening summary (19:00), Asia/Kolkata, every day: team and per-agent
  sections, priorities from the records, completed kept apart from in progress, tokens, no invented
  deadlines or costs. Markdown in `data/reports/`, notification that opens it on the phone.
- ✅ Persistent schedule (`reports`, one row per kind and date): no duplicates across restarts, windows
  without gaps, labelled catch-up for the latest missed time, earlier ones recorded as missed, failures
  retried 3 times then raised in the inbox, delivered once the phone confirms.
- ✅ APIs: assignments, summary, history, task timing, mission progress, reports, schedule, on demand.
- ✅ Phone: report notifications on their own channel, Office → More → Reports, the report view.
- ✅ Checks: `verify-agent-office.sh` (timelines, IST schedule, both builders, the real scheduler with fake
  runs and a moved clock: once per time, restart, two-day catch-up, missed records, delivery, failures;
  the HTTP API), the app's unit tests and APK build.

### Still to do

- 🔬 Live: the first scheduled standup (10:00) and evening summary (19:00) on this laptop and the phone.

## Milestone 27 — Agent Office: Virtual Office and Command Center (2026-11-19)

Guide: docs/AGENT_OFFICE.md, "The two views". Milestone 3 of the Agent Office upgrade.

### Done (software, checked)

- ✅ One overview for every view (`GET /api/overview`) with one status word per agent decided by the office
  (working, blocked, error, paused, idle); honest progress only (mission tasks done, run time, actions).
- ✅ Virtual Office (default): desk cards under the floor, name-tag colours for blocked and error, each
  agent's Work tab (now, up next, needs you, 24 hours, 7-day history, outputs).
- ✅ Command Center: figures, agents table, task timelines, missions, Action Inbox, work time, daily
  reports, tokens and cost; the same side panel and windows as the Virtual Office.
- ✅ View switch (top bar, Alt+1/Alt+2) kept in the office's database through restarts; never automatic;
  the manager can't change it. The desktop now has the Action Inbox (acknowledge never approves;
  approving needs the operator key) and the reports.
- ✅ Phone: today's figures, the same status words, run times, the Work tab's desk and 7-day history.
- ✅ Checks: `verify-agent-office.sh` (status rule, overview through the office with fake runs, the API,
  views.js rules) and `verify-agent-office-ui.py` in headless Chrome (desks, workspace, switching with
  the panel kept, the view after a reload, inbox acknowledge without approval, a report on demand);
  the app's unit tests (OfficeDeskTest) and APK build. Live office restarted; `/api/overview` and
  `/api/ui` answer.

### Still to do

- 🔬 Live: both views in the operator's browser while agents work; the phone's Team and Work tabs
  (install the APK: `scripts/build-link-app.sh --install`).

## Milestone 28 — Kinect fitness: form, points, muscle map, a program; Mario and OpenJarvis (2026-11-20)

Guide: docs/KINECT_MOTION.md, "Form, points and the muscle map". From the research: Xbox Fitness
(points, multiplier, muscle view), Nike+ Kinect Training (goal, assessment, four-week plan,
retest), open-source pose trainers (weighted form factors; FormCheck has no licence, so the idea
was re-derived and no code copied), OpenJarvis (Apache-2.0).

### Done (software, checked)

- ✅ Per-repetition form: range, control, even, steady, technique (`form.py`); a fault caps the score.
- ✅ Points with a clean-repetition multiplier, for repetitions and holds; on the cards, over each head, in
  the summary and the history.
- ✅ Muscle map: live in a session, per workout in the summary, per week in History with what was missed
  and exercises that fit here (`muscles.py`, `static/musclemap.js`).
- ✅ Four-week program from a goal and your own fitness check, swaps for exercises that do not fit, a
  retest at the end; Fitness → Program and Home's Today card; schema version 3 (`program.py`).
- ✅ Mario: start my workout, let's do 20 squats, pause / resume / next / stop, how did I train this week.
- ✅ Mario: OpenJarvis as an optional local engine (after LOOM, before Ollama) and "Ask Jarvis …".
- ✅ Checks: `verify-kinect-motion.py` (form, points, muscle map, program, the new API),
  `verify-mario-commands.py`, `verify-mario.py` (OpenJarvis against a stand-in server),
  `verify-kinect-app.py` (the window on a virtual display); screenshots of a demo program session.

### Still to do

- 🔬 Live: the form factors against a person (do clean squats score clean, bounced ones lose control?),
  the multiplier's feel, a full program week.
- 🔬 OpenJarvis: install it and run `jarvis serve`, then check its real reply shape against Mario.

## Milestone 29 — From three desktop reels: Quick Look, Shelf, Glance, Modes, HUD, glass (2026-12-08)

Source: three short videos (a desktop "Dynamic Island", ironthese's dock for Windows with a notch,
widgets, a HUD and five profiles, and the LunariaOS distribution). Ideas only; nothing installed or
copied. Order: Quick Look, palette previews, Shelf, Glance, Modes + HUD, glass. Not adopted: widgets
on the desktop (Home stays a layer on Super+H), live blur, boot/GDM themes, sounds.

### Done (software, checked)

- ✅ Quick Look (`apps/adaptive-quicklook/`): Space in Files previews pictures (animated too), PDF pages
  with thumbnails, code with highlighting in the terminal colours, Markdown drawn as text, folders,
  archives, 3D scan figures, audio and video, and the facts of anything else. It answers
  org.gnome.NautilusPreviewer2 as sushi does, so the fork and stock Nautilus both use it; D-Bus
  activated, exits two minutes after the last preview. Every arrow goes to Files (its list view moves
  only up and down); Page keys and the wheel scroll. A Space held in Files, or typing elsewhere when it
  takes focus, does not close it. Open with, Send to phone (the QR share), Put on Shelf (once the Shelf
  exists). Checks: `verify-quicklook.py` (rules; every kind on its own Xvfb and bus; activation),
  `verify-quicklook-files.py` (the fork: Space, arrows, held Space, Escape).
- ✅ Installed here; shown on the live desktop through D-Bus (a PDF, mapped, Visible true then false).
- ✅ Palette previews (`apps/adaptive-command/preview.py`, `main.py`): the palette is two columns of
  fixed width, results and a preview of the selected one: a file's first 40 lines, or the lines
  around an In Files hit with the hit marked; a folder's or archive's first entries and how many more;
  a picture or a PDF's first page at most 480×300 (never scaled up); a card for anything else. Read
  on a worker after a 110 ms pause, so held arrows read only where they stop; at most 64 KB of a
  file. On a file: Ctrl+Y Quick Look (Space still types), Ctrl+Shift+S the Shelf (offered only when
  the Shelf is on the bus), Alt+Enter show in Files. In Files hits now carry their own path (rg's
  `./` removed). Checks: `verify-palette.py` (pane contents, fixed width with long names and big
  pictures, the three keys against stand-in services), `verify-feature-logic.py` (reading rules).

- ✅ Shelf (`apps/adaptive-shelf/`, `docs/SHELF.md`): a drag from another app that reaches the island
  opens the Shelf under it (`shelfDrop.js` watches Main.xdndHandler; GNOME 42's shell cannot take the
  drop itself); drop files, words or pictures; drag tiles out one at a time or all with the header
  handle. Also Files ▸ Put on Shelf, palette and Quick Look Ctrl+Shift+S, Super+Ctrl+S. Files are only
  referenced (a drop is always a copy, never a move); its own notes and pictures are the only files it
  deletes. Survives restarts. Right-click: Open, Quick Look, Show in Files, Copy path, Send to phone,
  Play on the TV, Zip into Downloads. Checks: `verify-shelf.py` (rules; the real Shelf on Xvfb with a
  real XDND drag in and out between apps), `verify-shelf-nested.sh` (the shell half). Installed here;
  shown live through D-Bus (centred under the top bar, Hide hides it).
- ✅ Glance (Super+I; `glance.js`, cards in `glanceModel.js`, hub reader `tools/glance_info.py`): one
  panel under the island with Next up (the next meeting, when and where, soon at 10 minutes), Now
  playing (the island's media, with the player buttons), Weather, AI limits (the island's quota rows;
  a provider without figures says why), This computer (CPU, GPU, memory, disk; opens the system panel)
  and Agent Office with the phone line; footer Shelf (with its count), Home, Agent Office. The day comes
  from Mario's hub (`/api/state`), read every 20 s only while open; with the hub down every card says
  so. Escape, a click outside or Super+I again closes it; it fits monitors narrower than its 880 px.
  Checks: `verify-glance.js` (cards), `verify-glance.py` (hub reading; full run: the helper against a
  stand-in hub and none), `verify-glance-nested.sh` (a real shell: opens with a stand-in hub, under
  the island, fits 800 px, equal columns, Escape, click outside, toggle, system panel, hub gone).
  Super+I installed here.
- ✅ Glance in the island, as the plan had it (2026-12-09): a hover over the idle island (250 ms)
  opens it hanging from the island, on the island's glass, without the keyboard, and moving away
  closes it; the pointer can cross from the island onto the cards. An island with a surfaced event
  or a live activity (timer, music, task, cast, mode) keeps its own card. Glance and every island
  card share one tab strip - Glance, Shelf (with its count), Timer, Media; a tab click is a choice,
  so Glance opens to keep and a card holds until the pointer has been on it. The mode on is a chip
  beside the title ('Deep Work · 42 min left'); Home is a button in the header. Rules in
  `glanceModel.js` (`hoverOpensGlance`, `tabs`, `modeChip`); checks: 15 more in `verify-glance.js`,
  8 more in `verify-glance-nested.sh` (hover opens without a grab, tabs, onto the cards, away
  closes, Timer tab and back, mode chip, a running timer keeps its card;
  `ADAPTIVE_GLANCE_SHOTS=<dir>` keeps pictures).
- ✅ Modes and the HUD (`docs/MODES.md`): Deep Work, Dev, Meeting, Present, Play on Super+Alt+1-5,
  the Control Center's Modes row, the palette's `mode`, Mario ("meeting mode", "end the mode") and
  Adaptive Settings ▸ Modes. Levers: Do Not Disturb (saved and restored; a change by hand wins; a focus
  session keeps it past the mode), power-profile hold, stay awake, dock down, island private, HUD,
  parked project back. Timed modes end on time (Deep Work two minutes before the next meeting); the
  island shows the mode with minutes left and an End button; a restart resumes or ends it. HUD
  (Super+Alt+D): load, git, last check (terminal hook `terminal/last-check.zsh`), AI limit; no input,
  hidden over full screen, polls only while shown; a failed check reaches the island. MangoHud is in
  `bootstrap.sh` for new machines (here: `sudo apt install mangohud`, not done: needs a password).
  Checks: `verify-modes.js`, `verify-hud.js`, `verify-hud-hook.py`, `verify-settings-modes.py`,
  `verify-modes-nested.sh`, plus the palette, Mario and Settings checks.
- ✅ Glass on the dock, the island's card, the Control Center (and the network, tasks and ROS 2
  menus) and the palette: the wallpaper picture Files already uses, blurred once, under a graphite
  tint baked into a copy of it (`glass-shell-<digest>.png`), lined up with the screen as St's
  background image (`windowGlass.js` `Surfaces`; the palette from GTK CSS). The tint is the `glass`
  token's 60%, stepping up the alpha scale only when secondary text would fall below 4.5:1 on the
  wallpaper's lightest part; the plan's 38% gave 2.7:1 on this laptop's wallpaper. The island card's
  live background blur is gone. Redrawn by St on the CPU only when a surface changes size or place
  (about 0.1 ms for the dock, measured); no shader, so the optional refraction was not needed.
  The dock's inset highlight is off on glass (St drew it as a 3% veil over the picture). Checks:
  `verify-glass.py` (tint rule, contrast, the tool end to end), `verify-window-glass-nested.sh`
  (every surface, a screenshot matched to the picture pixel for pixel with a misplaced picture
  shown to fail, moving parents, no picture), `verify-palette.py` (the palette on the screen).

### Still to do

- 🔬 Live: Space in the real Files on this desktop, arrows across a folder of mixed files, a long video.
- 🔬 Live: Alt+Space on this desktop, previews of real files, Ctrl+Y into Quick Look, Alt+Enter into Files.
- 🔬 Live (after a shell restart, which loads `shelfDrop.js`): drag a file from Files to the island,
  drop it on the Shelf, drag it into another app; Super+Ctrl+S; Files ▸ Put on Shelf.
- 🔬 Live (after the same restart): a hover over the island and Super+I on this desktop with the real hub, a real meeting coming
  up, music playing; the cards' clicks into Home and the Agent Office.
- 🔬 Live (after the same restart): each mode from Super+Alt+1-5 and the Control Center, the real
  power-profile hold in Dev/Play (`powerprofilesctl` shows it), Present's stay-awake, the HUD over a
  real full-screen video, a failing `verify-*` in a new terminal reaching the island; the HUD's shell
  CPU against idle (budget: within 0.5%); "Mario, meeting mode" once the hub restarts with the new phrases.
- 🔬 Live (after the same restart): the dock, island card, Control Center and palette on this
  desktop's wallpaper; a wallpaper change reaching all four; the dock's magnification still smooth.

## Immediate next work

0. ROS 2 panel: `./scripts/sync-shell.sh`, restart the shell, open the
   nine-dot button left of Network, Start demo, expand `/talker`, open RViz2.
   Then Gazebo with a world, Record and Stop (watch the icon and the island),
   a launch file with an argument, and `ros` in the command palette. Then
   Build on `robotics_learning_lab` (its `.build/humble` tree), a plot, the
   graph view, and a parameter profile restore. Then **New package…**: a C++
   node with `std_msgs`, built, and run from Executable nodes.
0. `./install.sh --status`, then `./install.sh`, then
   `./scripts/reload-adaptive-shell.sh --restart-shell`. As of Milestone 16
   the live extension is two milestones behind the repository, four
   shortcuts are missing and the file index is not installed. Then work
   through `record-live-verification.py status`.

1. Reinstall the session wrapper so `XDG_DATA_DIRS` takes effect:
   `./scripts/install-adaptive-session.sh` (asks for sudo), then log out and in.
2. Export the Figma frames into `design/figma-exports/`, then build
   `theme/Adaptive`.
3. `./scripts/sync-shell.sh && ./scripts/reload-adaptive-shell.sh --restart-shell`
   and `./scripts/install-keybindings.sh` (Super+Alt+N), then work through
   the six new checks in Settings → Live verification. Optional extras:
   `sudo apt install tesseract-ocr` (screen text), KDE Connect or GSConnect
   (phones).
4. `./scripts/install-adaptive-settings.sh`, restart the Project Context
   Service (or log out and in) so it applies project focus profiles, then click
   through all three Adaptive Settings sections. Record the physical checks
   from its Live verification list as you do the rest of this list.
5. Type a project name in the overview and confirm results appear; the
   provider itself answers `GetInitialResultSet` and passes `should_show()`.
6. Verify audio output switching — five sinks are present on this machine,
   so the submenu can finally be exercised.

## Known live-only traps

- **A helper moved to another file is `undefined` where it used to be found,
  and nothing says so until that code runs.** `CC.makeRow` kept parsing,
  linting and loading after `makeRow` left `controlCenter.js`; it threw when a
  menu opened. `verify-shell-imports.py` checks every `Module.name` and every
  destructured import against what the module really exports.
- **`PopupMenu.open()` does nothing on an empty menu.** A panel button whose
  menu is built in its `open-state-changed` handler therefore never opens.
  Fill the menu before it can be asked to open.
- **PyGObject raises where C returns NULL.** `Gio.DesktopAppInfo.new(id)` for
  an app that is not installed is a `TypeError`, not `None`.
- **A nested shell's children need to be told where it is.** Apps the shell
  launches, and services D-Bus activates, inherit no `WAYLAND_DISPLAY` in a
  nested session and open on the X display behind it. `verify-shell-nested.sh`
  sets it in the shell process and in the bus's activation environment.
- **argparse: a positional named like the subparser's `dest` replaces it.**
  `startup add <command>` stored its words in `args.command`, which is also
  where the chosen subcommand lives, so no branch matched and the CLI printed
  nothing and exited 0.
- **Stopping a wrapper is not stopping what it wraps.** `xvfb-run` and
  `dbus-run-session` each start their command in a way that a signal to the
  wrapper, or to its process group, does not reach. A test that started the
  link daemon that way left it running and holding its port, and the next
  run failed with "address already in use". Find the processes by something
  they all carry (the sandbox path in their environment) and stop those.
- **A preference saved with `apply()` may not be saved.** Android writes it
  in the background; a process that ends first loses it. The app's pairing
  record is written with `commit()`.
- **Closing a listener does not close its connections.** Switching the link
  off closed the port but left an open screen stream running until aiohttp's
  shutdown timeout, a minute later. Open sockets are tracked and closed first.
- Only one Adaptive rail extension may be enabled. `adaptive-shell-v16@local`
  is a retired duplicate kept for rollback; when both it and
  `adaptive-shell@local` are enabled, two rails stack and every dock label
  renders with its first glyph covered. `verify-live-readiness.sh` now fails
  on this.
- GNOME disables user extensions on the lock screen, so `gnome-extensions
  enable` looks like a no-op (state stays DISABLED, no error) until unlock.
- Window-manager keybindings beat `media-keys` custom keybindings. A custom
  shortcut that duplicates one in `org.gnome.desktop.wm.keybindings` never
  grabs, and the only symptom is a "Failed to grab accelerator" line at login.
- Apps launched from Files inherit its journal identifier, so Antigravity's
  Electron errors appear under `org.gnome.Nautilus[pid]`. Check the pid with
  `ps` before treating those as file-manager faults.
- GNOME 42 caches an extension's JS module for the life of the shell process
  and `ReloadExtension` is deprecated, so disable/enable re-runs the old code.
  Changed rail source needs `reload-adaptive-shell.sh --restart-shell` (X11)
  or a fresh login.
- **`node --check` is not enough for a GJS module.** GJS resolves method names
  at call time, so a method deleted by a bad edit still parses, still loads, and
  fails only when something calls it — for a menu handler, the first time the
  popup is opened. This bit twice while building v2. `verify-shell-methods.py`
  now cross-checks every `this._x()` call site against the definitions in the
  same file, and runs in both verification suites.
- St's CSS parser rejects a quoted, comma-separated `font-family` list: it logs
  "Couldn't parse family in font property" and drops the declaration silently,
  so the font never applies. A single unquoted family works. GNOME's own shell
  CSS sets no `font-family` at all.
- `CalendarMessageList` stacks the "No Notifications" placeholder over the whole
  list with a `Clutter.BinLayout`, sharing that space with the box that holds the
  scroll view *and* the Do Not Disturb row. Stock GNOME only gets away with it
  because the list is tall enough that the centred placeholder clears the
  controls; compress the list and they overlap. The shade moves the placeholder
  into that vertical box so it is in normal flow and cannot overlap at any
  height — and puts it back on detach, like every other GNOME actor it moves.
- `/proc/loadavg`'s fourth field counts **tasks**, kernel threads included —
  ~3100 against ~500 real processes on this machine. Labelling it "processes"
  is wrong by a factor of six; the process count comes from the `/proc` walk.
- `verify-stability-suite.sh` resolved three paths against the caller's cwd
  instead of `${REPO}`, so it only passed when run from the repo root. Fixed,
  and it now syntax-checks every shell module rather than just extension.js.
- `Calendar.DBusEventSource.requestRange()` REPLACES the calendar server's time
  range rather than widening it, and `Calendar.Calendar._rebuildCalendar()`
  already calls it for the displayed month grid. A second caller makes the two
  fight, each forcing a reload on a shared server. The shade's calendar reads
  with `getEvents()` and never requests a range.
- GNOME's `CalendarEvent` keeps only `{id, date, end, summary}` — it discards the
  DBus `a{sv}` extras — and the Google source's local `.source` file has an empty
  `Color=`. There is no upstream per-calendar colour to honour, so the shade
  hashes the source uid out of the event id prefix onto the Adaptive palette.
- `MessageList.MessageListSection` defines `_messages` as "every child of `_list`,
  unwrapped", so inserting group headers into that list corrupts its own
  `empty`/`can-clear`/`clear()` logic. Group by implementing the contract
  `CalendarMessageList` consumes, not by subclassing the section.
- **Reading a temperature is not always cheap.** An NVMe hwmon `temp1_input`
  issues a SMART admin command to the drive and costs ~27 ms on this machine;
  every other sensor here is 0.01-0.14 ms. v1.7 read them all synchronously
  every second, blocking the compositor's main loop for 27 ms a second the whole
  time the shade was open. v2 times every sensor once at discovery, reads
  anything over 2 ms asynchronously via `load_contents_async`, and only every
  ten seconds. Measured, not guessed by device name, because which sensors are
  slow is a property of the hardware and driver.
  Result: median tick 1.37 ms, max 12.6 ms, 3.44 ms/s amortised, and zero ticks
  over a 16.7 ms frame budget - from 11.0 ms/s with a 48 ms worst case.
- Never let two expensive samplers run on the same tick. The `/proc` walk and a
  slow sensor together were ~38 ms, two dropped frames; each is scheduled on its
  own next-due counter and yields if the other already ran.
- A `Clutter.FixedLayout` child is positioned in absolute coordinates, so
  anything laid out inside one must be placed against the width the container is
  actually allocated, via `notify::width` - not against the constant it was
  built with. An `x_expand` column is never the width you asked for.
- Events from `DBusEventSource` are shared cache objects and the same event can
  appear in several day columns. Never write layout state onto them; keep it in
  a Map beside them.
- A full `/proc` walk costs ~5 ms across ~500 processes. That is far too much to
  spend every second on the compositor's main loop, so the process table samples
  every third tick. Per-process CPU also has to skip processes that appeared
  since the last scan, or their whole lifetime's CPU is reported as if it were
  spent in the last interval.
- `notify-send --app-name` is not enough to prove grouping across applications:
  the notification daemon may fold several senders into one source. Check the
  group count in the popup, not just that the notifications arrived.
- Intel `gt_act_freq_mhz` reads 0 whenever the render engine is in RC6, which is
  correct but looks like a dead sensor. GPU busy comes from RC6 residency deltas
  instead (`100 - Δrc6_ms/Δwall_ms`), which needs no perf access and no
  `intel_gpu_top`; measured 17% idle against 100% under `glxgears`. The shade
  shows "Idle" rather than "0 MHz" when the clock is genuinely down.
- Thermal zone indices and DRM card numbers are assigned in probe order, not
  fixed, so `telemetry.js` resolves sensors by reading each zone's `type` and
  each card's attributes. `thermal_zone10` is the package sensor on this machine
  today and need not be tomorrow. `INT3400` is an ACPI policy device, not a
  sensor: it reports a constant 20°C and is filtered out.
- `intel-rapl` `energy_uj` is root-only, so package wattage is not available to
  the shell, and this machine exposes no fan tachometer. Both are deliberately
  absent from the shade rather than faked.
- Assigning `actor.style` forces St to reparse the rule. Per-tick colour writes
  across sixteen core bars and a dozen temperature chips are real work, so the
  shade only writes a style when the value's colour band actually changes.
- `adaptive-project-context.desktop` must keep `NoDisplay=false`. GNOME's
  `loadRemoteSearchProviders` drops any provider whose `DesktopId` fails
  `should_show()`, so hiding the service from the app grid also removes
  project results from overview search.
