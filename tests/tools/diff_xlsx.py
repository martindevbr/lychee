"""std/xlsx against openpyxl, in both directions:

    python3 tests/tools/diff_xlsx.py [--seed N] [--files N] [--record] [path to lychee]

openpyxl writes random workbooks (numbers, dates, times, booleans, errors, formulas, texts with
every kind of letter, gaps, merged cells, several sheets, both ways to count days), std/xlsx
reads them, and the cells must be the same. Then std/xlsx writes random sheets and openpyxl must
read the values, their types, the formats, the widths and the bold header. Where XlsxWriter
is installed too, it writes half of the workbooks to read. --record writes
tests/xlsx_files/openpyxl.xlsx, which tests/xlsx.lych reads where openpyxl is not installed.
"""
import argparse
import datetime
import json
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
PROGRAM = """import "std/fs"
import "std/json"
import "std/xlsx"

struct Given { name str  rows [][]str  widths []int  formats []str  plain bool }

fn main() ! {
	a := args()
	for path in lines(read_file(a[1])?) {
		if a[0] == "read" {
			sheets := xlsx_parse(read_file(path)?) catch e {
				write_file(path + ".json", json_encode({"error": e}))?
				continue
			}
			write_file(path + ".json", json_encode(sheets))?
		} else {
			given := json_decode[[]Given](read_file(path)?)?
			sheets := map(given, g => Sheet{name: g.name, rows: g.rows, widths: g.widths, formats: g.formats, plain: g.plain})
			write_file(path + ".xlsx", xlsx_text(sheets)?)?
		}
	}
}
"""
LETTERS = ["a", "Z", "0", " ", "  ", "<", ">", "&", "\"", "'", "\n", "\t", "é", "ß", "日本", "🍒", "_x", "_x00_", "=1+1", "&amp;", "]]>", ",", ";", "\u00a0"]


def text(r):
    while True:
        s = "".join(r.choice(LETTERS) for _ in range(r.randrange(1, 9)))
        if s.strip("0"):  # not a number
            return s


