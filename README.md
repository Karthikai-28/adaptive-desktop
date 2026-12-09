# Adaptive Desktop

A productivity-first desktop experience layer built on Ubuntu LTS, working
product name **Karthi's OS**. Ubuntu stays underneath as the stable foundation
and the guaranteed recovery path; the visible desktop stops feeling like Ubuntu.

Governing principle:

> Use Ubuntu/GNOME for proven infrastructure. Own the Adaptive experience layer.

This is not a distribution, a theme pack, or a launcher pasted over GNOME. Where
Ubuntu already has a mature backend — file operations, MIME, mounts, search,
notifications, workspaces, power — it is preserved and reskinned, not replaced.

## Target platform

The development machine:

```text
Ubuntu 22.04.5 LTS · GNOME Shell 42.x · GDM · X11 Adaptive session
Intel integrated graphics · 16 GB RAM · 1920x1200
Nautilus baseline: Ubuntu Nautilus 42.6
```

It also installs on **Ubuntu 24.04** (GNOME 46, X11 session) and **26.04**
(GNOME 50, Wayland session): the shell is built for GNOME 45+ from the same
source (`scripts/build-shell-esm.py`, version differences in `compat.js`),
and each release is installed and checked in a VM by
`scripts/verify-ubuntu-release.sh`. The release table is
`config/ubuntu-releases.json`; what still differs is in `docs/NEW_MACHINE.md`
and `docs/GNOME_PORT.md`. Keep GNOME 42 working first: it is the machine this
runs on every day.

## Architecture

| Layer | What owns it |
| --- | --- |
| Shell (rail, top bar, overview, system panel) | `shell/adaptive-shell@local/` |
| File manager | Forked Nautilus in `.local/adaptive-nautilus/`, skinned |
| Settings | `gnome-control-center` 41.7 (GTK3), skinned; Adaptive-only sections in `apps/adaptive-settings/` |
| Project context | `services/project-context/` over D-Bus |
| Command palette | `apps/adaptive-command/` (`providers.py` answers, `modes.py` modes), the shell bridge `shellActions.js` |
| Screenshot annotation | `apps/adaptive-annotate/` |
| Phone link | `services/adaptive-link/` (daemon), `apps/adaptive-link-android/` (Android app) |
| AI company (Agent Office) | `services/agent-office/`: Gemini agents through `agy`, managed by Claude, in a pixel office at 127.0.0.1:8790 |
| Design system | `tokens/adaptive.tokens.json`, `theme/`, `icons/` |

### Where it lives

The checkout can be anywhere, for any user; nothing names a home folder.
Scripts find it from their own location (`scripts/adaptive-paths.sh`), the
Python from `__file__`. The systemd units and desktop entries in `services/`
and `apps/` are templates holding `@ADAPTIVE_REPO@`, filled in as they are
installed. Two things cannot see the checkout - the login session's wrapper
and the shell's live copy - so `install.sh` records its path in
`~/.config/adaptive-desktop/repo`, and `ADAPTIVE_REPO` overrides all of it.
Move the checkout, then run `./install.sh` again from its new place.

### Canonical paths

```text
shell source   shell/adaptive-shell@local/          (all relative to the checkout)
shell live     ~/.local/share/gnome-shell/extensions/adaptive-shell@local/
files fork     .local/adaptive-nautilus/bin/nautilus
files routing  scripts/adaptive-files-dispatch.sh
```

Only one Adaptive shell extension exists. The retired `adaptive-shell-v16@local`
duplicate and the v1.x/v2.x one-off scripts were deleted; git history holds them
if a rollback is ever needed.

## Install

One command, on a new machine or one that has it already (Ubuntu 22.04,
24.04 or 26.04):

```sh
bash <(curl -fsSL https://raw.githubusercontent.com/Karthikai-28/adaptive-desktop/master/get.sh)
```

New machine: it clones into `~/adaptive-desktop` and does everything -
packages, the login session, the phone link, the Agent Office (and on 22.04
the Files build) - then verifies it all and says *Installed and verified*. A
terminal at the first Adaptive login finishes the sign-ins and pairs the
phone. Installed machine: it upgrades, verifies, and puts the old version back
if the new one fails. See `docs/NEW_MACHINE.md`.

To hand someone the install as one file instead (USB stick, download link),
`scripts/build-installer.sh` writes `dist/adaptive-desktop-install.sh`; they
run `bash adaptive-desktop-install.sh` and it does the same.

