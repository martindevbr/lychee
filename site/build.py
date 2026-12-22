"""Builds the website of Lychee into _site/: the home page, the playground and the
documentation, all from files of this repository.

    python site/build.py [--lychee path/to/lychee] [--out _site]

Needs the `markdown` package (pip install markdown). The lychee executable is used to
print the diagnostics shown on the home page and to build the compiler of the playground:
compiler/lyc.lych, which then compiles compiler/playground.lych to WebAssembly.

"""

import argparse
import gzip
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import markdown

REPO = Path(__file__).resolve().parent.parent
SITE = REPO / "site"
GITHUB = "https://github.com/martindevbr/lychee"

# Pages of the documentation: slug, source file, title in the menu, one-line summary.
DOCS = [
    ("The language", [
        ("tour", "docs/TOUR.md", "Tour", "The language in five minutes, with the errors the compiler gives."),
        ("spec", "SPEC.md", "Specification", "The whole language on one page, as a model reads it: `lychee spec`."),
        ("reference", "docs/REFERENCE.md", "Reference", "The long form: every rule, builtin and module with examples, `lychee spec full`."),
        ("modules", "docs/MODULES.md", "Standard modules", "std/math, time, encoding, hash, csv, regex, template, url, db, web and the rest."),
    ]),
    ("Using it", [
        ("tutorial", "docs/TUTORIAL.md", "Tutorial", "A shared shopping list, step by step: accounts, a database, a live page and photos."),
        ("install", "docs/INSTALL.md", "Installing", "Releases, building from source, the commands and the editors."),
        ("ai-agents", "docs/AI-AGENTS.md", "With an AI agent", "What to tell a coding agent, and the compiler as tools: `lychee mcp`."),
        ("status", "docs/STATUS.md", "What works today", "Each area, its state and the test file that covers it; the roadmap in four lines."),
        ("limits", "docs/LIMITS.md", "Limits", "What Lychee does not do, or does slowly."),
        ("playground", "docs/PLAYGROUND.md", "The playground", "How the browser runs Lychee, and what it cannot do."),
        ("editors", "editors/README.md", "Editors", "VS Code, Vim, Neovim and any editor that speaks the language server protocol."),
        ("wasm", "docs/WASM.md", "WebAssembly", "Programs for the browser and for node: what works, JavaScript, size and speed."),
        ("linux", "docs/LINUX.md", "The Linux target", "Static executables with system calls only: what differs from Windows."),
    ]),
    ("Inside the compiler", [
        ("how-it-works", "docs/HOW-IT-WORKS.md", "How it works", "The stages of the compiler and facts about the programs it writes."),
        ("architecture", "docs/ARCHITECTURE.md", "Repository map", "Which file to open for what, and the rules for new files."),
        ("files", "docs/FILES.md", "Files", "Every file of the compiler and the library, and what it is for."),
        ("backend", "docs/BACKEND.md", "Code generator", "Intermediate form, passes, register allocation, x86-64."),
        ("security", "docs/SECURITY-REVIEW.md", "Security review", "What was checked in the parts that meet hostile input, what was found, and what was not checked."),
        ("selfhost", "docs/SELFHOST.md", "Compiler in Lychee", "How the compiler builds itself, is compared, and is released."),
        ("port", "docs/PORT.md", "The port from Rust", "How the compiler came to be written in Lychee, and what that showed."),
        ("embedded", "docs/EMBEDDED.md", "Microcontrollers", "The plan for ESP32-class boards."),
    ]),
    ("Research", [
        ("why", "docs/WHY.md", "Why another language", "What changes when the author of the code is a model."),
        ("ai-study", "docs/AI-STUDY.md", "How models write code", "What decided the design: how models read and write programs."),
        ("research", "docs/RESEARCH.md", "Literature reviews", "Code generation, memory management and models, with the decisions taken."),
        ("measurements", "docs/MEASUREMENTS.md", "Measurements", "Every measured number: speed, tokens, network, database, with method and limits."),
        ("trials", "docs/trials/README.md", "Model trials", "The same tasks written by a model in Lychee and in Python."),
        ("problems", "docs/problems/README.md", "Ten problems", "Math and logic problems in Lychee and Python, measured."),
    ]),
    ("Project", [
        ("changelog", "CHANGELOG.md", "Changelog", "What each version added."),
        ("roadmap", "TODO.md", "Roadmap", "Everything still missing, explained item by item."),
    ]),
]

