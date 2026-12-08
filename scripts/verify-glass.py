#!/usr/bin/env python3
"""The shell's glass picture (shell/adaptive-shell@local/tools/glass_wallpaper.py), without a shell.

    scripts/verify-glass.py

The tint rule: the glass token's colour at the first strength from the token file that keeps
secondary text at 4.5:1 over the picture's lightest part. Checked on dark, light and impossible
pictures, then the command line end to end in a throwaway folder: both pictures written, the
plain one unchanged in size, nothing half-written left behind, bad input refused. The positions on
the screen are checked in a real shell by verify-window-glass-nested.sh and verify-palette.py.
"""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TOOL = REPO / "shell/adaptive-shell@local/tools/glass_wallpaper.py"
sys.path.insert(0, str(TOOL.parent))
sys.path.insert(0, str(REPO / "scripts"))

import adaptive_tokens  # noqa: E402
import glass_wallpaper as gw  # noqa: E402

failures = 0


def check(ok, what):
    global failures
    print(("OK   " if ok else "FAIL ") + what)
    failures += 0 if ok else 1


tokens = adaptive_tokens.load()
tint_hex, strength = tokens.colors["glass"]
text_hex = tokens.colors["text.secondary"][0]
steps = [a for a in tokens.raw["alpha"] if a >= strength]
tint, text = gw.hex_rgb(tint_hex), gw.hex_rgb(text_hex)

# ---- the shell's copy of the token values -----------------------------------------------------
shell_tokens = (REPO / "shell/adaptive-shell@local/designTokens.js").read_text()
check(f"var GLASS = {{ tint: '{tint_hex}', alphas: [{', '.join(map(str, steps))}] }};" in shell_tokens,
      f"the shell reads the glass token: {tint_hex} from {strength}% ({steps})")
check(f"'text.secondary': '{text_hex}'" in shell_tokens, "and the secondary text colour it is measured with")

# ---- the arithmetic ------------------------------------------------------------------------------
check(gw.hex_rgb("#0A84ff") == (10, 132, 255), "a colour is read from #RRGGBB")
for bad in ("0A84F", "#GG0000", "", "#12345678"):
    try:
        gw.hex_rgb(bad)
        check(False, f"{bad!r} is refused")
    except ValueError:
        pass
check(round(gw.contrast((255, 255, 255), (0, 0, 0)), 2) == 21.0 and gw.contrast((90, 90, 90), (90, 90, 90)) == 1.0,
      "contrast runs from 1:1 to 21:1, as WCAG defines it")
check(gw.mix((0, 0, 0), (255, 255, 255), 60) == (153, 153, 153) and gw.mix((10, 20, 30), (200, 0, 0), 0) == (10, 20, 30),
      "a tint at a strength blends as the compositor does")

dark = [(20, 30, 60), (40, 40, 50)]
alpha, worst = gw.shell_alpha(dark, tint, text, steps)
check(alpha == steps[0] and worst >= gw.CONTRAST, f"a dark wallpaper keeps the token's own strength ({alpha}%, {worst:.2f}:1)")

earthrise = [(148, 185, 218)]                  # the lightest part of the laptop's wallpaper, blurred
alpha, worst = gw.shell_alpha(earthrise, tint, text, steps)
check(alpha == 60 and worst >= gw.CONTRAST, f"the laptop's wallpaper: {alpha}% gives {worst:.2f}:1")
check(gw.contrast(text, gw.mix(earthrise[0], tint, 38)) < gw.CONTRAST,
      "the plan's 38% would not have been enough there (why the token's strength is the floor)")

alpha, worst = gw.shell_alpha([(255, 255, 255), (10, 10, 10)], tint, text, steps)
check(alpha > steps[0] and worst >= gw.CONTRAST and
      gw.contrast(text, gw.mix((255, 255, 255), tint, steps[steps.index(alpha) - 1])) < gw.CONTRAST,
      f"a white wallpaper takes the first stronger step that is enough ({alpha}%, {worst:.2f}:1)")

alpha, worst = gw.shell_alpha([(255, 255, 255)], (200, 200, 200), text, [60, 80])
check(alpha == 80 and worst < gw.CONTRAST, "when no step is enough, the strongest, and it says how far it got")
for args in (([], tint, text, steps), (dark, tint, text, [])):
    try:
        gw.shell_alpha(*args)
        check(False, "nothing to measure is refused")
    except ValueError:
        pass

