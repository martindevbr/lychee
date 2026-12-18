// JSON values, parsing and writing. import "std/json"

enum Json {
	JNull
	JBool(bool)
	JNum(float)
	JStr(str)
	JList([]Json)
	JObj(map[str]Json)
}

struct JsonReader {
	text str
	at int
}

fn __json_ws(r JsonReader) {
	while r.at < len(r.text) && __is_space(r.text[r.at]) { r.at += 1 }
}

fn __json_fail(r JsonReader, what str) str {
	return "json: ${what} at position ${r.at}"
}

fn __json_hex(c int) int {
	if c >= 48 && c <= 57 { return c - 48 }
	if c >= 97 && c <= 102 { return c - 87 }
	if c >= 65 && c <= 70 { return c - 55 }
	return -1
}

fn __json_is(r JsonReader, c int) bool {
	return r.at < len(r.text) && r.text[r.at] == c
}

// Consumes `word` when the text continues with it.
fn __json_word(r JsonReader, word str) bool {
	n := len(word)
	if r.at + n > len(r.text) { return false }
	for i in 0..n {
		if r.text[r.at + i] != word[i] { return false }
	}
	r.at += n
	return true
}

fn __json_string(r JsonReader) !str {
	out := make([]byte, 0)
	r.at += 1
	while true {
		if r.at >= len(r.text) { fail __json_fail(r, "unterminated string") }
		c := r.text[r.at]
		r.at += 1
		if c == '"' { break }
		if c != '\\' {
			append(out, c)
			continue
		}
		if r.at >= len(r.text) { fail __json_fail(r, "unterminated string") }
		e := r.text[r.at]
		r.at += 1
		if e == 'n' {
			append(out, 10)
		} else if e == 't' {
			append(out, 9)
		} else if e == 'r' {
			append(out, 13)
		} else if e == 'b' {
			append(out, 8)
		} else if e == 'f' {
			append(out, 12)
		} else if e == 'u' {
			if r.at + 4 > len(r.text) { fail __json_fail(r, "bad unicode escape") }
			cp := 0
			for k in 0..4 {
				h := __json_hex(r.text[r.at + k])
				if h < 0 { fail __json_fail(r, "bad unicode escape") }
				cp = cp * 16 + h
			}
			r.at += 4
			if cp < 128 {
				append(out, byte(cp))
			} else if cp < 2048 {
				append(out, byte(192 | (cp >> 6)))
				append(out, byte(128 | (cp & 63)))
			} else {
				append(out, byte(224 | (cp >> 12)))
				append(out, byte(128 | ((cp >> 6) & 63)))
				append(out, byte(128 | (cp & 63)))
			}
		} else {
			append(out, e)
		}
	}
	return str(out)
}

fn __json_value(r JsonReader) !Json {
	__json_ws(r)
	if r.at >= len(r.text) { fail __json_fail(r, "unexpected end") }
	c := r.text[r.at]
	if c == '"' { return JStr(__json_string(r)?) }
	if c == '{' {
		r.at += 1
		fields := make(map[str]Json)
		__json_ws(r)
		if __json_is(r, '}') {
			r.at += 1
			return JObj(fields)
		}
		while true {
			__json_ws(r)
			if !__json_is(r, '"') { fail __json_fail(r, "expected a key") }
			key := __json_string(r)?
			__json_ws(r)
			if !__json_is(r, ':') { fail __json_fail(r, "expected ':'") }
			r.at += 1
			fields[key] = __json_value(r)?
			__json_ws(r)
			if __json_is(r, ',') {
				r.at += 1
				continue
			}
			if __json_is(r, '}') {
				r.at += 1
				return JObj(fields)
			}
			fail __json_fail(r, "expected ',' or '}'")
		}
	}
	if c == '[' {
		r.at += 1
		items := make([]Json, 0)
		__json_ws(r)
		if __json_is(r, ']') {
			r.at += 1
			return JList(items)
		}
		while true {
			append(items, __json_value(r)?)
			__json_ws(r)
			if __json_is(r, ',') {
				r.at += 1
				continue
			}
			if __json_is(r, ']') {
				r.at += 1
				return JList(items)
			}
			fail __json_fail(r, "expected ',' or ']'")
		}
	}
	if __json_word(r, "true") { return JBool(true) }
	if __json_word(r, "false") { return JBool(false) }
	if __json_word(r, "null") { return JNull }
	start := r.at
	while r.at < len(r.text) {
		d := r.text[r.at]
		if !((d >= '0' && d <= '9') || d == '-' || d == '+' || d == '.' || d == 'e' || d == 'E') { break }
		r.at += 1
	}
	if r.at == start { fail __json_fail(r, "unexpected character") }
	x := parse_float(r.text[start..r.at]) catch e { fail __json_fail(r, "bad number") }
	return JNum(x)
}

// Parses a JSON document. Errors name the position.
fn json_parse(text str) !Json {
	r := JsonReader{text: text, at: 0}
	v := __json_value(r)?
	__json_ws(r)
	if r.at != len(text) { fail __json_fail(r, "unexpected text") }
	return v
}

fn __json_quote(buf []byte, s str) []byte {
	append(buf, '"')
	for c in s {
		if c == '"' {
			push(buf, "\\\"")
		} else if c == '\\' {
			push(buf, "\\\\")
		} else if c == 10 {
			push(buf, "\\n")
		} else if c == 13 {
			push(buf, "\\r")
		} else if c == 9 {
			push(buf, "\\t")
		} else if c < 32 {
			push(buf, " ")
		} else {
			append(buf, c)
		}
	}
	append(buf, '"')
	return buf
}

fn __json_write(buf []byte, j Json) []byte {
	match j {
		JNull { push(buf, "null") }
		JBool(b) { push(buf, str(b)) }
		JNum(x) {
			if x == float(int(x)) && x < 1000000000000000.0 && x > -1000000000000000.0 {
				push(buf, str(int(x)))
			} else {
				push(buf, str(x))
			}
		}
		JStr(s) { buf = __json_quote(buf, s) }
		JList(items) {
			append(buf, '[')
			for i, it in items {
				if i > 0 { append(buf, ',') }
				buf = __json_write(buf, it)
			}
			append(buf, ']')
		}
		JObj(fields) {
			append(buf, '{')
			first := true
			for k, v in fields {
				if !first { append(buf, ',') }
				first = false
				buf = __json_quote(buf, k)
				append(buf, ':')
				buf = __json_write(buf, v)
			}
			append(buf, '}')
		}
	}
	return buf
}

// Compact JSON text of a value.
fn json_text(j Json) str {
	return str(__json_write(make([]byte, 0), j))
}

// A string as a JSON literal, with quotes and escapes. For building JSON by hand.
fn json_quote(s str) str {
	return str(__json_quote(make([]byte, 0), s))
}

// The value of a key in an object, or none when absent or when j is not an object.
fn json_get(j Json, key str) ?Json {
	match j {
		JObj(fields) {
			if has(fields, key) { return fields[key] }
		}
		else { }
	}
	return none
}
