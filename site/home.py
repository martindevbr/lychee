"""The home page. Every program on it is a file of site/home/, and what the page says about a
program (errors, edits, output, size) comes from the compiler while the page is built."""

import importlib.util
import json
import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from contents import REPO
from documents import GITHUB, esc, play_link
from highlight import highlight

HOME = REPO / "site" / "home"


def source(name):
    return (HOME / name).read_text(encoding="utf-8")


class Compiler:
    """Runs the compiler on copies of the programs of site/home/."""

    def __init__(self, exe, work):
        self.exe, self.work = exe, Path(work)
        shutil.copytree(HOME, self.work, dirs_exist_ok=True)

    def call(self, *args, code=0):
        r = subprocess.run([self.exe, *args], cwd=self.work, capture_output=True, text=True, encoding="utf-8")
        if r.returncode != code:
            raise SystemExit(f"lychee {' '.join(args)} on the home page:\n{r.stdout}{r.stderr}")
        return r

    def output(self, name):
        return self.call("run", name).stdout.rstrip()

    def corrected(self, name):
        """The program with the compiler's own edits marked in it, and what it prints after them."""
        said = [json.loads(x) for x in self.call("check", "--json", name, code=1).stderr.splitlines() if x.startswith("{")]
        lines = source(name).rstrip("\n").split("\n")
        rows, fixed = [], []
        for number, line in enumerate(lines, 1):
            here = [d for d in said if d["line"] == number]
            at, marked, clean = 0, "", ""
            for edit in sorted((e for d in here for e in d["edits"]), key=lambda e: e["col"]):
                a, b = edit["col"] - 1, edit["end_col"] - 1
                marked += esc(line[at:a]) + (f"<del>{esc(line[a:b])}</del>" if b > a else "") + f"<ins>{esc(edit['text'])}</ins>"
                clean += line[at:a] + edit["text"]
                at = b
            fixed.append(clean + line[at:])
            code = marked + esc(line[at:]) if here else highlight(line)
            notes = "".join(f'<span class="note">{esc(d["message"][0].upper() + d["message"][1:])}: {self.first_fix(d["fix"])}</span>' for d in here)
            depth = len(line) - len(line.lstrip("\t"))
            rows.append(f'<div class="line{" wrong" if here else ""}"{f' style="--in:{depth}"' if depth else ""}><code>{code.lstrip(chr(9)) or " "}</code>{notes}</div>')
        (self.work / name).write_text("\n".join(fixed) + "\n", encoding="utf-8", newline="\n")
        return "".join(rows), len(said), self.output(name)

    @staticmethod
    def first_fix(text):
        # The first of several remedies; the page shows the edit that goes with it.
        text = text.split(", ")[0]
        text += "" if text.endswith("?") else "."
        return re.sub(r"`([^`]+)`", r"<code>\1</code>", esc(text))


def chart():
    """The rows of docs/charts/summary.svg as a table with bars, and the count of each verdict."""
    spec = importlib.util.spec_from_file_location("make_charts", REPO / "docs" / "charts" / "make_charts.py")
    charts = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(charts)
    counts = json.loads((REPO / "docs/tokens/counts.json").read_text(encoding="utf-8"))
    measured = json.loads((REPO / "docs/charts/measured.json").read_text(encoding="utf-8"))
    tally = {"ahead": 0, "level": 0, "behind": 0}
    out = []
    for title, rows in charts.summary_rows(charts.load("windows.json"), charts.load("linux.json"), counts, measured):
        cells = []
        for name, against, ratio, up, down in rows:
            v = charts.verdict(ratio)
            tally[v] += 1
            factor = max(ratio, 1 / ratio)
            said = "level" if v == "level" else f"{charts.times(factor).replace('x', '×')} {up if ratio > 1 else down}"
            width = min(math.log10(factor), 1) * 100
            cells.append(f'<tr class="{v}"><th scope="row">{esc(name)}<small>{esc(against)}</small></th><td class="against">{esc(against)}</td>'
                         f'<td class="scale" aria-hidden="true"><i style="width:{width / 2:.1f}%"></i></td><td class="said">{said}</td></tr>')
        out.append(f'<tbody><tr class="group"><th colspan="4" scope="rowgroup">{esc(title)}</th></tr>{"".join(cells)}</tbody>')
    return "".join(out), tally