# ---- the command line ----------------------------------------------------------------------------
from PIL import Image  # noqa: E402

with tempfile.TemporaryDirectory() as folder:
    folder = Path(folder)
    wall = folder / "wall.png"
    picture = Image.new("RGB", (1200, 800), (250, 250, 250))
    picture.paste(Image.new("RGB", (600, 800), (20, 40, 90)), (0, 0))
    picture.save(wall)
    plain, shell = folder / "out" / "glass.png", folder / "out" / "glass-shell-x.png"

    def run(*extra):
        return subprocess.run([sys.executable, str(TOOL), str(wall), "1920", "1200", str(plain), *extra],
                              capture_output=True, text=True, timeout=60)

    done = run()
    check(done.returncode == 0 and plain.is_file() and not shell.exists() and done.stdout == "",
          "the Files backdrop alone, as before: four arguments, one picture")
    done = run(str(shell), tint_hex, text_hex, ",".join(map(str, steps)))
    report = json.loads(done.stdout or "{}")
    check(done.returncode == 0 and shell.is_file() and report.get("alpha") in steps and report.get("contrast", 0) >= gw.CONTRAST,
          f"with the shell's arguments both pictures, and what it chose ({done.stdout.strip()})")
    flat, tinted = Image.open(plain).convert("RGB"), Image.open(shell).convert("RGB")
    check(flat.size == tinted.size == (640, 400), "the same small picture in the screen's shape")
    lightest = gw.lightest(tinted, 256)
    check(min(gw.contrast(text, c) for c in lightest) >= gw.CONTRAST,
          "secondary text reads at 4.5:1 or better everywhere on the shell's picture")
    left, right = tinted.getpixel((20, 200)), tinted.getpixel((620, 200))
    check(left == gw.mix(flat.getpixel((20, 200)), tint, report["alpha"]) or
          max(abs(a - b) for a, b in zip(left, gw.mix(flat.getpixel((20, 200)), tint, report["alpha"]))) <= 1,
          "the shell's picture is the Files backdrop with the tint laid over it")
    check(sum(right) < sum(flat.getpixel((620, 200))), "the light half is darkened")

    before = {p.name: p.stat().st_mtime_ns for p in (plain, shell)}
    for args, what in (((str(shell), "#zzzzzz", text_hex, "60"), "a bad colour"),
                       ((str(shell), tint_hex, text_hex, "0,60"), "a strength of 0"),
                       ((str(shell), tint_hex, text_hex, ""), "no strengths"),
                       ((str(shell), tint_hex), "too few arguments")):
        done = run(*args)
        check(done.returncode == 2 and {p.name: p.stat().st_mtime_ns for p in (plain, shell)} == before,
              f"{what} is refused and nothing is touched")
    check(sorted(p.name for p in (folder / "out").iterdir()) == ["glass-shell-x.png", "glass.png"],
          "no half-written picture is left behind")

    broken = folder / "broken.jpg"
    broken.write_bytes(b"not a picture")
    done = subprocess.run([sys.executable, str(TOOL), str(broken), "1920", "1200", str(plain), str(shell),
                           tint_hex, text_hex, "60"], capture_output=True, text=True, timeout=60)
    check(done.returncode == 1 and {p.name: p.stat().st_mtime_ns for p in (plain, shell)} == before and
          sorted(p.name for p in (folder / "out").iterdir()) == ["glass-shell-x.png", "glass.png"],
          "a wallpaper that will not open leaves both pictures as they were")

# ---- the shell module names a picture per wallpaper and screen -----------------------------------
source = (REPO / "shell/adaptive-shell@local/windowGlass.js").read_text()
check(re.search(r"function shellGlassKey\(source, width, height\)", source) is not None and
      "Tokens.GLASS.tint" in source and "Tokens.COLOR['text.secondary']" in source,
      "the shell's picture is named after the wallpaper, the screen and the token values")
check("BlurEffect" not in (REPO / "shell/adaptive-shell@local/islandUI.js").read_text(),
      "the island's card no longer blurs the screen live")

print(f"\n{failures} glass check(s) failed" if failures else "\nGlass checks passed")
sys.exit(1 if failures else 0)
