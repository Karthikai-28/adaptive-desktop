#!/usr/bin/env python3
"""Configure the installed KTERM as Terminal. Preview by default; --apply installs.

KTERM ships with the Catppuccin Mocha scheme. This step replaces it, in the files KTERM wrote
(the Terminator profile, both Starship prompts, the shell's menu and suggestion colours) and in
the editor's terminal, with the scheme under "terminal" in tokens/adaptive.tokens.json, so the
terminal sits on the same graphite ground and uses the same hues as the rest of the desktop.
The originals are kept once under logs/terminal-setup-before/.
"""

import argparse
import ast
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import adaptive_tokens  # noqa: E402


REPO = Path(__file__).resolve().parent.parent
HOME = Path.home()
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME", HOME / ".config"))
DATA = Path(os.environ.get("XDG_DATA_HOME", HOME / ".local/share"))
BIN = HOME / ".local/bin"


# Catppuccin Mocha, by its own names, and the token each becomes.
CATPPUCCIN = {
    "#11111b": "surface.ground", "#181825": "surface.ground", "#1e1e2e": "surface.window",
    "#313244": "surface.card", "#45475a": "surface.raised", "#585b70": "line.solid",
    "#6c7086": "text.disabled", "#7f849c": "text.quaternary", "#9399b2": "text.tertiary",
    "#a6adc8": "text.tertiary", "#bac2de": "text.secondary", "#cdd6f4": "text.secondary",
    "#f5e0dc": "accent", "#f2cdcd": "red.pale", "#f5c2e7": "purple.pale", "#cba6f7": "purple",
    "#f38ba8": "red", "#eba0ac": "red.pale", "#fab387": "orange", "#f9e2af": "yellow",
    "#a6e3a1": "green", "#94e2d5": "cyan", "#89dceb": "cyan", "#74c7ec": "blue.light",
    "#89b4fa": "blue", "#b4befe": "blue.pale",
}


def recolour(text, tokens):
    """Every Catppuccin value in a KTERM file becomes the token's value."""
    text = re.sub("|".join(CATPPUCCIN), lambda m: tokens.hex(CATPPUCCIN[m.group(0).lower()]), text, flags=re.I)
    return text.replace("catppuccin_mocha", "adaptive")


def terminator_profile(text, tokens):
    """The Terminator profile on the token scheme: ground, text, cursor and the ANSI sixteen."""
    scheme = tokens.terminal()
    values = {"background_color": scheme["background"], "foreground_color": scheme["foreground"],
              "cursor_color": scheme["cursor"], "palette": ":".join(scheme["ansi"])}
    text = recolour(text, tokens)
    for key, value in values.items():
        text = re.sub(rf"^(\s*{key} = ).*$", lambda m, v=value: f'{m.group(1)}"{v}"', text, flags=re.M)
    return text


LAST_CHECK_LINE = ('[[ -r "${XDG_CONFIG_HOME:-$HOME/.config}/karthi-shell/last-check.zsh" ]] && '
                   'source "${XDG_CONFIG_HOME:-$HOME/.config}/karthi-shell/last-check.zsh"  # adaptive-desktop: HUD check line')


