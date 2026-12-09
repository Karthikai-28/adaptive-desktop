# A new machine

From a laptop with nothing of Adaptive Desktop on it to the full desktop,
paired with your phone: one command, one reboot, one login.

```sh
bash <(curl -fsSL https://raw.githubusercontent.com/Karthikai-28/adaptive-desktop/master/get.sh)
```

That clones the repository into `~/adaptive-desktop` (`ADAPTIVE_DIR=...` for
another folder) and runs `bootstrap.sh`, which installs everything and ends
by **verifying** it: what is installed, every check in `verify-all.sh`, and
the shell loaded into a sandboxed copy of this release's own GNOME Shell.
The last line says *Installed and verified*, or which stage to look at.

The same command on a machine that has it **upgrades** it (see *Upgrading*
below). Options are passed on: `... get.sh) --skip ollama,tailscale`.

### Or: one file to hand to someone

For a laptop where cloning is awkward, or to give someone a fixed, tested
release on a USB stick or a download link, build the whole installer as one
file on a machine that has the checkout:

```sh
scripts/build-installer.sh        # -> dist/adaptive-desktop-install.sh (~60 MB) + .sha256
```

It packs `master`'s last commit (committed work only) and tests the file.
On the new laptop, all they need is that file:

```sh
bash adaptive-desktop-install.sh                       # or: --skip ollama,tailscale, --restore FILE
```

It checks its own SHA-256, unpacks into `~/adaptive-desktop` (`--dir` for
another folder) and runs `bootstrap.sh`; from there it is the same install
as below, ending in the same verify stage. Nothing comes from GitHub to start
(apt and the other downloads still need internet). The folder it leaves is a
git checkout of the public repository, so `adaptive-desktop upgrade` and
`get.sh` upgrade it like any other. Run on a machine that already has
Adaptive Desktop, the file upgrades that install instead. `--info` says which
release a file holds; `--extract-only` only unpacks it.

## What the laptop needs

- **Ubuntu 22.04, 24.04 or 26.04 LTS** (Desktop or minimal). Those three are
  installed and checked in virtual machines by
  `scripts/verify-ubuntu-release.sh`; `config/ubuntu-releases.json` lists
  them. A newer release installs with the newest tested settings and says it
  is *untested*; 22.10-23.10 (GNOME 43/44) and anything before 22.04 are
  refused. `./bootstrap.sh --platform` says what a machine gets. If GNOME is
  missing, the bootstrap installs it.
- x86_64, 30 GB free on `/`, internet, and an account that can use `sudo`.
- Run it from a terminal inside your desktop, or over SSH: it needs a
  systemd user session, which a desktop or SSH login has and `su` does not.

### What differs between releases

| | 22.04 (GNOME 42) | 24.04 (GNOME 46) | 26.04 (GNOME 50) |
| --- | --- | --- | --- |
| Shell extension | the source as it is | ES module build made from it (`scripts/build-shell-esm.py`) | the same build |
| Adaptive session | X11 | X11 (Ubuntu still ships it) | Wayland (Ubuntu has no X11 session) |
| Control Center | in the system menu | in Quick Settings | in Quick Settings |
| Files | the Nautilus 42.6 fork with the inspector | Ubuntu's Files, no inspector | Ubuntu's Files, no inspector |

On Wayland, tools that move other windows from outside the shell
(`xdotool`, `wmctrl`) only reach X11 apps; the shell's own actions (tiling,
the drop-down terminal, park and resume) work everywhere.
[GNOME_PORT.md](GNOME_PORT.md) has the details.

## Before: on the old machine (optional)

Take your settings with you - projects, dock, snippets, commands, templates,
workspace names, notes, and the link's Google project:

```sh
<your checkout>/scripts/adaptive-backup.py export --notes ~/adaptive-settings.tar.gz
```

Copy that file to the new laptop. The export never carries the old computer's
link identity or paired phones (each computer has its own key, so the phone
pairs with the laptop as a second computer), nor passwords or accounts.

The Agent Office's work (its projects, meetings, ledger) is outside settings;
to bring it too, copy `~/.local/share/adaptive-desktop/agent-office/` across.

## 1. Clone and run

Clone it wherever you like, under any user name: nothing assumes a home
folder or a path (see *Where it lives* in the README). The only rule is no
spaces in the path, which systemd units and desktop entries cannot hold.

```sh
bash <(curl -fsSL https://raw.githubusercontent.com/Karthikai-28/adaptive-desktop/master/get.sh) \
    --restore ~/adaptive-settings.tar.gz         # or without --restore
```

or, the same by hand:

```sh
sudo apt install -y git
git clone https://github.com/Karthikai-28/adaptive-desktop.git ~/adaptive-desktop   # or anywhere
~/adaptive-desktop/bootstrap.sh --restore ~/adaptive-settings.tar.gz
```

It asks for your password once and then runs about 30-60 minutes, most of it
building Files and downloading. Leave it alone; it says what it is doing.

