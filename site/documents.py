"""The documentation: Markdown files of the repository as pages, with the menu, the contents of
each page and the index of the search."""

import base64
import html
import json
import os
import re
import shutil
import subprocess
import tempfile
import zlib
from pathlib import Path

import markdown

from contents import DOCS, REPO
from highlight import highlight, looks_like_lychee

GITHUB = "https://github.com/martindevbr/lychee"

# Documents whose sections are files of a directory: each file is a page too, shown in the
# menu below its document.
PARTS = {
    "docs/MODULES.md": "docs/modules",
    "docs/MEASUREMENTS.md": "docs/measurements",
    "docs/RESEARCH.md": "docs/research",
    "TODO.md": "docs/todo",
}


def esc(s):
    return html.escape(s, quote=True)


def plain(markup):
    """The text of a piece of HTML."""
    return html.unescape(re.sub(r"<[^>]+>", "", markup))


def slugify(value, separator="-"):
    # GitHub's anchors: lower case, punctuation dropped, spaces to dashes.
    value = plain(value).strip().lower()
    value = re.sub(r"[^\w\- ]", "", value)
    return value.replace(" ", separator)


def inline(text):
    return re.sub(r"`([^`]+)`", lambda m: f"<code>{esc(m.group(1))}</code>", esc(text))


def play_link(root, code):
    """A link that opens the playground with this program (static/lychee.js reads it)."""
    packer = zlib.compressobj(9, zlib.DEFLATED, -15)
    data = packer.compress(code.encode()) + packer.flush()
    return f"{root}play/#code=z{base64.urlsafe_b64encode(data).decode().rstrip('=')}"


class Page:
    """One file of the documentation."""

    def __init__(self, slug, src, title, summary, parent=None):
        self.slug, self.src, self.title, self.summary, self.parent = slug, src, title, summary, parent


def all_pages():
    for _, pages in DOCS:
        for slug, src, title, summary in pages:
            doc = Page(slug, src, title, summary)
            yield doc
            for part in sorted((REPO / PARTS[src]).glob("*.md")) if src in PARTS else []:
                heading = part.read_text(encoding="utf-8").split("\n", 1)[0].lstrip("# ")
                yield Page(f"{slug}-{part.stem}", part.relative_to(REPO).as_posix(), heading, f"{title}: {heading}.", doc)


PAGES = list(all_pages())
SLUG_OF = {p.src: p.slug for p in PAGES}


