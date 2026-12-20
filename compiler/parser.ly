// Tokens to syntax tree, following src/parser.rs: the same language, the same error
// messages and fix hints. Foreign forms the compiler accepts are rewritten to the
// canonical form while parsing (see docs/SELFHOST.md for the list).
//
// Errors are values: px_parse returns a PxParsed whose diags list holds at most 10
// entries. After a syntax error, parsing resumes at the next top-level item that starts
// in column 1, as the Rust parser does.

import "lexer.ly"
import "ast.ly"

struct PxParser {
	// tokens without comments
	toks []PxTok
	i int
	// True while parsing an `if`/`while`/`for`/`match` header, where `Name {` starts the block.
	no_struct bool
	file str
	// comments, and for each token the range of comments just before it
	cmts []PxTok
	cs []int
	ce []int
	// comments passed over and not yet attached to a node
	pending []PxTok
	ids PxIds
	// enums declared in this file, for `Shape.Circle(x)`
	enums map[str]bool
	// calls written with method syntax and the name as written, settled once the file's
	// functions and struct fields are known (px_settle_methods)
	methods []PxCall
	method_names []str
	// id of the last `Shape.Dot` rewritten to `Dot`, which is not a name for `:=`
	qualified int
	// rewrites the checker needs to undo, by node id (shared with the parsers of `${ }`)
	notes map[int]PxNote
	err_line int
	err_col int
	err_msg str
	err_fix str
}

// Lexes and parses one file.
fn px_parse(src str, file str) PxParsed {
	lx := px_lex(src, file)
	if len(lx.diags) > 0 {
		return PxParsed{file: file, unit: PxUnit{items: [], tail: []}, ids: PxIds{lines: [], cols: []}, diags: lx.diags}
	}
	return px_parse_tokens(lx.toks, file)
}

fn px_parser_new(toks []PxTok, file str, ids PxIds, enums map[str]bool, notes map[int]PxNote) PxParser {
	p := PxParser{toks: make([]PxTok, 0), i: 0, file: file, cmts: make([]PxTok, 0), cs: make([]int, 0), ce: make([]int, 0), pending: make([]PxTok, 0), ids: ids, enums: enums, qualified: -1, notes: notes}
	start := 0
	for t in toks {
		if t.kind == TK_COMMENT {
			append(p.cmts, t)
		} else {
			append(p.toks, t)
			append(p.cs, start)
			append(p.ce, len(p.cmts))
			start = len(p.cmts)
		}
	}
	for k in 0..p.ce[0] { append(p.pending, p.cmts[k]) }
	return p
}

fn px_parse_tokens(toks []PxTok, file str) PxParsed {
	enums := make(map[str]bool)
	for k, t in toks {
		if t.kind == TK_KW && t.text == "enum" && k + 1 < len(toks) && toks[k + 1].kind == TK_IDENT { enums[toks[k + 1].text] = true }
	}
	p := px_parser_new(toks, file, PxIds{lines: make([]int, 0), cols: make([]int, 0)}, enums, make(map[int]PxNote))
	unit := PxUnit{items: make([]PxItem, 0), tail: []}
	diags := make([]PxDiag, 0)
	while true {
		px_skip_nl(p)
		if px_kind(p) == TK_EOF { break }
		lead := px_take_lead(p, len(unit.items) == 0)
		start := px_tok(p)
		k := px_item(p) catch e {
			append(diags, PxDiag{file: file, line: p.err_line, col: p.err_col, code: "E001", msg: p.err_msg, fix: p.err_fix})
			if len(diags) >= 10 { break }
			p.no_struct = false
			while true {
				px_next(p)
				t := px_tok(p)
				if t.kind == TK_EOF { break }
				if t.kind == TK_KW && t.col == 1 && (t.text == "fn" || t.text == "struct" || t.text == "enum" || t.text == "const" || t.text == "import" || t.text == "extern" || t.text == "test") { break }
			}
			p.pending = []
			continue
		}
		trail := px_take_trail(p)
		append(unit.items, PxItem{id: px_id(p, start), k: k, lead: lead, trail: trail})
	}
	unit.tail = px_take_tail(p, len(unit.items) == 0)
	px_settle_methods(p, unit)
	return PxParsed{file: file, unit: unit, ids: p.ids, diags: diags, notes: p.notes}
}

// Names the checker knows without a declaration: builtins and the core library.
fn px_core_names() map[str]bool {
	m := make(map[str]bool)
	for n in split("print println len append remove make str int byte float sqrt has delete keys sort contains flush exit bytes chr push min max abs find_from find starts_with ends_with split join trim replace lower upper parse_int sort_ints sort_strs parse_float live_objects args read_line time_ms unix_time sleep random env floor ceil round fmt repeat pad_left pad_right", " ") { m[n] = true }
	return m
}

// `x.f(a)` is parsed as `f(x, a)`. Once the whole file is known, each such call is
// settled as the checker would read it:
// - x is a plain name and some struct of the file has a function field f: a call
//   through that field, printed `x.f(a)`;
// - f is a function of the file: `f(x, a)`;
// - f is a builtin or core function, or a foreign name for one (`x.length()` is
//   `len(x)`), or x is not a plain name: `f(x, a)`;
// - otherwise x may hold a struct with a function field declared in another file, so
//   the call keeps its method syntax.
fn px_settle_methods(p PxParser, unit PxUnit) {
	if len(p.methods) == 0 { return }
	fns := make(map[str]bool)
	fields := make(map[str]bool)
	for it in unit.items {
		match it.k {
			ItFn(f) { fns[f.name] = true }
			ItStruct(name, ms, tail) {
				for m in ms {
					match m.types[0] {
						TyFn(ps, r, fl) { fields[m.name] = true }
						else { }
					}
				}
			}
			else { }
		}
	}
	core := px_core_names()
	for k, c in p.methods {
		written := p.method_names[k]
		plain := false
		match c.args[0].k {
			ExIdent(n) { plain = true }
			else { }
		}
		if plain && has(fields, written) {
			c.name = written
			c.method = true
		} else if has(fns, written) {
			c.name = written
		} else if plain && !has(core, written) && c.name == written {
			c.method = true
		}
	}
}