EXAMPLES = {
    "hello": "Hello and recursion",
    "errors": "Errors and optionals",
    "shapes": "Enums and match",
    "closures": "Function literals, generics",
    "tests": "Test blocks (press Test)",
    "json": "Typed JSON",
    "threads": "Threads and channels",
    "files": "Files, in memory",
    "trap": "A runtime error",
    "mistakes": "Other languages' habits (Check)",
    "input": "Standard input",
}
EXAMPLE_STDIN = {"input": "the quick brown fox\njumps over the lazy dog\nthe dog sleeps\n"}

# Snippets for "the compiler answers with the change to make", checked at build time.
MISTAKES = [
    ("An error left unhandled", 'fn main() {\n\tn := parse_int("42")\n\tprintln(n + 1)\n}\n'),
    ("A number used as a condition", 'fn main() {\n\titems := [1, 2, 3]\n\tif len(items) { println("some") }\n}\n'),
    ("A method from another language", "fn main() {\n\txs := [1, 2, 3]\n\tprintln(xs.length)\n}\n"),
    ("A path that returns nothing", "fn total(xs []int) int {\n\tt := 0\n\tfor x in xs { t += x }\n}\n\nfn main() { println(total([1, 2])) }\n"),
]

HOME_SAMPLE = """// Words of a text, counted and sorted. Press Run, or Ctrl+Enter.

struct Count {
	word str
	n int
}

fn count(text str) []Count {
	seen := make(map[str]int)
	for w in split(lower(text), " ") {
		w2 := trim(w)
		if w2 != "" { seen[w2] = (seen[w2] or 0) + 1 }
	}
	out := make([]Count, 0)
	for w, n in seen { append(out, Count{word: w, n: n}) }
	sort(out, (a, b) => a.n > b.n || (a.n == b.n && a.word < b.word))
	return out
}

fn main() {
	text := "the cat saw the dog and the dog saw the cat run"
	for c in count(text)[..4] {
		println("${pad_right(c.word, 5)} ${repeat("#", c.n)}")
	}
}

test "count" {
	assert count("b a b")[0] == Count{word: "b", n: 2}
}
"""


def esc(s):
    return html.escape(s, quote=True)


def slugify(value, separator="-"):
    # GitHub's anchors: lower case, punctuation dropped, spaces to dashes.
    value = re.sub(r"<[^>]+>", "", value)
    value = html.unescape(value).strip().lower()
    value = re.sub(r"[^\w\- ]", "", value)
    return value.replace(" ", separator)


def version():
    return (REPO / "VERSION").read_text(encoding="utf-8").strip()


# Documents whose sections are files of a directory: each file is a page too, reached from
# the page of the document and not from the menu.
PARTS = {
    "docs/MODULES.md": "docs/modules",
    "docs/MEASUREMENTS.md": "docs/measurements",
    "docs/RESEARCH.md": "docs/research",
    "TODO.md": "docs/todo",
}


def doc_pages():
    for group, pages in DOCS:
        for slug, src, title, summary in pages:
            yield group, slug, src, title, summary
            for part in sorted((REPO / PARTS[src]).glob("*.md")) if src in PARTS else []:
                heading = part.read_text(encoding="utf-8").split("\n", 1)[0].lstrip("# ")
                yield group, f"{slug}-{part.stem}", part.relative_to(REPO).as_posix(), heading, f"{title}: {heading}."


SLUG_OF = {src: slug for _, slug, src, _, _ in doc_pages()}
# The menu marks the document that a part belongs to.
MENU = {slug: SLUG_OF.get(next((d for d, where in PARTS.items() if Path(src).parent.as_posix() == where), src)) for src, slug in SLUG_OF.items()}


