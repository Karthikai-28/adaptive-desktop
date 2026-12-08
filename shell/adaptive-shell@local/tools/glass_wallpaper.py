#!/usr/bin/env python3
"""Make the glass backdrop: the wallpaper, cropped to the screen's shape and blurred once.

    glass_wallpaper.py SOURCE WIDTH HEIGHT DEST [SHELL_DEST TINT TEXT ALPHAS]

Files and Home are drawn as a graphite tint over this picture. It is made when the wallpaper
changes, not while anything moves, so nothing is blurred live: a small PNG the shell and the Home
page stretch over the screen. Blurred this heavily, a 640 px wide picture is indistinguishable
from a full-size one.

With SHELL_DEST it also writes the shell's glass (dock, island card, Control Center, palette): the
same picture with the TINT colour (#RRGGBB) laid over it at the first strength in ALPHAS
("60,80,95", per cent, from the token file) that keeps TEXT (#RRGGBB, the secondary text colour)
at 4.5:1 or better over the brightest part of the picture, the last one if none does. The tint is
in the picture because St draws one background picture and no colour over it. Pillow only: without
it SHELL_DEST is not written and the shell's surfaces keep their flat colour.

Pillow when it is installed, ImageMagick's convert otherwise. Exit status 0 and DEST written, or
non-zero and DEST untouched.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

OUT_WIDTH = 640
# In output pixels: about 40 px on a 1920 px screen, the strength the live blur had.
BLUR = 13
SATURATION = 1.25


def with_pillow(source, width, height, dest):
    from PIL import Image, ImageEnhance, ImageFilter, ImageOps

    image = Image.open(source)
    image.draft("RGB", (OUT_WIDTH * 2, height * 2))      # decode a JPEG small: no need for all of it
    image = ImageOps.exif_transpose(image).convert("RGB")
    image = ImageOps.fit(image, (OUT_WIDTH, height), Image.BILINEAR, centering=(0.5, 0.5))
    image = image.filter(ImageFilter.GaussianBlur(BLUR))
    image = ImageEnhance.Color(image).enhance(SATURATION)
    image.save(dest, "PNG")


# ---- the shell's tint (pure, checked by scripts/verify-glass.py) ------------------------------

CONTRAST = 4.5


def hex_rgb(value):
    value = value.strip().lstrip("#")
    if not re.fullmatch(r"[0-9A-Fa-f]{6}", value):
        raise ValueError(f"not a #RRGGBB colour: {value!r}")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def luminance(rgb):
    """WCAG relative luminance of an sRGB colour (0-255 channels)."""
    def linear(channel):
        channel /= 255
        return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4
    r, g, b = (linear(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(one, two):
    a, b = luminance(one), luminance(two)
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def mix(under, over, alpha):
    """OVER at ALPHAs per cent laid on UNDER, as the compositor blends it."""
    return tuple(round(u + (o - u) * alpha / 100) for u, o in zip(under, over))


def shell_alpha(colours, tint, text, alphas):
    """The first strength in ALPHAS at which TEXT keeps CONTRAST over every colour of the picture.

    Light text loses contrast as what is behind it gets lighter, so the colours to check are the
    picture's lightest; all of them are checked, not one, because tinting changes how they rank.
    Returns (alpha, worst contrast at it)."""
    alphas = sorted(set(alphas))
    if not alphas or not colours:
        raise ValueError("needs strengths and colours")
    worst = 0.0
    for alpha in alphas:
        worst = min(contrast(text, mix(colour, tint, alpha)) for colour in colours)
        if worst >= CONTRAST:
            return alpha, worst
    return alphas[-1], worst


def lightest(image, count=64):
    """The COUNT lightest colours of a picture, read from a small copy: the picture is blurred
    heavily, so nothing lighter hides between the samples."""
    from PIL import Image
    small = image.convert("RGB").resize((max(1, image.width // 4), max(1, image.height // 4)), Image.BILINEAR)
    colours = set(small.getpixel((x, y)) for x in range(small.width) for y in range(small.height))
    return sorted(colours, key=luminance, reverse=True)[:count]


def shell_glass(glass_path, dest, tint, text, alphas):
    from PIL import Image
    image = Image.open(glass_path).convert("RGB")
    alpha, worst = shell_alpha(lightest(image), tint, text, alphas)
    tinted = Image.blend(image, Image.new("RGB", image.size, tint), alpha / 100)
    tinted.save(dest, "PNG")
    return alpha, worst


def with_convert(source, width, height, dest):
    size = f"{OUT_WIDTH}x{height}"
    subprocess.run(["convert", f"{source}[0]", "-auto-orient", "-resize", f"{size}^", "-gravity", "center",
                    "-extent", size, "-blur", f"0x{BLUR}", "-modulate", f"100,{int(SATURATION * 100)},100",
                    f"PNG:{dest}"], check=True, capture_output=True, timeout=60)


def main(argv):
    if len(argv) not in (5, 9):
        print(__doc__.strip().splitlines()[2].strip(), file=sys.stderr)
        return 2
    source, dest = argv[1], argv[4]
    try:
        screen_w, screen_h = max(1, int(argv[2])), max(1, int(argv[3]))
        shell = None
        if len(argv) == 9:
            shell = (argv[5], hex_rgb(argv[6]), hex_rgb(argv[7]),
                     [int(a) for a in argv[8].split(",") if a.strip()])
            if not shell[3] or any(not 0 < a <= 100 for a in shell[3]):
                raise ValueError("strengths are per cent, 1-100")
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    if not os.path.isfile(source):
        print(f"no such picture: {source}", file=sys.stderr)
        return 1
    height = max(1, round(OUT_WIDTH * screen_h / screen_w))
    os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
    handle, partial = tempfile.mkstemp(suffix=".png", dir=os.path.dirname(dest) or ".")
    os.close(handle)
    shell_partial = None
    try:
        try:
            with_pillow(source, OUT_WIDTH, height, partial)
        except ImportError:
            if not shutil.which("convert"):
                print("needs Pillow or ImageMagick", file=sys.stderr)
                return 1
            with_convert(source, OUT_WIDTH, height, partial)
        report = {}
        if shell:
            try:
                handle, shell_partial = tempfile.mkstemp(suffix=".png", dir=os.path.dirname(shell[0]) or ".")
                os.close(handle)
                alpha, worst = shell_glass(partial, shell_partial, *shell[1:])
                report = {"alpha": alpha, "contrast": round(worst, 2)}
            except ImportError:
                report = {"alpha": None, "why": "no Pillow"}
        os.replace(partial, dest)        # readers see the old picture or the new one, never half
        if shell_partial and report.get("alpha") is not None:
            os.replace(shell_partial, shell[0])
        if shell:
            print(json.dumps(report))
        return 0
    except Exception as error:           # a picture that will not decode must not leave a broken DEST
        print(f"could not make the glass backdrop: {error}", file=sys.stderr)
        return 1
    finally:
        for path in (partial, shell_partial):
            if path and os.path.exists(path):
                os.unlink(path)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
