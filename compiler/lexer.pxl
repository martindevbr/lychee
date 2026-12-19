// Source text to tokens, following src/lexer.rs. Newlines end statements, so a Newline
// token is emitted after a line whose last token can end a statement, unless the line
// break sits inside ( ) or [ ]. Braces open a fresh context.
//
// Unlike the Rust lexer, comments are kept as TK_COMMENT tokens, and every token records
// whether a blank line precedes it, so that the formatter can preserve both.

const TK_INT = 1
const TK_FLOAT = 2
const TK_STR = 3
const TK_IDENT = 4
const TK_KW = 5
const TK_SYM = 6
const TK_NL = 7
const TK_EOF = 8
const TK_COMMENT = 9
const TK_CHAR = 10

const PX_INT_MAX = 9223372036854775807

struct PxTok {
	kind int
	// Identifier, keyword or symbol text; number and character literals as written;
	// a comment from `//` to the end of the line, without trailing spaces.
	text str
	// Value of an integer or character literal.
	val int
	line int
	col int
	// Line of the last character: differs from line for a string that spans lines.
	end_line int
	// Pieces of a string literal.
	parts []PxLexPart
	// For a comment: nothing else precedes it on its line.
	own_line bool
	// At least one empty line separates this token from the previous one.
	blank bool
}

// One piece of a string literal: literal text exactly as written (escapes kept), or the
// tokens of a `${ }` interpolation.
struct PxLexPart {
	code bool
	raw str
	toks []PxTok
}

// A compiler diagnostic: `file:line:col CODE message | fix: hint`.
struct PxDiag {
	file str
	line int
	col int
	code str
	msg str
	fix str
}

fn px_diag_text(d PxDiag) str {
	s := "${d.file}:${d.line}:${d.col} ${d.code} ${d.msg}"
	if d.fix != "" { s = "${s} | fix: ${d.fix}" }
	return s
}

struct PxLexer {
	src str
	i int
	line int
	col int
	toks []PxTok
	kws map[str]bool
	// Bracket depth per brace context; newlines end statements only at depth 0.
	depth []int
	// Line breaks since the last token, and whether the current line has a token yet.
	nls int
	line_used bool
	// The last token (comments excepted) can end a statement.
	ends bool
	err_line int
	err_col int
	err_msg str
	err_fix str
}

struct PxLexOut {
	toks []PxTok
	diags []PxDiag
}

fn px_keywords() map[str]bool {
	m := make(map[str]bool)
	for k in split("fn struct enum match extern import const global test if else while for in return fail break continue assert var true false none catch or", " ") { m[k] = true }
	return m
}

fn px_lexer_new(src str, line int, col int, kws map[str]bool) PxLexer {
	return PxLexer{src: src, i: 0, line: line, col: col, toks: make([]PxTok, 0), kws: kws, depth: [0]}
}

// Lexes a whole file. On an error the token list is incomplete and diags holds one entry.
fn px_lex(src str, file str) PxLexOut {
	lx := px_lexer_new(src, 1, 1, px_keywords())
	out := PxLexOut{toks: lx.toks, diags: make([]PxDiag, 0)}
	px_lex_run(lx) catch e {
		append(out.diags, PxDiag{file: file, line: lx.err_line, col: lx.err_col, code: "E001", msg: lx.err_msg, fix: lx.err_fix})
	}
	out.toks = lx.toks
	return out
}

// Records an error and returns its message, for `fail px_lex_fail(...)`.
fn px_lex_fail(lx PxLexer, line int, col int, msg str, fix str) str {
	lx.err_line = line
	lx.err_col = col
	lx.err_msg = msg
	lx.err_fix = fix
	return msg
}

fn px_ends_stmt(kind int, text str) bool {
	if kind == TK_INT || kind == TK_FLOAT || kind == TK_STR || kind == TK_IDENT || kind == TK_CHAR { return true }
	if kind == TK_KW { return text == "return" || text == "break" || text == "continue" || text == "none" || text == "true" || text == "false" }
	if kind == TK_SYM { return text == ")" || text == "]" || text == "}" || text == "?" || text == "!" || text == "++" || text == "--" }
	return false
}