// ---- layout of bracketed items ----

fn px_items_new() PxItems {
	return PxItems{breaks: make([]bool, 0), leads: make([][]str, 0), trails: make([]str, 0), tail: make([]str, 0), close_nl: false}
}

// True when the current token starts a line after the previous token ended.
fn px_line_break(p PxParser) bool {
	return p.i > 0 && px_tok(p).line > p.toks[p.i - 1].end_line
}

// Gives the comments passed over since the previous item: one at the end of the previous
// item's line becomes its trail, the others go to out (lines above what comes next).
fn px_items_comments(p PxParser, it PxItems, out []str) []str {
	for c in p.pending {
		if !c.own_line && len(it.trails) > 0 && it.trails[len(it.trails) - 1] == "" {
			it.trails[len(it.trails) - 1] = c.text
		} else {
			append(out, c.text)
		}
	}
	if len(p.pending) > 0 { p.pending = [] }
	return out
}

// True when the last item has a trailing comment, so what follows must start a line.
fn px_after_trail(it PxItems) bool {
	return len(it.trails) > 0 && it.trails[len(it.trails) - 1] != ""
}

// Called before each item. Comments always end up before a line break, also those
// written inside an item's expression, which move to the end of the item.
fn px_item_start(p PxParser, it PxItems) {
	leads := px_items_comments(p, it, make([]str, 0))
	append(it.breaks, px_line_break(p) || px_after_trail(it) || len(leads) > 0)
	append(it.leads, leads)
	append(it.trails, "")
}

// Called at the closing bracket, before it is consumed.
fn px_items_close(p PxParser, it PxItems) {
	it.tail = px_items_comments(p, it, it.tail)
	it.close_nl = px_line_break(p) || px_after_trail(it) || len(it.tail) > 0
}

// ---- token access ----

fn px_tok(p PxParser) PxTok {
	return p.toks[p.i]
}

fn px_kind(p PxParser) int {
	return p.toks[p.i].kind
}

fn px_peek_at(p PxParser, k int) PxTok {
	return p.toks[min(p.i + k, len(p.toks) - 1)]
}

// Returns the current token and moves to the next one, collecting the comments between.
fn px_next(p PxParser) PxTok {
	t := p.toks[p.i]
	if p.i < len(p.toks) - 1 {
		p.i += 1
		for k in p.cs[p.i]..p.ce[p.i] { append(p.pending, p.cmts[k]) }
	}
	return t
}

fn px_is_sym(p PxParser, s str) bool {
	t := p.toks[p.i]
	return t.kind == TK_SYM && t.text == s
}

fn px_is_kw(p PxParser, s str) bool {
	t := p.toks[p.i]
	return t.kind == TK_KW && t.text == s
}

fn px_is_ident(p PxParser, s str) bool {
	t := p.toks[p.i]
	return t.kind == TK_IDENT && t.text == s
}

fn px_tok_is_sym(t PxTok, s str) bool {
	return t.kind == TK_SYM && t.text == s
}

fn px_eat_sym(p PxParser, s str) bool {
	if px_is_sym(p, s) {
		px_next(p)
		return true
	}
	return false
}

fn px_eat_kw(p PxParser, s str) bool {
	if px_is_kw(p, s) {
		px_next(p)
		return true
	}
	return false
}

// Skips line ends and semicolons; returns how many line ends it skipped.
fn px_skip_nl(p PxParser) int {
	n := 0
	while true {
		t := p.toks[p.i]
		if t.kind == TK_NL {
			n += 1
		} else if !(t.kind == TK_SYM && t.text == ";") {
			return n
		}
		px_next(p)
	}
}

fn px_describe(t PxTok) str {
	k := t.kind
	if k == TK_INT || k == TK_CHAR { return "number ${t.val}" }
	if k == TK_FLOAT { return "number ${px_float_text(t.text)}" }
	if k == TK_STR { return "string" }
	if k == TK_IDENT || k == TK_SYM { return "'${t.text}'" }
	if k == TK_KW { return "keyword '${t.text}'" }
	if k == TK_NL { return "end of line" }
	return "end of file"
}

// A float literal as Rust prints its value: plain decimal digits, no exponent, no
// trailing zeros (1.50 is 1.5, 2.0 is 2, 1e3 is 1000). Exact for literals of up to 15
// significant digits, where the shortest round-trip form is the literal itself.
fn px_float_text(raw str) str {
	digits := make([]byte, 0)
	point := -1
	exp := 0
	k := 0
	while k < len(raw) {
		c := raw[k]
		if c == 'e' || c == 'E' {
			exp = parse_int(raw[k + 1..]) or 0
			break
		}
		if c == '.' {
			point = len(digits)
		} else if c != '_' {
			append(digits, c)
		}
		k += 1
	}
	if point < 0 { point = len(digits) }
	point += exp
	// Integer part: digits before the point, padded with zeros.
	out := make([]byte, 0)
	for j in 0..max(point, 0) {
		if j < len(digits) {
			append(out, digits[j])
		} else {
			append(out, '0')
		}
	}
	frac := make([]byte, 0)
	for j in min(point, 0)..0 { append(frac, '0') }
	for j in max(point, 0)..len(digits) { append(frac, digits[j]) }
	// Drop leading zeros of the integer part and trailing zeros of the fraction.
	a := 0
	while a < len(out) - 1 && out[a] == '0' { a += 1 }
	b := len(frac)
	while b > 0 && frac[b - 1] == '0' { b -= 1 }
	text := str(out)[a..]
	if text == "" { text = "0" }
	if b > 0 { text = "${text}.${str(frac)[..b]}" }
	return text
}

