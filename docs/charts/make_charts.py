"""Draws the charts of the README and docs/MEASUREMENTS.md as SVG files, with the Python standard library only.

    python docs/charts/make_charts.py

Inputs, all in this repository:
  docs/bench/results/windows.json, linux.json   written by docs/bench/compare.py
  docs/tokens/counts.json                       written by docs/tokens/count.py
  docs/charts/measured.json                     figures measured earlier and published in
                                                docs/MEASUREMENTS.md (HTTP, database, crypto, sizes),
                                                each with the section it comes from
Every bar is a number from one of these files. A language that was not measured is left
out of a chart, never estimated.

The SVGs have a transparent background and only mid-tone colors (gray text, gray and blue
bars), which keep a contrast of about 4:1 on both GitHub's light and dark pages. A
prefers-color-scheme switch was not used: inside an <img> some browsers apply the system
setting instead of the page theme, which would put light text on a light page.
"""
import json
import math
import pathlib
from xml.sax.saxutils import escape

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]

FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"
STYLE = """
<style>
  .t { font: 600 16px %(f)s; fill: #6e7781; }
  .s { font: 12px %(f)s; fill: #6e7781; }
  .h { font: 600 13px %(f)s; fill: #6e7781; }
  .l { font: 12px %(f)s; fill: #6e7781; }
  .lb { font: 700 12px %(f)s; fill: #2f81f7; }
  .v { font: 12px %(f)s; fill: #6e7781; }
  .vb { font: 700 12px %(f)s; fill: #2f81f7; }
  .vl { font: 700 12px %(f)s; fill: #d4622a; }
  .bar { fill: #8c959f; }
  .hi { fill: #2f81f7; }
  .lose { fill: #d4622a; }
  .axis { stroke: #8c959f; stroke-width: 1; }
  .grid { stroke: #8c959f; stroke-width: 1; stroke-opacity: 0.35; }
</style>
""" % {"f": FONT}

CHAR = 6.6  # average width of a 12px character, for layout


def text(x, y, s, cls, anchor="start"):
    return f'<text x="{x:.1f}" y="{y:.1f}" class="{cls}" text-anchor="{anchor}">{escape(str(s))}</text>'


def svg(width, height, body, title):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img">'
        f"<title>{escape(title)}</title>{STYLE}{''.join(body)}</svg>\n"
    )


def bar(x, y, w, h, cls):
    w = max(w, 1.5)
    r = min(3, h / 2, w / 2)
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{r:.1f}" class="{cls}"/>'


def header(title, subtitle_lines, width):
    body = [text(16, 26, title, "t")]
    y = 26
    for line in subtitle_lines:
        y += 17
        body.append(text(16, y, line, "s"))
    return body, y + 14


def footer(lines, y):
    body = []
    for line in lines:
        y += 16
        body.append(text(16, y, line, "s"))
    return body, y + 12


def fmt_time(ms):
    if ms >= 1000:
        return f"{ms / 1000:.2f} s"
    if ms >= 100:
        return f"{ms:.0f} ms"
    return f"{ms:.1f} ms"


def bar_panel(x, y, width, title, rows, unit_fmt, lower_better=True, highlight="Lychee", best_word="fastest"):
    """rows: [(label, value)]. Draws one horizontal bar panel; returns (elements, height)."""
    body = [text(x, y + 13, title, "h")]
    y += 24
    if not rows:
        return body, 24
    rows = sorted(rows, key=lambda r: r[1], reverse=not lower_better)
    best = rows[0][1]
    label_w = max(len(r[0]) for r in rows) * CHAR + 10
    value_w = 150
    plot_w = width - label_w - value_w
    vmax = max(r[1] for r in rows)
    bh, gap = 16, 6
    for i, (label, v) in enumerate(rows):
        yy = y + i * (bh + gap)
        hi = label.startswith(highlight)
        body.append(text(x + label_w - 8, yy + 12, label, "lb" if hi else "l", "end"))
        w = plot_w * v / vmax
        body.append(bar(x + label_w, yy, w, bh, "hi" if hi else "bar"))
        if lower_better:
            ratio = best_word if v == best else f"{v / best:.1f}x"
        else:
            ratio = "most" if v == best else f"{best / v:.1f}x fewer"
        body.append(text(x + label_w + w + 6, yy + 12, f"{unit_fmt(v)}  {ratio}", "vb" if hi else "v"))
    body.append(f'<line x1="{x + label_w:.1f}" y1="{y - 2}" x2="{x + label_w:.1f}" y2="{y + len(rows) * (bh + gap) - gap + 2}" class="axis"/>')
    return body, 24 + len(rows) * (bh + gap) + 4