def with_last_check(text):
    """modern.zsh with the one line that loads the HUD's check hook, once."""
    lines = [line for line in text.splitlines() if "# adaptive-desktop: HUD check line" not in line]
    return "\n".join(lines).rstrip("\n") + "\n" + LAST_CHECK_LINE + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    profile = CONFIG / "karthi-shell/terminator-modern.conf"
    if not profile.is_file() or not shutil.which("terminator"):
        raise SystemExit("Install KTERM first: terminal/install-kterm-ubuntu.sh")
    backup = REPO / "logs/terminal-setup-before"

    def write(path, content, mode=None):
        content = content.encode() if isinstance(content, str) else content
        if path.is_file() and path.read_bytes() == content:
            return
        print(f"{'Update' if args.apply else 'Would update'} {path}")
        if not args.apply:
            return
        if mode is None:
            mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
        if path.is_file():
            saved = backup / path.relative_to(HOME)
            if not saved.exists():
                saved.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, saved)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        path.chmod(mode)

    launcher = (REPO / "terminal/launcher.py").read_bytes()
    for name in ("kterm-terminal", "x-terminal-emulator", "gnome-terminal", "terminal"):
        write(BIN / name, launcher, 0o755)
    write(CONFIG / "karthi-shell/state/default-mode", "modern\n")
    tokens = adaptive_tokens.load()
    modern = terminator_profile(profile.read_text(), tokens)
    write(profile, modern)
    write(CONFIG / "terminator/config", modern)
    for name in ("starship-rich.toml", "starship-compact.toml", "modern.zsh"):
        kterm_file = CONFIG / "karthi-shell" / name
        if kterm_file.is_file():
            text = recolour(kterm_file.read_text(), tokens)
            if name == "modern.zsh":
                text = with_last_check(text)
            write(kterm_file, text)
    # The HUD's check line: terminal/last-check.zsh, sourced from modern.zsh.
    write(CONFIG / "karthi-shell" / "last-check.zsh", (REPO / "terminal/last-check.zsh").read_text())

    desktop = f'''[Desktop Entry]
Version=1.0
Type=Application
Name=Terminal
GenericName=Terminal
Comment=Open a command line
Exec="{BIN / 'kterm-terminal'}"
Icon=kterm-terminal
Terminal=false
Categories=System;TerminalEmulator;
StartupNotify=true
StartupWMClass=kterm-terminal
X-TerminalArgExec=-x
X-TerminalArgDir=--working-directory
X-TerminalArgTitle=--title
Keywords=shell;command;commandline;kterm;terminator;terminal;
Actions=NewWindow;

[Desktop Action NewWindow]
Name=New Window
Exec="{BIN / 'kterm-terminal'}"
Icon=kterm-terminal
'''
    write(DATA / "applications/kterm-terminal.desktop", desktop)
    write(DATA / "applications/terminal.desktop", desktop.replace("StartupWMClass=kterm-terminal\n", "StartupWMClass=kterm-terminal\nNoDisplay=true\n"))
    # Keep legacy desktop IDs launchable, but show only one Terminal in the app grid.
    for name in ("org.gnome.Terminal.desktop", "terminator.desktop", "kterm-classic-terminal.desktop"):
        alias = desktop.replace("StartupWMClass=kterm-terminal\n", "NoDisplay=true\n")
        write(DATA / "applications" / name, alias)
    for name in ("xdg-terminals.list", "gnome-xdg-terminals.list", "ubuntu-xdg-terminals.list"):
        path = CONFIG / name
        previous = path.read_text().splitlines() if path.exists() else []
        previous = [line for line in previous if line not in ("terminal.desktop", "kterm-terminal.desktop", "terminator.desktop", "org.gnome.Terminal.desktop")]
        write(path, "\n".join(["terminal.desktop", "kterm-terminal.desktop", *previous]) + "\n")

    # agy and claude as apps: each opens one session the laptop and
    # the phone (Adaptive Link) share. See terminal/agent.py.
    write(BIN / "adaptive-agent", (REPO / "terminal/agent.py").read_bytes(), 0o755)
    write(CONFIG / "karthi-shell/agents.tmux.conf", (REPO / "terminal/agents.tmux.conf").read_bytes())
    agents = {"claude": ("Claude Code", "Anthropic's coding agent", "claude;anthropic;"),
              "agy": ("Antigravity CLI", "Gemini through the Antigravity CLI", "agy;antigravity;gemini;google;")}
    for agent, (name, comment, keywords) in agents.items():
        entry = DATA / f"applications/adaptive-agent-{agent}.desktop"
        if not shutil.which(agent) and not (BIN / agent).exists():
            if entry.exists():
                print(f"{'Remove' if args.apply else 'Would remove'} {entry} ({agent} is not installed)")
                if args.apply:
                    entry.unlink()
            continue
        icon = f"adaptive-agent-{agent}"
        write(DATA / f"icons/hicolor/scalable/apps/{icon}.svg", (REPO / f"terminal/icons/{icon}.svg").read_bytes())
        write(entry, f'''[Desktop Entry]
Version=1.0
Type=Application
Name={name}
GenericName=AI agent
Comment={comment}, in a terminal. The same session on the laptop and the phone
Exec="{BIN / 'adaptive-agent'}" {agent}
Icon={icon}
Terminal=false
Categories=Development;
StartupNotify=false
Keywords=ai;agent;terminal;{keywords}
Actions=new-window;

[Desktop Action new-window]
Name=New Session
Exec="{BIN / 'adaptive-agent'}" {agent} --new
''')

    dropdown = CONFIG / "adaptive-desktop/dropdown.json"
    options = json.loads(dropdown.read_text()) if dropdown.exists() else {}
    options["terminal"] = "kterm-terminal"
    write(dropdown, json.dumps(options, indent=2) + "\n")

    for ide_dir in ("Antigravity IDE", "Antigravity"):
        settings_file = CONFIG / ide_dir / "User/settings.json"
        settings_file.parent.mkdir(parents=True, exist_ok=True)
        settings = json.loads(settings_file.read_text()) if settings_file.exists() else {}
        profiles = settings.setdefault("terminal.integrated.profiles.linux", {})
        profiles["Terminal"] = {"path": "/usr/bin/zsh", "args": ["-l"], "overrideName": True,
                                "icon": "terminal", "env": {"KARTHI_SHELL_MODE": "modern",
                                "KARTHI_MODERN_LOADED": None, "KARTHI_HUD_SHOWN": None}}
        settings.update({"terminal.external.linuxExec": str(BIN / "kterm-terminal"),
                         "terminal.explorerKind": "external",
                         "terminal.integrated.defaultProfile.linux": "Terminal",
                         "terminal.integrated.fontFamily": "JetBrainsMono Nerd Font, monospace",
                         "terminal.integrated.fontSize": 15,
                         "terminal.integrated.cursorStyle": "line",
                         "terminal.integrated.cursorBlinking": True})
        colors = settings.setdefault("workbench.colorCustomizations", {})
        scheme = tokens.terminal()
        colors.update({"terminal.background": scheme["background"], "terminal.foreground": scheme["foreground"],
                       "terminalCursor.foreground": scheme["cursor"]})
        names = ["Black", "Red", "Green", "Yellow", "Blue", "Magenta", "Cyan", "White"]
        for i, color in enumerate(scheme["ansi"]):
            colors["terminal.ansi" + ("Bright" if i >= 8 else "") + names[i % 8]] = color
        write(settings_file, json.dumps(settings, indent=4) + "\n")

    write(DATA / "nautilus-python/extensions/kterm_open_terminal.py",
          (REPO / "terminal/kterm_open_terminal.py").read_bytes())
    if args.apply:
        subprocess.run(["update-desktop-database", str(DATA / "applications")], check=True)
        if (DATA / "icons/hicolor/icon-theme.cache").exists() and shutil.which("gtk-update-icon-cache"):
            # A stale cache hides the agents' new icons.
            subprocess.run(["gtk-update-icon-cache", "-q", "-f", "-t", str(DATA / "icons/hicolor")], check=False)
        # Apply to both this Adaptive session and the normal Ubuntu user profile.
        # Before the session stage has made the Adaptive profile there is no
        # Adaptive database to write to; install.sh's terminal part, run again
        # by the desktop stage after it, sets it there.
        adaptive_profile = Path("/etc/dconf/profile/adaptive").exists()
        for profile_name in ("adaptive", None):
            if profile_name and not adaptive_profile:
                continue
            env = dict(os.environ)
            if profile_name:
                env["DCONF_PROFILE"] = profile_name
            else:
                env.pop("DCONF_PROFILE", None)
            def setting(schema, key, value):
                subprocess.run(["gsettings", "set", schema, key, value], env=env, check=True)
            setting("org.gnome.desktop.default-applications.terminal", "exec", str(BIN / "kterm-terminal"))
            setting("org.gnome.desktop.default-applications.terminal", "exec-arg", "-x")
            media = "org.gnome.settings-daemon.plugins.media-keys"
            shortcut = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/kterm/"
            current = subprocess.check_output(["gsettings", "get", media, "custom-keybindings"], env=env, text=True)
            paths = ast.literal_eval(current.removeprefix("@as ").strip())
            if shortcut not in paths:
                setting(media, "custom-keybindings", repr([*paths, shortcut]))
            schema = media + ".custom-keybinding:" + shortcut
            setting(schema, "name", "Terminal")
            setting(schema, "command", str(BIN / "kterm-terminal"))
            setting(schema, "binding", "<Primary><Alt>t")
            setting(media, "terminal", "[]")
        print("Terminal configured. Existing terminal sessions keep their current shell.")


if __name__ == "__main__":
    main()