def shown(v):
    """How std/xlsx shows what openpyxl was given."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, datetime.datetime):
        return v.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(v, datetime.date):
        return v.isoformat()
    if isinstance(v, datetime.time):
        return v.strftime("%H:%M:%S")
    if isinstance(v, datetime.timedelta):
        s = round(v.total_seconds())
        return "%02d:%02d:%02d" % (s // 3600, s // 60 % 60, s % 60)
    if isinstance(v, float):
        return number(v)
    return str(v)


def number(v):
    v = float("%.16g" % v)  # as openpyxl writes it
    if v == int(v) and abs(v) < 1e15:
        return str(int(v))
    s = repr(v)
    if "e" in s:  # Lychee: 1.0e21, 2.5e-7
        m, e = s.split("e")
        return "%se%d" % (m if "." in m else m + ".0", int(e))
    return s


def value(r):
    k = r.randrange(12)
    if k == 0:
        return r.randrange(-10**9, 10**9)
    if k == 1:
        return round(r.uniform(-1e6, 1e6), r.randrange(1, 6))
    if k == 2:
        return r.random() * 10 ** r.randrange(-3, 14)
    if k == 3:
        return r.random() < 0.5
    if k == 4:
        return datetime.date(1900, 3, 1) + datetime.timedelta(r.randrange(0, 80000))
    if k == 5:
        return datetime.datetime(1950, 1, 1) + datetime.timedelta(seconds=r.randrange(0, 4 * 10**9))
    if k == 6:
        return datetime.time(r.randrange(24), r.randrange(60), r.randrange(60))
    if k == 7:
        return datetime.timedelta(seconds=r.randrange(0, 10**6))
    if k == 8:
        return r.choice(["#N/A", "#DIV/0!", "#REF!"])
    if k == 9:
        return None
    return text(r)


def grid(rows):
    """Without empty rows at the end, and all of one width."""
    while rows and not any(rows[-1]):
        rows.pop()
    width = max([max([i + 1 for i, c in enumerate(row) if c], default=0) for row in rows], default=0)
    return [(row + [""] * width)[:width] for row in rows]


def workbook(r):
    """A workbook and what std/xlsx should make of it."""
    import openpyxl
    from openpyxl.utils.datetime import CALENDAR_MAC_1904
    book = openpyxl.Workbook()
    mac = r.random() < 0.2
    if mac:
        book.epoch = CALENDAR_MAC_1904
    book.remove(book.active)
    want = []
    for n in range(r.randrange(1, 4)):
        page = book.create_sheet("%s %d" % (r.choice(["A & B", "Été", "<x>", "日本"]), n))
        rows = [[""] * 12 for _ in range(40)]
        for _ in range(r.randrange(0, 120)):
            i, k = min(r.randrange(40), r.randrange(40)), r.randrange(12)
            v = None if rows[i][k] else value(r)
            if v is None:
                continue
            if mac and isinstance(v, datetime.date) and v.year < 1905:
                continue
            cell = page.cell(i + 1, k + 1)
            cell.value = v
            if isinstance(v, str) and v.startswith("="):
                cell.data_type = "s"
            rows[i][k] = shown(v)
            if isinstance(v, (int, float)) and not isinstance(v, bool) and r.random() < 0.3:
                cell.number_format = r.choice(["0.00", "#,##0.00", "[Red]0.0;-0.0", '0" days"', "0.00E+00", "@", "0%"])
            if type(v) is datetime.date and r.random() < 0.5:
                cell.number_format = r.choice(["dd/mm/yyyy", "[$-409]d mmm yy;@", "mmmm", 'yyyy" year"'])
        if r.random() < 0.3:
            page.merge_cells("N1:P3")
        want.append((page.title, grid(rows)))
    return book, want


def second_author(r, path):
    """The same by XlsxWriter, which keeps texts in a table of their own and formulas with values."""
    import xlsxwriter
    mac = r.random() < 0.2
    book = xlsxwriter.Workbook(path, {"date_1904": mac, "strings_to_formulas": False, "strings_to_urls": False})
    bold = book.add_format({"bold": True})
    want = []
    for n in range(r.randrange(1, 4)):
        page = book.add_worksheet("Blätt & %d" % n)
        rows = [[""] * 9 for _ in range(30)]
        for i in range(30):
            for k in range(9):
                if r.random() < 0.6:
                    continue
                v, form = value(r), {}
                if v is None or mac and isinstance(v, datetime.date) and v.year < 1905:
                    continue
                if isinstance(v, bool):
                    page.write_boolean(i, k, v)
                elif isinstance(v, (int, float)):
                    if r.random() < 0.3:
                        v = float("%.12g" % v)
                        page.write_formula(i, k, "=SUM(A1,2)", None, v)
                    else:
                        page.write_number(i, k, v, book.add_format({"num_format": r.choice(["General", '0.0" m"', "0.0;[Red]-0.0"])}))
                elif isinstance(v, str):
                    way = r.randrange(3)
                    if way == 0 and len(v) > 1:
                        page.write_rich_string(i, k, v[:1], bold, v[1:])
                    elif way == 1:
                        page.write_formula(i, k, '="x"', None, v)
                    else:
                        page.write_string(i, k, v)
                else:
                    form = {datetime.date: "d.m.yy", datetime.datetime: "yyyy-mm-dd hh:mm", datetime.time: "h:mm AM/PM", datetime.timedelta: "[h]:mm:ss"}[type(v)]
                    page.write_datetime(i, k, v, book.add_format({"num_format": form}))
                rows[i][k] = shown(v)
        want.append((page.get_name(), grid(rows)))
    book.close()
    return want


def given(r):
    """Sheets for std/xlsx, with what openpyxl should read: (value, format or None, bold)."""
    sheets, want = [], []
    for n in range(r.randrange(1, 4)):
        width = r.randrange(1, 7)
        formats = [r.choice(["", "", "text", "0.0", "#,##0.00", "dd/mm/yyyy", "hh:mm"]) for _ in range(width)]
        plain = r.random() < 0.3
        rows, cells = [], []
        for i in range(r.randrange(1, 20)):
            row, seen = [], []
            for f in formats:
                kind = r.randrange(9)
                v, s, form = None, "", None
                if kind == 0:
                    v = r.randrange(-10**14, 10**14)
                    s, form = str(v), f or "General"
                elif kind == 1:
                    d = r.randrange(1, 5)
                    s = "%.*f" % (d, r.uniform(-1e5, 1e5))
                    if s.lstrip("-0.") == "":
                        s = "1.5"
                    v, form = float(s), f or ("0." + "0" * len(s.split(".")[1]) if s.endswith("0") else "General")
                elif kind == 2:
                    v = r.random() < 0.5
                    s = "true" if v else "false"
                elif kind == 3:
                    v = datetime.datetime(1901, 1, 1) + datetime.timedelta(r.randrange(0, 60000))
                    s, form = v.strftime("%Y-%m-%d"), f or "yyyy-mm-dd"
                elif kind == 4:
                    v = datetime.datetime(1960, 1, 1) + datetime.timedelta(seconds=r.randrange(0, 3 * 10**9))
                    s, form = v.strftime(r.choice(["%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"])), f or "yyyy-mm-dd hh:mm:ss"
                elif kind == 5:
                    s = v = r.choice(["007", "1.2.3", "12345678901234567", "10:30", "1999-02-30", "+5", "1,5", ".5", "5.", "-", "TRUE", "1900-01-05"])
                elif kind == 6:
                    pass
                else:
                    s = v = text(r)
                dated = f in ("dd/mm/yyyy", "hh:mm")
                if kind in (0, 1) and dated:
                    form = "General" if kind == 0 or not s.endswith("0") else "0." + "0" * len(s.split(".")[1])
                if kind in (3, 4) and f and not dated:
                    v, form = s, None
                if s == "10:30" and dated:
                    v, form = datetime.time(10, 30), f
                if s and (f == "text" or (i == 0 and not plain)):
                    v, form = s, None
                row.append(s)
                seen.append((v, form, i == 0 and not plain and s != ""))
            rows.append(row)
            cells.append(seen)
        widths = [r.choice([0, 12, 40]) for _ in range(r.randrange(width + 1))]
        sheets.append(dict(name="S%d é&" % n, rows=rows, widths=widths, formats=formats, plain=plain))
        want.append((sheets[-1]["name"], cells, widths))
    return sheets, want


def same(got, v, form):
    if isinstance(v, datetime.datetime) and form == "hh:mm":
        return isinstance(got, datetime.datetime) and abs(got - v) < datetime.timedelta(milliseconds=2)
    if isinstance(v, datetime.datetime):
        return isinstance(got, datetime.datetime) and abs(got - v) < datetime.timedelta(milliseconds=2)
    return type(got) is type(v) and got == v or isinstance(v, float) and isinstance(got, int) and got == v


def first_differences(got, want):
    if isinstance(got, dict) or [g[0] for g in got] != [w[0] for w in want]:
        return ["%r" % (got if isinstance(got, dict) else [g[0] for g in got])]
    out = []
    for (name, a), (_, b) in zip(got, want):
        if [len(x) for x in a] != [len(x) for x in b]:
            out.append("%s has %d rows of %d, wanted %d of %d" % (name, len(a), len(a[0]) if a else 0, len(b), len(b[0]) if b else 0))
        out += ["%s row %d cell %d wanted %r, got %r" % (name, i + 1, k + 1, v, u) for i, (x, y) in enumerate(zip(a, b)) for k, (u, v) in enumerate(zip(x, y)) if u != v]
    return out[:4]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--files", type=int, default=100)
    ap.add_argument("--record", action="store_true")
    ap.add_argument("lychee", nargs="?", default=os.path.join(ROOT, "target", "release", "lychee" + (".exe" if os.name == "nt" else "")))
    a = ap.parse_args()
    try:
        import openpyxl
    except ImportError:
        return print("openpyxl is not installed: nothing compared")
    try:
        import xlsxwriter
        second = ", XlsxWriter " + xlsxwriter.__version__
    except ImportError:
        second = ""
    if a.record:
        return record()
    bad = cells = 0
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "x.lych"), "w", encoding="utf-8", newline="\n") as f:
            f.write(PROGRAM)
        exe = os.path.join(d, "x.exe")
        subprocess.run([os.path.abspath(a.lychee), "build", os.path.join(d, "x.lych"), "-o", exe], check=True, stdout=subprocess.DEVNULL)

        def run(mode, paths):
            with open(os.path.join(d, "list"), "w", encoding="utf-8", newline="\n") as f:
                f.write("\n".join(paths))
            subprocess.run([exe, mode, os.path.join(d, "list")], check=True)

        wants, paths = [], []
        for n in range(a.files):
            paths.append(os.path.join(d, "r%d.xlsx" % n))
            r = random.Random("r%d.%d" % (a.seed, n))
            if second and n % 2:
                wants.append(second_author(r, paths[-1]))
                continue
            book, want = workbook(r)
            book.save(paths[-1])
            wants.append(want)
        run("read", paths)
        for n, want in enumerate(wants):
            with open(paths[n] + ".json", encoding="utf-8") as f:
                got = json.load(f)
            got = [(s["name"], s["rows"]) for s in got] if isinstance(got, list) else got
            cells += sum(len(row) for _, rows in want for row in rows)
            if got != want:
                bad += 1
                print("reading, file %d: %s" % (n, "; ".join(first_differences(got, want))))

        wants, paths = [], []
        for n in range(a.files):
            sheets, want = given(random.Random("w%d.%d" % (a.seed, n)))
            paths.append(os.path.join(d, "w%d" % n))
            with open(paths[-1], "w", encoding="utf-8") as f:
                json.dump(sheets, f)
            wants.append(want)
        run("write", paths)
        for n, want in enumerate(wants):
            book = openpyxl.load_workbook(paths[n] + ".xlsx")
            faults = [] if book.sheetnames == [w[0] for w in want] else ["names %r" % book.sheetnames]
            for name, rows, widths in want:
                page = book[name]
                for i, row in enumerate(rows):
                    for k, (v, form, bold) in enumerate(row):
                        cells += 1
                        c = page.cell(i + 1, k + 1)
                        if not same(c.value, v, form) or c.data_type == "f" or form and c.number_format != form or bool(c.font.b) != bold:
                            faults.append("%s%s wanted %r, got %r" % (name, c.coordinate, (v, form, bold), (c.value, c.number_format, c.font.b)))
                for k, w in enumerate(widths):
                    got = page.column_dimensions[openpyxl.utils.get_column_letter(k + 1)].width
                    if w and got != w:
                        faults.append("width of column %d: %r, not %r" % (k + 1, got, w))
            if faults:
                bad += 1
                print("writing, file %d: %s" % (n, "; ".join(faults[:3])))
    print("xlsx: %d files each way, %d cells, %d files differ (openpyxl %s%s)" % (a.files, cells, bad, openpyxl.__version__, second))
    sys.exit(bad > 0)


def record():
    import openpyxl
    from openpyxl.cell.rich_text import CellRichText, TextBlock
    from openpyxl.cell.text import InlineFont
    book = openpyxl.Workbook()
    page = book.active
    page.title = "Stock & more"
    page.append(["Name", "Unit price", "Qty", "Since", "Sold", "Ratio"])
    page.append(["Bolt <M4>", 0.1 + 0.2, 12, datetime.date(2026, 12, 22), True, 0.5])
    page.append([CellRichText("two ", TextBlock(InlineFont(b=True), "looks")), 1e21, -3, datetime.datetime(2026, 1, 5, 14, 30), False, None])
    page["F2"].number_format = "0%"
    page["H5"] = "far"
    book.create_sheet("Empty")
    path = os.path.join(ROOT, "tests", "xlsx_files", "openpyxl.xlsx")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    book.save(path)
    print("written", path)


main()