// Records an error at the current token and returns its message, for `fail px_fail(...)`.
fn px_fail(p PxParser, msg str, fix str) str {
	t := p.toks[p.i]
	return px_fail_at(p, t.line, t.col, msg, fix)
}

fn px_fail_at(p PxParser, line int, col int, msg str, fix str) str {
	p.err_line = line
	p.err_col = col
	p.err_msg = msg
	p.err_fix = fix
	return msg
}

fn px_expect_sym(p PxParser, s str) ! {
	if px_eat_sym(p, s) { return }
	fail px_fail(p, "expected '${s}', found ${px_describe(px_tok(p))}", "")
}

fn px_ident(p PxParser) !str {
	t := p.toks[p.i]
	if t.kind == TK_IDENT {
		px_next(p)
		return t.text
	}
	fail px_fail(p, "expected a name, found ${px_describe(t)}", "")
}

// ---- nodes, comments ----

// A new node id at the position of token t.
fn px_id(p PxParser, t PxTok) int {
	append(p.ids.lines, t.line)
	append(p.ids.cols, t.col)
	return len(p.ids.lines) - 1
}

fn px_node(p PxParser, t PxTok, k PxEk) PxExpr {
	return PxExpr{id: px_id(p, t), k: k}
}

// Forgets the most recent node when a rewrite drops it, so that ids stay the same as in
// the parse of the canonical text.
fn px_drop(p PxParser, e PxExpr) {
	last := len(p.ids.lines) - 1
	if e.id == last {
		remove(p.ids.lines, last)
		remove(p.ids.cols, last)
	}
}

// Comments and blank lines above the current token. At the start of a block or file
// a blank line is dropped.
fn px_take_lead(p PxParser, first bool) []str {
	out := make([]str, 0)
	for c in p.pending {
		if c.blank && !(first && len(out) == 0) { append(out, "") }
		append(out, c.text)
	}
	if px_tok(p).blank && !(first && len(out) == 0) { append(out, "") }
	if len(p.pending) > 0 { p.pending = [] }
	return out
}

// The comment at the end of the line just parsed, if any. Other pending comments stay
// for the next node: a comment inside a multi-line expression moves below it.
fn px_take_trail(p PxParser) str {
	n := len(p.pending)
	if n == 0 { return "" }
	c := p.pending[n - 1]
	if c.own_line { return "" }
	remove(p.pending, n - 1)
	return c.text
}

// Comments before a closing brace or the end of the file.
fn px_take_tail(p PxParser, first bool) []str {
	out := make([]str, 0)
	for c in p.pending {
		if c.blank && !(first && len(out) == 0) { append(out, "") }
		append(out, c.text)
	}
	if len(p.pending) > 0 { p.pending = [] }
	return out
}

// ---- items ----

fn px_item(p PxParser) !PxIk {
	if px_eat_kw(p, "fn") { return ItFn(px_func(p, false, "", "")?) }
	if px_eat_kw(p, "extern") {
		dll := px_plain_string(p, "a DLL name, like extern \"kernel32.dll\" fn Sleep(ms int)")?
		// Optional second string: the exported symbol, when the local name differs.
		sym := ""
		if px_kind(p) == TK_STR { sym = px_plain_string(p, "a symbol name")? }
		if !px_eat_kw(p, "fn") { fail px_fail(p, "expected 'fn' after the DLL name", "extern \"kernel32.dll\" fn Sleep(ms int)") }
		return ItFn(px_func(p, true, dll, sym)?)
	}
	if px_eat_kw(p, "struct") {
		name := px_ident(p)?
		px_expect_sym(p, "{")?
		fields := make([]PxMember, 0)
		tail := make([]str, 0)
		while true {
			px_skip_members(p)
			if px_is_sym(p, "}") {
				tail = px_take_tail(p, len(fields) == 0)
				px_next(p)
				break
			}
			lead := px_take_lead(p, len(fields) == 0)
			f := px_ident(p)?
			px_eat_sym(p, ":")
			t := px_type(p)?
			append(fields, PxMember{name: f, types: [t], lead: lead, trail: px_take_trail(p)})
		}
		return ItStruct(name, fields, tail)
	}
	if px_eat_kw(p, "enum") {
		name := px_ident(p)?
		px_expect_sym(p, "{")?
		variants := make([]PxMember, 0)
		tail := make([]str, 0)
		while true {
			px_skip_members(p)
			if px_is_sym(p, "}") {
				tail = px_take_tail(p, len(variants) == 0)
				px_next(p)
				break
			}
			lead := px_take_lead(p, len(variants) == 0)
			v := px_ident(p)?
			payload := make([]PxType, 0)
			if px_eat_sym(p, "(") {
				while !px_is_sym(p, ")") {
					if px_kind(p) == TK_IDENT && px_tok_is_sym(px_peek_at(p, 1), ":") { fail px_fail(p, "variant values have no names", "write `${v}(int, str)` with types only") }
					append(payload, px_type(p)?)
					if !px_eat_sym(p, ",") { break }
				}
				px_expect_sym(p, ")")?
			} else if px_is_sym(p, "{") {
				fail px_fail(p, "variant values go in parentheses", "write `${v}(int, str)`")
			}
			append(variants, PxMember{name: v, types: payload, lead: lead, trail: px_take_trail(p)})
		}
		return ItEnum(name, variants, tail)
	}
	if px_eat_kw(p, "import") { return ItImport(px_plain_string(p, "a path, like import \"std/http\"")?) }
	if px_eat_kw(p, "const") {
		name := px_ident(p)?
		px_expect_sym(p, "=")?
		return ItConst(name, px_expr(p)?)
	}
	if px_eat_kw(p, "global") {
		name := px_ident(p)?
		return ItGlobal(name, px_type(p)?)
	}
	if px_eat_kw(p, "test") {
		name := px_plain_string(p, "a test name, like test \"adds\" { assert 1 + 1 == 2 }")?
		return ItTest(name, px_block(p)?)
	}
	fix := "top level allows: fn, struct, enum, const, import, extern, test"
	t := px_tok(p)
	if t.kind == TK_IDENT {
		s := t.text
		if s == "func" || s == "def" || s == "function" || s == "proc" {
			fix = "functions start with `fn`: fn name(a int) int { ... }"
		} else if s == "pub" || s == "export" || s == "public" || s == "static" {
			fix = "there are no visibility modifiers; remove this word"
		} else if s == "use" || s == "include" || s == "from" || s == "package" || s == "mod" {
			fix = "use `import \"path\"`"
		} else if s == "let" || s == "var" {
			fix = "no global variables; use `const name = value` or pass values as parameters"
		} else if s == "class" || s == "type" || s == "interface" || s == "impl" || s == "trait" || s == "union" {
			fix = "data is `struct Name { field type }` or `enum Name { A, B(int) }`; behavior is plain functions"
		}
	}
	fail px_fail(p, "unexpected ${px_describe(t)} at top level", fix)
}