class Documents:
    def __init__(self, site):
        self.site = site
        self.copied = set()
        self.sections = []

    # ---- markdown ----

    def markdown(self, text, src):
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
        body = re.sub(r"<pre><code(?: class=\"language-(\w+)\")?>(.*?)</code></pre>", self.code, body, flags=re.S)
        # A row that only names a group, like "| **Speed** | | | |", takes the whole width.
        body = re.sub(r"<tr>\s*<td>((?:(?!</td>).)+)</td>((?:\s*<td></td>){2,})\s*</tr>",
                      lambda m: f'<tr class="group"><td colspan="{m.group(2).count("<td>") + 1}">{m.group(1)}</td></tr>', body)
        body = body.replace("<table>", '<div class="table"><table>').replace("</table>", "</table></div>")
        return body, conv.toc_tokens

    def code(self, m):
        lang, text = m.group(1), html.unescape(m.group(2)).rstrip("\n")
        if lang != "lychee" and (lang or not looks_like_lychee(text)):
            return f"<pre><code>{html.escape(text, quote=False)}</code></pre>"
        link = ""
        if self.runs_in_browser(text):
            link = f'<a class="try" href="{play_link("../", text + chr(10))}">Open in the playground</a>'
        return f"<div class=\"program\"><pre><code>{highlight(text)}</code></pre>{link}</div>"

    def runs_in_browser(self, text):
        """Whether a piece of code is a whole program without what a browser does not have."""
        if not re.search(r"^fn main\(\)", text, re.M) or re.search(r"std/(http|web|ws|js|chip)\b|\bextern\b|\b(run|start|run_input)\(", text):
            return False
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "main.lych").write_text(text + "\n", encoding="utf-8", newline="\n")
            return subprocess.run([self.site.lychee, "check", "main.lych"], cwd=d, capture_output=True).returncode == 0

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
            dest = self.site.out / "repo" / target
            if target not in self.copied:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(full, dest)
                self.copied.add(target)
            return f"../repo/{target}"
        kind = "tree" if full.is_dir() else "blob"
        return f"{GITHUB}/{kind}/main/{target}{frag}"

    # ---- pages ----

    def build(self):
        for i, page in enumerate(PAGES):
            self.page(page, PAGES[i - 1] if i else None, PAGES[i + 1] if i + 1 < len(PAGES) else None)
        self.index()
        self.write_search()

    def page(self, page, before, after):
        text = (REPO / page.src).read_text(encoding="utf-8")
        body, toc = self.markdown(text, page.src)
        body = re.sub(r'(<h1[^>]*>.*?)<a class="anchor"[^>]*>#</a>(</h1>)', r"\1\2", body, flags=re.S)
        h1 = re.search(r"<h1[^>]*>(.*?)</h1>", body, re.S)
        title = plain(h1.group(1)).strip() if h1 else page.title
        self.collect(page, title, body)
        contents = self.contents(toc)
        parent = f'<p class="parent"><a href="{page.parent.slug}.html">{esc(page.parent.title)}</a></p>\n' if page.parent else ""
        pager = "".join(
            f'<a class="{cls}" rel="{cls}" href="{p.slug}.html"><span>{word}</span> {esc(p.title)}</a>'
            for p, cls, word in ((before, "prev", "Previous"), (after, "next", "Next")) if p
        )
        main = f"""{self.shelf(page.title, contents)}
<div class="docs">
{self.menu(page)}
<main id="main" class="doc">
{parent}{body}
<nav class="pager" aria-label="Next and previous page">{pager}</nav>
<p class="source">Written in <a href="{GITHUB}/blob/main/{page.src}">{page.src}</a></p>
</main>
{contents}
</div>"""
        self.site.page(f"docs/{page.slug}.html", f"{title} · Lychee", main, root="../", nav="docs", sheets=["docs.css"], scripts=["docs.js"], body_class="docs-page",
                       description=page.summary.replace("`", ""))

    def shelf(self, title, contents):
        """The bar of narrow screens, which opens the menu and the contents of the page."""
        toc = '<button type="button" popovertarget="toc">On this page</button>' if contents else ""
        return f'<div class="shelf{"" if contents else " bare"}"><button type="button" class="open-menu" popovertarget="menu"><span class="visually-hidden">All pages, now: </span>{esc(title)}</button>{toc}</div>'

    def contents(self, toc):
        items = []
        for t in toc:
            items += t["children"] if t["level"] == 1 else [t]
        if len(items) < 2:
            return ""

        def entry(t):
            link = f'<a href="#{t["id"]}">{esc(html.unescape(plain(t["name"])))}</a>'
            below = "".join(f"<li>{entry(c)}</li>" for c in t["children"])
            return link + (f"<ul>{below}</ul>" if below else "")

        return f'<nav class="toc" id="toc" popover aria-labelledby="toc-title"><h2 id="toc-title">On this page</h2><ul>{"".join(f"<li>{entry(t)}</li>" for t in items)}</ul></nav>'

    def menu(self, current):
        """All documents, with only the group of the current page open, and the parts of a
        document only where the reader is in it."""
        doc = (current.parent or current) if current else None
        groups = []

        def here(slug):
            return ' aria-current="page"' if current and slug == current.slug else ""

        for name, pages in DOCS:
            items = []
            for slug, src, title, _ in pages:
                parts = ""
                if doc and doc.src == src and src in PARTS:
                    parts = "".join(f'<li><a href="{p.slug}.html"{here(p.slug)}>{esc(p.title)}</a></li>'
                                    for p in PAGES if p.parent and p.parent.src == src)
                    parts = f"<ul>{parts}</ul>"
                items.append(f'<li><a href="{slug}.html"{here(slug)}>{esc(title)}</a>{parts}</li>')
            is_open = " open" if not doc or any(src == doc.src for _, src, _, _ in pages) else ""
            groups.append(f"<details{is_open}><summary>{esc(name)}</summary><ul>{''.join(items)}</ul></details>")
        return f'<nav class="menu" id="menu" popover aria-label="Documentation">{"".join(groups)}</nav>'

    def index(self):
        groups = []
        for name, pages in DOCS:
            rows = "".join(f'<li><a href="{slug}.html">{esc(title)}</a> <span>{inline(summary)}</span></li>' for slug, _, title, summary in pages)
            groups.append(f'<section><h2 id="{slugify(name)}">{esc(name)}</h2><ul>{rows}</ul></section>')
        main = f"""<main id="main" class="library">
<h1>Documentation</h1>
<p class="lead">To write Lychee, read the <a href="tour.html">tour</a> and then the <a href="spec.html">specification</a>, the same text that a model gets from <code>lychee spec</code>. The <a href="reference.html">reference</a> has every rule with examples, and the <a href="tutorial.html">tutorial</a> builds a whole website.</p>
{"".join(groups)}
</main>"""
        self.site.page("docs/index.html", "Documentation · Lychee", main, root="../", nav="docs", sheets=["docs.css"])

    # ---- search ----

    def collect(self, page, title, body):
        """Keeps the text of each section of a page for the index."""
        for k, piece in enumerate(re.split(r"(?=<h[23] )", body)):
            head = re.match(r'<h[23] id="([^"]*)">(.*?)<a class="anchor"', piece, re.S)
            if k and not head:
                continue
            anchor, heading = (html.unescape(head.group(1)), plain(head.group(2)).strip()) if head else ("", "")
            text = re.sub(r"^<h[23].*?</h[23]>", "", piece, flags=re.S) if head else re.sub(r"<h1.*?</h1>", "", piece, flags=re.S)
            text = re.sub(r"\s+", " ", plain(re.sub(r"</(?:p|li|td|th|pre|h\d)>|<a class=\"(?:try|anchor)\".*?</a>", " ", text, flags=re.S))).strip()
            if head or text:
                self.sections.append((page, title, anchor, heading, text))

    def write_search(self):
        """search.json: the pages, the sections with the start of their text, and for each word
        the sections that have it, as steps from one to the next. static/search.js reads it at the first search."""
        pages, sections, words = [], [], {}
        number = {}
        for page, title, anchor, heading, text in self.sections:
            if page.slug not in number:
                number[page.slug] = len(pages)
                pages.append([page.slug, title])
            start = text[:110].rsplit(" ", 1)[0] if len(text) > 110 else text
            sections.append([number[page.slug], anchor if anchor != slugify(heading) else 0, heading, start])
            for w in re.findall(r"[a-z0-9_]{2,24}", f"{heading} {text}".lower()):
                # A name such as json_decode is found by its parts too.
                for part in {w, *(p for p in w.split("_") if len(p) > 1)}:
                    of = words.setdefault(part, {})
                    of[len(sections) - 1] = of.get(len(sections) - 1, 0) + 1
        packed = {}
        for w in sorted(words):
            if re.fullmatch(r"[0-9_]+", w) or len(words[w]) > len(sections) / 3:
                continue
            at, steps = 0, []
            for s in sorted(words[w]):
                # A dot marks the sections that say the word often.
                steps.append(f"{s - at}." if words[w][s] > 2 else str(s - at))
                at = s
            packed[w] = " ".join(steps)
        data = {"pages": pages, "sections": sections, "words": " ".join(packed), "in": list(packed.values())}
        (self.site.out / "static" / "search.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")