```sh
adaptive-desktop upgrade    # the same upgrade, later
adaptive-desktop status     # what is installed, what is out of date
adaptive-desktop verify     # every check, now
```

By hand, on a machine that has it:

```sh
./install.sh --status     # what is installed and what is out of date
./install.sh              # everything that needs no sudo
./install.sh --session    # also the login session (sudo)
./uninstall.sh --dry-run  # the other direction; your data is left alone
```

`install.sh` runs the per-part scripts in `scripts/` in order; each still works
on its own. It never restarts your shell.

## Development workflow

```sh
./scripts/sync-shell.sh                        # repo -> live extension
./scripts/reload-adaptive-shell.sh --restart-shell   # X11; JS is cached per shell process
```

GNOME 42 caches an extension's JavaScript for the life of the shell process and
`ReloadExtension` is deprecated, so disable/enable silently re-runs the old
code. The reload script detects this and says so.

Files activation needs no launcher. A dispatcher answers the standard D-Bus
names and picks the fork inside Adaptive Desktop, stock Nautilus everywhere
else:

```sh
./scripts/install-files-session-integration.sh
```

The fork only scans its own prefix for extensions, so apt-installed ones (the
gnome-terminal extension behind "Open in Terminal") have to be linked in. This
runs as part of `install-nautilus-fork-local.sh`, or on its own:

```sh
./scripts/install-nautilus-fork-extensions.sh
```

Adaptive Settings (projects and workspaces, shortcuts and search, updates and
recovery) installs into the app grid with:

```sh
./scripts/install-adaptive-settings.sh
```

Day to day: Alt+Space opens the Command palette, which also calculates
(`12*7`), converts (`5 km to mi`), finds emoji (`:rocket`), open windows and
clipboard history (`clip`, Ctrl+P pins an entry). Beside the results a pane
previews the selected one: a file's first lines (around the line an `/text`
search found), a folder's entries, a picture or a PDF's first page. On a file,
Ctrl+Y opens it in Quick Look, Ctrl+Shift+S puts it on the Shelf and Alt+Enter
shows it in Files. A word in front asks for one thing:

| Type | For |
| --- | --- |
| `snip`, `snip save <name>` | saved snippets |
| `todo` | the project's quick-note inbox as tasks; Enter ticks one |
| `git` | every project's branch and uncommitted or unpushed work |
| `time` | time per project, today and this week |
| `/text` or `grep text` | search inside the active project's files |
| `branch` | switch the active project's git branch |
| `timer 10m tea` | a notification after that long |
| `keys` | every Adaptive keyboard shortcut (also Super+/) |
| `kill <name>` | ask one of your processes to quit |
| `ssh <host>` | hosts from `~/.ssh/config`, in a terminal |
| `new <template> <folder>` | a project from a template |
| `ros`, `ros record /a /b`, `ros domain 7` | ROS 2: launch, RViz2, record, stop, saved setups |

Executables in `~/.config/adaptive-desktop/commands/` show up as actions.

The active project and its git status sit at the top left; its menu parks and
resumes the project, running its startup commands when it comes back.
Super+Alt+N takes a quick note, Super+Return drops a terminal from the top of
the screen, Super+Shift+S annotates a screenshot. See Milestones 15 and 16 in
`docs/BACKLOG.md`.

Space in Files shows the selected file in Quick Look. Drag a file up to the
clock in the middle of the top bar and the Shelf opens under it: put the file
down there and drag it out where it is needed (Super+Ctrl+S opens it; Files ▸
Put on Shelf too). `docs/SHELF.md`.

Glance lives in the island: rest the pointer on the idle island (or press
Super+I) and it opens under the clock with the next meeting, what is playing,
the weather, the AI plan limits, this computer's load and how the Agent Office
and the phone are doing, in one look, with the mode on beside its title. Moving
away closes it (Escape or Super+I again, if Super+I opened it). Its tabs - Glance,
Shelf, Timer, Media - are on the island's own cards too.