fn px_push(lx PxLexer, t PxTok) {
	t.blank = lx.nls >= 2
	t.end_line = lx.line
	if t.kind == TK_COMMENT {
		t.own_line = !lx.line_used
	} else {
		lx.ends = px_ends_stmt(t.kind, t.text)
	}
	lx.nls = 0
	lx.line_used = true
	append(lx.toks, t)
}

fn px_bump(lx PxLexer) {
	if lx.src[lx.i] == '\n' {
		lx.line += 1
		lx.col = 1
	} else {
		lx.col += 1
	}
	lx.i += 1
}

fn px_is_digit(c int) bool {
	return c >= '0' && c <= '9'
}

fn px_is_ident_start(c int) bool {
	return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_'
}

fn px_hex(c int) int {
	if c >= '0' && c <= '9' { return c - '0' }
	if c >= 'a' && c <= 'f' { return c - 'a' + 10 }
	if c >= 'A' && c <= 'F' { return c - 'A' + 10 }
	return -1
}

// A byte as the character of the same number, UTF-8 encoded, as Rust's `c as char` prints.
fn px_latin1(c int) str {
	if c < 128 { return chr(c) }
	return str([byte(192 | (c >> 6)), byte(128 | (c & 63))])
}

// Byte at i, or 0 past the end.
fn px_at(s str, i int) int {
	if i < len(s) { return s[i] }
	return 0
}

// Length of the symbol starting with c, d: 2, 1, or 0 when c starts no symbol.
fn px_sym_len(c int, d int) int {
	if c == '+' {
		if d == '+' || d == '=' { return 2 }
		return 1
	}
	if c == '-' {
		if d == '-' || d == '=' || d == '>' { return 2 }
		return 1
	}
	if c == ':' || c == '=' || c == '!' || c == '*' || c == '/' {
		if d == '=' { return 2 }
		return 1
	}
	if c == '<' || c == '>' {
		if d == '=' || d == c { return 2 }
		return 1
	}
	if c == '&' || c == '|' || c == '.' {
		if d == c { return 2 }
		return 1
	}
	if c == '%' || c == '^' || c == '(' || c == ')' || c == '[' || c == ']' || c == '{' || c == '}' || c == ',' || c == ';' || c == '?' { return 1 }
	return 0
}

