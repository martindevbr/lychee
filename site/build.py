"""Builds the website of Lychee into _site/: the home page, the playground and the
documentation, all from files of this repository.

    python site/build.py [--lychee path/to/lychee] [--out _site]

Needs the `markdown` package (pip install markdown) and a lychee executable. It compiles the
programs of the home page, so that every error, output and size shown there is real, and builds
the compiler of the playground: compiler/lyc.lych, which then compiles
compiler/playground.lych to WebAssembly.

    contents.py   the list of pages and examples
    documents.py  the documentation and the index of its search
    home.py       the home page, with the programs of home/
    templates/    the markup of the home page, of its fruit and of 404.html, with places written {{name}}
    highlight.py  the colours of Lychee code
    palettes/     the colors: one file each, and PALETTE below names the one in use
    fonts.py      made the files of static/fonts/; not part of a build
"""

import argparse
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import home
import palettes
from contents import EXAMPLE_STDIN, EXAMPLES, REPO
from documents import GITHUB, Documents, esc

SITE = REPO / "site"

# The colors of the site: the name of a file in palettes/.
PALETTE = "night"

SEARCH = """<button type="button" class="find" aria-haspopup="dialog" aria-keyshortcuts="/"><svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><circle cx="6.75" cy="6.75" r="4.75" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="M10.4 10.4 14.5 14.5" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg><span>Search</span></button>"""