| Stage | What it does |
| --- | --- |
| preflight | Checks the Ubuntu release (tested, untested or refused), disk, network; records where the checkout is |
| packages | Every apt package the shell, apps, link and office use (and GNOME itself if missing); a package a release renamed or dropped is resolved per release |
| groups | Adds you to `plugdev` (USB switches from the phone) and `input` (touchpad gestures) |
| python | `aiortc` into `.local/link-pydeps` (screen as video, away access) |
| node | Node.js 22 into `~/.local/opt/node` (Jammy's is 12, too old for the checks to parse the shell's JavaScript) |
| terminal | KTERM: Terminator, Zsh, the JetBrainsMono Nerd Font (`--skip terminal` to keep bash) |
| files-fork | Ubuntu 22.04 only: enables source repositories, builds Nautilus 42.6 into `.local/adaptive-nautilus`, links Open in Terminal and nautilus-python into it, routes Files to it inside Adaptive only |
| session | The **Adaptive Desktop** entry on the login screen (X11, or Wayland where the release has no X11), with its own dconf database |
| restore | Your old settings, from `--restore FILE` |
| desktop | `./install.sh`: shell, theme, fonts, shortcuts, Settings, gestures, Files inspector, wallpaper, file index, Adaptive Link, Agent Office (started at login); the lid watcher |
| gnome | In the Adaptive session only: the shell extension on, Ubuntu Dock off |
| link-extras | The phone as a webcam and as a second display (kernel modules), its stylus as a drawing pen, USB switches |
| link-cloud | The link's Google project, from `--link-cloud FILE` or the restored settings |
| ollama | Ollama and the office's local model (`--skip ollama` saves a few GB) |
| tailscale | Tailscale, for the Control Center network tile |
| verify | `install.sh --status`, `verify-all.sh` (every check, the shell in a sandboxed gnome-shell); runs every time; records the release for upgrades |
| first-login | A one-time helper for your first Adaptive login |

The normal **Ubuntu** session is left exactly as it was: everything Adaptive
sets in GNOME goes into the Adaptive session's own settings database.

If a stage fails, fix what it says and run `./bootstrap.sh` again: finished
stages are skipped, failed ones retried. `./bootstrap.sh --status` shows
where it is; `--list` the stages; `--skip a,b` leaves optional ones out.

### Secure Boot

If the laptop has Secure Boot on, the link-extras stage asks you to choose a
password for the camera and display modules. At the reboot a blue **Perform
MOK management** screen appears: **Enroll MOK → Continue → Yes**, type that
password, **Reboot**. Miss it and those two features stay off until you run
`sudo mokutil --import /var/lib/shim-signed/mok/MOK.der` and reboot again.

## 2. Reboot and log in to Adaptive Desktop

On the login screen pick your name, then the **gear** at the bottom right →
**Adaptive Desktop**, then your password. (Ubuntu stays on the same menu.)

## 3. Finish, in the terminal that opens

A terminal titled *Finish Adaptive Desktop setup* opens by itself and walks
through what only you can do:

1. **Claude Code** sign-in - the Agent Office's manager.
2. **agy** sign-in - the Gemini agents, with the Google account that has AI Pro.
   Quit agy once it shows you are signed in.
3. **Tailscale** - connects the laptop to your tailnet.
4. **Your phone.** If the link's Google project came across, it offers to sign
   the laptop in to your Google account first. Then pairing:
   on the phone open **Adaptive Link → computer icon → add → Scan pairing code**;
   when both screens show the same six digits, press **Pair** on the laptop.
   The phone keeps the old computer too: switch with the computer icon.
5. Optionally, **sudo by fingerprint**: the phone approves `sudo` here (the
   password still works).
6. The checks: `install.sh --status` and the live readiness check.

It removes itself when done. Run `bootstrap.sh --finish` from the checkout
any time to go through it again.

## After

- For a supported laptop fingerprint reader, open **Adaptive Settings → Updates
  & Recovery → Fingerprint unlock → Manage fingers**. Register and test one or
  more fingers; optionally enable fingerprint for sudo there. The bootstrap
  installs the Ubuntu packages and checks for a usable reader. Password login
  remains available. See [fingerprint setup](FINGERPRINT.md).

- `Alt+Space` the command palette, `Super+/` every shortcut.
- Agent Office: http://127.0.0.1:8790 (Chrome, for voice input).
- Things to record by hand on this machine (reboot, suspend, external
  monitor, TTY recovery): `scripts/record-live-verification.py status`.
- Optional extra not installed for you: KDE Connect/GSConnect.

## If something goes wrong

The Ubuntu session is always on the login screen's gear menu and never
changed. From a terminal there: `gnome-extensions disable adaptive-shell@local`
does nothing to it, and the full procedures are in
[RECOVERY_RUNBOOK.md](RECOVERY_RUNBOOK.md). To take Adaptive off again:
`./uninstall.sh --session`.

## Upgrading

```sh
adaptive-desktop upgrade        # or the get.sh command again, or ./bootstrap.sh --upgrade
```

1. Fetches and fast-forwards the checkout. Local commits or changes that the
   new version touches stop it before anything changes.
2. Runs the *new* `bootstrap.sh`: the stages the new version needs (the
   desktop parts and GNOME settings every time; anything never finished).
3. Verifies, as a fresh install does.
4. If the checks fail, puts the previous version back (`git reset --keep`,
   then `install.sh`) and says so. The next upgrade tries again.

`adaptive-desktop status`, `verify`, `platform`, `version` and `uninstall`
are the other commands; the command is put in `~/.local/bin` by `install.sh`.

### After an Ubuntu release upgrade

`do-release-upgrade` replaces GNOME, and the new GNOME refuses the old shell
build; going to 26.04 also removes X11 and the old login entry with it. At the
next login (any session) a check notices the new release, puts the shell
build for the new GNOME in place, and asks you to run
`adaptive-desktop upgrade`. That repeats everything built for the old release
(packages, Python libraries, the login session, now X11 or Wayland), then
verifies. Log out and in, and pick **Adaptive Desktop** again.

## Checking a release without a second laptop

```sh
scripts/verify-ubuntu-release.sh 24.04     # or 26.04; --fresh to start over
```

Boots Ubuntu's checksummed cloud image of that release under KVM, publishes
this checkout (uncommitted work included) to an origin inside it, and runs
`get.sh` there exactly as a person would: a fresh install the first time, an
upgrade every time after. Then the shell is loaded into the guest's own
gnome-shell. The guest's disk stays in `~/.cache/adaptive-desktop/releases/`.