// Separators between struct fields, enum variants and match arms.
fn px_skip_members(p PxParser) {
	while px_kind(p) == TK_NL || px_is_sym(p, ",") || px_is_sym(p, ";") { px_next(p) }
}

// A string literal without interpolation, as written between the quotes.
fn px_plain_string(p PxParser, what str) !str {
	t := px_tok(p)
	if t.kind == TK_STR && len(t.parts) == 1 && !t.parts[0].code {
		px_next(p)
		return t.parts[0].raw
	}
	fail px_fail(p, "expected ${what}", "")
}

// Parses a function after `fn`: `name(a int, b str) !int { ... }`.
fn px_func(p PxParser, is_extern bool, dll str, sym str) !PxFunc {
	name := px_ident(p)?
	px_expect_sym(p, "(")?
	params := make([]PxParam, 0)
	lay := px_items_new()
	while !px_is_sym(p, ")") {
		px_item_start(p, lay)
		// `a int` is the Lychee form; `a: int` is accepted too.
		pn := px_ident(p)?
		px_eat_sym(p, ":")
		append(params, PxParam{name: pn, ty: px_type(p)?})
		if !px_eat_sym(p, ",") { break }
	}
	if px_is_sym(p, ")") { px_items_close(p, lay) }
	px_expect_sym(p, ")")?
	px_eat_sym(p, "->")
	fallible := px_eat_sym(p, "!")
	ret := TyVoid
	if !(px_is_sym(p, "{") || px_kind(p) == TK_NL || px_kind(p) == TK_EOF) { ret = px_type(p)? }
	f := PxFunc{name: name, params: params, params_lay: lay, ret: ret, fallible: fallible, body: none, is_extern: is_extern, dll: dll, sym: sym}
	if !is_extern { f.body = px_block(p)? }
	return f
}

// The canonical name of a type name carried over from another language.
fn px_type_name(n str) str {
	if n == "f64" || n == "f32" || n == "double" { return "float" }
	if n == "i64" || n == "u64" || n == "usize" || n == "isize" || n == "u32" || n == "i16" || n == "u16" || n == "long" || n == "integer" { return "int" }
	if n == "u8" || n == "char" { return "byte" }
	if n == "string" || n == "String" { return "str" }
	if n == "boolean" { return "bool" }
	return n
}

fn px_type(p PxParser) !PxType {
	if px_eat_kw(p, "fn") {
		// A function type: fn(int, str) bool, fn(str) !int, fn(int).
		px_expect_sym(p, "(")?
		params := make([]PxType, 0)
		while !px_is_sym(p, ")") {
			n := px_peek_at(p, 1)
			if px_kind(p) == TK_IDENT && (n.kind == TK_IDENT || px_tok_is_sym(n, ":")) { fail px_fail(p, "a function type lists types only", "write `fn(int, str) bool`, without parameter names") }
			append(params, px_type(p)?)
			if !px_eat_sym(p, ",") { break }
		}
		px_expect_sym(p, ")")?
		px_eat_sym(p, "->")
		fallible := px_eat_sym(p, "!")
		ret := TyVoid
		if px_kind(p) == TK_IDENT || px_is_sym(p, "[") || px_is_sym(p, "?") || px_is_kw(p, "fn") { ret = px_type(p)? }
		return TyFn(params, ret, fallible)
	}
	if px_eat_sym(p, "[") {
		px_expect_sym(p, "]")?
		return TyList(px_type(p)?)
	}
	if px_eat_sym(p, "?") { return TyOpt(px_type(p)?) }
	if px_is_sym(p, "&") || px_is_sym(p, "*") { fail px_fail(p, "no pointer or borrow types", "struct, slice and str values are already references; write the plain type") }
	if px_is_sym(p, "!") { fail px_fail(p, "'!' is only allowed on a function return type", "write `fn f() !int`") }
	if px_kind(p) != TK_IDENT { fail px_fail(p, "expected a type, found ${px_describe(px_tok(p))}", "types: int byte bool str []T ?T StructName") }
	n := px_ident(p)?
	if n == "map" && px_eat_sym(p, "[") {
		k := px_type(p)?
		px_expect_sym(p, "]")?
		return TyMap(k, px_type(p)?)
	}
	return TyName(px_type_name(n))
}