def runnable(name, label, before):
    """A program with a Run button. Without JavaScript it is the program and what it printed."""
    code = source(name)
    return f"""<div class="runner" data-program>
<div class="runner-head"><span>{label}</span><a class="open" href="{play_link("", code)}">Open in the playground</a><button type="button" class="run">Run</button></div>
<div class="runner-code"><pre><code>{highlight(code.rstrip())}</code></pre></div>
<pre class="output" role="status" aria-label="Output"><span class="recorded">{esc(before)}</span></pre>
</div>"""


# The torn edge of the mark (assets/README.md): two uneven scoops that meet in one flap, left of
# the middle. One unit is 1/1240 of the width of the content, and the middle is at x = 1300.
TEAR = "M0 0H2600V452C2420 372 2230 318 2000 318C1530 318 1236 372 1187 962C1112 838 980 776 806 776C520 776 250 842 0 930Z"


# The same edge below the text on narrow screens.
TEAR_SMALL = "M0 0H1000V34C900 22 800 16 690 16C520 16 420 40 392 100C340 58 250 38 150 38C90 38 40 46 0 58Z"


def tear(name, box, path):
    return f'<svg class="tear {name}" viewBox="0 0 {box}" preserveAspectRatio="none" aria-hidden="true"><path d="{path}"/></svg>'