def load(name):
    p = ROOT / "docs" / "bench" / "results" / name
    return json.loads(p.read_text()) if p.exists() else None


def machine_line(r, label):
    m = r["machine"]
    return f"{label}: {m['cpu']}, {m['os']}, measured {r['date']}"


def lang_label(name, versions, short=True):
    return name


def cpu_chart(bench, title, what, results, out):
    """One chart per benchmark: a panel per system."""
    width = 980
    panels = [(label, r) for label, r in results if r and bench in r["bench"]]
    if not panels:
        print("no results for", bench)
        return
    body, y = header(title, [what], width)
    col_w = (width - 48) / max(len(panels), 1)
    heights = []
    for i, (label, r) in enumerate(panels):
        rows = [(name, d["median_ms"]) for name, d in r["bench"][bench]["results"].items()]
        el, h = bar_panel(16 + i * (col_w + 16), y, col_w, label, rows, fmt_time)
        body += el
        heights.append(h)
    y += max(heights) + 4
    notes = [machine_line(r, label) for label, r in panels]
    notes.append(f"Median of {panels[0][1]['runs']} runs of the whole process, pinned to one logical processor; lower is better. "
                 "\"2.0x\" = twice the time of the fastest.")
    notes.append("Includes process start-up and, for Java and JavaScript, JIT warm-up. Sources and runner: docs/bench (compare.py).")
    notes.append("No C compiler on the Windows side and no javac under WSL, so C is measured on Linux only and Java on Windows only.")
    el, y = footer(notes, y)
    body += el
    (HERE / out).write_text(svg(width, y, body, title), encoding="utf-8", newline="\n")


def parallel_chart(results, out):
    width = 980
    title = "CPU-parallel: primes below 10 million by trial division"
    body, y = header(title, ["Time of the whole process with 1 thread and with 12 threads (8 on the performance cores plus 4 efficiency cores)."], width)
    panels = []
    for label, r in results:
        if not r or not r.get("parallel"):
            continue
        for t in ("1", "12"):
            rows = [(name, d[t] * 1000) for name, d in r["parallel"].items() if t in d]
            panels.append((f"{label}, {t} thread{'s' if t != '1' else ''}", rows))
    if not panels:
        print("no results for parallel")
        return
    col_w = (width - 48) / 2
    for row_start in range(0, len(panels), 2):
        heights = []
        for i, (label, rows) in enumerate(panels[row_start:row_start + 2]):
            el, h = bar_panel(16 + i * (col_w + 16), y, col_w, label, rows, fmt_time)
            body += el
            heights.append(h)
        y += max(heights) + 8
    notes = [machine_line(r, label) for label, r in results if r and r.get("parallel")]
    runs = next(r["parallel_runs"] for _, r in results if r and r.get("parallel"))
    notes.append(f"Median of {runs} runs; lower is better. Threads: OS threads, goroutines (Go), worker_threads (Node);")
    notes.append("Python uses processes (multiprocessing) because of its interpreter lock, and was timed with 12 only; on Windows each")
    notes.append("process starts a new interpreter (spawn), which adds to its time there.")
    el, y = footer(notes, y)
    body += el
    (HERE / out).write_text(svg(width, y, body, title), encoding="utf-8", newline="\n")