// ---- statements ----

fn px_block(p PxParser) !PxBlock {
	if !px_is_sym(p, "{") { fail px_fail(p, "expected '{', found ${px_describe(px_tok(p))}", "blocks always use braces") }
	open := px_next(p).line
	saved := p.no_struct
	p.no_struct = false
	b := PxBlock{stmts: make([]PxStmt, 0), inline: true, open: "", tail: []}
	if len(p.pending) > 0 && !p.pending[0].own_line {
		b.open = p.pending[0].text
		remove(p.pending, 0)
		b.inline = false
	}
	while true {
		if px_skip_nl(p) > 0 { b.inline = false }
		if px_is_sym(p, "}") {
			b.tail = px_take_tail(p, len(b.stmts) == 0)
			px_next(p)
			break
		}
		if px_kind(p) == TK_EOF { fail px_fail(p, "missing '}'", "") }
		if len(b.stmts) == 0 && px_tok(p).line != open { b.inline = false }
		lead := px_take_lead(p, len(b.stmts) == 0)
		s := px_stmt(p)?
		s.lead = lead
		s.trail = px_take_trail(p)
		if len(lead) > 0 || s.trail != "" { b.inline = false }
		append(b.stmts, s)
		if !(px_kind(p) == TK_NL || px_is_sym(p, ";") || px_is_sym(p, "}")) { fail px_fail(p, "unexpected ${px_describe(px_tok(p))} after statement", "put each statement on its own line") }
	}
	if len(b.tail) > 0 { b.inline = false }
	if len(b.stmts) == 0 && len(b.tail) == 0 && b.open == "" { b.inline = true }
	p.no_struct = saved
	return b
}

fn px_cond(p PxParser) !PxExpr {
	saved := p.no_struct
	p.no_struct = true
	e := px_expr(p)?
	p.no_struct = saved
	return e
}

fn px_stmt(p PxParser) !PxStmt {
	t := px_tok(p)
	k := px_stmt_kind(p)?
	return PxStmt{id: px_id(p, t), k: k, lead: [], trail: ""}
}

fn px_stmt_kind(p PxParser) !PxSk {
	start := px_tok(p)
	if px_eat_kw(p, "if") { return px_if(p)? }
	if px_eat_kw(p, "while") {
		c := px_cond(p)?
		return StWhile(c, px_block(p)?)
	}
	if px_eat_kw(p, "for") { return px_for(p)? }
	if px_eat_kw(p, "match") { return px_match(p)? }
	if px_eat_kw(p, "return") {
		if px_kind(p) == TK_NL || px_is_sym(p, "}") || px_is_sym(p, ";") { return StReturn(none) }
		return StReturn(px_expr(p)?)
	}
	if px_eat_kw(p, "fail") { return StFail(px_expr(p)?) }
	if px_eat_kw(p, "break") { return StBreak }
	if px_eat_kw(p, "continue") { return StContinue }
	if px_eat_kw(p, "assert") { return StAssert(px_expr(p)?) }
	if px_eat_kw(p, "var") {
		name := px_ident(p)?
		if px_eat_sym(p, "=") || px_eat_sym(p, ":=") { return StLet(name, none, px_expr(p)?) }
		px_eat_sym(p, ":")
		t := px_type(p)?
		px_expect_sym(p, "=")?
		return StLet(name, t, px_expr(p)?)
	}
	if px_eat_kw(p, "const") {
		name := px_ident(p)?
		px_expect_sym(p, "=")?
		return StLet(name, none, px_expr(p)?)
	}
	// `let x = 1`, `let mut x: int = 1` are accepted as declarations.
	if (px_is_ident(p, "let") || px_is_ident(p, "auto") || px_is_ident(p, "val")) && px_peek_at(p, 1).kind == TK_IDENT {
		px_next(p)
		if px_is_ident(p, "mut") && px_peek_at(p, 1).kind == TK_IDENT { px_next(p) }
		name := px_ident(p)?
		var annot ?PxType = none
		if px_eat_sym(p, ":") { annot = px_type(p)? }
		if !px_eat_sym(p, "=") { px_expect_sym(p, ":=")? }
		return StLet(name, annot, px_expr(p)?)
	}
	if px_is_ident(p, "elif") || px_is_ident(p, "elsif") { fail px_fail(p, "unknown keyword", "write `else if`") }
	if px_is_ident(p, "switch") {
		n := px_peek_at(p, 1)
		if !(px_tok_is_sym(n, "=") || px_tok_is_sym(n, ":=") || px_tok_is_sym(n, "(")) { fail px_fail(p, "there is no switch", "use `match value { Variant { } else { } }` for enums, or `if / else if` for other types") }
	}
	if px_is_kw(p, "else") { fail px_fail(p, "`else` without a matching `if`", "put `else` on the same line as the closing '}' of the if block") }
	e := px_expr(p)?
	if px_eat_sym(p, ":=") {
		// Parentheses around the name are dropped, as the Rust parser does.
		inner := e
		while true {
			match inner.k {
				ExParen(x) {
					px_drop(p, inner)
					inner = x
				}
				else { break }
			}
		}
		match inner.k {
			ExIdent(n) {
				if inner.id != p.qualified {
					// The name is not an expression node, as in `let x = v`.
					px_drop(p, inner)
					return StLet(n, none, px_expr(p)?)
				}
			}
			else { }
		}
		fail px_fail_at(p, start.line, start.col, "left side of `:=` must be a new variable name", "use `=` to assign to a field or element")
	}
	if px_eat_sym(p, "=") { return StAssign(e, px_expr(p)?) }
	t := px_tok(p)
	if t.kind == TK_SYM && (t.text == "+=" || t.text == "-=" || t.text == "*=" || t.text == "/=") {
		px_next(p)
		return StOpAssign(t.text[0..1], e, px_expr(p)?)
	}
	if t.kind == TK_SYM && (t.text == "++" || t.text == "--") {
		px_next(p)
		one := px_node(p, start, ExInt(1, "1"))
		return StOpAssign(t.text[0..1], e, one)
	}
	if px_is_sym(p, ":") { fail px_fail(p, "unexpected ':'", "typed declaration is `var name <type> = value`; untyped is `name := value`") }
	return StExpr(e)
}

