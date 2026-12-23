"""Differential test of std/csv against Python's csv module and RFC 4180.

    python tests/tools/diff_csv.py [--seed N] [--cases N]

csv_text is compared with csv.writer (minimal quoting, LF line ends) and its
output is read back by csv.reader. csv_parse is compared with a strict RFC 4180
reader written here, csv_row with csv_parse on each text cut at every byte, and with csv.reader on the texts where the two agree on
what CSV is. Round trips csv_parse(csv_text(rows)) == rows run on random rows
over an alphabet full of commas, quotes and line breaks.

Where Python's module differs by design (counted, not failures):
  - an empty line: csv.reader gives an empty row, csv_parse a row holding one
    empty field (so csv.writer writes "" for such a row and csv_text nothing);
  - a quote inside an unquoted field and text after a closing quote: csv.reader
    keeps them as data, csv_parse reports an error;
  - a lone CR: csv.reader ends the row there, csv_parse keeps it as data,
    because RFC 4180 rows end in CRLF (LF alone is accepted too).
"""
import csv
import io
import random

import lychdiff

PROGRAM = r'''
import "std/fs"
import "std/csv"
''' + lychdiff.HEX_HELPERS + r'''
fn show(rows [][]str) str {
	out := make([]str, 0)
	for row in rows {
		fs := make([]str, 0)
		for f in row { append(fs, "f" + tohex(f)) }
		append(out, join(fs, ","))
	}
	return "${len(rows)} " + join(out, ";")
}

fn rows_of(text str) [][]str {
	rows := make([][]str, 0)
	// Every row ends in a semicolon.
	parts := split(text, ";")
	for i in 0..len(parts) - 1 {
		r := parts[i]
		row := make([]str, 0)
		if r != "" {
			for f in split(r, ",") { append(row, unhex(f[1..])) }
		}
		append(rows, row)
	}
	return rows
}

// What the reader of rows gives for the text in pieces of `size` bytes, the first of `first`.
fn by_row(text str, first int, size int) str {
	at := [0]
	c := csv_from(() => {
		a := at[0]
		if a >= len(text) { return none }
		at[0] = min(len(text), a + size)
		if a == 0 { at[0] = min(len(text), first) }
		return text[a..at[0]]
	})
	return all_rows(c)
}

fn all_rows(c CsvReader) str {
	rows := make([][]str, 0)
	while true {
		r := csv_row(c) catch e { return "E " + e }
		append(rows, r or break)
	}
	return show(rows)
}

fn main() ! {
	n := 0
	for line in split(read_file(args()[0])?, "\n") {
		p := split(line, " ")
		if p[0] == "p" {
			text := unhex(p[1])
			got := ""
			rows := csv_parse(text) catch e {
				got = "E " + e
				[]
			}
			if got == "" { got = show(rows) }
			println(got)
			// csv_row leaves a byte order mark out (tests/csv.lych).
			if starts_with(text, "\xef\xbb\xbf") { continue }
			// Cut once at every byte, into single bytes, and from a file.
			for k in 1..len(text) + 1 {
				if by_row(text, k, len(text)) != got { println("DIFFERENT cut at ${k}: ${by_row(text, k, len(text))}") }
			}
			if by_row(text, 1, 1) != got { println("DIFFERENT byte by byte: ${by_row(text, 1, 1)}") }
			n += 1
			if n % 20 == 0 {
				write_file(args()[0] + ".csv", text)?
				if all_rows(csv_open(args()[0] + ".csv")?) != got { println("DIFFERENT from a file") }
			}
		} else {
			rows := rows_of(p[1])
			text := csv_text(rows)
			back := csv_parse(text) catch e {
				println("E " + e)
				continue
			}
			println("${tohex(text)} ${back == rows}")
		}
	}
}
'''


def show(rows):
    return "%d %s" % (len(rows), ";".join(",".join("f" + lychdiff.hx(f) for f in row) for row in rows))


def rfc_parse(text):
    """Rows of a CSV text read strictly by RFC 4180 (LF or CRLF), or an error string."""
    rows = []
    n = len(text)
    i = 0
    line = 1

    def at_end(j):
        return j >= n or text[j] in ",\n" or text.startswith("\r\n", j)

    while i < n:
        row = []
        while True:
            if i < n and text[i] == '"':
                i += 1
                field = []
                while True:
                    if i >= n:
                        return "E csv: unterminated quote on line %d" % line
                    if text[i] == '"':
                        if text.startswith('""', i):
                            field.append('"')
                            i += 2
                            continue
                        i += 1
                        break
                    if text[i] == "\n":
                        line += 1
                    field.append(text[i])
                    i += 1
                if not at_end(i):
                    return "E csv: text after closing quote on line %d" % line
                row.append("".join(field))
            else:
                j = i
                while not at_end(j):
                    if text[j] == '"':
                        return "E csv: quote inside unquoted field on line %d" % line
                    j += 1
                row.append(text[i:j])
                i = j
            if i < n and text[i] == ",":
                i += 1
                if i >= n:
                    row.append("")
                    break
                continue
            break
        if text.startswith("\r\n", i):
            i += 2
            line += 1
        elif i < n and text[i] == "\n":
            i += 1
            line += 1
        rows.append(row)
    return rows


def py_rows(text):
    return [row for row in csv.reader(io.StringIO(text, newline=""), strict=True)]


def py_text(rows):
    out = io.StringIO(newline="")
    csv.writer(out, lineterminator="\n", quoting=csv.QUOTE_MINIMAL).writerows(rows)
    return out.getvalue()


