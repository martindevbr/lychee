# The logo

A half-peeled lychee: the round white fruit in a thin ring, sitting in what is left of its bumpy red rind. The torn edge is two uneven scoops that meet in one flap, left of the middle.

| File | Use |
|---|---|
| `mark.svg` | the mark in color, on light and dark backgrounds |
| `mark-ink.svg`, `mark-pale.svg` | the mark in one color, for light and for dark backgrounds |
| `favicon.svg` | a simpler drawing with a thicker ring, a wider flap and fewer bumps, for 16 to 24 pixels |
| `lockup-light.svg`, `lockup-dark.svg` | the mark with the name, for light and for dark backgrounds |
| `banner-light.svg`, `banner-dark.svg` | the top of the README |
| `social.svg`, `social.png` | the preview of a link, 1280 x 640 |
| `icon-*.png`, `favicon.ico` | made from the SVG files by `render.py`, as are `social.png` and the icon in `editors/vscode` |

The SVG files are the source. After changing one, run `python assets/render.py`; it needs Pillow and Edge, Chrome or Chromium.

## Colors

| | Hex | Where |
|---|---|---|
| Rind | `#D92B4B` | rind and ring, the same on light and dark |
| Flesh | `#FFF1EA` | the fruit |
| Ink | `#1F1B19` | the name and the one-color mark on light |
| Pale | `#ECE5DF` | the name and the one-color mark on dark |

## Rules

- Clear space: keep a quarter of the height of the mark free on every side.
- Smallest size: `favicon.svg` 16 pixels, `mark.svg` 28 pixels, the lockup 28 pixels high.
- In one color the flesh is a hole: the background shows through it.
- On a photograph or a colored surface use a one-color mark.
- Do not change the colors, add gradients, shadows or an outline, tilt, mirror or stretch it, take the ring away, even out the torn edge, or add a leaf, a seed, braces or a face.
- Do not set the name again in another font, and do not put a slogan inside the lockup.

## The letters

The name is set in Source Serif 4 Semibold, and the line in the social preview in Source Serif 4 Regular, by Adobe, under the SIL Open Font License 1.1. The letters are outlines in the SVG files; the font itself is not in this repository.