fn px_lex_run(lx PxLexer) ! {
	src := lx.src
	n := len(src)
	while lx.i < n {
		c := src[lx.i]
		if c == ' ' || c == '\t' || c == '\r' {
			lx.i += 1
			lx.col += 1
			continue
		}
		line := lx.line
		col := lx.col
		if c == '/' && px_at(src, lx.i + 1) == '/' {
			start := lx.i
			while lx.i < n && src[lx.i] != '\n' { lx.i += 1 }
			lx.col += lx.i - start
			px_push(lx, PxTok{kind: TK_COMMENT, text: trim(src[start..lx.i]), line: line, col: col})
			continue
		}
		if c == '\n' {
			lx.i += 1
			lx.line += 1
			lx.col = 1
			lx.nls += 1
			lx.line_used = false
			if lx.depth[len(lx.depth) - 1] == 0 && lx.ends {
				append(lx.toks, PxTok{kind: TK_NL, text: "", line: line, col: col, end_line: line})
				lx.ends = false
			}
			continue
		}
		if px_is_digit(c) {
			px_lex_number(lx, line, col)?
			continue
		}
		if px_is_ident_start(c) {
			start := lx.i
			while lx.i < n && (px_is_ident_start(src[lx.i]) || px_is_digit(src[lx.i])) { lx.i += 1 }
			lx.col += lx.i - start
			word := src[start..lx.i]
			kind := TK_IDENT
			if has(lx.kws, word) { kind = TK_KW }
			px_push(lx, PxTok{kind: kind, text: word, line: line, col: col})
			continue
		}
		if c == '"' {
			px_bump(lx)
			parts := px_lex_string(lx, line, col)?
			px_push(lx, PxTok{kind: TK_STR, text: "", line: line, col: col, parts: parts})
			continue
		}
		if c == '\'' {
			start := lx.i
			px_bump(lx)
			bad_fix := "write one byte between single quotes: 'a', '\\n', '\\\\' for a backslash, '\\'' for a quote"
			if lx.i + 1 >= n { fail px_lex_fail(lx, line, col, "malformed character literal", bad_fix) }
			v := int(src[lx.i])
			px_bump(lx)
			if v == '\\' {
				e := int(src[lx.i])
				px_bump(lx)
				v = px_escape(lx, e, line, col)?
			}
			if lx.i >= n { fail px_lex_fail(lx, line, col, "malformed character literal", bad_fix) }
			q := src[lx.i]
			px_bump(lx)
			if q != '\'' { fail px_lex_fail(lx, line, col, "malformed character literal", bad_fix) }
			px_push(lx, PxTok{kind: TK_CHAR, text: src[start..lx.i], val: v, line: line, col: col})
			continue
		}
		k := px_sym_len(c, px_at(src, lx.i + 1))
		if k == 0 { fail px_lex_fail(lx, line, col, "unexpected character '${px_latin1(c)}'", "") }
		s := src[lx.i..lx.i + k]
		lx.i += k
		lx.col += k
		top := len(lx.depth) - 1
		if s == "(" || s == "[" {
			lx.depth[top] += 1
		} else if s == ")" || s == "]" {
			lx.depth[top] -= 1
		} else if s == "{" {
			append(lx.depth, 0)
		} else if s == "}" {
			if top > 0 { remove(lx.depth, top) }
		}
		px_push(lx, PxTok{kind: TK_SYM, text: s, line: line, col: col})
	}
	if lx.ends { append(lx.toks, PxTok{kind: TK_NL, text: "", line: lx.line, col: lx.col, end_line: lx.line}) }
	append(lx.toks, PxTok{kind: TK_EOF, text: "", line: lx.line, col: lx.col, end_line: lx.line})
}

fn px_lex_number(lx PxLexer, line int, col int) ! {
	src := lx.src
	n := len(src)
	start := lx.i
	if src[lx.i] == '0' && (px_at(src, lx.i + 1) == 'x' || px_at(src, lx.i + 1) == 'X') {
		lx.i += 2
		u := 0
		digits := 0
		while lx.i < n && (px_hex(src[lx.i]) >= 0 || src[lx.i] == '_') {
			c := src[lx.i]
			lx.i += 1
			if c == '_' { continue }
			digits += 1
			if digits > 16 {
				lx.col += lx.i - start
				fail px_lex_fail(lx, line, col, "integer literal does not fit in 64 bits", "")
			}
			u = u * 16 + px_hex(c)
		}
		lx.col += lx.i - start
		px_push(lx, PxTok{kind: TK_INT, text: src[start..lx.i], val: u, line: line, col: col})
		return
	}
	v := 0
	while lx.i < n && (px_is_digit(src[lx.i]) || src[lx.i] == '_') {
		c := src[lx.i]
		lx.i += 1
		if c == '_' { continue }
		d := c - '0'
		if v > 922337203685477580 || (v == 922337203685477580 && d > 7) {
			v = PX_INT_MAX
		} else {
			v = v * 10 + d
		}
	}
	// A fraction needs a digit after the dot, so that `0..n` stays a range.
	fraction := px_at(src, lx.i) == '.' && px_is_digit(px_at(src, lx.i + 1))
	if fraction || px_exponent_at(src, lx.i) {
		if fraction {
			lx.i += 1
			while lx.i < n && px_is_digit(src[lx.i]) { lx.i += 1 }
		}
		if px_exponent_at(src, lx.i) {
			lx.i += 2
			while lx.i < n && px_is_digit(src[lx.i]) { lx.i += 1 }
		}
		lx.col += lx.i - start
		px_push(lx, PxTok{kind: TK_FLOAT, text: src[start..lx.i], line: line, col: col})
		return
	}
	lx.col += lx.i - start
	text := src[start..lx.i]
	if v == PX_INT_MAX && text != "9223372036854775807" { fail px_lex_fail(lx, line, col, "integer literal does not fit in 64 bits", "") }
	px_push(lx, PxTok{kind: TK_INT, text: text, val: v, line: line, col: col})
}