def tokens_chart(out):
    counts = json.loads((ROOT / "docs" / "tokens" / "counts.json").read_text())
    titles = {
        "inventory": "Inventory: structs, parsing, errors, optionals, a test",
        "server": "HTTP server with three routes",
        "report": "Report: group, sort by key, top 3, filter, average",
    }
    width = 980
    title = "Tokens to write the same program"
    body, y = header(title, ["Each language in its usual style with its standard library only. Fewer tokens is better."], width)
    col_w = (width - 48) / 2
    panels = []
    for task, t in titles.items():
        rows = [(lang, n) for lang, n in counts["tasks"][task].items() if lang in
                ("Lychee", "Python", "JavaScript", "TypeScript", "Go", "Rust", "Java", "C")]
        panels.append((t, rows))
    for row_start in range(0, len(panels), 2):
        heights = []
        for i, (label, rows) in enumerate(panels[row_start:row_start + 2]):
            el, h = bar_panel(16 + i * (col_w + 16), y, col_w, label, rows, lambda v: f"{v:.0f}", best_word="fewest")
            body += el
            heights.append(h)
        y += max(heights) + 8
    notes = [
        f"Tokenizer: the open {counts['tokenizer']}; other models split text differently, so these are relative sizes. \"1.4x\" = 1.4 times the shortest.",
        "C has no HTTP in its standard library and was not written for the server; Rust's server uses raw TCP for the same reason.",
        f"A model writing Lychee also reads the {counts['spec_tokens']:,}-token specification once per session. Sources: docs/tokens (count.py).",
    ]
    el, y = footer(notes, y)
    body += el
    (HERE / out).write_text(svg(width, y, body, title), encoding="utf-8", newline="\n")


def http_chart(m, out):
    width = 980
    title = "HTTP server throughput"
    body, y = header(title, ["Requests per second, 64 keep-alive connections, a server that answers \"hello\". Higher is better."], width)
    col_w = (width - 48) / 2
    heights = []
    for i, (label, data) in enumerate(m["http_server"]["systems"].items()):
        el = [text(16 + i * (col_w + 16), y + 13, label, "h")]
        rows = sorted(data.items(), key=lambda kv: -kv[1][1])
        label_w = max(len(k) for k in data) * CHAR + 10
        x0 = 16 + i * (col_w + 16) + label_w
        plot_w = col_w - label_w - 150
        vmax = max(v[1] for v in data.values())
        yy = y + 24
        for name, (lo, hi_) in rows:
            hl = name.startswith("Lychee")
            el.append(text(x0 - 8, yy + 12, name, "lb" if hl else "l", "end"))
            el.append(bar(x0, yy, plot_w * lo / vmax, 16, "hi" if hl else "bar"))
            if hi_ > lo:
                el.append(f'<rect x="{x0 + plot_w * lo / vmax:.1f}" y="{yy + 6}" width="{plot_w * (hi_ - lo) / vmax:.1f}" height="4" rx="2" class="{"hi" if hl else "bar"}" opacity="0.6"/>')
            rng = f"{lo / 1000:,.1f}k" if lo == hi_ else f"{lo / 1000:,.0f}k to {hi_ / 1000:,.0f}k"
            el.append(text(x0 + plot_w * hi_ / vmax + 6, yy + 12, rng, "vb" if hl else "v"))
            yy += 22
        body += el
        heights.append(yy - y)
    y += max(heights) + 4
    el, y = footer(m["http_server"]["notes"], y)
    body += el
    (HERE / out).write_text(svg(width, y, body, title), encoding="utf-8", newline="\n")


def ratio_chart(title, subtitle, rows, notes, out, left_word="slower", right_word="faster"):
    """rows: [(label, ratio, detail)] where ratio > 1 means Lychee is better by that factor.
    Bars grow right from 1x when Lychee is better and left when it is worse, on a log scale."""
    width = 980
    body, y = header(title, subtitle, width)
    data_rows = [r for r in rows if not r[0].startswith("#")]
    label_w = max(len(r[0]) for r in data_rows) * CHAR + 12
    detail_w = max(len(r[2]) for r in data_rows) * CHAR + 8
    plot_w = width - 32 - label_w - detail_w
    lim = max(abs(math.log10(r[1])) for r in rows)
    lim = max(1.0, math.ceil(lim * 2) / 2)
    x_mid = 16 + label_w + plot_w / 2
    scale = (plot_w / 2 - 70) / lim
    y += 6
    body.append(text(x_mid - 8, y + 4, f"Lychee {left_word}", "s", "end"))
    body.append(text(x_mid + 8, y + 4, f"Lychee {right_word}", "s"))
    y += 14
    ticks = [10 ** (k / 2) for k in range(-int(lim * 2), int(lim * 2) + 1)]
    top = y
    bh, gap = 16, 8
    for label, r, detail in rows:
        if label.startswith("#"):
            body.append(text(16, y + 14, label[1:], "h"))
            y += 22
            continue
        lr = math.log10(r)
        w = abs(lr) * scale
        cls = "hi" if lr >= 0 else "lose"
        body.append(text(16 + label_w - 8, y + 12, label, "l", "end"))
        body.append(bar(x_mid if lr >= 0 else x_mid - w, y, w, bh, cls))
        f = r if r >= 1 else 1 / r
        word = f"{f:.2f}x" if f < 1.1 else f"{f:.1f}x"
        word += f" {right_word}" if r >= 1 else f" {left_word}"
        if lr >= 0:
            body.append(text(x_mid + w + 6, y + 12, word, "vb"))
        else:
            body.append(text(x_mid - w - 6, y + 12, word, "vl", "end"))
        body.append(text(width - 16, y + 12, detail, "v", "end"))
        y += bh + gap
    for t in ticks:
        x = x_mid + math.log10(t) * scale
        body.insert(0, f'<line x1="{x:.1f}" y1="{top - 2}" x2="{x:.1f}" y2="{y}" class="grid"/>')
        lab = f"{t:g}x" if t >= 1 else f"1/{1 / t:g}x"
        if abs(t - round(t)) < 1e-9 or t < 1 and abs(1 / t - round(1 / t)) < 1e-9:
            body.append(text(x, y + 14, lab, "s", "middle"))
    body.append(f'<line x1="{x_mid:.1f}" y1="{top - 4}" x2="{x_mid:.1f}" y2="{y + 2}" class="axis"/>')
    y += 18
    el, y = footer(notes, y)
    body += el
    (HERE / out).write_text(svg(width, y, body, title), encoding="utf-8", newline="\n")


