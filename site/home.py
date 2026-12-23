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
TEMPLATES = REPO / "site" / "templates"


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

    def refused(self, name):
        """What the compiler says about a program with one mistake: the error, and the first of its remedies."""
        said, fix = self.call("run", name, code=1).stderr.splitlines()[0].split(" | fix: ")
        first, *others = fix.split(", ")
        return said, first + (", …" if others else "")

    def corrected(self, name, notes=True):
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
            said_here = "" if not notes else "".join(f'<span class="note">{esc(d["message"][0].upper() + d["message"][1:])}: {self.first_fix(d["fix"])}</span>' for d in here)
            depth = len(line) - len(line.lstrip("\t"))
            rows.append(f'<div class="line{" wrong" if here else ""}"{f' style="--in:{depth}"' if depth else ""}><code>{code.lstrip(chr(9)) or " "}</code>{said_here}</div>')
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


def fill(name, **places):
    """A file of site/templates/ with its places, written {{name}}, filled in. The text put into a
    place is not searched for places again, and a place without a value ends the build."""
    text = (TEMPLATES / name).read_text(encoding="utf-8")
    return re.sub(r"\{\{(\w+)\}\}", lambda m: str(places[m.group(1)]), text)


def build(site):
    with tempfile.TemporaryDirectory() as d:
        lychee = Compiler(site.lychee, d)
        marked, mistakes, bill = lychee.corrected("mistakes.lych")
        lychee.call("check", "threads.lych")
        error, fix = lychee.refused("total.lych")
        total, _, sum_ = lychee.corrected("total.lych", notes=False)
        inventory, shop = lychee.output("hero.lych"), lychee.output("shop/main.lych")
        exe = Path(d) / "guestbook.exe"
        lychee.call("build", "guestbook.lych", "-o", str(exe))
        size = round(exe.stat().st_size / 1000)
    guestbook = source("guestbook.lych").rstrip()
    board, tally = chart()
    numbers = ["no", "one", "two", "three", "four", "five", "six"]
    body = fill(
        "home.html",
        fruit_flesh=fill("fruit-flesh.html"), fruit_rind=fill("fruit-rind.html"),
        hero_program=total, hero_error=esc(error), hero_fix=esc(fix), hero_output=esc(sum_), hero_link=play_link("", source("total.lych")),
        mistakes=numbers[mistakes], proof=marked, proof_output=esc(bill),
        inventory=runnable("hero.lych", "inventory.lych", inventory), threads=runnable("threads.lych", "primes.lych", "Run it to see the times of your machine."),
        guestbook=highlight(guestbook), guestbook_lines=len(guestbook.splitlines()), guestbook_size=size,
        shop_item=highlight(source("shop/stock/item.lych").rstrip()), shop_take=highlight(source("shop/stock/take.lych").rstrip()),
        shop_main=highlight(source("shop/main.lych").rstrip()), shop_output=esc(shop),
        ahead=tally["ahead"], level=tally["level"], behind=tally["behind"], board=board, version=site.version,
    )
    site.page("index.html", "Lychee: a language for AI agents to write", body, root="", nav="home", sheets=["home.css"], scripts=["home.js"], body_class="home")
