"""Cuts the fonts of the site down to the characters it uses, into site/static/fonts/.

    python site/fonts.py DIRECTORY_WITH_THE_FULL_FONTS

Only needed to change a font: the results are in the repository, and site/build.py does not
call this. Needs fonttools and brotli. The families get names of their own, because the
SIL Open Font License reserves the original names for unmodified files.
"""

import sys
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

OUT = Path(__file__).parent / "static" / "fonts"
TEXT = "".join(chr(c) for c in [*range(0x20, 0x7F), *range(0xA0, 0x180)]) + "–—‘’“”„…•·′″→←↑↓↗−×÷≈≤≥≠∞√€™\u2009\u202f"
FONTS = [
    ("NationalPark-Regular.ttf", "head", "Lychee Head", "Regular"),
    ("NationalPark-Bold.ttf", "head-bold", "Lychee Head", "Bold"),
    ("SourceSerif4-Regular-6b053e98.ttf.woff2", "text", "Lychee Text", "Regular"),
    ("SourceSerif4-It-ca3b17ed.ttf.woff2", "text-italic", "Lychee Text", "Italic"),
    ("SourceSerif4-Semibold-457a13ac.ttf.woff2", "text-bold", "Lychee Text", "Semibold"),
    ("RedHatMono-Regular.ttf", "code", "Lychee Code", "Regular"),
]


def main():
    source = Path(sys.argv[1])
    OUT.mkdir(parents=True, exist_ok=True)
    for file, name, family, style in FONTS:
        font = TTFont(source / file)
        options = subset.Options()
        options.flavor = "woff2"
        options.hinting = False
        options.layout_features = ["kern", "mark", "mkmk", "liga", "locl", "ccmp", "tnum", "lnum"] if name != "code" else ["ccmp", "mark"]
        options.name_IDs = [0, 1, 2, 3, 4, 5, 6, 13, 14]
        cut = subset.Subsetter(options)
        cut.populate(text=TEXT)
        cut.subset(font)
        for record in font["name"].names:
            new = {1: family, 2: style, 3: f"{family} {style} subset", 4: f"{family} {style}", 6: f"{family}-{style}".replace(" ", "")}
            if record.nameID in new:
                record.string = new[record.nameID]
        if "fvar" in font:
            print(name, [(a.axisTag, a.minValue, a.maxValue) for a in font["fvar"].axes])
        font.flavor = "woff2"
        font.save(OUT / f"{name}.woff2")
        missing = [c for c in TEXT if ord(c) not in font.getBestCmap()]
        print(f"{name}: {(OUT / f'{name}.woff2').stat().st_size} bytes; without {''.join(missing)[:60]}")


if __name__ == "__main__":
    main()
