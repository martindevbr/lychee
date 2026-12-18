// CSV text as rows of fields, following RFC 4180. import "std/csv"

fn __csv_fail(line int, what str) str {
	return "csv: ${what} on line ${line}"
}

// Parses CSV text into rows of fields. Fields may be quoted with ", a quote inside is
// written "", and a quoted field may hold commas and line breaks. Rows end with LF or
// CRLF; a final line break does not add an empty row. An empty line is a row with one
// empty field. A quote inside an unquoted field, text after a closing quote, and a
// quote that never closes are errors.
fn csv_parse(text str) ![][]str {
	rows := make([][]str, 0)
	n := len(text)
	i := 0
	line := 1
	while i < n {
		row := make([]str, 0)
		// One row: fields until a line break or the end of the text.
		while true {
			field := make([]byte, 0)
			if i < n && text[i] == '"' {
				i += 1
				while true {
					if i >= n { fail __csv_fail(line, "unterminated quote") }
					c := text[i]
					if c == '"' {
						if i + 1 < n && text[i + 1] == '"' {
							append(field, '"')
							i += 2
							continue
						}
						i += 1
						break
					}
					if c == 10 { line += 1 }
					append(field, c)
					i += 1
				}
				if i < n && text[i] != ',' && text[i] != 10 && !(text[i] == 13 && i + 1 < n && text[i + 1] == 10) {
					fail __csv_fail(line, "text after closing quote")
				}
			} else {
				while i < n && text[i] != ',' && text[i] != 10 && !(text[i] == 13 && i + 1 < n && text[i + 1] == 10) {
					if text[i] == '"' { fail __csv_fail(line, "quote inside unquoted field") }
					append(field, text[i])
					i += 1
				}
			}
			append(row, str(field))
			if i < n && text[i] == ',' {
				i += 1
				// A comma at the very end of the text still opens one last empty field.
				if i >= n {
					append(row, "")
					break
				}
				continue
			}
			break
		}
		// Consume the line break.
		if i < n && text[i] == 13 { i += 1 }
		if i < n && text[i] == 10 {
			i += 1
			line += 1
		}
		append(rows, row)
	}
	return rows
}

fn __csv_needs_quotes(s str) bool {
	for c in s {
		if c == ',' || c == '"' || c == 10 || c == 13 { return true }
	}
	return false
}

// Rows of fields as CSV text, one row per line ending in LF. A field is quoted only
// when it holds a comma, a quote or a line break.
fn csv_text(rows [][]str) str {
	out := make([]byte, 0)
	for row in rows {
		for i, f in row {
			if i > 0 { append(out, ',') }
			if __csv_needs_quotes(f) {
				append(out, '"')
				for c in f {
					if c == '"' { append(out, '"') }
					append(out, c)
				}
				append(out, '"')
			} else {
				push(out, f)
			}
		}
		append(out, 10)
	}
	return str(out)
}