def main():
    args = lychdiff.parser(__doc__.split("\n")[0], 30000).parse_args()
    rng = random.Random(args.seed)
    rep = lychdiff.Report("std/csv")
    alphabet = ['a', 'b', ',', ',', '"', '"', '\n', '\r', '\r\n', ' ', '\xe9', '\t', ';', "'", '""', '\x00']

    # csv_text, and the way back through csv_parse.
    rowsets = [[], [[]], [[""]], [["", ""]], [["a"]], [["a", "b"], ["c"]], [['"']], [[","]], [["\n"]], [["\r"]], [["\r\n"]], [[" a "]], [["a", ""], ["", "b"]], [[""], [""]], [[], ["a"]], [["a" * 5000, '"' * 500]]]
    for _ in range(args.cases):
        rowsets.append([["".join(rng.choice(alphabet) for _ in range(rng.choice([0, 0, 1, 1, 2, 3, 5, 9]))) for _ in range(rng.choice([1, 1, 2, 3, 5]))] for _ in range(rng.choice([0, 1, 1, 2, 3, 6]))])
    lines = []
    want = []
    writer_differs = 0
    lossy = 0
    for rows in rowsets:
        lines.append("t " + "".join(",".join("f" + lychdiff.hx(f) for f in row) + ";" for row in rows))
        # By the documented rules: quotes only around a field with a comma, a quote or a line break.
        text = "".join(",".join('"' + f.replace('"', '""') + '"' if any(c in f for c in ',"\n\r') else f for f in row) + "\n" for row in rows)
        # A row without fields is written as an empty line, which reads back as one empty field.
        exact = all(len(row) > 0 for row in rows)
        if not exact:
            lossy += 1
        want.append("%s %s" % (lychdiff.hx(text), "true" if exact else "false"))
        special = any(row == [""] or row == [] for row in rows)
        if py_text(rows) != text:
            assert special, rows
            writer_differs += 1
        if not special:
            assert py_rows(text) == rows, rows
    got = lychdiff.run_lychee(args.lychee, "csv_text", PROGRAM, lines)
    lychdiff.compare(rep, "csv_text and the round trip", [repr(r)[:300] for r in rowsets], got, want)
    rep.note("%d row sets hold a row with no field or one empty field: csv.writer writes \"\" for [\"\"], csv_text an empty line (by design)" % writer_differs)
    rep.note("%d row sets hold a row with no field at all: it is written as an empty line and reads back as one empty field" % lossy)

    # csv_parse on text.
    texts = ["", "\n", "\r\n", "\r", "a", "a\n", "a\r\n", "a\r", "a,b", "a,b\n", "a,", "a,\n", ",", ",\n", ",,", '""', '""\n', '"a"', '"a"\n', '"a",', '"a","b"', '"a""b"', '"a,b"', '"a\nb"', '"a\r\nb"\r\n', '"', '"a', 'a"', 'a"b', '"a"b', '"a" ', ' "a"',
             '"a"\r', '"a"\rb', "a\rb", "a\r\rb\n", "a\n\nb", "a\n\n", "\n\n", "\na", 'a,"b', '"a"",b', '"a"""', '""""', '"""', "a,b\r\nc,d\r\n", "a,b\nc,d", "\xef\xbb\xbfa,b\n", "a\x00b,c", 'a,"b""c",d\n"e\nf",g\n']
    for _ in range(args.cases):
        if rng.random() < 0.5:
            # Valid text made from rows, sometimes with CRLF, sometimes without the last line break.
            rows = [["".join(rng.choice(alphabet) for _ in range(rng.choice([0, 1, 2, 4]))) for _ in range(rng.choice([1, 2, 3]))] for _ in range(rng.choice([1, 2, 3]))]
            eol = rng.choice(["\n", "\r\n"])
            t = eol.join(",".join('"' + f.replace('"', '""') + '"' if rng.random() < 0.3 or any(c in f for c in ',"\n\r') else f for f in row) for row in rows)
            if rng.random() < 0.7:
                t += eol
            if rng.random() < 0.15 and t:
                i = rng.randrange(len(t))
                t = t[:i] + rng.choice(['"', ",", "\n", "\r", "a", ""]) + t[i + rng.randint(0, 1):]
        else:
            t = "".join(rng.choice(['a', 'b', ',', ',', '"', '"', '\n', '\r\n', '\r', ' ']) for _ in range(rng.randint(0, 12)))
        texts.append(t)
    refs = [rfc_parse(t) for t in texts]
    same = 0
    reasons = {"empty line": 0, "csv.reader keeps a stray quote or text after a quote": 0, "lone CR": 0}
    for t, r in zip(texts, refs):
        try:
            py = py_rows(t)
        except csv.Error:
            py = "E"
        mine = "E" if isinstance(r, str) else r
        if py == mine:
            same += 1
        elif "\r" in t.replace("\r\n", ""):
            reasons["lone CR"] += 1
        elif mine == "E":
            reasons["csv.reader keeps a stray quote or text after a quote"] += 1
        else:
            assert py != "E" and [x if x else [""] for x in py] == mine, (t, py, mine)
            reasons["empty line"] += 1
    got = lychdiff.run_lychee(args.lychee, "csv_parse", PROGRAM, ["p " + lychdiff.hx(t) for t in texts])
    lychdiff.compare(rep, "csv_parse", [repr(t) for t in texts], got, [r if isinstance(r, str) else show(r) for r in refs])
    rep.note("csv.reader in strict mode gives the same rows on %d of %d texts" % (same, len(texts)))
    for why, c in reasons.items():
        rep.note("%d texts differ from csv.reader by design: %s" % (c, why))
    rep.finish()


if __name__ == "__main__":
    main()
