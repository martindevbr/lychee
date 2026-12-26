# std/csv

```
csv_parse(text str) ![][]str            RFC 4180 rows of fields
csv_text(rows [][]str) str              one row per line, LF line ends, quotes only where needed

csv_open(path str) !CsvReader           a file, one row at a time
csv_from(more fn() !?str) CsvReader     the same for any source: pieces cut anywhere, none at the end
csv_row(c CsvReader) !?[]str            the next row, none after the last
csv_row_as[T](c CsvReader) !?T          the next row as a struct; the first row names the columns
csv_row_with[T](c CsvReader, decimal str) !?T   the same with the sign before the decimals: "1,234" is 1.234 with ","
csv_close(c CsvReader)                  only to stop before the end, which closes the file by itself
```

`csv_parse` accepts LF or CRLF, quoted fields with `""` for a quote, and commas and line breaks inside quotes. A final line break adds no row. An empty line is a row holding one empty field. A CR that is not followed by LF is data, as RFC 4180 has it, and a byte order mark at the start of a file is part of the first field. `csv_parse(csv_text(rows))` gives `rows` back whatever bytes the fields hold, except that a row with no field at all is written as an empty line and so comes back with one empty field. Python's `csv` module differs in three places: it reads an empty line as a row without fields, keeps a stray quote as data where `csv_parse` fails, and ends a row at a lone CR (`tests/tools/diff_csv.py` counts them). It fails on an unterminated quote, text after a closing quote, and a quote inside an unquoted field. The error names the line.

## Row by row

`csv_parse` holds the whole text and all rows. For a large file, or one that is still coming, read a row at a time:

```
import "std/csv"

struct Sale { date str  unit_price float  quantity int  note ?str }

fn main() ! {
	total := 0.0
	c := csv_open("sales.csv")?
	while s := csv_row_as[Sale](c)? { total += s.unit_price * s.quantity }
	println(total)
}
```

`csv_from` takes a function that gives the next piece of the text, and `none` at the end. So rows come from whatever the library reads in pieces:

```
s := http_stream("GET", url, make(map[str]str), "")?
c := csv_from(() => http_piece(s)?)              // std/http

c = csv_from(() => {                             // standard input
	b := read_bytes(65536)
	if len(b) == 0 { return none }
	return str(b)
})
```

The rows and errors are those of `csv_parse`, but for one thing: a byte order mark at the start is left out. The rows before a fault have been read by then, and the error comes again with each later call. `c.line` is the line on which the last row began. A row may have 16 MB, `c.max = n` changes that: it ends a quote that is never closed, whose field would be the rest of the file.

**Structs.** A field `unit_price` takes the column "unit_price" or "Unit price"; without regard to capital letters, spaces and signs, as `xlsx_rows` does. Other columns and empty lines are left out. A missing column is an error unless the field is optional. An empty cell, or one that a short row lacks, is `none`, or zero in a field that is not optional. A value that does not fit is an error, `csv: line 3: field "unit_price": expected float, found "1,5"`, and the next call goes on with the next row. Lines before the header can be read with `csv_row` first.

**Cost.** Memory is that of the longest row and some 64 KB. The totals of a file of 100 MB and 1.66 million rows ([csv.lych](../../docs/bench/csv.lych)), whole process, median of 11 runs in turns on Windows, 22 December 2026, with other work on the machine:

| | Time | Memory |
|---|---|---|
| `csv_row_as` | 0.32 s | 4 MB |
| `csv_row` | 0.40 s | 4 MB |
| `csv_parse(read_file(path)?)?` | 0.60 s | 1,303 MB |
| Go, encoding/csv ([csv.go](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/bench/csv.go)) | 0.50 s | 13 MB |

`tests/tools/diff_csv.py` compares `csv_row` with `csv_parse`, and that with Python, on random texts cut at every byte.
