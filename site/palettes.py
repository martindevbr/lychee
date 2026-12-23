"""Reads a palette of the site and refuses one that is incomplete or hard to read.

    python site/palettes.py        checks every file of site/palettes/

A palette is one CSS file with all colors of the site, for light and for dark. PALETTE in
build.py names the one in use."""

import re
import sys
from pathlib import Path

DIRECTORY = Path(__file__).parent / "palettes"

# Text and the grounds it stands on: a contrast of 4.5 (WCAG AA).
TEXT = [
    ("ink ink-2 ink-3 link", "page sheet tint"),
    ("alert", "sheet"),
    ("ahead-said", "page"),
    ("ink", "mark"),
    ("t-kw t-str t-num t-com t-type t-op", "sheet tint"),
    ("on-accent", "accent accent-deep"),
    ("on-open", "open"),
    ("on-open-button", "open-button open-button-deep"),
    ("on-close", "close"),
    ("flesh-ink flesh-kw flesh-str flesh-quiet", "flesh"),
    ("on-seed on-seed-2", "skin scale tip"),
    ("on-seed-alert", "skin scale tip"),
    ("on-seed on-seed-2 on-seed-alert", "seed"),
]
# Shapes that carry a meaning: 3.
SHAPES = [("ahead behind", "page"), ("accent", "page")]


def luminance(color):
    parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def themes(css):
    """The variables of the light and of the dark theme."""
    light, dark = re.findall(r":root \{(.*?)\}", css, re.S)
    light, dark = (dict(re.findall(r"--([\w-]+): ([^;]+);", block)) for block in (light, dark))
    return {"light": light, "dark": dark}


def problems(css):
    found = []
    both = themes(css)
    for name in sorted(both["light"].keys() ^ both["dark"].keys()):
        found.append(f"--{name} is in one theme only")
    for theme, colors in both.items():
        for pairs, least in ((TEXT, 4.5), (SHAPES, 3)):
            for texts, grounds in pairs:
                for text in texts.split():
                    for ground in grounds.split():
                        if text not in colors or ground not in colors:
                            found.append(f"{theme}: --{text} or --{ground} is missing")
                        elif contrast(colors[text], colors[ground]) < least:
                            found.append(f"{theme}: --{text} on --{ground} is {contrast(colors[text], colors[ground]):.2f}, less than {least}")
    return found


def read(name):
    css = (DIRECTORY / f"{name}.css").read_text(encoding="utf-8")
    found = problems(css)
    if found:
        raise SystemExit(f"the palette {name}:\n" + "\n".join(found))
    return css


if __name__ == "__main__":
    for file in sorted(DIRECTORY.glob("*.css")):
        found = problems(file.read_text(encoding="utf-8"))
        print(f"{file.stem}: " + ("; ".join(found) or "good"))
    sys.exit(any(problems(f.read_text(encoding="utf-8")) for f in DIRECTORY.glob("*.css")))