fn px_if(p PxParser) !PxSk {
	bind := ""
	if px_kind(p) == TK_IDENT && px_tok_is_sym(px_peek_at(p, 1), ":=") {
		bind = px_ident(p)?
		px_next(p)
	}
	c := px_cond(p)?
	then := px_block(p)?
	// `else` may sit on the line after the closing brace.
	save := p.i
	npend := len(p.pending)
	while px_kind(p) == TK_NL { px_next(p) }
	if px_eat_kw(p, "else") {
		if px_is_kw(p, "if") {
			t := px_next(p)
			inner := px_if(p)?
			s := PxStmt{id: px_id(p, t), k: inner, lead: [], trail: ""}
			return StIf(bind, c, then, ElIf(s))
		}
		return StIf(bind, c, then, ElBlock(px_block(p)?))
	}
	p.i = save
	if len(p.pending) > npend { p.pending = p.pending[0..npend] }
	return StIf(bind, c, then, ElNone)
}

fn px_match(p PxParser) !PxSk {
	subject := px_cond(p)?
	px_expect_sym(p, "{")?
	arms := make([]PxArm, 0)
	tail := make([]str, 0)
	while true {
		px_skip_members(p)
		if px_is_sym(p, "}") {
			tail = px_take_tail(p, len(arms) == 0)
			px_next(p)
			break
		}
		lead := px_take_lead(p, len(arms) == 0)
		t := px_tok(p)
		if px_eat_kw(p, "else") {
			for a in arms {
				if a.is_else { fail px_fail_at(p, t.line, t.col, "a match has only one `else` arm", "merge the two `else` blocks into one") }
			}
			body := px_block(p)?
			append(arms, PxArm{id: px_id(p, t), is_else: true, variant: "", binds: [], body: body, lead: lead, trail: px_take_trail(p)})
			continue
		}
		if px_is_ident(p, "case") || px_is_ident(p, "_") { fail px_fail(p, "arms are written `Variant(x) { ... }`", "remove `case`; the catch-all arm is `else { ... }`") }
		variant := px_ident(p)?
		binds := make([]str, 0)
		if px_eat_sym(p, "(") {
			while !px_is_sym(p, ")") {
				append(binds, px_ident(p)?)
				if !px_eat_sym(p, ",") { break }
			}
			px_expect_sym(p, ")")?
		}
		if px_is_sym(p, "=") || px_is_sym(p, "->") || px_is_sym(p, ":") { fail px_fail(p, "no arrow or colon after the pattern", "write `${variant} { ... }`") }
		body := px_block(p)?
		append(arms, PxArm{id: px_id(p, t), is_else: false, variant: variant, binds: binds, body: body, lead: lead, trail: px_take_trail(p)})
	}
	return StMatch(subject, arms, tail)
}

fn px_for(p PxParser) !PxSk {
	if px_is_sym(p, "(") { fail px_fail(p, "C-style for loops do not exist", "write `for i in 0..n { }` or `while cond { }`") }
	// `for { }` and `for cond { }` are accepted as `while` loops.
	if px_is_sym(p, "{") {
		yes := px_node(p, px_tok(p), ExBool(true))
		return StWhile(yes, px_block(p)?)
	}
	n := px_peek_at(p, 1)
	if !(px_kind(p) == TK_IDENT && ((n.kind == TK_KW && n.text == "in") || px_tok_is_sym(n, ","))) {
		c := px_cond(p)?
		return StWhile(c, px_block(p)?)
	}
	first := px_ident(p)?
	second := ""
	two := false
	if px_eat_sym(p, ",") {
		second = px_ident(p)?
		two = true
	}
	if !px_eat_kw(p, "in") { fail px_fail(p, "`for` iterates with 'in'; it does not take a condition", "a loop with a condition is `while cond { }`; iteration is `for x in items { }`, `for i, x in items { }` or `for i in 0..n { }`") }
	saved := p.no_struct
	p.no_struct = true
	a := px_bin(p, 0)?
	if px_eat_sym(p, "..") {
		b := px_bin(p, 0)?
		if two { fail px_fail(p, "a range loop has a single variable", "write `for i in 0..n { }`") }
		p.no_struct = saved
		return StForRange(first, a, b, px_block(p)?)
	}
	p.no_struct = saved
	body := px_block(p)?
	if two { return StForEach(first, second, a, body) }
	return StForEach("", first, a, body)
}

// ---- expressions ----

fn px_expr(p PxParser) !PxExpr {
	e := px_bin(p, 0)?
	while true {
		t := px_tok(p)
		if px_eat_kw(p, "or") {
			d := px_bin(p, 0)?
			e = px_node(p, t, ExOr(e, d))
		} else if px_eat_kw(p, "catch") {
			name := px_ident(p)?
			body := px_block(p)?
			e = px_node(p, t, ExCatch(e, name, body))
		} else {
			return e
		}
	}
}

