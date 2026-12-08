# Modes and the HUD

Five modes change several things at once and put them all back when they end.
Switch one on with **Super+Alt+1 to 5**, the **Modes** row in the Control
Center, the palette (`mode`, `mode meet`, `mode off`) or Mario ("meeting mode",
"end the mode"). The same key or button again ends it. While a mode is on, the
island shows it with the minutes left; its card has an **End** button.

| Key | Mode | What it changes | How long |
| --- | --- | --- | --- |
| Super+Alt+1 | Deep Work | Notifications held, HUD off, your parked project reopened | 90 min, ending 2 min before the next meeting |
| Super+Alt+2 | Dev | HUD on, performance power profile | until you end it |
| Super+Alt+3 | Meeting | Notifications held, screen stays awake, HUD off | 60 min |
| Super+Alt+4 | Present | Notifications held, island private, dock kept down, no sleep, HUD off | until you end it |
| Super+Alt+5 | Play | Notifications held, performance power profile, HUD off | until you end it |

"Held" is GNOME's Do Not Disturb: banners wait in the notification list, and
urgent ones (calls, failures sent as critical) still show. Every mode can be
changed in **Adaptive Settings ▸ Modes** (lengths, each setting, the parked
project); the edits are `~/.config/adaptive-desktop/modes.json` and apply the
next time a mode is switched on.

## How things come back

The rules are `shell/adaptive-shell@local/modesModel.js`, checked by
`scripts/verify-modes.js`; `modes.js` carries them out.

- **Do Not Disturb** is a desktop setting, so it is *saved*: before a mode
  changes it, what it replaces is written to
  `~/.local/state/adaptive-desktop/mode.json`, and the mode's end writes that
  back. If you change it yourself while the mode is on, your change wins: the
  end leaves it as you set it. Switching straight from one mode to another keeps
  the first original, so ending the second still restores what was there before
  either.
- A **focus session** (the island's timer) started during a mode keeps Do Not
  Disturb past the mode's end and puts back the original when it ends itself.
- Everything else is *held* by the shell and goes with it, so nothing can be
  left behind: the power profile is a power-profiles-daemon hold (the charger
  rule is untouched and the daemon drops the hold if the shell stops), staying
  awake is a session inhibitor, the dock, the island's privacy and the HUD are
  the shell's own.
- A shell restart picks the mode up again from the state file; one whose time
  ran out meanwhile ends then and restores.
- Turning the extension off does not end a mode: GNOME 42 turns every later
  extension off and on again whenever an earlier one is toggled, and that must
  not end Deep Work. So after `gnome-extensions disable adaptive-shell@local`
  Do Not Disturb stays as the mode left it (switch it off in GNOME's own menu if
  you need to); the held levers go with the shell, and when the extension comes
  back the mode resumes or, if its time is up, ends and restores.
- Play cannot change fan curves (root and hardware-specific): it sets the power
  profile only.

## The HUD (Super+Alt+D)

Four lines at the top right: load (CPU, GPU, memory, temperature), the active
project's git (branch, changed files, commits to push or pull), the last check
you ran in the terminal, and the tightest AI plan limit. It takes no input (the
pointer goes through it), hides over full-screen windows, and reads load every
second and the rest every ten seconds only while it is shown. Dev turns it on;
Super+Alt+D during a mode is your choice until the mode ends.

The check line comes from `terminal/last-check.zsh`, loaded from KTERM's
`modern.zsh` by `./install.sh --only terminal`: after `verify-*`, `pytest`,
`colcon build|test`, `npm|yarn|pnpm test`, `cargo|go test` or `make test|check`
it writes the command, exit code, time and duration to
`$XDG_RUNTIME_DIR/adaptive-last-check.json` (nothing for other commands). A
failure also goes to the island, as "Check failed" while the screen is shared.

### Frames per second in games

The HUD hides over full-screen games. Frame times inside the game come from
MangoHud (0.6.5 in Ubuntu 22.04's archive; `bootstrap.sh` installs it on a new
machine):

```sh
sudo apt install mangohud
mangohud %command%        # Steam: Properties ▸ Launch options
mangohud ./game           # anything else
```

## Checks

`scripts/verify-modes.js` (every pair of modes on and off, changes by hand,
crash recovery, times, modes.json), `scripts/verify-hud.js` (the HUD's lines),
`scripts/verify-hud-hook.py` (the zsh hook in a real zsh), the palette's
`verify-feature-logic.py`, Mario's `verify-mario-commands.py`,
`verify-adaptive-settings.py` and `verify-settings-modes.py` (the Settings page
on a virtual display), and `scripts/verify-modes-nested.sh` in a real shell
(each mode's settings, the Control Center row clicked, the island pill, the HUD
taking no input, a mode ending on time, restart recovery, a failed check reaching
the island). The nested shell shares this laptop's system bus, so there the power
hold is recorded but never asked of the daemon.