fn px_exponent_at(s str, k int) bool {
	c := px_at(s, k)
	if c != 'e' && c != 'E' { return false }
	d := px_at(s, k + 1)
	if px_is_digit(d) { return true }
	return (d == '-' || d == '+') && px_is_digit(px_at(s, k + 2))
}

// The byte an escape stands for.
fn px_escape(lx PxLexer, c int, line int, col int) !int {
	if c == 'n' { return 10 }
	if c == 't' { return 9 }
	if c == 'r' { return 13 }
	if c == '0' { return 0 }
	if c == '\\' || c == '"' || c == '\'' || c == '$' { return c }
	fail px_lex_fail(lx, line, col, "unknown escape '\\${chr(c)}'", "valid escapes: \\n \\t \\r \\0 \\\\ \\\" \\' \\$")
}

// Reads a string body after the opening quote. `${expr}` becomes a code part.
fn px_lex_string(lx PxLexer, line int, col int) ![]PxLexPart {
	src := lx.src
	n := len(src)
	parts := make([]PxLexPart, 0)
	start := lx.i
	open_fix := "close the string with \""
	while true {
		if lx.i >= n { fail px_lex_fail(lx, line, col, "unterminated string", open_fix) }
		c := src[lx.i]
		px_bump(lx)
		if c == '"' { break }
		if c == '\\' {
			if lx.i >= n { fail px_lex_fail(lx, line, col, "unterminated string", open_fix) }
			e := int(src[lx.i])
			px_bump(lx)
			if e == 'x' {
				// \xNN: one byte given as two hex digits.
				if px_hex(px_at(src, lx.i)) < 0 || px_hex(px_at(src, lx.i + 1)) < 0 { fail px_lex_fail(lx, line, col, "\\x needs two hex digits", "write a byte as \\x41") }
				px_bump(lx)
				px_bump(lx)
				continue
			}
			px_escape(lx, e, line, col)?
			continue
		}
		if c == '$' && px_at(src, lx.i) == '{' {
			raw := src[start..lx.i - 1]
			px_bump(lx)
			code_line := lx.line
			code_col := lx.col
			from := lx.i
			depth := 1
			while depth > 0 {
				if lx.i >= n { fail px_lex_fail(lx, line, col, "unterminated string", open_fix) }
				d := src[lx.i]
				px_bump(lx)
				if d == '{' {
					depth += 1
				} else if d == '}' {
					depth -= 1
				} else if d == '"' {
					// Skip a nested string literal inside the expression.
					while true {
						if lx.i >= n { fail px_lex_fail(lx, line, col, "unterminated string", open_fix) }
						q := src[lx.i]
						px_bump(lx)
						if q == '\\' && lx.i < n {
							px_bump(lx)
						} else if q == '"' {
							break
						}
					}
				}
			}
			if raw != "" { append(parts, PxLexPart{code: false, raw: raw}) }
			sub := px_lexer_new(src[from..lx.i - 1], code_line, code_col, lx.kws)
			px_lex_run(sub) catch e {
				lx.err_line = sub.err_line
				lx.err_col = sub.err_col
				lx.err_fix = sub.err_fix
				lx.err_msg = sub.err_msg
				fail e
			}
			append(parts, PxLexPart{code: true, toks: sub.toks})
			start = lx.i
			continue
		}
	}
	raw := src[start..lx.i - 1]
	if raw != "" || len(parts) == 0 { append(parts, PxLexPart{code: false, raw: raw}) }
	return parts
}