// The binary operator of this precedence level at the current token, or "".
fn px_binop(t PxTok, level int) str {
	if t.kind == TK_SYM {
		s := t.text
		if level == 0 {
			if s == "||" { return s }
		} else if level == 1 {
			if s == "&&" { return s }
		} else if level == 2 {
			if s == "==" || s == "!=" || s == "<" || s == "<=" || s == ">" || s == ">=" { return s }
		} else if level == 3 {
			if s == "+" || s == "-" || s == "|" || s == "^" { return s }
		} else if s == "*" || s == "/" || s == "%" || s == "<<" || s == ">>" || s == "&" {
			return s
		}
		return ""
	}
	if t.kind == TK_IDENT && level == 1 && t.text == "and" { return "&&" }
	return ""
}

fn px_bin(p PxParser, level int) !PxExpr {
	if level == 5 { return px_unary(p)? }
	l := px_bin(p, level + 1)?
	while true {
		t := px_tok(p)
		op := px_binop(t, level)
		if op == "" { return l }
		px_next(p)
		r := px_bin(p, level + 1)?
		l = px_node(p, t, ExBinary(op, l, r))
	}
}

fn px_unary(p PxParser) !PxExpr {
	t := px_tok(p)
	if px_eat_sym(p, "-") {
		e := px_unary(p)?
		return px_node(p, t, ExUnary("-", e))
	}
	word_not := false
	if px_is_ident(p, "not") {
		n := px_peek_at(p, 1)
		k := n.kind
		word_not = k == TK_IDENT || k == TK_INT || k == TK_CHAR || k == TK_STR || (k == TK_KW && (n.text == "true" || n.text == "false")) || px_tok_is_sym(n, "(") || px_tok_is_sym(n, "!")
	}
	if word_not || px_is_sym(p, "!") {
		px_next(p)
		e := px_unary(p)?
		return px_node(p, t, ExUnary("!", e))
	}
	if px_is_sym(p, "&") || px_is_sym(p, "*") { fail px_fail(p, "no address-of or dereference operators", "struct, slice and str values are already references; use the value directly") }
	return px_postfix(p)?
}

fn px_upper(s str) bool {
	return len(s) > 0 && s[0] >= 'A' && s[0] <= 'Z'
}

// `Shape.Circle(1.0)`, `Shape.Dot`: the name before the dot is an enum of this file, or
// looks like a type name (capitalized, not all capitals) in front of a capitalized variant.
fn px_enum_prefix(p PxParser, e PxExpr, member str) bool {
	match e.k {
		ExIdent(n) {
			if has(p.enums, n) { return true }
			if !px_upper(n) || !px_upper(member) { return false }
			return lower(n) != n && upper(n) != n
		}
		else { return false }
	}
}

// The note for a receiver name about to be dropped by a rewrite.
fn px_recv_note(p PxParser, e PxExpr, kind int, name str) PxNote {
	recv := ""
	match e.k {
		ExIdent(n) { recv = n }
		else { }
	}
	return PxNote{kind: kind, name: name, recv: recv, line: p.ids.lines[e.id], col: p.ids.cols[e.id]}
}

// Builtin names for method calls carried over from other languages, when the mapping
// does not depend on types. `push` is kept: on a byte buffer it is the real `push`.
fn px_method_name(name str, nargs int) str {
	if nargs == 1 {
		if name == "to_string" || name == "toString" || name == "to_str" || name == "string" { return "str" }
		if name == "length" || name == "size" || name == "count" { return "len" }
	}
	if nargs == 2 {
		if name == "push_back" || name == "add" { return "append" }
		if name == "contains_key" || name == "has_key" { return "has" }
		if name == "includes" { return "contains" }
	}
	return name
}

fn px_postfix(p PxParser) !PxExpr {
	e := px_primary(p)?
	while true {
		t := px_tok(p)
		if px_eat_sym(p, ".") {
			name := px_ident(p)?
			if px_eat_sym(p, "(") {
				// `x.f(a)` means `f(x, a)`.
				if px_enum_prefix(p, e, name) {
					note := px_recv_note(p, e, 2, name)
					px_drop(p, e)
					c := px_args(p)?
					c.name = name
					e = px_node(p, t, ExCall(c))
					p.notes[e.id] = note
					continue
				}
				// Parentheses around the receiver are not needed in argument position.
				// They are dropped before the arguments are parsed, so that the ids
				// match those of the canonical text.
				recv := e
				while true {
					match recv.k {
						ExParen(x) {
							px_drop(p, recv)
							recv = x
						}
						else { break }
					}
				}
				c := px_args(p)?
				args := [recv]
				for a in c.args { append(args, a) }
				c.args = args
				// The receiver becomes the first item, on the line of '('.
				lay := c.lay
				breaks := [false]
				leads := [make([]str, 0)]
				trails := [""]
				for k in 0..len(lay.breaks) {
					append(breaks, lay.breaks[k])
					append(leads, lay.leads[k])
					append(trails, lay.trails[k])
				}
				lay.breaks = breaks
				lay.leads = leads
				lay.trails = trails
				c.name = px_method_name(name, len(args))
				append(p.methods, c)
				append(p.method_names, name)
				e = px_node(p, t, ExCall(c))
				p.notes[e.id] = PxNote{kind: 1, name: name, recv: "", line: 0, col: 0}
				continue
			}
			if px_enum_prefix(p, e, name) {
				note := px_recv_note(p, e, 3, name)
				px_drop(p, e)
				e = px_node(p, t, ExIdent(name))
				p.notes[e.id] = note
				p.qualified = e.id
			} else {
				e = px_node(p, t, ExField(e, name))
			}
		} else if px_is_sym(p, "[") {
			px_next(p)
			saved := p.no_struct
			p.no_struct = false
			e = px_index(p, e, t)?
			p.no_struct = saved
		} else if px_eat_sym(p, "?") {
			e = px_node(p, t, ExTry(e))
		} else {
			return e
		}
	}
}