def db_chart(m, out):
    d = m["database"]
    rows = []
    for op, (lychee, wal, default) in d["rows"].items():
        rows.append((op, wal / lychee, f"std/db {lychee:,} ms, SQLite WAL {wal:,} ms"))
    ratio_chart(
        "Database: std/db against SQLite (WAL) driven from Python",
        ["Time of SQLite divided by time of std/db, 100,000 keys or rows; log scale. Right: std/db is faster."],
        rows, d["notes"], out)


# The summary chart: one row per comparison, grouped, read as a verdict.
LEVEL = 1.10   # a ratio within 10% either way is drawn as level (docs/MEASUREMENTS.md: "read differences under about 10% as ties")
CAP = 10.0     # bars stop at 10x; the text column always carries the exact ratio

# Rows of measured.json "summary_extra": label there -> (group, short name, word if ahead, word if behind).
SUMMARY_EXTRA = {
    "HTTP server, Windows (requests/s)": ("net", "HTTP requests/s, Windows", "faster", "slower"),
    "HTTP server, Linux (requests/s)": ("net", "HTTP requests/s, Linux", "faster", "slower"),
    "HTTP GET on a kept connection": ("net", "HTTP GET, kept connection", "faster", "slower"),
    "HTTPS handshake, Linux": ("net", "HTTPS handshake, Linux", "faster", "slower"),
    "ChaCha20-Poly1305, Linux": ("net", "ChaCha20-Poly1305, Linux", "faster", "slower"),
    "AES-128-GCM, Linux": ("net", "AES-128-GCM, Linux", "faster", "slower"),
    "Database: 100,000 inserts": ("db", "100,000 inserts", "faster", "slower"),
    "Database: indexed rows insert": ("db", "Indexed rows insert", "faster", "slower"),
    "Database: single commits": ("db", "Single commits", "faster", "slower"),
    "Hello world executable size": ("size", "Hello world, Linux", "smaller", "larger"),
}


def verdict(r):
    """r > 1 means Lychee is ahead by that factor."""
    if 1 / LEVEL < r < LEVEL:
        return "level"
    return "ahead" if r > 1 else "behind"


def times(f):
    return f"{f:.2f}x" if f < 1.995 else f"{f:.1f}x"