class Site:
    def __init__(self, out, lychee, palette=PALETTE):
        self.palette = palette
        self.out = Path(out)
        self.lychee = str(Path(lychee).resolve())
        if not Path(self.lychee).exists():
            raise SystemExit(f"no lychee executable at {lychee}: name one with --lychee")
        self.version = (REPO / "VERSION").read_text(encoding="utf-8").strip()
        self.stamps = {}

    # ---- page frame ----

    def static(self, root, name):
        """The address of a static file, which changes with its content."""
        if name not in self.stamps:
            self.stamps[name] = hashlib.sha256((self.out / "static" / name).read_bytes()).hexdigest()[:8]
        return f"{root}static/{name}?{self.stamps[name]}"

    def page(self, path, title, body, *, root, nav, sheets=(), scripts=(), body_class="", description="", footer=True):
        def item(label, href, key):
            current = ' aria-current="page"' if nav == key else ""
            return f'<a href="{href}"{current}>{label}</a>'

        links = SEARCH + item("Docs", root + "docs/", "docs") + item("Playground", root + "play/", "play") + item("GitHub", GITHUB, None)
        styles = "".join(f'<link rel="stylesheet" href="{self.static(root, s)}">\n' for s in ["style.css", *sheets])
        js = "".join(f'<script type="module" src="{self.static(root, s)}"></script>\n' for s in ["search.js", *scripts])
        # The editors of these pages are in the first view.
        early = f'<link rel="preload" href="{root}static/fonts/code.woff2" as="font" type="font/woff2" crossorigin>\n' if nav in ("home", "play") else ""
        desc = description or "Lychee is a small compiled language designed to be written by AI coding agents. Try it in the browser."
        if nav == "home":
            logo = self.logo()
        else:
            logo = f'<picture><source media="(prefers-color-scheme: dark)" srcset="{root}img/lockup-dark.svg"><img src="{root}img/lockup-light.svg" alt="Lychee" width="129" height="36"></picture>'
        doc = f"""<!DOCTYPE html>
<html lang="en" data-root="{root}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="color-scheme" content="light dark">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:type" content="website">
<meta property="og:image" content="https://martindevbr.github.io/lychee/img/social.png">
<meta property="og:image:width" content="1280">
<meta property="og:image:height" content="640">
<meta property="og:image:alt" content="The Lychee logo: a half-peeled lychee beside the name">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="{root}img/favicon.ico" sizes="16x16 24x24 32x32 48x48">
<link rel="icon" type="image/svg+xml" href="{root}img/favicon.svg">
<link rel="preload" href="{root}static/fonts/head-bold.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="{root}static/fonts/text.woff2" as="font" type="font/woff2" crossorigin>
<style>@view-transition {{ navigation: auto; }} @media (prefers-reduced-motion: reduce) {{ @view-transition {{ navigation: none; }} }}</style>
{early}{styles}</head>
<body class="{body_class}">
<a class="skip" href="#main">Skip to content</a>
<header class="bar">
<a class="brand" href="{root or './'}">{logo}</a>
<nav aria-label="Site">{links}</nav>
</header>
{body}
{self.footer(root) if footer else ""}
{js}</body>
</html>
"""
        target = self.out / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(doc, encoding="utf-8", newline="\n")

    def footer(self, root):
        return f"""<footer><div class="wrap">
<span>Lychee {self.version}</span>
<a href="{root}docs/changelog.html">Changelog</a>
<a href="{root}docs/roadmap.html">Roadmap</a>
<a href="{GITHUB}/blob/main/LICENSE">MIT license</a>
</div></footer>"""

    # ---- playground ----

    def playground(self):
        examples = []
        for f in sorted((SITE / "examples").glob("*.lych")):
            name = re.sub(r"^\d+-", "", f.stem)
            examples.append({"id": name, "title": EXAMPLES.get(name, name), "code": f.read_text(encoding="utf-8"), "stdin": EXAMPLE_STDIN.get(name, "")})
        data = json.dumps(examples).replace("</", "<\\/")
        body = f"""<main id="main" class="bench">
<h1 class="visually-hidden">Playground</h1>
<div class="tools" role="toolbar" aria-label="Program">
<select id="example" aria-label="Example"><option value="">Your program</option></select>
<div class="acts">
<button id="run" class="primary" aria-keyshortcuts="Control+Enter" title="Ctrl+Enter">Run</button>
<button id="stop" class="primary" hidden>Stop</button>
<button id="check" title="Report errors without running">Check</button>
<button id="test" title="Run the test blocks">Test</button>
</div>
<div class="more">
<button id="stdin-toggle" aria-expanded="false" aria-controls="stdin-box">Input</button>
<button id="share">Share</button>
<span id="shared" role="status"></span>
</div>
</div>
<div class="panes">
<div id="editor"></div>
<div class="side">
<div id="stdin-box" hidden><label for="stdin">Standard input</label><textarea id="stdin" spellcheck="false" placeholder="Text that the program reads with read_line() or read_all()"></textarea></div>
<div id="output" class="output" role="log" aria-label="Output" tabindex="0"></div>
<div class="empty"><p>Run compiles the program in your browser and shows here what it prints. The compiler is loaded once, about {self.compiler_size}&nbsp;KB.</p>
<p>Press <kbd>Ctrl</kbd> <kbd>Enter</kbd> to run from the editor. <kbd>Esc</kbd> leaves it, so that <kbd>Tab</kbd> moves on.</p>
<p>A page has no sockets and no other processes. <a href="../docs/playground.html">What works here</a></p></div>
</div>
</div>
</main>
<noscript><p class="wrap">The playground needs JavaScript. The <a href="../docs/tour.html">tour</a> shows the language without it.</p></noscript>
<script type="application/json" id="examples">{data}</script>"""
        self.page("play/index.html", "Playground · Lychee", body, root="../", nav="play", body_class="play", sheets=["play.css"], scripts=["play.js"], footer=False,
                  description="Write and run Lychee in the browser: the real compiler, built for WebAssembly.")

    def not_found(self):
        body = home.fill("404.html")
        self.page("404.html", "Not found · Lychee", body, root="/lychee/", nav="")

    # ---- files ----

    def build_compiler(self):
        """The compiler of the playground: lychee builds lyc, which builds it for WebAssembly."""
        # As `lychee build --target wasm` writes it for a program with threads.
        loader = b"".join((REPO / "std" / f).read_bytes() for f in ("os_wasm_threads.js", "os_wasm.js"))
        (self.out / "static" / "loader.js").write_bytes(loader)
        with tempfile.TemporaryDirectory() as d:
            lyc, wasm = Path(d) / ("lyc.exe" if os.name == "nt" else "lyc"), Path(d) / "compiler.wasm"
            for cmd in ([self.lychee, "build", "compiler/lyc.lych", "-o", str(lyc)], [str(lyc), "build", "--target", "wasm", "compiler/playground.lych", "-o", str(wasm)]):
                r = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace")
                if r.returncode:
                    raise SystemExit(f"the compiler of the playground does not build:\n{r.stdout}{r.stderr}")
            data = wasm.read_bytes()
        (self.out / "static" / "compiler.wasm").write_bytes(data)
        # What a visitor downloads: the server compresses it.
        self.compiler_size = round(len(gzip.compress(data)) // 1000, -1)

    def images(self):
        (self.out / "img").mkdir()
        for f in ("favicon.ico", "favicon.svg", "lockup-light.svg", "lockup-dark.svg", "social.png"):
            shutil.copyfile(REPO / "assets" / f, self.out / "img" / f)

    def logo(self):
        """The lockup in the opening of the home page, with the colors of the palette. On a
        colored field the mark is in one color and its flesh is a hole (assets/README.md)."""
        lockup = (REPO / "assets/lockup-light.svg").read_text(encoding="utf-8")
        for color, part in (("#FFF1EA", "flesh-of"), ("#D92B4B", "rind-of"), ("#1F1B19", "name-of")):
            lockup = lockup.replace(f'fill="{color}"', f'class="{part}"')
        return re.sub(r"<title>.*?</title>|\n", "", lockup).replace('width="460" height="128"', 'class="logo" width="129" height="36"')

    def build(self):
        if self.out.exists():
            shutil.rmtree(self.out)
        shutil.copytree(SITE / "static", self.out / "static")
        style = self.out / "static" / "style.css"
        style.write_text(palettes.read(self.palette) + "\n" + style.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
        self.build_compiler()
        self.images()
        (self.out / ".nojekyll").write_text("")
        home.build(self)
        self.playground()
        Documents(self).build()
        self.not_found()
        print(f"built {sum(1 for _ in self.out.rglob('*.html'))} pages into {self.out}")


def main():
    exe = "lychee.exe" if os.name == "nt" else "lychee"
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(REPO / "_site"))
    ap.add_argument("--lychee", default=str(REPO / "target/release" / exe))
    # Before 0.15 the path of an interpreter; not used any more.
    ap.add_argument("--wasm", help=argparse.SUPPRESS)
    ap.add_argument("--palette", default=PALETTE, help="a file of site/palettes/ (default: %(default)s)")
    a = ap.parse_args()
    Site(a.out, a.lychee, a.palette).build()


if __name__ == "__main__":
    main()
