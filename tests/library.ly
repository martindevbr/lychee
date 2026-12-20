// Standard library beyond the core: environment, formatting, JSON, files.
// Run with: lychee test tests/library.ly
import "std/json"
import "std/fs"

// A program may reuse a library name. Its own code calls its version.
fn repeat(s str, n int) str {
	return "${n}x${s}"
}

fn round(n int) int {
	return n * 100
}

test "own functions with library names" {
	assert repeat("ab", 3) == "3xab"
	assert round(2) == 200
	// The library still uses its own repeat internally.
	assert pad_left("7", 3) == "  7"
	assert pad_right("7", 3) + "|" == "7  |"
}

test "numbers" {
	assert floor(2.7) == 2 && floor(-2.1) == -3 && floor(5.0) == 5
	assert ceil(2.1) == 3 && ceil(-2.7) == -2 && ceil(5.0) == 5
	assert fmt(3.14159, 2) == "3.14"
	assert fmt(2.5, 0) == "3"
	assert fmt(-0.456, 1) == "-0.5"
	assert fmt(12.0, 3) == "12.000"
	assert fmt(0.004, 2) == "0.00"
}

test "time and random" {
	a := time_ms()
	sleep(20)
	assert time_ms() - a >= 15
	assert unix_time() > 1700000000
	seen := make(map[int]bool)
	for i in 0..200 {
		r := random(10)
		assert r >= 0 && r < 10
		seen[r] = true
	}
	assert len(seen) > 5
	assert random(0) == 0
}

test "environment" {
	assert env("LYCHEE_DOES_NOT_EXIST_123") == none
	path := env("PATH") or ""
	assert len(path) > 0
	assert len(args()) == 0
}

test "json parse" {
	j := json_parse("{\"name\": \"pax\", \"n\": -12.5, \"ok\": true, \"none\": null, \"tags\": [1, 2, \"x\"], \"nested\": {\"a\": []}}")?
	match j {
		JObj(fields) {
			assert len(fields) == 6
			assert fields["name"] == JStr("pax")
			assert fields["n"] == JNum(-12.5)
			assert fields["ok"] == JBool(true)
			assert fields["none"] == JNull
			assert fields["tags"] == JList([JNum(1.0), JNum(2.0), JStr("x")])
		}
		else { fail "expected an object" }
	}
	assert (json_get(j, "name") or JNull) == JStr("pax")
	assert json_get(j, "missing") == none
	assert json_parse("  [ ]  ")? == JList([])
	assert json_parse("\"a\\n\\u00e9\\\"\"")? == JStr("a\né\"")
}

test "json errors" {
	msg := ""
	json_parse("{\"a\": }") catch e { msg = e }
	assert msg == "json: unexpected character at position 6"
	json_parse("[1, 2") catch e { msg = e }
	assert starts_with(msg, "json: expected ',' or ']'")
	json_parse("{\"a\": 1} x") catch e { msg = e }
	assert starts_with(msg, "json: unexpected text")
	json_parse("\"abc") catch e { msg = e }
	assert starts_with(msg, "json: unterminated string")
}

test "json text" {
	obj := make(map[str]Json)
	obj["id"] = JNum(7.0)
	obj["ratio"] = JNum(0.5)
	obj["name"] = JStr("a \"quoted\"\nline")
	obj["items"] = JList([JBool(false), JNull])
	text := json_text(JObj(obj))
	assert text == "{\"id\":7,\"ratio\":0.5,\"name\":\"a \\\"quoted\\\"\\nline\",\"items\":[false,null]}"
	assert json_parse(text)? == JObj(obj)
	assert json_quote("tab\there") == "\"tab\\there\""
}

test "json frees its memory" {
	before := live_objects()
	for i in 0..200 {
		j := json_parse("{\"list\": [1, 2, {\"deep\": [true, \"text ${i}\"]}], \"k\": \"v\"}")?
		assert len(json_text(j)) > 10
	}
	assert live_objects() == before
}

test "directories and appending" {
	dir := "lychee_test_dir"
	if !file_exists("${dir}/a.txt") { make_dir(dir) catch e { } }
	write_file("${dir}/b.txt", "one\n")?
	append_file("${dir}/b.txt", "two\n")?
	append_file("${dir}/a.txt", "x")?
	assert read_file("${dir}/b.txt")? == "one\ntwo\n"
	names := list_dir(dir)?
	assert names == ["a.txt", "b.txt"]
	delete_file("${dir}/a.txt")?
	delete_file("${dir}/b.txt")?
	assert len(list_dir(dir)?) == 0
	assert len(list_dir("no/such/dir") or ["x"]) == 1
}