def summary_rows(win, lin, counts, m):
    """[(group title, [(name, against, ratio, ahead word, behind word)])]"""
    groups = []
    names = {"numbers": "Calls and arithmetic", "trees": "Allocation", "words": "Text and maps",
             "pipeline": "Closures and generics", "hello": "Start-up"}
    for title, r in (("Speed on Windows 11", win), ("Speed on Linux (WSL 2)", lin)):
        if not r:
            continue
        rows = []
        for b, label in names.items():
            res = r["bench"].get(b, {}).get("results", {})
            if "Lychee" not in res:
                continue
            others = {k: v["median_ms"] for k, v in res.items() if k != "Lychee"}
            best = min(others, key=others.get)
            rows.append((label, best, others[best] / res["Lychee"]["median_ms"], "faster", "slower"))
        if r.get("parallel") and "Lychee" in r["parallel"]:
            others = {k: v["12"] for k, v in r["parallel"].items() if k != "Lychee" and "12" in v}
            best = min(others, key=others.get)
            rows.append(("Primes, 12 threads", best, others[best] / r["parallel"]["Lychee"]["12"], "faster", "slower"))
        groups.append((title, rows))
    rows = []
    for task, label in (("inventory", "Inventory program"), ("server", "HTTP server"), ("report", "Data report")):
        t = counts["tasks"][task]
        others = {k: v for k, v in t.items() if k not in ("Lychee", "Lychee 0.9", "Lychee+SQL")}
        best = min(others, key=others.get)
        rows.append((label, best, others[best] / t["Lychee"], "fewer", "more"))
    groups.append(("Tokens to write the same program", rows))
    extra = {"net": [], "db": [], "size": []}
    for label, ratio, detail in m["summary_extra"]:
        if label not in SUMMARY_EXTRA:
            raise SystemExit(f"summary_extra row {label!r} has no entry in SUMMARY_EXTRA in make_charts.py")
        group, name, up, down = SUMMARY_EXTRA[label]
        against = detail.split(":", 1)[0].removeprefix("vs ").strip()
        extra[group].append((name, against, ratio, up, down))
    groups.append(("Network and cryptography", extra["net"]))
    groups.append(("Database, against SQLite", extra["db"]))
    groups.append(("Executable size", extra["size"]))
    return [(t, rows) for t, rows in groups if rows]


def summary_chart(win, lin, counts, m, out):
    groups = summary_rows(win, lin, counts, m)
    width = 820
    title = "Where Lychee stands"
    cls_of = {"ahead": "vb", "level": "v", "behind": "vl"}
    bar_of = {"ahead": "hi", "level": "bar", "behind": "lose"}
    body = [text(16, 26, title, "t"),
            text(16, 45, "Each row: Lychee against the best other language or library measured on it, named in the second column.", "s"),
            '<text x="16" y="62" class="s">'
            '<tspan class="vb">Blue</tspan>: Lychee ahead.  '
            '<tspan class="h">Gray</tspan>: level, within 10%.  '
            '<tspan class="vl">Orange</tspan>: Lychee behind.  '
            'Bars on a log scale, cut at 10x.</text>']
    x_name, x_against, x_verdict = 16, 192, 296
    x0, x1 = 392, width - 16
    x_mid = (x0 + x1) / 2
    scale = (x_mid - x0) / math.log10(CAP)
    ticks = (2, 5, 10)

    def tick_labels(yy):
        el = [text(x_mid, yy, "1", "s", "middle")]
        for t in ticks:
            d = math.log10(t) * scale
            el.append(text(x_mid - d, yy, f"{t}x", "s", "middle" if t < CAP else "start"))
            el.append(text(x_mid + d, yy, f"{t}x", "s", "middle" if t < CAP else "end"))
        return el

    y = 92
    body.append(text(x_against, y, "against", "h"))
    body.append(text(x_verdict, y, "Lychee is", "h"))
    body.append(text(x_mid - 8, y, "behind", "h", "end"))
    body.append(text(x_mid + 8, y, "ahead", "h"))
    y += 16
    body += tick_labels(y)
    y += 8
    top = y
    bh, pitch = 12, 20
    grid = []
    for gtitle, rows in groups:
        y += 8
        grid.append(f'<line x1="16" y1="{y:.1f}" x2="{x1}" y2="{y:.1f}" class="grid"/>')
        y += 20
        body.append(text(x_name, y - 2, gtitle, "h"))
        tally = {"ahead": 0, "level": 0, "behind": 0}
        for row in rows:
            tally[verdict(row[2])] += 1
        parts = [f'<tspan class="{cls_of[k]}">{n} {k}</tspan>' for k, n in tally.items() if n]
        body.append(f'<text x="{x1}" y="{y - 2:.1f}" class="s" text-anchor="end">{", ".join(parts)}</text>')
        y += 6
        for t in ticks:   # grid lines run beside the rows only, so the group headings stay clear
            d = math.log10(t) * scale
            for x in (x_mid - d, x_mid + d):
                grid.append(f'<line x1="{x:.1f}" y1="{y - 4}" x2="{x:.1f}" y2="{y + len(rows) * pitch}" class="grid"/>')
        for name, against, r, up, down in rows:
            v = verdict(r)
            f = r if r >= 1 else 1 / r
            body.append(text(x_name, y + 11, name, "l"))
            body.append(text(x_against, y + 11, against, "l"))
            body.append(text(x_verdict, y + 11, "level" if v == "level" else f"{times(f)} {up if r > 1 else down}", cls_of[v]))
            w = min(abs(math.log10(r)), math.log10(CAP)) * scale
            sign = 1 if r >= 1 else -1
            if f > CAP:   # cut bar: a gap 4 px before the end shows it goes on
                body.append(bar(x_mid if sign > 0 else x_mid - w + 7, y, w - 7, bh, bar_of[v]))
                body.append(bar(x_mid + w - 3 if sign > 0 else x_mid - w, y, 3, bh, bar_of[v]))
            else:
                body.append(bar(x_mid if sign > 0 else x_mid - w, y, w, bh, bar_of[v]))
            y += pitch
    y += 2
    grid.append(f'<line x1="{x_mid:.1f}" y1="{top}" x2="{x_mid:.1f}" y2="{y}" class="axis"/>')
    body = body[:1] + grid + body[1:]
    y += 14
    body += tick_labels(y)
    el, y = footer([
        "Speed: Lychee 0.35.0 on a desktop (Ryzen 5 5600GT), 24 December 2026, medians of 21 runs (C on Linux only, Go on Windows only).",
        "Tokens: docs/tokens/counts.json. Other rows: docs/charts/measured.json, copied from the sections of docs/MEASUREMENTS.md it names.",
        "Level: within 10%, the run-to-run spread noted there. Every number, how it was taken and its limits: docs/MEASUREMENTS.md.",
    ], y + 6)
    body += el
    (HERE / out).write_text(svg(width, y, body, title), encoding="utf-8", newline="\n")