fn px_index(p PxParser, obj PxExpr, t PxTok) !PxExpr {
	var lo ?PxExpr = none
	if !px_is_sym(p, "..") { lo = px_bin(p, 0)? }
	var e ?PxExpr = none
	if px_eat_sym(p, "..") {
		var hi ?PxExpr = none
		if !px_is_sym(p, "]") { hi = px_bin(p, 0)? }
		e = px_node(p, t, ExSlice(obj, lo, hi))
	} else if px_is_sym(p, ":") {
		fail px_fail(p, "slices use '..'", "write `s[a..b]`")
	} else if l := lo {
		e = px_node(p, t, ExIndex(obj, l))
	}
	px_expect_sym(p, "]")?
	if r := e { return r }
	fail px_fail(p, "expected an index", "")
}

// Call arguments after '(' up to and including ')'. The name is set by the caller.
fn px_args(p PxParser) !PxCall {
	saved := p.no_struct
	p.no_struct = false
	c := PxCall{name: "", args: make([]PxExpr, 0), lay: px_items_new(), method: false}
	while !px_is_sym(p, ")") {
		px_item_start(p, c.lay)
		append(c.args, px_expr(p)?)
		if !px_eat_sym(p, ",") { break }
	}
	if px_is_sym(p, ")") { px_items_close(p, c.lay) }
	px_expect_sym(p, ")")?
	p.no_struct = saved
	return c
}

fn px_primary(p PxParser) !PxExpr {
	t := px_tok(p)
	at := p.i
	px_next(p)
	k := t.kind
	if k == TK_INT || k == TK_CHAR { return px_node(p, t, ExInt(t.val, t.text)) }
	if k == TK_FLOAT { return px_node(p, t, ExFloat(t.text)) }
	if k == TK_KW {
		if t.text == "true" { return px_node(p, t, ExBool(true)) }
		if t.text == "false" { return px_node(p, t, ExBool(false)) }
		if t.text == "none" { return px_node(p, t, ExNone) }
	}
	if k == TK_STR {
		parts := make([]PxPart, 0)
		for part in t.parts {
			if !part.code {
				append(parts, PtLit(part.raw))
				continue
			}
			sub := px_parser_new(part.toks, p.file, p.ids, p.enums, p.notes)
			e := px_expr(sub) catch err {
				px_fail_at(p, sub.err_line, sub.err_col, sub.err_msg, sub.err_fix)
				fail err
			}
			if !(px_kind(sub) == TK_NL || px_kind(sub) == TK_EOF) {
				px_fail(sub, "unexpected text inside \${ }", "put a single expression inside \${ }")
				fail px_fail_at(p, sub.err_line, sub.err_col, sub.err_msg, sub.err_fix)
			}
			// Comments written inside the braces are kept, after the expression.
			notes := make([]str, 0)
			for c in part.toks {
				if c.kind == TK_COMMENT { append(notes, c.text) }
			}
			append(parts, PtCode(e, notes))
		}
		return px_node(p, t, ExStr(parts))
	}
	if k == TK_SYM && t.text == "(" {
		saved := p.no_struct
		p.no_struct = false
		e := px_expr(p)?
		p.no_struct = saved
		px_expect_sym(p, ")")?
		return px_node(p, t, ExParen(e))
	}
	if k == TK_SYM && t.text == "[" {
		saved := p.no_struct
		p.no_struct = false
		items := make([]PxExpr, 0)
		lay := px_items_new()
		while !px_is_sym(p, "]") {
			px_item_start(p, lay)
			append(items, px_expr(p)?)
			if !px_eat_sym(p, ",") { break }
		}
		if px_is_sym(p, "]") { px_items_close(p, lay) }
		px_expect_sym(p, "]")?
		p.no_struct = saved
		return px_node(p, t, ExList(items, lay))
	}
	if k == TK_IDENT {
		name := t.text
		if name == "make" && px_is_sym(p, "(") {
			px_next(p)
			ty := px_type(p)?
			var n ?PxExpr = none
			if px_eat_sym(p, ",") { n = px_expr(p)? }
			px_expect_sym(p, ")")?
			return px_node(p, t, ExMake(ty, n))
		}
		if px_eat_sym(p, "(") {
			c := px_args(p)?
			c.name = name
			return px_node(p, t, ExCall(c))
		}
		if px_is_sym(p, "{") && !p.no_struct && px_upper(name) {
			px_next(p)
			fields := make([]PxFieldInit, 0)
			lay := px_items_new()
			while true {
				while px_kind(p) == TK_NL || px_is_sym(p, ",") { px_next(p) }
				if px_is_sym(p, "}") {
					px_items_close(p, lay)
					px_next(p)
					break
				}
				px_item_start(p, lay)
				f := px_ident(p)?
				if !px_eat_sym(p, ":") { fail px_fail(p, "struct fields are written `name: value`", "write `${name}{${f}: value}`") }
				append(fields, PxFieldInit{name: f, value: px_expr(p)?})
			}
			return px_node(p, t, ExStruct(name, fields, lay))
		}
		if name == "null" || name == "nil" { return px_node(p, t, ExNone) }
		return px_node(p, t, ExIdent(name))
	}
	p.i = at
	fix := ""
	if k == TK_KW && (t.text == "if" || t.text == "match") { fix = "`if` and `match` are statements: declare the variable first, then assign it inside each branch" }
	fail px_fail_at(p, t.line, t.col, "expected an expression, found ${px_describe(t)}", fix)
}
