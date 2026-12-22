# std/csv

```
csv_parse(text str) ![][]str            RFC 4180 rows of fields
csv_text(rows [][]str) str              one row per line, LF line ends, quotes only where needed
```

`csv_parse` accepts LF or CRLF, quoted fields with `""` for a quote, and commas and line breaks inside quotes. A final line break adds no row. An empty line is a row holding one empty field. A CR that is not followed by LF is data, as RFC 4180 has it, and a byte order mark at the start of a file is part of the first field. `csv_parse(csv_text(rows))` gives `rows` back whatever bytes the fields hold, except that a row with no field at all is written as an empty line and so comes back with one empty field. Python's `csv` module differs in three places: it reads an empty line as a row without fields, keeps a stray quote as data where `csv_parse` fails, and ends a row at a lone CR (`tests/tools/diff_csv.py` counts them). It fails on an unterminated quote, text after a closing quote, and a quote inside an unquoted field. The error names the line.
