// std/csv. Run with: lychee test tests/csv.ly
import "std/csv"

fn fails(text str) bool {
	ok := true
	csv_parse(text) catch e { ok = false }
	return !ok
}

fn error_of(text str) str {
	msg := ""
	csv_parse(text) catch e { msg = e }
	return msg
}

test "plain rows" {
	assert csv_parse("a,b,c\n1,2,3\n")? == [["a", "b", "c"], ["1", "2", "3"]]
	assert csv_parse("a,b,c\n1,2,3")? == [["a", "b", "c"], ["1", "2", "3"]]
	assert csv_parse("single")? == [["single"]]
	assert csv_parse("one,two")? == [["one", "two"]]
	assert len(csv_parse("a\nb\nc\n")?) == 3
	assert csv_parse("  a , b ")? == [["  a ", " b "]]
}

test "empty input and empty fields" {
	assert len(csv_parse("")?) == 0
	assert csv_parse("\n")? == [[""]]
	assert csv_parse(",")? == [["", ""]]
	assert csv_parse(",,")? == [["", "", ""]]
	assert csv_parse("a,,c")? == [["a", "", "c"]]
	assert csv_parse("a,b,")? == [["a", "b", ""]]
	assert csv_parse("a,b,\n")? == [["a", "b", ""]]
	assert csv_parse(",a")? == [["", "a"]]
	assert csv_parse("a\n\nb")? == [["a"], [""], ["b"]]
	assert csv_parse("\"\"")? == [[""]]
	assert csv_parse("\"\",\"\"")? == [["", ""]]
}

test "line endings" {
	assert csv_parse("a,b\r\nc,d\r\n")? == [["a", "b"], ["c", "d"]]
	assert csv_parse("a,b\r\nc,d")? == [["a", "b"], ["c", "d"]]
	assert csv_parse("a,b\nc,d\r\ne,f\n")? == [["a", "b"], ["c", "d"], ["e", "f"]]
	assert csv_parse("a\r\n\r\nb\r\n")? == [["a"], [""], ["b"]]
	assert csv_parse("a,\r\n")? == [["a", ""]]
}

test "quoted fields" {
	assert csv_parse("\"a,b\",c")? == [["a,b", "c"]]
	assert csv_parse("\"say \"\"hi\"\"\",x")? == [["say \"hi\"", "x"]]
	assert csv_parse("\"line1\nline2\",x\ny,z\n")? == [["line1\nline2", "x"], ["y", "z"]]
	assert csv_parse("\"line1\r\nline2\"\r\nnext\r\n")? == [["line1\r\nline2"], ["next"]]
	assert csv_parse("\"\"\"\"")? == [["\""]]
	assert csv_parse("\"a\",\"b\"\n")? == [["a", "b"]]
	assert csv_parse("x,\"\"\n")? == [["x", ""]]
	assert csv_parse("\"  spaced  \"")? == [["  spaced  "]]
	assert csv_parse("\"é,ü\"")? == [["é,ü"]]
	assert csv_parse("\"a\"\n\"b\"")? == [["a"], ["b"]]
}

test "parse errors" {
	assert fails("\"abc")
	assert fails("a,\"abc")
	assert fails("\"abc\"\"")
	assert fails("a\"b")
	assert fails("a,b\"c,d")
	assert fails("\"a\"b")
	assert fails("\"a\" ,b")
	assert fails("x\"")
	assert !fails("\"a\"")
	assert error_of("a,b\nc\"d") == "csv: quote inside unquoted field on line 2"
	assert error_of("a\n\"never closes\n") == "csv: unterminated quote on line 3"
	assert error_of("\"a\"x") == "csv: text after closing quote on line 1"
}

test "csv text quotes only when needed" {
	assert csv_text([["a", "b"], ["c", "d"]]) == "a,b\nc,d\n"
	assert csv_text([["a,b", "c"]]) == "\"a,b\",c\n"
	assert csv_text([["say \"hi\""]]) == "\"say \"\"hi\"\"\"\n"
	assert csv_text([["two\nlines", "x"]]) == "\"two\nlines\",x\n"
	assert csv_text([["cr\rhere"]]) == "\"cr\rhere\"\n"
	assert csv_text([["plain", " spaced ", "ünï"]]) == "plain, spaced ,ünï\n"
	assert csv_text([["", ""]]) == ",\n"
	assert csv_text([[""]]) == "\n"
	assert csv_text(make([][]str, 0)) == ""
	assert csv_text([["a"], ["b"]]) == "a\nb\n"
}

test "text round trip" {
	rows := [["name", "note"], ["Ann", "likes \"quotes\", commas"], ["Bob", "two\nlines"], ["", ""], ["x", ""], ["", "y"], ["\"", ","], ["a\r\nb", "c"]]
	text := csv_text(rows)
	assert csv_parse(text)? == rows
	assert csv_text(csv_parse(text)?) == text
	one := [["", "", ""]]
	assert csv_parse(csv_text(one))? == one
	assert csv_parse(csv_text([[""]]))? == [[""]]
}

test "csv frees its memory" {
	before := live_objects()
	for i in 0..200 {
		rows := [["id", "text"], ["${i}", "a \"b\", c"], ["x", "multi\nline"]]
		parsed := csv_parse(csv_text(rows))?
		assert parsed == rows
		bad := csv_parse("a,\"broken") or [["none"]]
		assert len(bad) == 1
	}
	assert live_objects() == before
}