def summary_data(win, lin, counts, m, out):
    """The rows of the summary chart as data, for the table on the home page of the site
    (site/home.lych)."""
    groups = []
    for title, rows in summary_rows(win, lin, counts, m):
        said = []
        for name, against, r, up, down in rows:
            v = verdict(r)
            words = "level" if v == "level" else f"{times(max(r, 1 / r)).replace('x', '×')} {up if r > 1 else down}"
            said.append({"name": name, "against": against, "ratio": r, "verdict": v, "said": words})
        groups.append({"title": title, "rows": said})
    (HERE / out).write_text(json.dumps(groups, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def main():
    win, lin = load("windows.json"), load("linux.json")
    results = [("Windows 11", win), ("Linux (WSL 2)", lin)]
    m = json.loads((HERE / "measured.json").read_text(encoding="utf-8"))
    cpu_chart("numbers", "Calls and arithmetic: fib(38) plus 100 million list additions", "numbers: recursive calls, then a loop over a list of 5 million integers, 20 times.", results, "numbers.svg")
    cpu_chart("trees", "Allocation: build and walk 40 binary trees of depth 16", "trees: 5.2 million nodes allocated, counted and released.", results, "trees.svg")
    cpu_chart("words", "Text and maps: 300,000 lines split, counted and upper-cased", "words: string formatting, splitting, a hash map from string to count, upper-casing.", results, "words.svg")
    cpu_chart("pipeline", "Closures and generics: 2 million structs filtered, mapped, folded and sorted", "pipeline: filter, map and fold with function literals, a stable sort by key, a generic search.", results, "pipeline.svg")
    cpu_chart("hello", "Start-up: a program that prints one line", "hello: the time to start a process, run it and exit, which every other figure includes.", results, "hello.svg")
    parallel_chart(results, "parallel.svg")
    tokens_chart("tokens.svg")
    http_chart(m, "http.svg")
    db_chart(m, "database.svg")
    counts = json.loads((ROOT / "docs" / "tokens" / "counts.json").read_text())
    summary_chart(win, lin, counts, m, "summary.svg")
    summary_data(win, lin, counts, m, "summary.json")
    print("wrote", ", ".join(sorted(p.name for p in HERE.glob("*.svg"))))


if __name__ == "__main__":
    main()
