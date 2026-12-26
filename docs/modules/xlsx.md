# std/xlsx

Spreadsheets as Excel, LibreOffice, Google Sheets and others save them: `.xlsx` files, read and written.

```
xlsx_parse(data str) ![]Sheet             the sheets of a file, hidden ones too
xlsx_text(sheets []Sheet) !str            the bytes of a file with these sheets
xlsx_rows[T](sheet Sheet) ![]T            the rows as structs; the first one names the columns
xlsx_sheet[T](name str, rows []T) Sheet   the other way: structs, or rows of std/db

struct Sheet {
	name str
	rows [][]str        cells as text, every row of the same length
	widths []int        for writing: letters for each column; 0, or left out, fits the text
	formats []str       for writing: "0.00", "#,##0.00", "dd/mm/yyyy" for each column; "" by the look; "text"
	plain bool          for writing: the first row is no header in bold letters
}
```

```
import "std/fs"
import "std/xlsx"

struct Item { name str  unit_price float  since ?str }

fn main() ! {
	items := xlsx_rows[Item](xlsx_parse(read_file("stock.xlsx")?)?[0])?
	sums := Sheet{name: "Sums", rows: [["What", "How much"], ["all", fmt(fold(items, 0.0, (a, x) => a + x.unit_price), 2)]]}
	write_file("out.xlsx", xlsx_text([xlsx_sheet("Stock", items), sums])?)?
}
```

A larger program: [examples/totals.lych](../../examples/totals.lych).

## Reading

A cell is text: a number as `str` writes it (`12.5`, `3`, also where the file has `0.30000000000000004` for 0.3 or shows `1,250.00 €`), `true` or `false`, a date as `2026-12-22` or `2026-12-22 14:30:00`, a time as `14:30:00`, hours that go on after 24 as `36:00:00`, an error as `#N/A`. A formula gives the value that was saved with it, or `""` when the program that wrote the file did not calculate it. Seconds are the smallest part of a time. `rows[0]` is row 1; empty rows and cells between others are there as `""`, those after the last one are not. Formats, colours, comments, pictures and charts are left out; of merged cells the first has the value.

`xlsx_rows[T]` matches the names of columns to the fields without regard to capital letters, spaces and signs: `unit_price` takes "Unit price". Other columns and empty rows are skipped, and rows above the header must be empty. A missing column is an error unless the field is optional. An empty cell is `none`, or zero in a field that is not optional. Errors name the row as the spreadsheet does: `xlsx: Stock, row 6: field "unit_price": expected float, found "1,5"`. Fields are int, float, bool, byte, str, a `Decimal` of std/decimal for money, and optionals of these; keep a date in a `str`. `xlsx_sheet` writes a `Decimal` of up to 15 digits as a number.

## Writing

With the format `""`, `12.50` becomes a number that is shown so, `true` a boolean, `2026-12-22`, also with ` 14:30` or ` 14:30:00`, a date. Everything else is text: `007`, `+5`, numbers of more than 15 digits, a time alone. Give the format `"text"` where a number is a name, such as a version or a telephone number. Any other format belongs to numbers, dates and times in its column. `xlsx_sheet` makes every `str` field text; for a date or an amount kept in one, set its place in `sheet.formats`.

A text that starts with `=` stays text, so what a visitor typed cannot become a formula. There is no way to write formulas. `xlsx_text` fails for what spreadsheets refuse: names of sheets that are longer than 31 letters, appear twice or hold one of `[ ] : * ? / \`, more than 1,048,576 rows, 16,384 columns or 32,767 letters in a cell, and text that is not UTF-8.

In a server: `Response{status: 200, type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", body: data}`.

## Files from strangers

A file may unpack to 400 MB, and to 100 MB for each part. All sheets together may have 40 million cells, the empty ones between others counted and 8 more for each row, so one cell in the last corner of many sheets is an error and does not fill the memory. A part is read once, whoever names it. The worst files that were made to do harm, 150 KB that unpack to one part of 100 MB, took 5 seconds and 1.1 GB of memory: a server that takes uploads limits their size, and how many it reads at a time. The reader of XML knows no document types and no entities but the five of XML and letters by number, which ends the "billion laughs", and at most 100 elements inside each other. Damaged files end in an error. `tests/tools/fuzz_parsers.lych` changes parts and archives at random with every access to memory checked.

Old `.xls` files, `.xlsb`, `.ods` and files with a password are refused.

## Tests

[tests/xlsx.lych](../../tests/xlsx.lych) has files made by hand and one by openpyxl. [tests/tools/diff_xlsx.py](../../tests/tools/diff_xlsx.py) compares both directions with openpyxl, and the reading also with files by XlsxWriter, where these are installed. No file saved by Excel or LibreOffice themselves was tried.