def build(site):
    with tempfile.TemporaryDirectory() as d:
        lychee = Compiler(site.lychee, d)
        marked, mistakes, bill = lychee.corrected("mistakes.lych")
        lychee.call("check", "threads.lych")
        hero, shop = lychee.output("hero.lych"), lychee.output("shop/main.lych")
        exe = Path(d) / "guestbook.exe"
        lychee.call("build", "guestbook.lych", "-o", str(exe))
        size = round(exe.stat().st_size / 1000)
    guestbook = source("guestbook.lych").rstrip()
    board, tally = chart()
    numbers = ["no", "one", "two", "three", "four", "five", "six"]

    body = f"""<main id="main">
<section class="hero">
{tear("wide", "2600 1000", TEAR)}
<div class="wrap">
<h1>A language for AI agents to&nbsp;write</h1>
<div class="hero-text">
{tear("small", "1000 100", TEAR_SMALL)}
<p>Lychee is a small compiled language. A model that has never seen it reads a specification of about 2,600 tokens and writes working programs. For each mistake, the compiler names the change to make.</p>
<p>It is for people who let a coding agent build their tools and servers, and want one small executable at the end.</p>
<p class="actions"><a class="button" href="#install">Install</a> <a href="docs/tour.html">Tour of the language</a></p>
</div>
{runnable("hero.lych", "inventory.lych", hero)}
</div>
</section>

<section class="wrap proof">
<h2>The compiler corrects the program</h2>
<div class="prose">
<p>A model writes Lychee with habits from Python, Go and JavaScript. Many of those forms are accepted. For the others, the error says what to write, and <code>lychee check --json</code> gives the edit itself, ready to apply.</p>
<p>Here is a program with {numbers[mistakes]} mistakes. The marks in red are the compiler’s own edits.</p>
</div>
<div class="proof-sheet">{marked}</div>
<pre class="terminal"><code><b>lychee run bill.lych</b>
{esc(bill)}</code></pre>
</section>

<section class="wrap split">
<div>
<h2>A whole website in {len(guestbook.splitlines())} lines</h2>
<p>This guestbook has a page, a form and a database. What the program does not mention is there too: <code>std/web</code> puts a token in the form and refuses a post without it, the template escapes what visitors write, and the database survives a crash.</p>
<p><code>lychee build</code> makes one executable of {size}&nbsp;KB with all of it inside. There is nothing to install beside it.</p>
<p><a href="docs/tutorial.html">Tutorial: a shared shopping list</a><br><a href="docs/modules-web.html">std/web</a></p>
</div>
<div class="program tall"><pre><code>{highlight(guestbook)}</code></pre></div>
</section>

<section class="wrap split flip">
<div>
<h2>Threads that share nothing</h2>
<p>A value sent to another thread arrives as a copy, so two threads can never write to the same memory, and there are no data races to look for.</p>
<p>In this page each thread is a worker of your browser. Run the program and compare the times.</p>
</div>
{runnable("threads.lych", "primes.lych", "Run it to see the times of your machine.")}
</section>

<section class="wrap packages">
<h2>A directory is a package</h2>
<p>The files of a directory see each other’s names, and other files reach them through its name. There is no package line and no list of exports; a name that starts with <code>_</code> stays inside.</p>
<div class="files">
<figure><figcaption>stock/item.lych</figcaption><pre><code>{highlight(source("shop/stock/item.lych").rstrip())}</code></pre></figure>
<figure><figcaption>stock/take.lych</figcaption><pre><code>{highlight(source("shop/stock/take.lych").rstrip())}</code></pre></figure>
<figure class="main"><figcaption>main.lych</figcaption><pre><code>{highlight(source("shop/main.lych").rstrip())}</code></pre>
<pre class="terminal"><code><b>lychee run main.lych</b>
{esc(shop)}</code></pre></figure>
</div>
<p>A package can also be a git repository. <code>lychee add github.com/user/repo@v1.2.0</code> pins its commit and its hash, and a build never uses the network. <a href="docs/reference.html#packages-from-git">Packages from git</a></p>
</section>

<section class="wrap board" id="scoreboard">
<h2>Ahead in {tally["ahead"]}, level in {tally["level"]}, behind in {tally["behind"]}</h2>
<div class="prose">
<p>Each row sets Lychee against the best other language or library measured for that task. A bar to the right is Lychee ahead, a bar to the left is Lychee behind, and less than 10% either way is level.</p>
<p>Lychee does best where a program allocates. Against C and Rust it is about level in all, and the programs are small. The figure that matters most to the project is one it has not reached: with a small model, a whole session costs <a href="docs/measurements-models.html#whole-sessions-of-a-model">1.5 to 2 times</a> as much as in Python.</p>
</div>
<table class="chart">
<thead><tr><td></td><th class="against" scope="col">Against</th><td class="scale"></td><th class="said" scope="col">Lychee is</th></tr></thead>
{board}
</table>
<p class="after"><a href="docs/measurements.html#scoreboard">Every number, with its method and limits</a></p>
</section>

<section class="wrap split limits">
<div>
<h2>What it cannot do</h2>
<p>Version {site.version} is an early base. It has seen the programs of its own repository and of the model trials, and few others. The <a href="docs/limits.html">limits</a> are written down in full.</p>
</div>
<dl>
<div><dt>Run on a Mac</dt><dd>It makes executables for Windows on x86-64 and for Linux on x86-64 and ARM64, WebAssembly, and programs for two ESP32 chips.</dd></div>
<div><dt>Free a cycle</dt><dd>Memory is counted by reference. Two values that point at each other stay allocated, so programs link by index.</dd></div>
<div><dt>Return two values</dt><dd>There are no tuples. On ten math problems, the solutions are 11% longer than in Python.</dd></div>
<div><dt>Vouch for its cryptography</dt><dd>TLS and the ciphers are written in Lychee and pass the published test vectors. Nobody outside the project has audited them.</dd></div>
</dl>
</section>
</main>

<section class="rind" id="install" aria-labelledby="install-title">
<div class="wrap">
<h2 id="install-title">Install</h2>
<div class="commands">
<h3>Windows</h3>
<pre class="copy"><code>irm https://raw.githubusercontent.com/martindevbr/lychee/main/install.ps1 | iex</code></pre>
<h3>Linux</h3>
<pre class="copy"><code>curl -fsSL https://raw.githubusercontent.com/martindevbr/lychee/main/install.sh | sh</code></pre>
<h3>Then tell your agent</h3>
<pre class="copy words"><code>Run `lychee spec` and read it. Write the program in Lychee, then use `lychee test` and `lychee run` until it works. Apply the "fix:" text of each error.</code></pre>
</div>
<p class="after">Both scripts check the SHA-256 of the release. <a href="docs/install.html">Other ways to install</a>, <a href="docs/ai-agents.html">setting up an agent</a>, <a href="docs/editors.html">editors</a>.</p>
</div>
</section>"""
    site.page("index.html", "Lychee: a language for AI agents to write", body, root="", nav="home", sheets=["home.css"], scripts=["home.js"], body_class="home")
