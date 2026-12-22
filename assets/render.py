"""Renders the PNG and ICO files of the logo from the SVG files beside this script.

    python assets/render.py [path of Edge, Chrome or Chromium]

Needs Pillow and a Chromium browser on this machine; downloads nothing. The SVG files are the source:
change them, run this, and commit both.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
BROWSERS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "microsoft-edge", "google-chrome", "chromium", "chromium-browser",
]
# Up to 24 pixels the simplified drawing, above that the full one.
ICONS = {16: "favicon.svg", 24: "favicon.svg", 32: "mark.svg", 48: "mark.svg", 128: "mark.svg", 256: "mark.svg", 512: "mark.svg"}


def browser():
    for b in sys.argv[1:] + BROWSERS:
        found = b if os.path.isfile(b) else shutil.which(b)
        if found:
            return found
    raise SystemExit("no Edge, Chrome or Chromium found; give its path as the argument")


def render(exe, svg, width, height, tmp):
    """One SVG at the given size, with a transparent background."""
    # The window of a headless browser has a smallest size, so the picture is cut out of a larger one.
    w, h = max(width, 600), max(height, 400)
    page, shot = Path(tmp) / "page.html", Path(tmp) / "shot.png"
    page.write_text(f'<!DOCTYPE html><body style="margin:0"><img src="{(HERE / svg).as_uri()}" width="{width}" height="{height}" style="display:block">', encoding="utf-8")
    shot.unlink(missing_ok=True)
    subprocess.run([exe, "--headless", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1", "--allow-file-access-from-files",
                    "--default-background-color=00000000", f"--user-data-dir={Path(tmp) / 'profile'}", f"--window-size={w},{h}", f"--screenshot={shot}", page.as_uri()],
                   check=True, capture_output=True, timeout=120)
    with Image.open(shot) as im:
        return im.convert("RGBA").crop((0, 0, width, height))


def main():
    exe = browser()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        icons = {size: render(exe, svg, size, size, tmp) for size, svg in ICONS.items()}
        for size, im in icons.items():
            if size != 24:
                im.save(HERE / f"icon-{size}.png", optimize=True)
        icons[48].save(HERE / "favicon.ico", sizes=[(s, s) for s in (16, 24, 32, 48)], append_images=[icons[s] for s in (16, 24, 32)])
        icons[256].save(REPO / "editors/vscode/icon.png", optimize=True)
        render(exe, "social.svg", 1280, 640, tmp).convert("RGB").save(HERE / "social.png", optimize=True)
    print("rendered the icons, favicon.ico, social.png and editors/vscode/icon.png")


if __name__ == "__main__":
    main()