class Builder:
    def __init__(self, out, lychee):
        self.out = Path(out)
        self.lychee = str(Path(lychee).resolve()) if lychee and (os.sep in lychee or "/" in lychee) else lychee
        self.version = version()
        self.copied = set()

    # ---- page frame ----

    def page(self, path, title, body, *, root, nav, body_class="", scripts=(), description=""):
        links = [("Playground", root + "play/"), ("Docs", root + "docs/"), ("Scoreboard", "#scoreboard" if nav == "home" else root + "#scoreboard"),
                 ("Changelog", root + "docs/changelog.html"), ("GitHub", GITHUB)]
        items = []
        for label, href in links:
            cur = ' aria-current="page"' if label.lower() == nav else ""
            wide = ' class="wide"' if label == "Changelog" else ""
            items.append(f'<a href="{href}"{cur}{wide}>{label}</a>')
        js = "".join(f'<script type="module" src="{root}static/{s}"></script>' for s in scripts)
        desc = description or "Lychee is a small compiled language designed to be written by AI coding agents. Try it in the browser."
        doc = f"""<!DOCTYPE html>
<html lang="en" data-root="{root}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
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
<link rel="stylesheet" href="{root}static/style.css">
</head>
<body class="{body_class}">
<a class="skip" href="#main">Skip to content</a>
<header class="bar">
<a class="brand" href="{root}"><picture><source media="(prefers-color-scheme: dark)" srcset="{root}img/lockup-dark.svg"><img src="{root}img/lockup-light.svg" alt="Lychee" width="115" height="32"></picture> <span class="v">{self.version}</span></a>
<nav aria-label="Site">{"".join(items)}</nav>
</header>
{body}
{js}
</body>
</html>
"""
        target = self.out / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(doc, encoding="utf-8", newline="\n")

    def footer(self, root):
        return f"""<footer><div class="wrap">
<span>Lychee {self.version} · MIT license · <a href="{GITHUB}">source on GitHub</a></span>
<span>This site is built from the repository by <a href="{GITHUB}/blob/main/site/build.py">site/build.py</a>.</span>
</div></footer>"""

    # ---- markdown ----

    def md(self, text, src):
        """Markdown of the file `src` (a path in the repository) to HTML, with links fixed."""
        conv = markdown.Markdown(
            extensions=["tables", "fenced_code", "toc", "sane_lists"],
            extension_configs={"toc": {"slugify": slugify, "permalink": "#", "permalink_class": "anchor", "permalink_title": "Link to this section", "toc_depth": "2-3"}},
        )
        body = conv.convert(text)
        base = Path(src).parent

        def fix(m):
            attr, url = m.group(1), html.unescape(m.group(2))
            return f'{attr}="{esc(self.link(url, base, image=attr == "src"))}"'

        # Only inside tags: an example in a code block may have href="..." as text.
        body = re.sub(r"<(?:a|img)\b[^>]*>", lambda t: re.sub(r'\b(href|src)="([^"]*)"', fix, t.group(0)), body)
        return body, conv.toc_tokens

    def link(self, url, base, image=False):
        if re.match(r"^[a-z]+:", url) or url.startswith("#") or url.startswith("//"):
            return url
        path, _, frag = url.partition("#")
        frag = "#" + frag if frag else ""
        target = os.path.normpath(base / path).replace("\\", "/")
        if target.startswith(".."):
            return url
        if target in SLUG_OF and not image:
            return f"{SLUG_OF[target]}.html{frag}"
        if target == "README.md":
            return f"{GITHUB}{frag or '#readme'}"
        full = REPO / target
        if image and full.is_file():
            dest = self.out / "repo" / target
            if target not in self.copied:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(full, dest)
                self.copied.add(target)
            return f"../repo/{target}"
        kind = "tree" if full.is_dir() else "blob"
        return f"{GITHUB}/{kind}/main/{target}{frag}"

    # ---- documentation ----

    def docs(self):
        flat = list(doc_pages())
        for i, (group, slug, src, title, summary) in enumerate(flat):
            text = (REPO / src).read_text(encoding="utf-8")
            body, toc = self.md(text, src)
            body = re.sub(r'(<h1[^>]*>.*?)<a class="anchor"[^>]*>#</a>(</h1>)', r"\1\2", body, flags=re.S)
            h1 = re.search(r"<h1[^>]*>(.*?)</h1>", body, re.S)
            page_title = re.sub(r"<[^>]+>", "", h1.group(1)).strip() if h1 else title
            prev = flat[i - 1] if i > 0 else None
            nxt = flat[i + 1] if i + 1 < len(flat) else None
            pager = '<nav class="pager" aria-label="Pages">'
            if prev:
                pager += f'<a href="{prev[1]}.html"><span>Previous</span>{esc(prev[3])}</a>'
            if nxt:
                pager += f'<a class="next" href="{nxt[1]}.html"><span>Next</span>{esc(nxt[3])}</a>'
            pager += "</nav>"
            toc_html = ""
            items = []
            for t in toc:
                if t["level"] == 1:
                    for c in t["children"]:
                        items.append(c)
                else:
                    items.append(t)
            if len(items) > 1:
                lis = []
                for t in items:
                    lis.append(f'<li><a href="#{t["id"]}">{esc(html.unescape(t["name"]))}</a></li>')
                    for c in t["children"]:
                        lis.append(f'<li class="h3"><a href="#{c["id"]}">{esc(html.unescape(c["name"]))}</a></li>')
                toc_html = f'<nav class="toc" aria-label="On this page"><span class="label">On this page</span><ul>{"".join(lis)}</ul></nav>'
            main = f"""<div class="docs">
{self.docs_nav(slug)}
<main id="main" class="doc">
<button class="docs-menu" type="button" aria-expanded="false" onclick="const n=document.querySelector('.docs-nav');this.setAttribute('aria-expanded',n.classList.toggle('open'))">All pages</button>
<div class="crumb"><a href="./">Docs</a> / {esc(group)}</div>
{body}
<p class="source-link">This page is <a href="{GITHUB}/blob/main/{src}">{src}</a> in the repository.</p>
{pager}
</main>
{toc_html}
</div>"""
            self.page(f"docs/{slug}.html", f"{page_title} · Lychee", main, root="../", nav="docs", scripts=["docs.js"], description=summary.replace("`", ""))

        groups = []
        for group, pages in DOCS:
            lis = "".join(f'<li><a href="{s}.html">{esc(t)}</a><p>{self.inline(summary)}</p></li>' for s, _, t, summary in pages)
            groups.append(f'<h2 id="{slugify(group)}">{esc(group)}</h2><ul class="docs-index">{lis}</ul>')
        main = f"""<div class="docs">
{self.docs_nav(None)}
<main id="main" class="doc">
<button class="docs-menu" type="button" aria-expanded="false" onclick="const n=document.querySelector('.docs-nav');this.setAttribute('aria-expanded',n.classList.toggle('open'))">All pages</button>
<h1>Documentation</h1>
<p>Start with the <a href="spec.html">specification</a>: it is short enough to read in ten minutes, and it is the same text a model gets from <code>lychee spec</code>. The <a href="reference.html">reference</a> has the details. Everything here is a file of the repository, so it changes with the compiler.</p>
{"".join(groups)}
</main>
</div>"""
        self.page("docs/index.html", "Documentation · Lychee", main, root="../", nav="docs", scripts=["docs.js"])

    def inline(self, text):
        return re.sub(r"`([^`]+)`", lambda m: f"<code>{esc(m.group(1))}</code>", esc(text))

    def docs_nav(self, current):
        parts = []
        for group, pages in DOCS:
            lis = []
            for slug, _, title, _ in pages:
                cur = ' aria-current="page"' if slug == MENU.get(current) else ""
                lis.append(f'<li><a href="{slug}.html"{cur}>{esc(title)}</a></li>')
            parts.append(f"<h2>{esc(group)}</h2><ul>{''.join(lis)}</ul>")
        return f'<nav class="docs-nav" aria-label="Documentation">{"".join(parts)}</nav>'

    # ---- playground ----

    def examples(self):
        out = []
        for f in sorted((SITE / "examples").glob("*.lych")):
            ex_id = re.sub(r"^\d+-", "", f.stem)
            out.append({"id": ex_id, "title": EXAMPLES.get(ex_id, ex_id), "code": f.read_text(encoding="utf-8"), "stdin": EXAMPLE_STDIN.get(ex_id, "")})
        return out

    def playground(self):
        data = json.dumps(self.examples()).replace("</", "<\\/")
        body = f"""<div class="tools" role="toolbar" aria-label="Playground">
<label class="label" for="example">Example</label>
<select id="example"><option value="">Your code</option></select>
<span class="sep"></span>
<button id="run" class="primary" aria-keyshortcuts="Control+Enter">Run <span class="k" aria-hidden="true">Ctrl+Enter</span></button>
<button id="check">Check</button>
<button id="test">Test</button>
<button id="stop" hidden>Stop</button>
<span class="sep"></span>
<button id="stdin-toggle" aria-expanded="false" aria-controls="stdin">stdin</button>
<button id="share">Share</button>
<span id="shared" hidden></span>
<span class="right"><a href="../docs/playground.html">Runs in your browser: no network, no processes</a></span>
</div>
<main id="main" class="panes">
<div id="editor"></div>
<div class="side">
<div class="stdin-box"><label class="label" for="stdin">Standard input</label><textarea id="stdin" spellcheck="false" placeholder="Text the program reads with read_line()"></textarea></div>
<div class="side-head"><span class="label">Output</span><span class="hint">Tab indents · Esc leaves the editor</span></div>
<pre id="output" class="output" aria-live="polite" data-empty="Run the program to see what it prints. The first run loads the compiler (about {self.compiler_size} KB)."></pre>
</div>
</main>
<script type="application/json" id="examples">{data}</script>"""
        self.page("play/index.html", "Playground · Lychee", body, root="../", nav="playground", body_class="play", scripts=["play.js"],
                  description="Write and run Lychee in the browser: the real compiler, built for WebAssembly.")

    # ---- home ----

    def diagnostics(self):
        if not self.lychee or not Path(self.lychee).exists():
            print("note: no lychee executable; the home page is built without the diagnostics", file=sys.stderr)
            return None
        items = []
        with tempfile.TemporaryDirectory() as d:
            for title, code in MISTAKES:
                p = Path(d) / "main.lych"
                p.write_text(code, encoding="utf-8", newline="\n")
                r = subprocess.run([self.lychee, "check", "main.lych"], cwd=d, capture_output=True, text=True)
                said = (r.stdout + r.stderr).strip()
                if r.returncode == 0:
                    raise SystemExit(f"the mistake '{title}' compiles: change the snippet")
                lines = []
                for line in said.splitlines():
                    msg, _, fix = line.partition(" | fix: ")
                    lines.append(esc(msg) + (f'\n<span class="fix">fix: {esc(fix)}</span>' if fix else ""))
                items.append(f"""<div class="mistake"><h3>{esc(title)}</h3>
<pre><code class="language-lychee">{esc(code.rstrip())}</code></pre>
<pre class="said plain"><code>{"<br>".join(lines)}</code></pre></div>""")
        return "".join(items)

    def scoreboard(self):
        readme = (REPO / "docs/MEASUREMENTS.md").read_text(encoding="utf-8")
        start = readme.index("## Scoreboard")
        end = readme.index("**Speed against more languages.**", start)
        part = readme[start:end]
        table = part[part.index("| Measure"):]
        table, _, after = table.partition("\n\n")
        body, _ = self.md(table, "docs/MEASUREMENTS.md")
        # Rows that only name a group, like "| **Speed** | | | | |", become headings of the table.
        body = re.sub(r"<tr>\s*<td><strong>(.*?)</strong></td>(\s*<td></td>)+\s*</tr>", lambda m: f'<tr class="group"><td colspan="5">{m.group(1)}</td></tr>', body, flags=re.S)
        body = body.replace("<strong>goal not met</strong>", '<strong class="miss">goal not met</strong>')
        body = re.sub(r"<strong>(behind[^<]*)</strong>", r'<strong class="miss">\1</strong>', body)
        body = body.replace("<table>", '<table class="board">')
        note, _ = self.md(after.strip(), "docs/MEASUREMENTS.md")

        def from_home(m):
            url = m.group(1)
            return m.group(0) if re.match(r"[a-z]+:", url) else f'href="docs/{"measurements.html" if url.startswith("#") else ""}{url}"'

        return tuple(re.sub(r'href="([^"]*)"', from_home, x) for x in (body, note))

    def home(self):
        diags = self.diagnostics()
        board, board_note = self.scoreboard()
        sample = HOME_SAMPLE.replace("</", "<\\/")
        mistakes = ""
        if diags:
            mistakes = f"""<section class="section"><div class="wrap">
<h2>The compiler answers with the change to make</h2>
<p class="lede">A model writing Lychee for the first time brings habits from Python, JavaScript and Go. Each mistake gets a message with a <code>fix:</code> that says exactly what to write instead, and <code style="white-space:nowrap">lychee check --json</code> gives the same as text edits. These four are printed by the compiler when this page is built.</p>
<div class="mistakes">{diags}</div>
</div></section>"""
        body = f"""<main id="main">
<div class="wrap intro">
<div>
<h1>A small compiled language for code that <em>AI agents</em> write.</h1>
<p>A model that has never seen Lychee can read one short specification and write working programs. When it gets something wrong, the compiler says what to change, in a form the model can apply.</p>
<p>The compiler turns <code>.lych</code> files into native Windows or Linux executables <strong>by itself</strong>: no LLVM, no C compiler, no linker, no C runtime. A web application with an HTTP server and file storage builds in about 50 ms into a 59 KB executable.</p>
<div class="install">
<div class="tabs" role="tablist">
<button role="tab" aria-selected="true" aria-controls="i-win" id="t-win">Windows</button>
<button role="tab" aria-selected="false" aria-controls="i-lin" id="t-lin">Linux</button>
</div>
<pre class="copy plain" id="i-win" role="tabpanel" aria-labelledby="t-win"><code>irm https://raw.githubusercontent.com/martindevbr/lychee/main/install.ps1 | iex</code></pre>
<pre class="copy plain" id="i-lin" role="tabpanel" aria-labelledby="t-lin" hidden><code>curl -fsSL https://raw.githubusercontent.com/martindevbr/lychee/main/install.sh | sh</code></pre>
<p class="after">x86-64 only. Then <code>lychee new site mysite</code>, <code>lychee run main.lych</code>.</p>
</div>
<div class="links">
<a class="button primary" href="play/">Open the playground</a>
<a class="button" href="docs/spec.html">Read the specification</a>
<a class="button" href="{GITHUB}">Source</a>
</div>
</div>
<div class="sample" data-sample>
<div class="sample-head"><span class="label">main.lych</span><a class="button open" href="play/">Open in playground</a><button class="run primary">Run</button></div>
<div class="sample-editor"></div>
<pre class="output sample-out" hidden aria-live="polite"></pre>
<script type="text/plain">
{sample}</script>
</div>
</div>
{mistakes}
<section class="section" id="scoreboard"><div class="wrap">
<h2>Scoreboard</h2>
<p class="lede">Where version {self.version} stands against other languages. Every number is measured with programs in the repository; the <a href="docs/measurements.html">measurements</a> explain each one and its limits. The project's own goals that are <strong class="miss">not met</strong> are marked, and most of them are.</p>
<div class="board-wrap">{board}</div>
<div class="note-small">{board_note}</div>
</div></section>
<section class="section"><div class="wrap">
<h2>What is in it</h2>
<dl class="facts">
<div><dt>Errors are values</dt><dd>A function that can fail says so with <code>!</code>; every call handles it with <code>?</code>, <code>or</code> or <code>catch</code>. No exceptions, no null.</dd></div>
<div><dt>Memory without a collector</dt><dd>Reference counts inserted by the compiler, checked indexes, no pointers. <code>lychee test</code> reports any object a test leaked.</dd></div>
<div><dt>Threads that share nothing</dt><dd>Values cross threads as copies, so there are no data races. Channels, and an HTTP server with one worker per processor.</dd></div>
<div><dt>A standard library in Lychee</dt><dd>HTTP and HTTPS, JSON into typed structs, a crash-safe database, templates that escape for their place in the HTML, regex, CSV, crypto.</dd></div>
<div><dt>Runtime errors with a trace</dt><dd>Overflow, bounds, a missing map key or a stack overflow stop the program with the line and the calls that led there.</dd></div>
<div><dt>Tools for the loop</dt><dd>Test blocks beside the code, diagnostics as JSON with edits, a language server, <code>lychee summary</code> for the public signatures of a module.</dd></div>
</dl>
</div></section>
<section class="section"><div class="wrap">
<h2>How the compiler works</h2>
<p class="lede">Written in Lychee, with no dependencies: it builds itself.</p>
<dl class="pipeline">
<dt>lexer.lych</dt><dd>Text to tokens; a newline ends a statement.</dd>
<dt>parser.lych</dt><dd>Tokens to a syntax tree. Recognizes syntax from other languages and suggests the Lychee form.</dd>
<dt>check.lych</dt><dd>Names and types. Lowers interpolation, string operators and builtins to calls.</dd>
<dt>lower.lych</dt><dd>Typed tree to an intermediate form with explicit reference counting.</dd>
<dt>opt.lych</dt><dd>Constants and copies, dead code, inlining, strength reduction, redundant counts removed.</dd>
<dt>regalloc.lych</dt><dd>Linear scan register allocation.</dd>
<dt>x64.lych</dt><dd>x86-64 machine code, written into a PE or ELF file directly.</dd>
<dt>wasm.lych</dt><dd>Or WebAssembly for browsers. The playground runs this compiler, compiled by itself.</dd>
</dl>
</div></section>
<section class="section"><div class="wrap">
<h2>Limits you should know</h2>
<p class="lede">Lychee {self.version} is an early base. The full list is in the <a href="docs/limits.html">limits</a> and the <a href="docs/roadmap.html">roadmap</a>.</p>
<ul class="limits">
<li><strong>x86-64 only</strong>, Windows and Linux. No macOS or ARM yet.</li>
<li><strong>Cycles are not freed.</strong> Link values that refer to each other by an index into a list.</li>
<li><strong>Not faster than Rust in general</strong>: ahead on allocation, text and the HTTP server, behind on arithmetic-heavy code.</li>
<li><strong>More expensive than Python for a small model</strong>: a whole session costs 1.5 to 2 times as much, because the language is new to it.</li>
<li><strong>One value per return and per assignment.</strong> No tuples, no big integers.</li>
<li><strong>The HTTP server has no TLS.</strong> Put Caddy or nginx in front of a public site.</li>
</ul>
</div></section>
</main>
{self.footer("")}
<script>
for (const b of document.querySelectorAll('.install [role="tab"]')) b.onclick = () => {{
  for (const o of document.querySelectorAll('.install [role="tab"]')) {{
    o.setAttribute("aria-selected", o === b);
    document.getElementById(o.getAttribute("aria-controls")).hidden = o !== b;
  }}
}};
</script>"""
        self.page("index.html", "Lychee: a small compiled language for code that AI agents write", body, root="", nav="home", scripts=["play.js", "docs.js"])

    def not_found(self):
        body = """<main id="main" class="wrap" style="padding-block:4rem"><h1>Not here</h1><p>No page has this address. Try the <a href="/lychee/">home page</a>, the <a href="/lychee/docs/">documentation</a> or the <a href="/lychee/play/">playground</a>.</p></main>"""
        self.page("404.html", "Not found · Lychee", body, root="/lychee/", nav="")

    def build_compiler(self):
        """The compiler of the playground: lychee builds lyc, which builds it for WebAssembly."""
        # As `lychee build --target wasm` writes it for a program with threads.
        loader = b"".join((REPO / "std" / f).read_bytes() for f in ("os_wasm_threads.js", "os_wasm.js"))
        (self.out / "static" / "loader.js").write_bytes(loader)
        self.compiler_size = 0
        if not self.lychee or not Path(self.lychee).exists():
            print("note: no lychee executable; the playground will not run", file=sys.stderr)
            return
        with tempfile.TemporaryDirectory() as d:
            lyc, wasm = Path(d) / ("lyc.exe" if os.name == "nt" else "lyc"), Path(d) / "compiler.wasm"
            for cmd in ([str(Path(self.lychee).resolve()), "build", "compiler/lyc.lych", "-o", str(lyc)], [str(lyc), "build", "--target", "wasm", "compiler/playground.lych", "-o", str(wasm)]):
                r = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace")
                if r.returncode:
                    raise SystemExit(f"the compiler of the playground does not build:\n{r.stdout}{r.stderr}")
            data = wasm.read_bytes()
        (self.out / "static" / "compiler.wasm").write_bytes(data)
        # What a visitor downloads: the server compresses it.
        self.compiler_size = round(len(gzip.compress(data)) // 1000, -1)

    def run(self):
        if self.out.exists():
            shutil.rmtree(self.out)
        (self.out / "static").mkdir(parents=True)
        for f in (SITE / "static").iterdir():
            shutil.copyfile(f, self.out / "static" / f.name)
        self.build_compiler()
        (self.out / "img").mkdir()
        for f in ("favicon.ico", "favicon.svg", "lockup-light.svg", "lockup-dark.svg", "social.png"):
            shutil.copyfile(REPO / "assets" / f, self.out / "img" / f)
        (self.out / ".nojekyll").write_text("")
        self.home()
        self.playground()
        self.docs()
        self.not_found()
        n = sum(1 for _ in self.out.rglob("*.html"))
        print(f"built {n} pages into {self.out}")


def main():
    exe = "lychee.exe" if os.name == "nt" else "lychee"
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(REPO / "_site"))
    ap.add_argument("--lychee", default=str(REPO / "target/release" / exe))
    # Before 0.15 the path of an interpreter; not used any more.
    ap.add_argument("--wasm", help=argparse.SUPPRESS)
    a = ap.parse_args()
    Builder(a.out, a.lychee).run()


if __name__ == "__main__":
    main()