Super+Alt+1 to 5 switch on a mode - Deep Work, Dev, Meeting, Present, Play -
which changes notifications, the power profile, the dock, the island and the
HUD together and puts every one back when it ends (the same key again, or the
Control Center's Modes row). Super+Alt+D shows the HUD: load, git, the last
check you ran, the AI limit. `docs/MODES.md`.

The dock, the island's card, the Control Center and the command palette are
glass, like Files: the wallpaper blurred once and darkened just enough that
their text stays readable, never a live blur.

## Verification

Everything that needs no physical machine, in one run:

```sh
./scripts/verify-all.sh           # about two minutes
./scripts/verify-all.sh --quick   # skip the sandboxes: a few seconds
```

The sandboxes run the real things - the extension in a nested GNOME Shell, the
palette and Annotate windows, Files with the inspector - on a virtual display
with a throwaway HOME and session bus, so they cannot touch the desktop you are
using. Run them before `sync-shell.sh`: they are how a change to the shell is
tried without restarting it.

The checks specific to this machine and session:

```sh
./scripts/verify-environment.sh
./scripts/verify-session-isolation.sh
./scripts/verify-shell-source.sh
./scripts/verify-adaptive-files-stack.sh
./scripts/verify-project-context-service.sh
./scripts/verify-stability-suite.sh
./scripts/verify-adaptive-settings.py   # no display needed
./scripts/verify-feature-logic.py       # palette, quick notes, workspace names
./scripts/verify-shell-helpers.js       # shell decisions, under Node
./scripts/verify-live-readiness.sh      # from inside the Adaptive session
```

Physical checks — TTY recovery, GDM fallback, reboot, suspend/resume, external
monitor, long-running memory — cannot be proven from code. Record them with:

```sh
./scripts/record-live-verification.py status
```

Source present, automated test passed, live GUI verified, and physically
verified are four different things. `docs/BACKLOG.md` keeps them apart. A pass
in a sandbox is the second of those, not the third.

## Current work

Milestone 16 is built and passes its checks; what is open is installing it
into the live session and the physical checks. Milestone 14 — one visual system
over Ubuntu's apps — is still waiting on the Figma exports. See `docs/BACKLOG.md`,
which is the status source of truth; older status claims in
`docs/MASTER_PROMPT.md` lose to it.

## Recovery

Normal Ubuntu must always remain selectable in GDM, and stock Nautilus stays
installed. If the shell misbehaves:

```sh
gnome-extensions disable adaptive-shell@local
```

Full procedures: `docs/RECOVERY_RUNBOOK.md`, `docs/UNINSTALL_AND_RECOVERY.md`.
For permanent transfer or retirement that leaves no operating system installed,
see `docs/ZERO_STATE_PROTOCOL.md`.

## Documentation map

| Document | Purpose |
| --- | --- |
| `docs/BACKLOG.md` | Status source of truth |
| `docs/PRODUCT_OVERVIEW.md` | What the product is |
| `docs/DESIGN_SYSTEM.md` | Palette, spacing, type, motion |
| `docs/UBUNTU_FILES_PARITY.md` | File manager architecture rule |
| `docs/COMMAND_PERMISSION_MODEL.md` | Command surface safety model |
| `docs/RECOVERY_RUNBOOK.md` | Getting back to a working desktop |
| `docs/NEW_MACHINE.md` | Setting up a new machine from nothing: `bootstrap.sh` |
| `docs/ZERO_STATE_PROTOCOL.md` | Safely sanitize a disk and leave the computer unprovisioned |
| `docs/GNOME_PORT.md` | What a move to GNOME 45+ and Wayland would take |
| `docs/ADAPTIVE_LINK.md` | The computer from your phone: setup and security model |
| `docs/AGENT_OFFICE.md` | The AI company: one-command setup, how to use it, security model |
| `docs/REPO_DOCUMENTATION_MAP.md` | Everything else |

## Copy text from any image

Install English recognition once with `sudo apt install tesseract-ocr tesseract-ocr-eng python3-pil`.
After syncing the shell and installing keybindings, press **Super+Shift+T**, or
choose **Copy Text from Screen** in Control Center or the command palette.
The desktop freezes while English words are recognized locally, without uploads.
Click a word, drag across words within a text block, or double-click a line.
Press **Ctrl+C** or **Copy** to copy the selection and close; **Ctrl+A** selects
all recognized words across the displays. **Esc** or **Cancel** leaves the clipboard unchanged. Use **Move** if the toolbar
covers text you want to select.

Works with visible images in local viewers, browsers, scanned PDFs and paused
video. Enlarge blurry or small text for better results. Only visible, capturable
pixels are recognized; handwriting and individual-character selection are not
supported. Recognition stops after 30 seconds, and temporary captures are removed.
