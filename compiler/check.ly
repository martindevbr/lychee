// Name resolution and type checking, a port of src/check.rs. It reports the same
// diagnostics in the same order and produces the typed, lowered program of tast.ly.
//
// The checker works on the program as the Rust parser builds it, which differs from the
// tree of parser.ly in a few places: parentheses are not nodes, `-1` is a literal,
// `x += v` is `x = x + v`, and method syntax, `Shape.Circle(x)` and `Shape.Dot` are kept
// as written, since what they mean depends on types. So each function body is first
// converted to that shape (PxU, below) using the parser notes, then checked.

import "parser.ly"
import "tast.ly"

// ---- the program before checking ----

struct PxPFunc {
	name str
	params []str
	ptys []PxType
	ret PxType
	fallible bool
	body PxBlock
	file int
	pos int
	is_test bool
	test_name str
	is_ext bool
	dll str
	sym str
}

struct PxPStruct {
	name str
	fields []str
	ftys []PxType
	file int
	pos int
}

struct PxPEnum {
	name str
	variants []str
	vtys [][]PxType
	file int
	pos int
}

struct PxProgram {
	funcs []PxPFunc
	structs []PxPStruct
	enums []PxPEnum
	const_names []str
	const_vals []PxExpr
	const_files []int
	global_names []str
	global_tys []PxType
	files []str
	trusted []bool
	// per file: positions and notes of its parse
	parses []PxParsed
}

// ---- untyped tree in the shape of the Rust parser's ----

struct PxU {
	k PxUk
	pos int
}

enum PxUk {
	UInt(int)
	UFloat(str)
	UStr(str)
	UBool(bool)
	UNone
	UInterp([]PxU)
	UIdent(str)
	UCall(str, []PxU)
	// receiver, name, arguments
	UMethod(PxU, str, []PxU)
	UMake(PxType, PxU)
	UField(PxU, str)
	UIndex(PxU, PxU)
	URange(PxU, PxU, ?PxU)
	UStruct(str, []str, []PxU)
	UList([]PxU)
	UUnary(str, PxU)
	UBinary(str, PxU, PxU)
	UTry(PxU)
	UCatch(PxU, str, []PxUS)
	UOr(PxU, PxU)
}

struct PxUS {
	k PxUsk
	pos int
}

enum PxUsk {
	UsLet(str, ?PxType, PxU)
	UsAssign(PxU, PxU)
	UsIf(PxU, []PxUS, []PxUS)
	UsIfLet(str, PxU, []PxUS, []PxUS)
	UsWhile(PxU, []PxUS)
	UsForRange(str, PxU, PxU, []PxUS)
	// index name or "", element name, collection, body
	UsForEach(str, str, PxU, []PxUS)
	UsReturn(?PxU)
	UsFail(PxU)
	UsBreak
	UsContinue
	UsAssert(PxU)
	UsExpr(PxU)
	// subject, arms, whether an else arm exists, the body of the last else arm
	UsMatch(PxU, []PxUArm, bool, []PxUS)
}

struct PxUArm {
	variant str
	binds []str
	body []PxUS
	pos int
}

// ---- conversion from the parser's tree ----

struct PxConv {
	ids PxIds
	notes map[int]PxNote
}

fn cv_pos(cv PxConv, id int) int {
	return px_pos(cv.ids.lines[id], cv.ids.cols[id])
}

// The bytes a string literal stands for; its escapes were checked by the lexer.
fn px_unescape(raw str) str {
	if find(raw, "\\") < 0 { return raw }
	out := make([]byte, 0)
	i := 0
	n := len(raw)
	while i < n {
		c := raw[i]
		if c != '\\' || i + 1 >= n {
			append(out, c)
			i += 1
			continue
		}
		e := raw[i + 1]
		i += 2
		if e == 'n' {
			append(out, 10)
		} else if e == 't' {
			append(out, 9)
		} else if e == 'r' {
			append(out, 13)
		} else if e == '0' {
			append(out, 0)
		} else if e == 'x' {
			append(out, byte(px_hex(raw[i]) * 16 + px_hex(raw[i + 1])))
			i += 2
		} else {
			append(out, e)
		}
	}
	return str(out)
}

fn cv_list(cv PxConv, es []PxExpr) []PxU {
	out := make([]PxU, 0)
	for e in es { append(out, cv_expr(cv, e)) }
	return out
}

fn cv_expr(cv PxConv, e PxExpr) PxU {
	match e.k {
		ExParen(x) { return cv_expr(cv, x) }
		else { }
	}
	pos := cv_pos(cv, e.id)
	k := UNone
	match e.k {
		ExInt(v, text) { k = UInt(v) }
		ExFloat(text) { k = UFloat(replace(text, "_", "")) }
		ExStr(parts) {
			if len(parts) == 1 {
				match parts[0] {
					PtLit(raw) { return PxU{k: UStr(px_unescape(raw)), pos: pos} }
					else { }
				}
			}
			items := make([]PxU, 0)
			for p in parts {
				match p {
					PtLit(raw) { append(items, PxU{k: UStr(px_unescape(raw)), pos: pos}) }
					PtCode(x, notes) { append(items, cv_expr(cv, x)) }
				}
			}
			k = UInterp(items)
		}
		ExBool(b) { k = UBool(b) }
		ExNone { k = UNone }
		ExIdent(n) {
			k = UIdent(n)
			if has(cv.notes, e.id) {
				note := cv.notes[e.id]
				recv := PxU{k: UIdent(note.recv), pos: px_pos(note.line, note.col)}
				k = UField(recv, n)
			}
		}
		ExCall(c) {
			args := cv_list(cv, c.args)
			k = UCall(c.name, args)
			if has(cv.notes, e.id) {
				note := cv.notes[e.id]
				if note.kind == 2 {
					k = UMethod(PxU{k: UIdent(note.recv), pos: px_pos(note.line, note.col)}, note.name, args)
				} else {
					k = UMethod(args[0], note.name, args[1..])
				}
			}
		}
		ExField(o, n) { k = UField(cv_expr(cv, o), n) }
		ExIndex(o, i) { k = UIndex(cv_expr(cv, o), cv_expr(cv, i)) }
		ExSlice(o, lo, hi) {
			l := PxU{k: UInt(0), pos: pos}
			if x := lo { l = cv_expr(cv, x) }
			var h ?PxU = none
			if x := hi { h = cv_expr(cv, x) }
			k = URange(cv_expr(cv, o), l, h)
		}
		ExStruct(n, fields, lay) {
			names := make([]str, 0)
			vals := make([]PxU, 0)
			for f in fields {
				append(names, f.name)
				append(vals, cv_expr(cv, f.value))
			}
			k = UStruct(n, names, vals)
		}
		ExList(items, lay) { k = UList(cv_list(cv, items)) }
		ExUnary(op, x) {
			u := cv_expr(cv, x)
			k = UUnary(op, u)
			if op == "-" {
				// The Rust parser folds a minus into a number literal.
				match u.k {
					UInt(v) { k = UInt(-v) }
					UFloat(t) {
						if starts_with(t, "-") {
							k = UFloat(t[1..])
						} else {
							k = UFloat("-${t}")
						}
					}
					else { }
				}
			}
		}
		ExBinary(op, l, r) { k = UBinary(op, cv_expr(cv, l), cv_expr(cv, r)) }
		ExTry(x) { k = UTry(cv_expr(cv, x)) }
		ExOr(x, d) { k = UOr(cv_expr(cv, x), cv_expr(cv, d)) }
		ExCatch(x, n, b) { k = UCatch(cv_expr(cv, x), n, cv_block(cv, b)) }
		ExMake(t, n) {
			u := PxU{k: UInt(0), pos: pos}
			if x := n { u = cv_expr(cv, x) }
			k = UMake(t, u)
		}
		ExParen(x) { }
	}
	return PxU{k: k, pos: pos}
}

fn cv_block(cv PxConv, b PxBlock) []PxUS {
	out := make([]PxUS, 0)
	for s in b.stmts { append(out, cv_stmt(cv, s)) }
	return out
}

fn cv_stmt(cv PxConv, s PxStmt) PxUS {
	pos := cv_pos(cv, s.id)
	k := UsBreak
	match s.k {
		StLet(n, t, e) { k = UsLet(n, t, cv_expr(cv, e)) }
		StAssign(t, e) { k = UsAssign(cv_expr(cv, t), cv_expr(cv, e)) }
		StOpAssign(op, t, e) {
			target := cv_expr(cv, t)
			k = UsAssign(target, PxU{k: UBinary(op, target, cv_expr(cv, e)), pos: pos})
		}
		StExpr(e) { k = UsExpr(cv_expr(cv, e)) }
		StIf(bind, c, then, els) {
			b := make([]PxUS, 0)
			match els {
				ElNone { }
				ElBlock(x) { b = cv_block(cv, x) }
				ElIf(x) { append(b, cv_stmt(cv, x)) }
			}
			if bind == "" {
				k = UsIf(cv_expr(cv, c), cv_block(cv, then), b)
			} else {
				k = UsIfLet(bind, cv_expr(cv, c), cv_block(cv, then), b)
			}
		}
		StWhile(c, b) { k = UsWhile(cv_expr(cv, c), cv_block(cv, b)) }
		StForRange(n, lo, hi, b) { k = UsForRange(n, cv_expr(cv, lo), cv_expr(cv, hi), cv_block(cv, b)) }
		StForEach(i, n, e, b) { k = UsForEach(i, n, cv_expr(cv, e), cv_block(cv, b)) }
		StMatch(e, arms, tail) {
			out := make([]PxUArm, 0)
			has_else := false
			els := make([]PxUS, 0)
			for a in arms {
				if a.is_else {
					// The parser allows one else arm.
					has_else = true
					els = cv_block(cv, a.body)
				} else {
					append(out, PxUArm{variant: a.variant, binds: a.binds, body: cv_block(cv, a.body), pos: cv_pos(cv, a.id)})
				}
			}
			k = UsMatch(cv_expr(cv, e), out, has_else, els)
		}
		StReturn(e) {
			if x := e {
				k = UsReturn(cv_expr(cv, x))
			} else {
				k = UsReturn(none)
			}
		}
		StFail(e) { k = UsFail(cv_expr(cv, e)) }
		StBreak { k = UsBreak }
		StContinue { k = UsContinue }
		StAssert(e) { k = UsAssert(cv_expr(cv, e)) }
	}
	return PxUS{k: k, pos: pos}
}

// ---- checker state ----

struct PxSig {
	pnames []str
	ptys []int
	ret int
	fallible bool
	ext bool
}

struct PxVariant {
	en str
	tag int
	tys []int
}

struct PxCk {
	tt PxTypes
	diags []PxDiag
	sigs map[str]PxSig
	// struct and enum definitions, by name, as indexes into the lists after them
	structs map[str]int
	s_fields [][]str
	s_ftys [][]int
	enums map[str]int
	e_names [][]str
	e_tys [][][]int
	variants map[str]PxVariant
	consts map[str]PxTE
	globals map[str]int
	global_tys []int
	files []str
	trusted []bool
	// the file of the code being checked
	file int
	scopes []map[str]int
	nslots int
	ret int
	fallible bool
	loops int
	is_test bool
	// set right before checking the operand of `?`, `catch` or `or`
	fok bool
	// set when the expression is a whole statement, so its value is discarded
	discard bool
	slot_types []int
	assigned []int
	slot_names []str
	// cycle check: the value in slot held[k] was stored inside the value in slot holder[k]
	holder []int
	held []int
	edge_pos []int
	defs str
	has_defs bool
}

struct PxCheckOut {
	prog PxTProg
	diags []PxDiag
}

fn ck_builtins() []str {
	return ["print", "println", "len", "append", "remove", "make", "str", "int", "byte", "float", "sqrt", "has", "delete", "keys", "sort"]
}

fn ck_intrinsics() []str {
	return ["__ld", "__st", "__ldb", "__stb", "__copy", "__addr", "__as_str", "__as_bytes", "__as_float", "__take_str", "__take_bytes", "__inc", "__dec", "__tid", "__settid", "__fill", "__call2", "__syscall"]
}

fn ck_error(c PxCk, pos int, code str, msg str, fix str) {
	if len(c.diags) >= 20 { return }
	d := PxDiag{file: c.files[c.file], line: px_pos_line(pos), col: px_pos_col(pos), code: code, msg: msg, fix: fix}
	// A node checked twice (the target of `x += v`, the list of a statement `append(xs, v)`)
	// would report the same error twice.
	for o in c.diags {
		if o.file == d.file && o.line == d.line && o.col == d.col && o.code == d.code && o.msg == d.msg { return }
	}
	append(c.diags, d)
}

// A function name as the program wrote it, without the `'` that marks a program's own
// version of a library function.
fn px_plain(name str) str {
	while ends_with(name, "'") { name = name[..len(name) - 1] }
	return name
}

fn ck_trusted(c PxCk) bool {
	return c.trusted[c.file]
}

fn ck_has_type(c PxCk, n str) bool {
	return has(c.structs, n) || has(c.enums, n)
}

// ---- did you mean ----

fn px_distance(a str, b str) int {
	prev := make([]int, 0)
	for j in 0..len(b) + 1 { append(prev, j) }
	for i in 1..len(a) + 1 {
		cur := make([]int, 0)
		append(cur, i)
		for j in 1..len(b) + 1 {
			sub := prev[j - 1]
			if a[i - 1] != b[j - 1] { sub += 1 }
			append(cur, min(sub, min(prev[j] + 1, cur[j - 1] + 1)))
		}
		prev = cur
	}
	return prev[len(b)]
}

// The closest candidate by edit distance, or "".
fn px_nearest(name str, cands []str) str {
	best := ""
	bd := -1
	limit := max(2, len(name) / 3)
	for cand in cands {
		d := px_distance(name, cand)
		if d <= limit && (bd < 0 || d < bd || (d == bd && cand < best)) {
			best = cand
			bd = d
		}
	}
	return best
}

// ---- types ----

fn ck_type(c PxCk, t PxType) int {
	match t {
		TyName(n) {
			if n == "int" { return TY_INT }
			if n == "float" { return TY_FLOAT }
			if n == "byte" { return TY_BYTE }
			if n == "bool" { return TY_BOOL }
			if n == "str" { return TY_STR }
			if n == "ptr" { return TY_PTR }
			if n == "i32" { return TY_I32 }
			return tt_named(c.tt, n)
		}
		TyList(e) { return tt_list(c.tt, ck_type(c, e)) }
		TyOpt(e) { return tt_opt(c.tt, ck_type(c, e)) }
		TyMap(k, v) { return tt_map(c.tt, ck_type(c, k), ck_type(c, v)) }
		TyFn(ps, r, fallible) {
			ids := make([]int, 0)
			for p in ps { append(ids, ck_type(c, p)) }
			return tt_fn(c.tt, ids, ck_type(c, r), fallible)
		}
		TyVoid { return TY_VOID }
	}
}

fn ck_show(c PxCk, t int) str {
	return tt_show(c.tt, t)
}

fn ck_valid_type(c PxCk, t int, pos int, ext bool) {
	tt := c.tt
	k := tt.kind[t]
	if k == TYK_LIST {
		if tt.a[t] == TY_BOOL { return }
		ck_valid_type(c, tt.a[t], pos, false)
	} else if k == TYK_OPT {
		e := tt.a[t]
		if !tt_is_ref(tt, e) {
			ck_error(c, pos, "E014", "optional of ${ck_show(c, e)} is not supported", "optionals work for str, slices and structs; for numbers use a sentinel value or a fallible function")
		} else {
			ck_valid_type(c, e, pos, false)
		}
	} else if k == TYK_FN {
		for p in tt.params[t] { ck_valid_type(c, p, pos, false) }
		if tt.a[t] != TY_VOID { ck_valid_type(c, tt.a[t], pos, false) }
	} else if k == TYK_MAP {
		if tt.a[t] != TY_INT && tt.a[t] != TY_STR { ck_error(c, pos, "E014", "map keys must be int or str, not ${ck_show(c, tt.a[t])}", "use `map[str]V` or `map[int]V`") }
		ck_valid_type(c, tt.b[t], pos, false)
	} else if k == TYK_NAMED {
		n := tt.name[t]
		if !ck_has_type(c, n) {
			fix := ""
			if n == "i64" || n == "i32" || n == "u64" || n == "u32" || n == "usize" || n == "isize" || n == "long" || n == "i16" || n == "u16" || n == "number" || n == "Int" || n == "integer" {
				fix = "use `int` (64-bit signed)"
			} else if n == "u8" || n == "char" || n == "i8" {
				fix = "use `byte`"
			} else if n == "string" || n == "String" || n == "text" {
				fix = "use `str`"
			} else if n == "boolean" || n == "Bool" {
				fix = "use `bool`"
			} else if n == "void" || n == "unit" {
				fix = "omit the return type"
			} else if n == "f64" || n == "f32" || n == "double" || n == "Float" || n == "real" {
				fix = "use `float` (64-bit)"
			} else if n == "dict" || n == "Map" || n == "HashMap" || n == "object" || n == "table" {
				fix = "use `map[str]V` or `map[int]V`"
			} else {
				s := px_nearest(n, keys(c.structs))
				if s != "" {
					fix = "did you mean `${s}`?"
				} else {
					fix = "define `struct ${n} { ... }`"
				}
			}
			ck_error(c, pos, "E014", "unknown type '${n}'", fix)
		}
	} else if (t == TY_PTR || t == TY_I32) && !ext {
		ck_error(c, pos, "E014", "type '${ck_show(c, t)}' is only valid in extern declarations", "use `int`")
	}
}

// ---- scopes and slots ----

fn ck_push(c PxCk) {
	append(c.scopes, make(map[str]int))
}

fn ck_pop(c PxCk) {
	remove(c.scopes, len(c.scopes) - 1)
}

fn ck_declare(c PxCk, name str, ty int, pos int) int {
	top := c.scopes[len(c.scopes) - 1]
	if has(top, name) { ck_error(c, pos, "E017", "'${name}' is already declared in this block", "use `${name} = value` to assign") }
	if !ck_trusted(c) && starts_with(name, "__") { ck_error(c, pos, "E050", "names starting with '__' are reserved", "rename the variable") }
	slot := c.nslots
	c.nslots += 1
	append(c.slot_types, ty)
	append(c.slot_names, name)
	top[name] = slot
	return slot
}

fn ck_fresh(c PxCk) int {
	c.nslots += 1
	append(c.slot_types, TY_INT)
	append(c.slot_names, "")
	return c.nslots - 1
}

// The slot of a local name, or -1.
fn ck_lookup(c PxCk, name str) int {
	k := len(c.scopes) - 1
	while k >= 0 {
		s := c.scopes[k]
		if has(s, name) { return s[name] }
		k -= 1
	}
	return -1
}

// ---- typed nodes ----

fn te_at(k PxTk, ty int, pos int) PxTE {
	return PxTE{k: k, ty: ty, pos: pos}
}

fn te_int(v int, pos int) PxTE {
	return PxTE{k: TeInt(v), ty: TY_INT, pos: pos}
}

fn te_str(s str, pos int) PxTE {
	return PxTE{k: TeStr(s), ty: TY_STR, pos: pos}
}

fn te_call(name str, args []PxTE, ty int, pos int) PxTE {
	return PxTE{k: TeCall(name, args), ty: ty, pos: pos}
}

fn te_bad() PxTE {
	return PxTE{k: TeInt(0), ty: TY_ERR, pos: 0}
}

fn te_concat(a PxTE, b PxTE, pos int) PxTE {
	return te_call("__concat", [a, b], TY_STR, pos)
}

// The slot of a plain local, or -1.
fn te_local(e PxTE) int {
	match e.k {
		TeLocal(slot) { return slot }
		else { return -1 }
	}
}

// The local at the root of a chain of field and element accesses, or -1.
fn te_base_local(e PxTE) int {
	match e.k {
		TeLocal(slot) { return slot }
		TeField(o, n, i) { return te_base_local(o) }
		TeIndex(o, i) { return te_base_local(o) }
		else { return -1 }
	}
}

// Source location as a string literal, passed to runtime checks.
fn ck_here(c PxCk, pos int) PxTE {
	return te_str("${c.files[c.file]}:${px_pos_line(pos)}", pos)
}

fn ck_assignable(c PxCk, from PxTE, to int) bool {
	f := from.ty
	tt := c.tt
	if f == to || f == TY_ERR || to == TY_ERR { return true }
	// An unknown type was already reported; do not pile on.
	if tt_is_named(tt, to) && !ck_has_type(c, tt.name[to]) { return true }
	if f == TY_BYTE && to == TY_INT { return true }
	if f == TY_INT && to == TY_BYTE {
		match from.k {
			TeInt(v) { return v >= 0 && v <= 255 }
			else { return false }
		}
	}
	if f == TY_NONE && tt_is_opt(tt, to) { return true }
	if f == TY_EMPTY && tt_is_list(tt, to) { return true }
	if tt_is_opt(tt, to) { return f == tt.a[to] }
	if to == TY_PTR { return f == TY_INT || f == TY_BYTE || tt_is_ref(tt, f) }
	return false
}

// Reports a mismatch with the most likely repair.
fn ck_mismatch(c PxCk, e PxTE, want int, what str) {
	got := e.ty
	tt := c.tt
	fix := ""
	to_text := "convert with `str(x)` or interpolate: \"\${x}\""
	if (got == TY_INT || got == TY_BYTE || got == TY_BOOL) && want == TY_STR {
		fix = to_text
	} else if got == TY_STR && want == TY_INT {
		fix = "convert with `parse_int(s)?`"
	} else if got == TY_INT && want == TY_BYTE {
		fix = "convert with `byte(x)`"
	} else if (got == TY_INT || got == TY_BYTE) && want == TY_FLOAT {
		fix = "convert with `float(x)`, or write the literal with a decimal point: 2.0"
	} else if got == TY_FLOAT && want == TY_INT {
		fix = "convert with `int(x)` (drops the fraction)"
	} else if got == TY_FLOAT && want == TY_STR {
		fix = to_text
	} else if got == TY_STR && want == TY_FLOAT {
		fix = "convert with `parse_float(s)?`"
	} else if tt_is_opt(tt, got) && tt.a[got] == want {
		fix = "unwrap the optional: `if v := x { ... }` or `x or default`"
	} else if got == TY_NONE {
		fix = "only optional types accept none; declare the type as ?${ck_show(c, want)}"
	} else if got == TY_BOOL && want == TY_INT {
		fix = "convert with `int(x)`"
	} else if got == TY_INT && want == TY_BOOL {
		fix = "compare explicitly: `x != 0`"
	} else if tt_is_list(tt, got) && tt.a[got] == TY_BYTE && want == TY_STR {
		fix = "convert with `str(x)`"
	} else if got == TY_STR && tt_is_list(tt, want) && tt.a[want] == TY_BYTE {
		fix = "convert with `bytes(x)`"
	} else if got == TY_VOID {
		fix = "the call returns nothing; do not use it as a value"
	}
	ck_error(c, e.pos, "E012", "${what}: expected ${ck_show(c, want)}, got ${ck_show(c, got)}", fix)
}

fn ck_want(c PxCk, e PxTE, t int, what str) {
	if !ck_assignable(c, e, t) { ck_mismatch(c, e, t, what) }
}

// A value adapts to the type expected from it: an int becomes a float, and a list of
// small int literals becomes a list of bytes.
fn ck_lit_to_float(c PxCk, e PxTE, to int) PxTE {
	if to == TY_FLOAT {
		match e.k {
			TeInt(v) { return PxTE{k: TeFloat("${v}"), ty: TY_FLOAT, pos: e.pos} }
			else { }
		}
		if e.ty == TY_INT || e.ty == TY_BYTE { return te_call("__i2f", [e], TY_FLOAT, e.pos) }
		return e
	}
	if tt_is_list(c.tt, to) && c.tt.a[to] == TY_BYTE {
		match e.k {
			TeList(items) {
				out := make([]PxTE, 0)
				for i in items {
					small := false
					match i.k {
						TeInt(v) { small = v >= 0 && v <= 255 }
						else { }
					}
					if !small { return e }
					append(out, PxTE{k: i.k, ty: TY_BYTE, pos: i.pos})
				}
				return PxTE{k: TeList(out), ty: to, pos: e.pos}
			}
			else { }
		}
	}
	return e
}

// Type descriptor read by `__show` in the prelude.
fn ck_desc(c PxCk, t int) str {
	tt := c.tt
	if t == TY_FLOAT { return "f" }
	if t == TY_BOOL { return "b" }
	if t == TY_BYTE { return "y" }
	if t == TY_STR { return "s" }
	k := tt.kind[t]
	if k == TYK_LIST { return "[${ck_desc(c, tt.a[t])}" }
	if k == TYK_MAP { return "{${ck_desc(c, tt.a[t])}${ck_desc(c, tt.b[t])}" }
	if k == TYK_OPT { return "?${ck_desc(c, tt.a[t])}" }
	if k == TYK_NAMED { return "@${tt.name[t]};" }
	return "i"
}

// Layout of every struct and enum, one per line, for `__show`.
fn ck_defs(c PxCk) str {
	if c.has_defs { return c.defs }
	out := make([]byte, 0)
	append(out, 10)
	names := keys(c.structs)
	sort_strs(names)
	for n in names {
		push(out, "${n}=S")
		i := c.structs[n]
		for k, f in c.s_fields[i] { push(out, "${f}:${ck_desc(c, c.s_ftys[i][k])},") }
		append(out, 10)
	}
	names = keys(c.enums)
	sort_strs(names)
	for n in names {
		push(out, "${n}=E")
		i := c.enums[n]
		for k, v in c.e_names[i] {
			ds := make([]str, 0)
			for t in c.e_tys[i][k] { append(ds, ck_desc(c, t)) }
			push(out, "${v}(${join(ds, ",")})|")
		}
		append(out, 10)
	}
	c.defs = str(out)
	c.has_defs = true
	return c.defs
}

// Converts a checked expression to str, for print, str() and interpolation.
fn ck_to_str(c PxCk, e PxTE) PxTE {
	t := e.ty
	tt := c.tt
	pos := e.pos
	if t == TY_STR || t == TY_ERR { return e }
	if t == TY_INT || t == TY_BYTE { return te_call("__itoa", [e], TY_STR, pos) }
	if t == TY_BOOL { return te_call("__btoa", [e], TY_STR, pos) }
	if t == TY_FLOAT { return te_call("__ftoa", [e], TY_STR, pos) }
	if tt_is_list(tt, t) && tt.a[t] == TY_BYTE { return te_call("__bstr", [e], TY_STR, pos) }
	if tt_is_list(tt, t) || tt_is_map(tt, t) || tt_is_opt(tt, t) || tt_is_named(tt, t) {
		// Any other value prints through a runtime walk guided by a type descriptor.
		return te_call("__show", [e, te_str(ck_desc(c, t), pos), te_int(0, pos), te_str(ck_defs(c), pos)], TY_STR, pos)
	}
	ck_error(c, pos, "E012", "cannot convert ${ck_show(c, t)} to str", "only int, float, byte, bool, str and []byte convert to str")
	return te_str("", pos)
}

fn ck_is_fallible_call(c PxCk, e PxTE) bool {
	match e.k {
		TeCall(n, args) {
			if has(c.sigs, n) { return c.sigs[n].fallible }
			return false
		}
		TeCallValue(f, args) { return tt_is_fn(c.tt, f.ty) && c.tt.fallible[f.ty] }
		else { return false }
	}
}

// ---- expressions ----

fn ck_list(c PxCk, us []PxU) []PxTE {
	out := make([]PxTE, 0)
	for u in us { append(out, ck_expr(c, u)) }
	return out
}

fn ck_expr(c PxCk, u PxU) PxTE {
	fok := c.fok
	c.fok = false
	discard := c.discard
	c.discard = false
	r := ck_kind(c, u, fok, discard)
	return PxTE{k: r.k, ty: r.ty, pos: u.pos}
}

fn ck_kind(c PxCk, u PxU, fok bool, discard bool) PxTE {
	pos := u.pos
	tt := c.tt
	match u.k {
		UInt(v) { return te_int(v, pos) }
		UFloat(t) { return te_at(TeFloat(t), TY_FLOAT, pos) }
		UStr(s) { return te_str(s, pos) }
		UBool(b) { return te_at(TeBool(b), TY_BOOL, pos) }
		UNone { return te_at(TeNone, TY_NONE, pos) }
		UInterp(parts) {
			acc := te_bad()
			for i, p in parts {
				s := ck_to_str(c, ck_expr(c, p))
				if i == 0 {
					acc = s
				} else {
					acc = te_concat(acc, s, pos)
				}
			}
			return te_at(acc.k, TY_STR, pos)
		}
		UIdent(name) { return ck_ident(c, name, pos) }
		UCall(name, args) { return ck_call(c, name, ck_list(c, args), pos, fok) }
		UMethod(recv, name, args) {
			// `Enum.Variant(x)` is the variant; anything else is `name(recv, args...)`.
			rn := ""
			match recv.k {
				UIdent(n) { rn = n }
				else { }
			}
			if rn != "" && ck_lookup(c, rn) < 0 && has(c.enums, rn) { return ck_call(c, name, ck_list(c, args), pos, fok) }
			// `obj.handler(x)` calls a function stored in a field.
			field_fn := false
			if rn != "" {
				slot := ck_lookup(c, rn)
				if slot >= 0 {
					st := c.slot_types[slot]
					if tt_is_named(tt, st) && has(c.structs, tt.name[st]) {
						i := c.structs[tt.name[st]]
						for k, f in c.s_fields[i] {
							if f == name && tt_is_fn(tt, c.s_ftys[i][k]) { field_fn = true }
						}
					}
				}
			}
			if field_fn {
				callee := ck_expr(c, PxU{k: UField(recv, name), pos: pos})
				return ck_call_value(c, callee, ck_list(c, args), pos, fok)
			}
			all := [recv]
			for a in args { append(all, a) }
			return ck_call(c, name, ck_list(c, all), pos, fok)
		}
		UMake(ty, n) { return ck_make(c, ck_type(c, ty), n, pos) }
		UField(obj, name) { return ck_field(c, obj, name, pos, fok, discard) }
		UIndex(obj, idx) {
			to := ck_expr(c, obj)
			ti := ck_expr(c, idx)
			t := to.ty
			if tt_is_map(tt, t) {
				ck_want(c, ti, tt.a[t], "map key")
				return te_call("__map_get", [to, ti, ck_here(c, pos)], tt.b[t], pos)
			}
			ck_want(c, ti, TY_INT, "index")
			et := TY_ERR
			if t == TY_STR {
				et = TY_BYTE
			} else if tt_is_list(tt, t) {
				et = tt.a[t]
			} else if t != TY_ERR {
				ck_error(c, pos, "E012", "cannot index ${ck_show(c, t)}", "only str, lists and maps are indexable")
			}
			return te_at(TeIndex(to, ti), et, pos)
		}
		URange(obj, lo, hi) {
			to := ck_expr(c, obj)
			tl := ck_expr(c, lo)
			ck_want(c, tl, TY_INT, "range start")
			th := te_int(PX_INT_MAX, pos)
			if h := hi {
				th = ck_expr(c, h)
				ck_want(c, th, TY_INT, "range end")
			}
			here := ck_here(c, pos)
			t := to.ty
			f := "__substr"
			if t == TY_STR || t == TY_ERR {
				f = "__substr"
			} else if tt_is_list(tt, t) {
				e := tt.a[t]
				if e == TY_BYTE {
					f = "__substr"
				} else if tt_counted(tt, e) {
					f = "__subslicer"
				} else {
					f = "__subslice"
				}
			} else {
				ck_error(c, pos, "E012", "cannot slice ${ck_show(c, t)}", "only str and slices can be sliced")
			}
			return te_call(f, [to, tl, th, here], t, pos)
		}
		UStruct(name, names, vals) { return ck_struct_lit(c, name, names, vals, pos) }
		UList(items) {
			if len(items) == 0 { return te_at(TeList([]), TY_EMPTY, pos) }
			elem := TY_ERR
			out := make([]PxTE, 0)
			for i, item in items {
				e := ck_expr(c, item)
				if i == 0 {
					elem = e.ty
					if elem == TY_NONE || elem == TY_VOID {
						ck_error(c, e.pos, "E018", "cannot infer the element type", "start from `make([]?Type, 0)` and append")
						elem = TY_ERR
					}
				} else {
					e = ck_lit_to_float(c, e, elem)
					ck_want(c, e, elem, "list element")
				}
				append(out, e)
			}
			return te_at(TeList(out), tt_list(tt, elem), pos)
		}
		UUnary(op, x) {
			e := ck_expr(c, x)
			if op == "-" && e.ty == TY_FLOAT { return te_at(TeUnary(op, e), TY_FLOAT, pos) }
			t := TY_BOOL
			what := "operand of '!'"
			if op == "-" {
				t = TY_INT
				what = "operand of '-'"
			}
			ck_want(c, e, t, what)
			return te_at(TeUnary(op, e), t, pos)
		}
		UBinary(op, l, r) { return ck_binary(c, op, ck_expr(c, l), ck_expr(c, r), pos) }
		UTry(inner) { return ck_try(c, inner, pos) }
		UCatch(inner, name, body) {
			c.fok = true
			e := ck_expr(c, inner)
			t := e.ty
			if t != TY_ERR && !ck_is_fallible_call(c, e) { ck_error(c, pos, "E020", "`catch` applies only to a call of a fallible function", "remove the catch block") }
			ck_push(c)
			slot := ck_declare(c, name, TY_STR, pos)
			b := ck_block_noscope(c, body)
			ck_pop(c)
			// The block may finish with an expression of the call's type, which becomes the value.
			yields := false
			if len(b) > 0 {
				last := b[len(b) - 1]
				match last.k {
					TsExpr(v) {
						w := ck_lit_to_float(c, v, t)
						b[len(b) - 1] = PxTS{k: TsExpr(w), pos: last.pos}
						yields = w.ty != TY_VOID && ck_assignable(c, w, t)
					}
					else { }
				}
			}
			if t != TY_VOID && t != TY_ERR && !discard && !yields && !ck_diverges(b) { ck_error(c, pos, "E023", "this catch block must end with a value of type ${ck_show(c, t)}, or leave with return, fail, break, continue or exit(code)", "for a plain fallback write `call() or default`; to keep the error text, assign it to a variable declared before the call") }
			return te_at(TeCatch(e, name, slot, b), t, pos)
		}
		UOr(inner, dflt) {
			c.fok = true
			e := ck_expr(c, inner)
			t := e.ty
			d := ck_expr(c, dflt)
			match e.k {
				TeCall(n, args) {
					if n == "__map_get" {
						d = ck_lit_to_float(c, d, t)
						ck_want(c, d, t, "default value")
						slot := te_call("__map_slot", [args[0], args[1]], TY_INT, pos)
						return te_at(TeMapOr(slot, d), t, pos)
					}
				}
				else { }
			}
			if ck_is_fallible_call(c, e) {
				if t == TY_VOID {
					ck_error(c, pos, "E020", "`or` needs a call that returns a value", "use `catch e { }` to handle the error of a call that returns nothing")
				} else {
					d = ck_lit_to_float(c, d, t)
					ck_want(c, d, t, "default value")
				}
				return te_at(TeOr(e, d, true), t, pos)
			}
			if tt_is_opt(tt, t) {
				d = ck_lit_to_float(c, d, tt.a[t])
				ck_want(c, d, tt.a[t], "default value")
				return te_at(TeOr(e, d, false), tt.a[t], pos)
			}
			if t == TY_ERR { return te_at(TeOr(e, d, false), TY_ERR, pos) }
			if t == TY_BOOL {
				// `a or b` between booleans is `a || b`.
				ck_want(c, d, TY_BOOL, "right operand of 'or'")
				return te_at(TeBinary("||", e, d), TY_BOOL, pos)
			}
			ck_error(c, pos, "E020", "`or` needs an optional, a map lookup or a fallible call on its left, got ${ck_show(c, t)}", "for booleans use `||`")
			return te_at(TeOr(e, d, false), t, pos)
		}
	}
}

fn ck_try(c PxCk, inner PxU, pos int) PxTE {
	c.fok = true
	e := ck_expr(c, inner)
	t := e.ty
	if tt_is_opt(c.tt, t) {
		ck_error(c, pos, "E020", "'?' is for errors, and this value is an optional", "unwrap it with `if v := value { ... }` or `value or default`")
	} else if t != TY_ERR && !ck_is_fallible_call(c, e) {
		ck_error(c, pos, "E020", "'?' applies only to a call of a fallible function", "remove the '?'")
	} else if !c.fallible {
		ck_error(c, pos, "E021", "'?' needs a fallible function around it", "mark this function's return type with '!' (for example `fn main() !`), or handle the error with `or default` / `catch e { }`")
	}
	return te_at(TeTry(e), t, pos)
}

fn ck_ident(c PxCk, name str, pos int) PxTE {
	slot := ck_lookup(c, name)
	if slot >= 0 { return te_at(TeLocal(slot), c.slot_types[slot], pos) }
	if has(c.consts, name) {
		v := c.consts[name]
		return te_at(v.k, v.ty, pos)
	}
	if has(c.globals, name) {
		i := c.globals[name]
		return te_at(TeGlobal(i), c.global_tys[i], pos)
	}
	if has(c.variants, name) {
		v := c.variants[name]
		if len(v.tys) == 0 { return te_at(TeEnum(v.tag, []), tt_named(c.tt, v.en), pos) }
		shape := make([]str, 0)
		for t in v.tys { append(shape, ck_show(c, t)) }
		ck_error(c, pos, "E013", "variant '${name}' carries ${len(v.tys)} value(s)", "write `${name}(${join(shape, ", ")})` with values of those types")
		return te_at(TeInt(0), TY_ERR, pos)
	}
	// A function named without a call is a value of its function type.
	fname := ck_resolve(c, name)
	if has(c.sigs, fname) {
		sig := c.sigs[fname]
		if !sig.ext && !starts_with(fname, "__") {
			ret := sig.ret
			if ret == TY_I32 { ret = TY_INT }
			return te_at(TeFuncRef(fname), tt_fn(c.tt, sig.ptys, ret, sig.fallible), pos)
		}
	}
	names := make([]str, 0)
	for s in c.scopes {
		for k in keys(s) { append(names, k) }
	}
	for k in keys(c.consts) { append(names, k) }
	fix := ""
	if name == "None" || name == "nullptr" || name == "undefined" {
		fix = "the empty optional is `none`"
	} else if has(c.sigs, name) {
		fix = "'${name}' is a function; call it: `${name}(...)`"
	} else {
		s := px_nearest(name, names)
		if s != "" {
			fix = "did you mean `${s}`?"
		} else {
			fix = "declare it first: `${name} := value`"
		}
	}
	ck_error(c, pos, "E010", "unknown name '${name}'", fix)
	return te_at(TeInt(0), TY_ERR, pos)
}

fn ck_make(c PxCk, t int, un PxU, pos int) PxTE {
	tt := c.tt
	ck_valid_type(c, t, pos, false)
	n := ck_expr(c, un)
	ck_want(c, n, TY_INT, "length")
	if tt_is_map(tt, t) {
		kind := 0
		if tt.a[t] == TY_STR { kind = 1 }
		valref := 0
		if tt_counted(tt, tt.b[t]) { valref = 1 }
		return te_call("__map_new", [te_int(kind, pos), te_int(valref, pos)], t, pos)
	}
	elem := TY_INT
	if tt_is_list(tt, t) {
		elem = tt.a[t]
	} else {
		ck_error(c, pos, "E012", "make needs a list or map type", "write `make([]int, n)` or `make(map[str]int)`")
	}
	zero := false
	match n.k {
		TeInt(v) { zero = v == 0 }
		else { }
	}
	if tt_is_ref(tt, elem) && !zero {
		e := ck_show(c, elem)
		ck_error(c, pos, "E012", "make([]${e}, n) with n > 0 would create empty references", "create it empty with `make([]${e}, 0)` and fill it with append, or use `[]?${e}`")
	}
	here := ck_here(c, pos)
	tid := 0
	if tt_counted(tt, elem) { tid = 1 }
	size := 8
	if elem == TY_BYTE { size = 1 }
	return te_call("__mk", [n, te_int(size, pos), here, te_int(tid, pos)], t, pos)
}

fn ck_field(c PxCk, obj PxU, name str, pos int, fok bool, discard bool) PxTE {
	tt := c.tt
	// `Enum.Variant` names the variant.
	match obj.k {
		UIdent(n) {
			if ck_lookup(c, n) < 0 && has(c.enums, n) { return ck_kind(c, PxU{k: UIdent(name), pos: pos}, fok, discard) }
		}
		else { }
	}
	o := ck_expr(c, obj)
	t := o.ty
	if tt_is_named(tt, t) {
		s := tt.name[t]
		if has(c.enums, s) {
			ck_error(c, pos, "E022", "${s} is an enum and has no fields", "read its values with `match value { Variant(x) { ... } else { } }`")
			return te_at(TeField(o, name, 0), TY_ERR, pos)
		}
		fields := make([]str, 0)
		ftys := make([]int, 0)
		if has(c.structs, s) {
			i := c.structs[s]
			fields = c.s_fields[i]
			ftys = c.s_ftys[i]
		}
		for k, f in fields {
			if f == name { return te_at(TeField(o, name, k), ftys[k], pos) }
		}
		ck_error(c, pos, "E022", "${s} has no field '${name}'", "fields: ${join(fields, ", ")}")
		return te_at(TeField(o, name, 0), TY_ERR, pos)
	}
	if t == TY_ERR { return te_at(TeField(o, name, 0), TY_ERR, pos) }
	if tt_is_opt(tt, t) {
		ck_error(c, pos, "E012", "cannot read '.${name}' of an optional", "unwrap it first: `if v := x { v.field }`")
		return te_at(TeField(o, name, 0), TY_ERR, pos)
	}
	fix := "only structs have fields"
	if name == "len" || name == "length" || name == "size" { fix = "use `len(x)`" }
	ck_error(c, pos, "E022", "${ck_show(c, t)} has no fields", fix)
	return te_at(TeField(o, name, 0), TY_ERR, pos)
}

fn ck_struct_lit(c PxCk, name str, names []str, uvals []PxU, pos int) PxTE {
	tt := c.tt
	if !has(c.structs, name) {
		s := px_nearest(name, keys(c.structs))
		fix := "define `struct ${name} { ... }`"
		if s != "" { fix = "did you mean `${s}`?" }
		ck_error(c, pos, "E014", "unknown struct '${name}'", fix)
		return te_at(TeInt(0), TY_ERR, pos)
	}
	di := c.structs[name]
	def := c.s_fields[di]
	dtys := c.s_ftys[di]
	fnames := make([]str, 0)
	idx := make([]int, 0)
	vals := make([]PxTE, 0)
	for k, fname in names {
		e := ck_expr(c, uvals[k])
		at := -1
		for j, d in def {
			if d == fname && at < 0 { at = j }
		}
		if at >= 0 {
			e = ck_lit_to_float(c, e, dtys[at])
			ck_want(c, e, dtys[at], "field '${fname}'")
			append(idx, at)
		} else {
			ck_error(c, e.pos, "E022", "${name} has no field '${fname}'", "fields: ${join(def, ", ")}")
			append(idx, 0)
		}
		append(fnames, fname)
		append(vals, e)
	}
	// Fields left out take the zero or empty value of their type, when one exists.
	missing := make([]str, 0)
	for i, fname in def {
		if contains(fnames, fname) { continue }
		ft := dtys[i]
		ok := true
		k := TeNone
		if ft == TY_INT || ft == TY_BYTE {
			k = TeInt(0)
		} else if ft == TY_FLOAT {
			k = TeFloat("0")
		} else if ft == TY_BOOL {
			k = TeBool(false)
		} else if ft == TY_STR {
			k = TeStr("")
		} else if tt_is_list(tt, ft) {
			k = TeList([])
		} else if tt_is_opt(tt, ft) {
			k = TeNone
		} else if tt_is_map(tt, ft) {
			kind := 0
			if tt.a[ft] == TY_STR { kind = 1 }
			valref := 0
			if tt_counted(tt, tt.b[ft]) { valref = 1 }
			k = TeCall("__map_new", [te_int(kind, pos), te_int(valref, pos)])
		} else {
			ok = false
		}
		if ok {
			append(fnames, fname)
			append(idx, i)
			append(vals, te_at(k, ft, pos))
		} else {
			append(missing, fname)
		}
	}
	if len(missing) > 0 { ck_error(c, pos, "E022", "${name} literal needs a value for: ${join(missing, ", ")}", "struct and enum fields have no default; numbers, text, lists, maps and optionals may be left out") }
	seen := make([]str, 0)
	for f in fnames {
		if contains(seen, f) { ck_error(c, pos, "E022", "field '${f}' is set twice", "keep one value") }
		append(seen, f)
	}
	return te_at(TeStruct(name, fnames, idx, vals), tt_named(tt, name), pos)
}

fn ck_cmp_op(op str) bool {
	return op == "==" || op == "!=" || op == "<" || op == "<=" || op == ">" || op == ">="
}

fn ck_binary(c PxCk, op str, l PxTE, r PxTE, pos int) PxTE {
	tt := c.tt
	if l.ty == TY_ERR || r.ty == TY_ERR {
		t := TY_ERR
		if ck_cmp_op(op) || op == "&&" || op == "||" { t = TY_BOOL }
		return te_at(TeBinary(op, l, r), t, pos)
	}
	if l.ty == TY_FLOAT { r = ck_lit_to_float(c, r, TY_FLOAT) }
	if r.ty == TY_FLOAT { l = ck_lit_to_float(c, l, TY_FLOAT) }
	lt := l.ty
	rt := r.ty
	if (lt == TY_FLOAT || rt == TY_FLOAT) && lt != TY_STR && rt != TY_STR {
		cmp := ck_cmp_op(op)
		out := TY_FLOAT
		if cmp { out = TY_BOOL }
		if lt != rt {
			ck_error(c, pos, "E012", "cannot mix ${ck_show(c, lt)} and ${ck_show(c, rt)} in '${op}'", "convert one side with `float(x)` or `int(x)`")
		} else if !cmp && op != "+" && op != "-" && op != "*" && op != "/" {
			ck_error(c, pos, "E012", "operator '${op}' does not work on float", "floats support + - * / and comparisons")
		}
		return te_at(TeBinary(op, l, r), out, pos)
	}
	if (op == "==" || op == "!=") && lt == rt && tt_is_named(tt, lt) && has(c.enums, tt.name[lt]) {
		plain := true
		for tys in c.e_tys[c.enums[tt.name[lt]]] {
			if len(tys) > 0 { plain = false }
		}
		if plain {
			// Variants without values compare by tag.
			a := te_at(TeLen(l), TY_INT, l.pos)
			b := te_at(TeLen(r), TY_INT, r.pos)
			return te_at(TeBinary(op, a, b), TY_BOOL, pos)
		}
	}
	if op == "+" && lt == TY_STR && rt == TY_STR { return te_call("__concat", [l, r], TY_STR, pos) }
	if op == "+" && (lt == TY_STR || rt == TY_STR) {
		// Text plus any value joins their text forms.
		a := ck_to_str(c, l)
		b := ck_to_str(c, r)
		return te_call("__concat", [a, b], TY_STR, pos)
	}
	if op == "+" || op == "-" || op == "*" || op == "/" || op == "%" || op == "&" || op == "|" || op == "^" || op == "<<" || op == ">>" {
		ck_want(c, l, TY_INT, "left operand of '${op}'")
		ck_want(c, r, TY_INT, "right operand of '${op}'")
		return te_at(TeBinary(op, l, r), TY_INT, pos)
	}
	if op == "==" || op == "!=" {
		ok_opt := (tt_is_opt(tt, lt) && rt == TY_NONE) || (tt_is_opt(tt, rt) && lt == TY_NONE)
		if lt == TY_STR && rt == TY_STR {
			eq := te_call("__streq", [l, r], TY_BOOL, pos)
			if op == "==" { return te_at(eq.k, TY_BOOL, pos) }
			return te_at(TeUnary("!", eq), TY_BOOL, pos)
		}
		if ok_opt || (tt_intlike(lt) && tt_intlike(rt)) || (lt == TY_BOOL && rt == TY_BOOL) { return te_at(TeBinary(op, l, r), TY_BOOL, pos) }
		if (lt == TY_EMPTY && tt_is_list(tt, rt)) || (rt == TY_EMPTY && tt_is_list(tt, lt)) {
			list := l
			if lt == TY_EMPTY { list = r }
			n := te_at(TeLen(list), TY_INT, pos)
			return te_at(TeBinary(op, n, te_int(0, pos)), TY_BOOL, pos)
		}
		if lt == rt || (tt_is_opt(tt, lt) && tt.a[lt] == rt) || (tt_is_opt(tt, rt) && tt.a[rt] == lt) {
			// Lists, maps, structs and enums compare by content.
			wide := lt
			if tt_is_opt(tt, rt) { wide = rt }
			d := te_str(ck_desc(c, wide), pos)
			defs := te_str(ck_defs(c), pos)
			eq := te_call("__eq", [l, r, d, te_int(0, pos), defs], TY_BOOL, pos)
			if op == "==" { return te_at(eq.k, TY_BOOL, pos) }
			return te_at(TeUnary("!", eq), TY_BOOL, pos)
		}
		ck_error(c, pos, "E012", "cannot compare ${ck_show(c, lt)} with ${ck_show(c, rt)}", "both sides must have the same type")
		return te_at(TeBinary(op, l, r), TY_BOOL, pos)
	}
	if ck_cmp_op(op) && lt == TY_STR && rt == TY_STR {
		cmp := te_call("__strcmp", [l, r], TY_INT, pos)
		return te_at(TeBinary(op, cmp, te_int(0, pos)), TY_BOOL, pos)
	}
	if ck_cmp_op(op) {
		ck_want(c, l, TY_INT, "left operand of '${op}'")
		ck_want(c, r, TY_INT, "right operand of '${op}'")
		return te_at(TeBinary(op, l, r), TY_BOOL, pos)
	}
	ck_want(c, l, TY_BOOL, "left operand of '${op}'")
	ck_want(c, r, TY_BOOL, "right operand of '${op}'")
	return te_at(TeBinary(op, l, r), TY_BOOL, pos)
}

// ---- calls ----

// A call through a function value. The arguments are already checked.
fn ck_call_value(c PxCk, callee PxTE, args []PxTE, pos int, fok bool) PxTE {
	tt := c.tt
	ft := callee.ty
	if !tt_is_fn(tt, ft) { return te_at(TeInt(0), TY_ERR, pos) }
	params := tt.params[ft]
	if tt.fallible[ft] && !fok { ck_error(c, pos, "E020", "the error of this call is not handled", "add `?` to pass it up, `or default` for a fallback value, or `catch e { ... }`") }
	if len(args) != len(params) {
		ck_error(c, pos, "E013", "this function takes ${len(params)} argument(s), got ${len(args)}", "its type is ${ck_show(c, ft)}")
		return te_at(TeInt(0), TY_ERR, pos)
	}
	out := make([]PxTE, 0)
	for k, a in args {
		a = ck_lit_to_float(c, a, params[k])
		ck_want(c, a, params[k], "argument")
		append(out, a)
	}
	return te_at(TeCallValue(callee, out), tt.a[ft], pos)
}

// The function a call refers to: a program's own version of a library name wins in its files.
fn ck_resolve(c PxCk, name str) str {
	if !ck_trusted(c) {
		own := "${name}'"
		if has(c.sigs, own) { return own }
	}
	return name
}

fn ck_arity(c PxCk, name str, args []PxTE, n int, usage str, pos int) bool {
	if len(args) != n {
		ck_error(c, pos, "E013", "${name} takes ${n} argument(s), got ${len(args)}", "usage: ${usage}")
		return false
	}
	return true
}

fn ck_bad(pos int) PxTE {
	return te_at(TeInt(0), TY_ERR, pos)
}

// Lowered list operation by element type: byte, counted reference, or 8-byte value.
fn ck_list_fn(c PxCk, base str, e int) str {
	if e == TY_BYTE { return "${base}1" }
	if tt_counted(c.tt, e) { return "${base}r" }
	return "${base}8"
}

fn ck_call(c PxCk, name str, args []PxTE, pos int, fok bool) PxTE {
	tt := c.tt
	// A local variable holding a function is called like a function.
	slot := ck_lookup(c, name)
	if slot >= 0 && tt_is_fn(tt, c.slot_types[slot]) { return ck_call_value(c, te_at(TeLocal(slot), c.slot_types[slot], pos), args, pos, fok) }
	// Names carried over from other languages map onto the Lychee builtins.
	n := len(args)
	first := -1
	if n > 0 { first = args[0].ty }
	known := has(c.sigs, name)
	if n == 2 && name == "push" && tt_is_list(tt, first) && (tt.a[first] != TY_BYTE || args[1].ty != TY_STR) {
		name = "append"
	} else if n == 2 && (name == "add" || name == "push_back") && tt_is_list(tt, first) && !known {
		name = "append"
	} else if n == 1 && (name == "length" || name == "size" || name == "count") && (first == TY_STR || tt_is_list(tt, first) || tt_is_map(tt, first)) && !known {
		name = "len"
	} else if n == 1 && (name == "to_string" || name == "toString" || name == "to_str" || name == "string") && !known {
		name = "str"
	} else if n == 2 && (name == "contains" || name == "includes" || name == "has") && first == TY_STR && !known {
		ck_want(c, args[1], TY_STR, "text to look for")
		found := te_call("find", [args[0], args[1]], TY_INT, pos)
		return te_at(TeBinary(">=", found, te_int(0, pos)), TY_BOOL, pos)
	} else if n == 2 && (name == "contains" || name == "includes" || name == "contains_key" || name == "has_key") && tt_is_map(tt, first) && !known {
		name = "has"
	} else if n == 2 && (name == "contains" || name == "includes" || name == "has") && tt_is_list(tt, first) && !known {
		v := ck_lit_to_float(c, args[1], tt.a[first])
		ck_want(c, v, tt.a[first], "value to look for")
		d := te_str(ck_desc(c, first), pos)
		defs := te_str(ck_defs(c), pos)
		return te_call("__list_has", [args[0], v, d, defs], TY_BOOL, pos)
	}
	if name == "print" || name == "println" {
		// Several values print separated by spaces; none prints an empty line.
		acc := te_str("", pos)
		for i, a in args {
			s := ck_to_str(c, a)
			if i == 0 {
				acc = s
			} else {
				acc = te_concat(te_concat(acc, te_str(" ", pos), pos), s, pos)
			}
		}
		f := "__println"
		if name == "print" { f = "__print" }
		return te_call(f, [acc], TY_VOID, pos)
	}
	if name == "str" {
		if !ck_arity(c, name, args, 1, "str(value)", pos) { return ck_bad(pos) }
		return te_at(ck_to_str(c, args[0]).k, TY_STR, pos)
	}
	if name == "len" {
		if !ck_arity(c, name, args, 1, "len(str_or_slice)", pos) { return ck_bad(pos) }
		a := args[0]
		if !(a.ty == TY_STR || tt_is_list(tt, a.ty) || tt_is_map(tt, a.ty) || a.ty == TY_ERR) { ck_error(c, pos, "E012", "len needs a str, list or map, got ${ck_show(c, a.ty)}", "") }
		return te_at(TeLen(a), TY_INT, pos)
	}
	if name == "append" {
		if !ck_arity(c, name, args, 2, "xs = append(xs, value)", pos) { return ck_bad(pos) }
		xs := args[0]
		v := args[1]
		t := xs.ty
		if tt_is_list(tt, t) {
			v = ck_lit_to_float(c, v, tt.a[t])
			ck_want(c, v, tt.a[t], "appended value")
			return te_call(ck_list_fn(c, "__append", tt.a[t]), [xs, v], t, pos)
		}
		if t == TY_ERR { return ck_bad(pos) }
		fix := ""
		if t == TY_STR { fix = "strings are immutable; concatenate with \"\${a}\${b}\" or use a []byte with push" }
		ck_error(c, pos, "E012", "append needs a slice, got ${ck_show(c, t)}", fix)
		return ck_bad(pos)
	}
	if name == "sort" {
		if !ck_arity(c, name, args, 2, "sort(list, less)", pos) { return ck_bad(pos) }
		xs := args[0]
		f := args[1]
		ok := false
		if tt_is_list(tt, xs.ty) && tt_is_fn(tt, f.ty) && !tt.fallible[f.ty] {
			e := tt.a[xs.ty]
			ps := tt.params[f.ty]
			ok = e != TY_BYTE && len(ps) == 2 && ps[0] == e && ps[1] == e && tt.a[f.ty] == TY_BOOL
		}
		if !ok && xs.ty != TY_ERR && f.ty != TY_ERR {
			elem := "T"
			if tt_is_list(tt, xs.ty) { elem = ck_show(c, tt.a[xs.ty]) }
			ck_error(c, pos, "E012", "sort needs a list and a function fn(${elem}, ${elem}) bool, got ${ck_show(c, xs.ty)} and ${ck_show(c, f.ty)}", "write `fn before(a ${elem}, b ${elem}) bool { return a.key < b.key }` and call `sort(list, before)`; for plain lists use sort_ints or sort_strs")
			return ck_bad(pos)
		}
		return te_call("__sort_by", [xs, f], TY_VOID, pos)
	}
	if name == "remove" {
		if !ck_arity(c, name, args, 2, "xs = remove(xs, index)", pos) { return ck_bad(pos) }
		xs := args[0]
		i := args[1]
		ck_want(c, i, TY_INT, "index")
		t := xs.ty
		if tt_is_list(tt, t) { return te_call(ck_list_fn(c, "__remove", tt.a[t]), [xs, i, ck_here(c, pos)], t, pos) }
		if t == TY_ERR { return ck_bad(pos) }
		fix := ""
		if tt_is_map(tt, t) { fix = "for a map use `delete(m, key)`" }
		ck_error(c, pos, "E012", "remove needs a list, got ${ck_show(c, t)}", fix)
		return ck_bad(pos)
	}
	if name == "int" {
		if !ck_arity(c, name, args, 1, "int(byte_or_bool)", pos) { return ck_bad(pos) }
		a := args[0]
		if a.ty == TY_FLOAT { return te_call("__f2i", [a], TY_INT, pos) }
		if !(a.ty == TY_INT || a.ty == TY_BYTE || a.ty == TY_BOOL || a.ty == TY_ERR) {
			fix := ""
			if a.ty == TY_STR { fix = "use `parse_int(s)?`" }
			ck_error(c, pos, "E012", "int() cannot convert ${ck_show(c, a.ty)}", fix)
		}
		return te_at(TeCast(a), TY_INT, pos)
	}
	if name == "float" {
		if !ck_arity(c, name, args, 1, "float(int)", pos) { return ck_bad(pos) }
		a := args[0]
		if a.ty == TY_FLOAT { return te_at(a.k, TY_FLOAT, pos) }
		if a.ty == TY_INT || a.ty == TY_BYTE || a.ty == TY_ERR { return te_call("__i2f", [a], TY_FLOAT, pos) }
		fix := ""
		if a.ty == TY_STR { fix = "use `parse_float(s)?`" }
		ck_error(c, pos, "E012", "float() cannot convert ${ck_show(c, a.ty)}", fix)
		return te_at(TeFloat("0"), TY_FLOAT, pos)
	}
	if name == "sqrt" {
		if !ck_arity(c, name, args, 1, "sqrt(float)", pos) { return ck_bad(pos) }
		a := ck_lit_to_float(c, args[0], TY_FLOAT)
		ck_want(c, a, TY_FLOAT, "argument of sqrt()")
		return te_call("__sqrt", [a], TY_FLOAT, pos)
	}
	if name == "has" || name == "delete" || name == "keys" {
		k := 2
		usage := "has(map, key)"
		if name == "keys" {
			k = 1
			usage = "keys(map)"
		} else if name == "delete" {
			usage = "delete(map, key)"
		}
		if !ck_arity(c, name, args, k, usage, pos) { return ck_bad(pos) }
		m := args[0]
		if !tt_is_map(tt, m.ty) {
			if m.ty == TY_ERR { return ck_bad(pos) }
			fix := ""
			if tt_is_list(tt, m.ty) && name == "delete" { fix = "for a list use `xs = remove(xs, index)`" }
			ck_error(c, pos, "E012", "${name} needs a map, got ${ck_show(c, m.ty)}", fix)
			return ck_bad(pos)
		}
		if k == 2 { ck_want(c, args[1], tt.a[m.ty], "map key") }
		if name == "has" { return te_call("__map_has", [m, args[1]], TY_BOOL, pos) }
		if name == "delete" { return te_call("__map_del", [m, args[1]], TY_VOID, pos) }
		return te_call("__map_keys", [m], tt_list(tt, tt.a[m.ty]), pos)
	}
	if name == "byte" {
		if !ck_arity(c, name, args, 1, "byte(int)", pos) { return ck_bad(pos) }
		ck_want(c, args[0], TY_INT, "argument of byte()")
		return te_at(TeBinary("&", args[0], te_int(255, pos)), TY_BYTE, pos)
	}
	if has(c.variants, name) {
		v := c.variants[name]
		if n != len(v.tys) {
			shape := make([]str, 0)
			for t in v.tys { append(shape, ck_show(c, t)) }
			form := "`${name}(${join(shape, ", ")})`"
			if len(v.tys) == 0 { form = "`${name}` without parentheses" }
			ck_error(c, pos, "E013", "variant '${name}' carries ${len(v.tys)} value(s), got ${n}", "write ${form}")
			return ck_bad(pos)
		}
		out := make([]PxTE, 0)
		for k, a in args {
			a = ck_lit_to_float(c, a, v.tys[k])
			ck_want(c, a, v.tys[k], "value of variant ${name}")
			append(out, a)
		}
		return te_at(TeEnum(v.tag, out), tt_named(tt, v.en), pos)
	}
	if contains(ck_intrinsics(), name) {
		if !ck_trusted(c) {
			ck_error(c, pos, "E050", "'${name}' is reserved for the standard library", "")
			return ck_bad(pos)
		}
		t := TY_VOID
		if name == "__ld" || name == "__ldb" || name == "__addr" || name == "__tid" || name == "__call2" || name == "__syscall" {
			t = TY_INT
		} else if name == "__as_float" {
			t = TY_FLOAT
		} else if name == "__as_str" || name == "__take_str" {
			t = TY_STR
		} else if name == "__as_bytes" || name == "__take_bytes" {
			t = tt_list(tt, TY_BYTE)
		}
		return te_call(name, args, t, pos)
	}
	name = ck_resolve(c, name)
	if !has(c.sigs, name) {
		fix := ""
		if name == "printf" || name == "puts" || name == "echo" || name == "console" || name == "log" {
			fix = "use `println(value)` with interpolation: println(\"x=\${x}\")"
		} else if name == "string" || name == "to_string" || name == "itoa" || name == "toString" || name == "String" {
			fix = "use `str(x)`"
		} else if name == "atoi" || name == "parseInt" || name == "to_int" || name == "parse" {
			fix = "use `parse_int(s)?`"
		} else if name == "add" || name == "insert" || name == "push_back" {
			fix = "use `xs = append(xs, value)`"
		} else if name == "pop" || name == "erase" || name == "splice" {
			fix = "use `xs = remove(xs, index)`"
		} else if name == "contains_key" || name == "has_key" || name == "exists" {
			fix = "use `has(m, key)`"
		} else if name == "pow" || name == "floor" || name == "ceil" || name == "round" {
			fix = "not in the core library yet; write the loop or use int(x) to drop the fraction"
		} else if name == "sorted" || name == "sort_by" {
			fix = "use `sort(xs, less)` with a function fn(T, T) bool, or `sort_ints(xs)` / `sort_strs(xs)`"
		} else if name == "length" || name == "size" || name == "count" {
			fix = "use `len(x)`"
		} else if name == "index_of" || name == "indexOf" {
			fix = "use `find(s, sub)`, which returns -1 when absent"
		} else if name == "get" {
			fix = "read a map with `m[key] or default`"
		} else if name == "panic" || name == "abort" || name == "die" {
			fix = "use `fail \"message\"` in a fallible function, or `exit(1)`"
		} else if ck_lookup(c, name) >= 0 {
			fix = "'${name}' is a variable, not a function"
		} else {
			cands := make([]str, 0)
			for k in keys(c.sigs) {
				if !starts_with(k, "__") { append(cands, px_plain(k)) }
			}
			s := px_nearest(name, cands)
			if s != "" {
				fix = "did you mean `${s}`?"
			} else {
				fix = "define it with `fn`, or import the module that has it (see `lychee spec`)"
			}
		}
		ck_error(c, pos, "E011", "unknown function '${name}'", fix)
		return ck_bad(pos)
	}
	sig := c.sigs[name]
	if !ck_trusted(c) && starts_with(name, "__") { ck_error(c, pos, "E050", "'${name}' is reserved for the standard library", "") }
	ret := sig.ret
	if ret == TY_I32 { ret = TY_INT }
	if sig.fallible && !fok { ck_error(c, pos, "E020", "the error of '${px_plain(name)}' is not handled", "add `?` to pass it up, `or default` for a fallback value, or `catch e { ... }`: `${px_plain(name)}(...)?`") }
	if n != len(sig.ptys) {
		ps := make([]str, 0)
		for k, p in sig.pnames { append(ps, "${p} ${ck_show(c, sig.ptys[k])}") }
		ck_error(c, pos, "E013", "${px_plain(name)} takes ${len(sig.ptys)} argument(s), got ${n}", "signature: fn ${px_plain(name)}(${join(ps, ", ")})")
		return te_call(name, args, ret, pos)
	}
	out := make([]PxTE, 0)
	for k, a in args {
		pt := sig.ptys[k]
		a = ck_lit_to_float(c, a, pt)
		ck_want(c, a, pt, "argument '${sig.pnames[k]}' of ${px_plain(name)}")
		if pt == TY_PTR && (a.ty == TY_STR || tt_is_list(tt, a.ty)) {
			append(out, te_at(TeDataPtr(a), TY_INT, a.pos))
		} else {
			append(out, a)
		}
	}
	return te_call(name, out, ret, pos)
}

// ---- statements ----

fn ck_block(c PxCk, body []PxUS) []PxTS {
	ck_push(c)
	out := ck_block_noscope(c, body)
	ck_pop(c)
	return out
}

fn ck_block_noscope(c PxCk, body []PxUS) []PxTS {
	out := make([]PxTS, 0)
	for s in body { append(out, ck_stmt(c, s)) }
	return out
}

fn ck_cond(c PxCk, u PxU) PxTE {
	e := ck_expr(c, u)
	ck_want(c, e, TY_BOOL, "condition")
	return e
}

fn ck_edge(c PxCk, holder int, held int, pos int) {
	append(c.holder, holder)
	append(c.held, held)
	append(c.edge_pos, pos)
}

// True for a call or a method call, or an access through one.
fn ck_has_call(u PxU) bool {
	match u.k {
		UCall(n, a) { return true }
		UMethod(r, n, a) { return true }
		UField(o, n) { return ck_has_call(o) }
		UIndex(o, i) { return ck_has_call(o) || ck_has_call(i) }
		else { return false }
	}
}

fn ck_stmt(c PxCk, s PxUS) PxTS {
	pos := s.pos
	tt := c.tt
	match s.k {
		UsLet(name, annot, u) {
			e := ck_expr(c, u)
			ty := e.ty
			if a := annot {
				ty = ck_type(c, a)
				ck_valid_type(c, ty, pos, false)
				e = ck_lit_to_float(c, e, ty)
				ck_want(c, e, ty, "value of '${name}'")
			} else if ty == TY_NONE {
				ck_error(c, pos, "E018", "cannot infer the type of '${name}' from none", "write `var ${name} ?Type = none`")
				ty = TY_ERR
			} else if ty == TY_EMPTY {
				ck_error(c, pos, "E018", "cannot infer the element type of '${name}' from []", "write `${name} := make([]T, 0)` with the element type, or `var ${name} []T = []`")
				ty = TY_ERR
			} else if ty == TY_VOID {
				ck_error(c, pos, "E012", "the right side returns nothing", "call it as a statement, without `:=`")
				ty = TY_ERR
			}
			slot := ck_declare(c, name, ty, pos)
			match e.k {
				TeStruct(n, names, idx, vals) {
					for v in vals {
						b := te_local(v)
						if b >= 0 { ck_edge(c, slot, b, pos) }
					}
				}
				TeEnum(tag, items) {
					for v in items {
						b := te_local(v)
						if b >= 0 { ck_edge(c, slot, b, pos) }
					}
				}
				TeList(items) {
					for v in items {
						b := te_local(v)
						if b >= 0 { ck_edge(c, slot, b, pos) }
					}
				}
				else { }
			}
			return PxTS{k: TsLet(name, e, slot), pos: pos}
		}
		UsAssign(target, value) { return ck_assign(c, target, value, pos) }
		UsIf(cu, a, b) {
			cond := ck_cond(c, cu)
			then := ck_block(c, a)
			return PxTS{k: TsIf(cond, then, ck_block(c, b)), pos: pos}
		}
		UsIfLet(name, u, a, b) {
			e := ck_expr(c, u)
			inner := TY_ERR
			if tt_is_opt(tt, e.ty) {
				inner = tt.a[e.ty]
			} else if e.ty != TY_ERR {
				ck_error(c, pos, "E012", "`if ${name} := ...` needs an optional value, got ${ck_show(c, e.ty)}", "use a plain `if condition { }`")
			}
			ck_push(c)
			slot := ck_declare(c, name, inner, pos)
			then := ck_block_noscope(c, a)
			ck_pop(c)
			return PxTS{k: TsIfLet(name, slot, e, then, ck_block(c, b)), pos: pos}
		}
		UsWhile(cu, body) {
			cond := ck_cond(c, cu)
			c.loops += 1
			b := ck_block(c, body)
			c.loops -= 1
			return PxTS{k: TsWhile(cond, b), pos: pos}
		}
		UsForRange(name, lu, hu, body) {
			lo := ck_expr(c, lu)
			ck_want(c, lo, TY_INT, "range start")
			hi := ck_expr(c, hu)
			ck_want(c, hi, TY_INT, "range end")
			ck_push(c)
			slot := ck_declare(c, name, TY_INT, pos)
			hislot := ck_fresh(c)
			c.loops += 1
			b := ck_block_noscope(c, body)
			c.loops -= 1
			ck_pop(c)
			return PxTS{k: TsForRange(name, slot, lo, hi, hislot, b), pos: pos}
		}
		UsForEach(idx, var_name, u, body) { return ck_for_each(c, idx, var_name, u, body, pos) }
		UsReturn(ue) {
			if u := ue {
				// `return f()` with a fallible f passes the error up, like `return f()?`.
				if c.fallible {
					match u.k {
						UCall(n, args) {
							fname := ck_resolve(c, n)
							if has(c.sigs, fname) && c.sigs[fname].fallible { u = PxU{k: UTry(u), pos: pos} }
						}
						else { }
					}
				}
				e := ck_expr(c, u)
				if c.ret == TY_VOID {
					ck_error(c, pos, "E012", "this function returns nothing", "declare a return type: `fn f() int`")
				} else {
					e = ck_lit_to_float(c, e, c.ret)
					ck_want(c, e, c.ret, "return value")
				}
				return PxTS{k: TsReturn(e), pos: pos}
			}
			if c.ret != TY_VOID { ck_error(c, pos, "E012", "missing return value of type ${ck_show(c, c.ret)}", "write `return value`") }
			return PxTS{k: TsReturn(none), pos: pos}
		}
		UsFail(u) {
			e := ck_expr(c, u)
			ck_want(c, e, TY_STR, "error message")
			if !c.fallible { ck_error(c, pos, "E021", "`fail` needs a fallible function", "mark the return type with '!': `fn f() !int`") }
			return PxTS{k: TsFail(e), pos: pos}
		}
		UsBreak {
			if c.loops == 0 { ck_error(c, pos, "E019", "break/continue outside of a loop", "") }
			return PxTS{k: TsBreak, pos: pos}
		}
		UsContinue {
			if c.loops == 0 { ck_error(c, pos, "E019", "break/continue outside of a loop", "") }
			return PxTS{k: TsContinue, pos: pos}
		}
		UsAssert(u) {
			cond := ck_cond(c, u)
			// Lower to `if !cond { fail/trap }`, adding the compared values to the message.
			var detail ?PxTE = ck_assert_detail(c, cond)
			here := ck_here(c, pos)
			failure := TsBreak
			if c.is_test {
				msg := te_concat(te_str("assert failed at ", pos), here, pos)
				if d := detail { msg = te_concat(msg, d, pos) }
				failure = TsFail(msg)
			} else {
				msg := te_str("assert failed", pos)
				if d := detail { msg = te_concat(msg, d, pos) }
				failure = TsExpr(te_call("__trap", [msg, here], TY_VOID, pos))
			}
			negated := te_at(TeUnary("!", cond), TY_BOOL, pos)
			return PxTS{k: TsIf(negated, [PxTS{k: failure, pos: pos}], []), pos: pos}
		}
		UsExpr(u) {
			// `append(xs, v)` alone would lose its result: treat it as `xs = append(xs, v)`.
			var target ?PxU = none
			match u.k {
				UCall(n, a) {
					if (n == "append" || n == "remove" || n == "push") && len(a) > 0 { target = a[0] }
				}
				UMethod(r, n, a) {
					if n == "append" || n == "remove" || n == "push" { target = r }
				}
				else { }
			}
			if t := target {
				match t.k {
					UIdent(n) { return ck_assign(c, t, u, pos) }
					UField(o, n) { return ck_assign(c, t, u, pos) }
					UIndex(o, i) { return ck_assign(c, t, u, pos) }
					else { }
				}
			}
			c.discard = true
			return PxTS{k: TsExpr(ck_expr(c, u)), pos: pos}
		}
		UsMatch(u, arms, has_else, els) { return ck_match(c, u, arms, has_else, els, pos) }
	}
}

fn ck_assign(c PxCk, target PxU, value PxU, pos int) PxTS {
	tt := c.tt
	if ck_has_call(target) {
		match value.k {
			UBinary(op, l, r) {
				if ck_has_call(l) { ck_error(c, pos, "E019", "compound assignment target contains a call", "store the call result in a variable first") }
			}
			else { }
		}
	}
	e := ck_expr(c, value)
	match target.k {
		UIdent(n) {
			if ck_lookup(c, n) < 0 && has(c.consts, n) {
				ck_error(c, pos, "E019", "cannot assign to a const", "use a local variable")
				return PxTS{k: TsExpr(e), pos: pos}
			}
		}
		else { }
	}
	t := te_bad()
	match target.k {
		UIdent(n) {
			t = ck_expr(c, target)
			s := te_local(t)
			if s >= 0 { append(c.assigned, s) }
		}
		UField(o, n) {
			t = ck_expr(c, target)
			s := te_local(t)
			if s >= 0 { append(c.assigned, s) }
		}
		UIndex(uo, ui) {
			obj := ck_expr(c, uo)
			idx := ck_expr(c, ui)
			ot := obj.ty
			et := TY_ERR
			if tt_is_map(tt, ot) {
				ck_want(c, idx, tt.a[ot], "map key")
				e = ck_lit_to_float(c, e, tt.b[ot])
				ck_want(c, e, tt.b[ot], "assigned value")
				a := te_base_local(obj)
				b := te_local(e)
				if a >= 0 && b >= 0 { ck_edge(c, a, b, pos) }
				return PxTS{k: TsExpr(te_call("__map_set", [obj, idx, e], TY_VOID, pos)), pos: pos}
			} else if tt_is_list(tt, ot) {
				ck_want(c, idx, TY_INT, "index")
				et = tt.a[ot]
			} else if ot == TY_STR {
				ck_error(c, pos, "E019", "str is immutable", "build text in a []byte with append/push, then convert with str(buf)")
			} else if ot != TY_ERR {
				ck_error(c, pos, "E012", "cannot index ${ck_show(c, ot)}", "only str, lists and maps are indexable")
			}
			t = te_at(TeIndex(obj, idx), et, target.pos)
		}
		else {
			ck_error(c, pos, "E019", "cannot assign to this expression", "assign to a variable, a field or an element")
			return PxTS{k: TsExpr(e), pos: pos}
		}
	}
	e = ck_lit_to_float(c, e, t.ty)
	ck_want(c, e, t.ty, "assigned value")
	// Remember which local ends up stored inside which, for the cycle check.
	appended := -1
	match e.k {
		TeCall(n, a) {
			if starts_with(n, "__append") && len(a) == 2 { appended = te_local(a[1]) }
		}
		else { }
	}
	holder := -1
	match t.k {
		TeField(o, n, i) { holder = te_base_local(o) }
		TeIndex(o, i) { holder = te_base_local(o) }
		TeLocal(slot) {
			if appended >= 0 { holder = slot }
		}
		else { }
	}
	held := appended
	if held < 0 { held = te_local(e) }
	if holder >= 0 && held >= 0 { ck_edge(c, holder, held, pos) }
	return PxTS{k: TsAssign(t, e), pos: pos}
}

fn ck_for_each(c PxCk, idx str, var_name str, u PxU, body []PxUS, pos int) PxTS {
	tt := c.tt
	e := ck_expr(c, u)
	slots := [0, 0, 0]
	if tt_is_map(tt, e.ty) {
		k := tt.a[e.ty]
		v := tt.b[e.ty]
		// Iterate a snapshot of the keys; with two names the second is the value.
		direct := false
		match e.k {
			TeLocal(s) { direct = true }
			TeGlobal(i) { direct = true }
			TeField(o, n, i) { direct = true }
			else { }
		}
		if idx != "" && !direct { ck_error(c, pos, "E019", "`for k, v in` needs the map in a variable", "store the map in a variable first, then iterate it") }
		m := e
		keys_call := te_call("__map_keys", [m], tt_list(tt, k), pos)
		ck_push(c)
		slots[0] = ck_fresh(c)
		slots[2] = ck_fresh(c)
		c.slot_types[slots[2]] = keys_call.ty
		has_first := false
		first := PxTS{k: TsBreak, pos: pos}
		if idx != "" {
			slots[1] = ck_declare(c, idx, k, pos)
			vslot := ck_declare(c, var_name, v, pos)
			key := te_at(TeLocal(slots[1]), k, pos)
			get := te_call("__map_get", [m, key, ck_here(c, pos)], v, pos)
			first = PxTS{k: TsLet(var_name, get, vslot), pos: pos}
			has_first = true
		} else {
			slots[1] = ck_declare(c, var_name, k, pos)
		}
		c.loops += 1
		b := ck_block_noscope(c, body)
		c.loops -= 1
		ck_pop(c)
		if has_first {
			all := [first]
			for st in b { append(all, st) }
			b = all
		}
		return PxTS{k: TsForEach("", var_name, keys_call, slots, b), pos: pos}
	}
	elem := TY_ERR
	if e.ty == TY_STR {
		elem = TY_BYTE
	} else if tt_is_list(tt, e.ty) {
		elem = tt.a[e.ty]
	} else if e.ty != TY_ERR {
		ck_error(c, pos, "E012", "cannot iterate over ${ck_show(c, e.ty)}", "iterate a slice, a str, or a range `a..b`")
	}
	ck_push(c)
	if idx != "" {
		slots[0] = ck_declare(c, idx, TY_INT, pos)
	} else {
		slots[0] = ck_fresh(c)
	}
	slots[1] = ck_declare(c, var_name, elem, pos)
	slots[2] = ck_fresh(c)
	c.slot_types[slots[2]] = e.ty
	c.loops += 1
	b := ck_block_noscope(c, body)
	c.loops -= 1
	ck_pop(c)
	return PxTS{k: TsForEach(idx, var_name, e, slots, b), pos: pos}
}

fn ck_match(c PxCk, u PxU, arms []PxUArm, has_else bool, els []PxUS, pos int) PxTS {
	tt := c.tt
	e := ck_expr(c, u)
	t := e.ty
	en := ""
	if tt_is_named(tt, t) && has(c.enums, tt.name[t]) {
		en = tt.name[t]
	} else if t != TY_ERR {
		ck_error(c, pos, "E012", "match needs an enum value, got ${ck_show(c, t)}", "use `if / else if` for other types")
	}
	tmp := ck_fresh(c)
	c.slot_types[tmp] = t
	vnames := make([]str, 0)
	vtys := make([][]int, 0)
	if en != "" {
		vnames = c.e_names[c.enums[en]]
		vtys = c.e_tys[c.enums[en]]
	}
	seen := make([]str, 0)
	out := make([]PxTArm, 0)
	for arm in arms {
		ck_push(c)
		found := -1
		for k, v in vnames {
			if v == arm.variant && found < 0 { found = k }
		}
		tys := make([]int, 0)
		tag := 0
		if found >= 0 {
			tys = vtys[found]
			tag = found
			if contains(seen, arm.variant) { ck_error(c, arm.pos, "E024", "variant '${arm.variant}' appears twice in this match", "keep one arm") }
			append(seen, arm.variant)
			if len(arm.binds) != len(tys) {
				shape := "`${arm.variant} { }`"
				if len(tys) > 0 {
					vs := make([]str, 0)
					for k in 0..len(tys) { append(vs, "v${k + 1}") }
					shape = "`${arm.variant}(${join(vs, ", ")}) { }`"
				}
				ck_error(c, arm.pos, "E013", "variant '${arm.variant}' carries ${len(tys)} value(s), this arm names ${len(arm.binds)}", "write ${shape}; use _ to ignore a value")
			}
		} else if en != "" {
			ck_error(c, arm.pos, "E022", "enum ${en} has no variant '${arm.variant}'", "variants: ${join(vnames, ", ")}")
		}
		slots := make([]int, 0)
		for k, name in arm.binds {
			ty := TY_ERR
			if k < len(tys) { ty = tys[k] }
			if name == "_" {
				append(slots, ck_fresh(c))
			} else {
				append(slots, ck_declare(c, name, ty, arm.pos))
			}
		}
		b := ck_block_noscope(c, arm.body)
		ck_pop(c)
		append(out, PxTArm{variant: arm.variant, tag: tag, binds: arm.binds, slots: slots, body: b, pos: arm.pos})
	}
	eb := make([]PxTS, 0)
	if has_else {
		eb = ck_block(c, els)
	} else {
		missing := make([]str, 0)
		for v in vnames {
			if !contains(seen, v) { append(missing, v) }
		}
		if en != "" && len(missing) > 0 { ck_error(c, pos, "E024", "match does not cover: ${join(missing, ", ")}", "add an arm for each, or a final `else { }` arm") }
	}
	return PxTS{k: TsMatch(e, out, has_else, eb, tmp), pos: pos}
}

// For `assert a == b` and friends: an expression producing ": <a> == <b>" from the
// operands, which are evaluated a second time only when the assertion has failed.
fn ck_assert_detail(c PxCk, cond PxTE) ?PxTE {
	pos := cond.pos
	op := ""
	l := cond
	r := cond
	match cond.k {
		TeCall(n, a) {
			if n == "__streq" || n == "__eq" {
				op = "=="
				l = a[0]
				r = a[1]
			}
		}
		TeUnary(u, inner) {
			if u == "!" {
				match inner.k {
					TeCall(n, a) {
						if n == "__streq" || n == "__eq" {
							op = "!="
							l = a[0]
							r = a[1]
						}
					}
					else { }
				}
			}
		}
		TeBinary(o, bl, br) {
			if ck_cmp_op(o) {
				op = o
				l = bl
				r = br
				match bl.k {
					TeCall(n, a) {
						if n == "__strcmp" {
							l = a[0]
							r = a[1]
						}
					}
					TeLen(x) {
						// Enums without values compare by tag; show the variants.
						match br.k {
							TeLen(y) {
								if tt_is_named(c.tt, x.ty) {
									l = x
									r = y
								}
							}
							else { }
						}
					}
					else { }
				}
			}
		}
		else { }
	}
	if op == "" { return none }
	if !ck_printable(c, l.ty) || !ck_printable(c, r.ty) { return none }
	left := ck_assert_show(c, l, pos)
	right := ck_assert_show(c, r, pos)
	msg := te_concat(te_str(": ", pos), left, pos)
	msg = te_concat(msg, te_str(" ${op} ", pos), pos)
	return te_concat(msg, right, pos)
}

// Function values compare but have no text form.
fn ck_printable(c PxCk, t int) bool {
	return t != TY_VOID && t != TY_ERR && t != TY_NONE && t != TY_EMPTY && t != TY_PTR && t != TY_I32 && !tt_is_fn(c.tt, t)
}

fn ck_assert_show(c PxCk, e PxTE, pos int) PxTE {
	quoted := e.ty == TY_STR
	// Long values are cut so that one failed assertion stays readable.
	s := te_call("__clip", [ck_to_str(c, e)], TY_STR, pos)
	if quoted { return te_concat(te_concat(te_str("\"", pos), s, pos), te_str("\"", pos), pos) }
	return s
}

// True when control never continues past the end of the block.
fn ck_diverges(body []PxTS) bool {
	if len(body) == 0 { return false }
	match body[len(body) - 1].k {
		TsReturn(e) { return true }
		TsFail(e) { return true }
		TsBreak { return true }
		TsContinue { return true }
		TsIf(cond, a, b) { return len(b) > 0 && ck_diverges(a) && ck_diverges(b) }
		TsIfLet(n, slot, e, a, b) { return len(b) > 0 && ck_diverges(a) && ck_diverges(b) }
		TsExpr(e) {
			match e.k {
				TeCall(n, args) { return n == "exit" || n == "__trap" || n == "ExitProcess" }
				else { return false }
			}
		}
		TsWhile(cond, b) {
			match cond.k {
				TeBool(v) { return v && !ck_has_break(b) }
				else { return false }
			}
		}
		// Without `else` the checker has already required every variant.
		TsMatch(e, arms, has_else, els, slot) {
			for a in arms {
				if !ck_diverges(a.body) { return false }
			}
			return !has_else || ck_diverges(els)
		}
		else { return false }
	}
}

fn ck_has_break(body []PxTS) bool {
	for s in body {
		match s.k {
			TsBreak { return true }
			TsIf(cond, a, b) {
				if ck_has_break(a) || ck_has_break(b) { return true }
			}
			TsIfLet(n, slot, e, a, b) {
				if ck_has_break(a) || ck_has_break(b) { return true }
			}
			TsMatch(e, arms, has_else, els, slot) {
				for a in arms {
					if ck_has_break(a.body) { return true }
				}
				if has_else && ck_has_break(els) { return true }
			}
			else { }
		}
	}
	return false
}

// ---- the whole program ----

fn ck_upper(s str) bool {
	return len(s) > 0 && s[0] >= 'A' && s[0] <= 'Z'
}

fn ck_new(prog PxProgram) PxCk {
	return PxCk{tt: tt_new(), diags: make([]PxDiag, 0), sigs: make(map[str]PxSig), structs: make(map[str]int), s_fields: make([][]str, 0), s_ftys: make([][]int, 0), enums: make(map[str]int), e_names: make([][]str, 0), e_tys: make([][][]int, 0), variants: make(map[str]PxVariant), consts: make(map[str]PxTE), globals: make(map[str]int), global_tys: make([]int, 0), files: prog.files, trusted: prog.trusted, scopes: make([]map[str]int, 0), slot_types: make([]int, 0), assigned: make([]int, 0), slot_names: make([]str, 0), holder: make([]int, 0), held: make([]int, 0), edge_pos: make([]int, 0)}
}

fn px_check(prog PxProgram) PxCheckOut {
	c := ck_new(prog)
	tt := c.tt
	out := PxTProg{types: tt, funcs: make([]PxTFunc, 0), structs: make([]PxTStruct, 0), enums: make([]PxTEnum, 0), const_names: make([]str, 0), const_vals: make([]PxTE, 0), global_names: make([]str, 0), global_tys: make([]int, 0), files: prog.files, trusted: prog.trusted}
	for s in prog.structs {
		c.file = s.file
		if !ck_upper(s.name) { ck_error(c, s.pos, "E014", "struct name '${s.name}' must start with an uppercase letter", "capitalize the name") }
		ftys := make([]int, 0)
		for t in s.ftys { append(ftys, ck_type(c, t)) }
		append(out.structs, PxTStruct{name: s.name, fields: s.fields, ftys: ftys, file: s.file, pos: s.pos})
		twice := has(c.structs, s.name)
		c.structs[s.name] = len(c.s_fields)
		append(c.s_fields, s.fields)
		append(c.s_ftys, ftys)
		if twice { ck_error(c, s.pos, "E015", "struct '${s.name}' is defined twice", "remove or rename one definition") }
	}
	for e in prog.enums {
		c.file = e.file
		if !ck_upper(e.name) { ck_error(c, e.pos, "E014", "enum name '${e.name}' must start with an uppercase letter", "capitalize the name") }
		vtys := make([][]int, 0)
		for tys in e.vtys {
			ids := make([]int, 0)
			for t in tys { append(ids, ck_type(c, t)) }
			append(vtys, ids)
		}
		append(out.enums, PxTEnum{name: e.name, variants: e.variants, vtys: vtys, file: e.file, pos: e.pos})
		dup := has(c.structs, e.name)
		if !dup {
			dup = has(c.enums, e.name)
			c.enums[e.name] = len(c.e_names)
			append(c.e_names, e.variants)
			append(c.e_tys, vtys)
		}
		if dup { ck_error(c, e.pos, "E015", "type '${e.name}' is defined twice", "remove or rename one definition") }
		for i, v in e.variants {
			if !ck_upper(v) { ck_error(c, e.pos, "E014", "variant name '${v}' must start with an uppercase letter", "capitalize the name") }
			vdup := has(c.structs, v)
			if !vdup {
				vdup = has(c.variants, v)
				c.variants[v] = PxVariant{en: e.name, tag: i, tys: vtys[i]}
			}
			if vdup { ck_error(c, e.pos, "E015", "the name '${v}' is already used by another variant or struct", "variant names are global; pick a distinct name") }
		}
	}
	for s in out.structs {
		c.file = s.file
		for t in s.ftys { ck_valid_type(c, t, s.pos, false) }
	}
	for e in out.enums {
		c.file = e.file
		for tys in e.vtys {
			for t in tys { ck_valid_type(c, t, e.pos, false) }
		}
	}
	for i, name in prog.global_names {
		t := ck_type(c, prog.global_tys[i])
		c.globals[name] = i
		append(c.global_tys, t)
		append(out.global_names, name)
		append(out.global_tys, t)
	}
	for i, name in prog.const_names {
		f := prog.const_files[i]
		c.file = f
		cv := PxConv{ids: prog.parses[f].ids, notes: prog.parses[f].notes}
		u := cv_expr(cv, prog.const_vals[i])
		v := te_at(TeInt(0), TY_ERR, u.pos)
		match u.k {
			UInt(x) { v = te_int(x, u.pos) }
			UFloat(x) { v = te_at(TeFloat(x), TY_FLOAT, u.pos) }
			UStr(x) { v = te_str(x, u.pos) }
			UBool(x) { v = te_at(TeBool(x), TY_BOOL, u.pos) }
			else { ck_error(c, u.pos, "E016", "const '${name}' must be a literal number, string or bool", "compute other values inside a function") }
		}
		c.consts[name] = v
		append(out.const_names, name)
		append(out.const_vals, v)
	}
	builtins := ck_builtins()
	for f in prog.funcs {
		c.file = f.file
		if !ck_trusted(c) && starts_with(f.name, "__") && !f.is_test { ck_error(c, f.pos, "E050", "names starting with '__' are reserved for the standard library", "rename the function") }
		if contains(builtins, f.name) { ck_error(c, f.pos, "E015", "'${f.name}' is a builtin and cannot be redefined", "rename the function") }
		ptys := make([]int, 0)
		for t in f.ptys {
			id := ck_type(c, t)
			ck_valid_type(c, id, f.pos, f.is_ext)
			append(ptys, id)
		}
		ret := ck_type(c, f.ret)
		if ret != TY_VOID { ck_valid_type(c, ret, f.pos, f.is_ext) }
		twice := has(c.sigs, f.name)
		c.sigs[f.name] = PxSig{pnames: f.params, ptys: ptys, ret: ret, fallible: f.fallible, ext: f.is_ext}
		if twice { ck_error(c, f.pos, "E015", "function '${replace(f.name, "'", "")}' is defined twice", "remove or rename one definition") }
	}
	for f in prog.funcs { append(out.funcs, ck_func(c, prog, f)) }
	return PxCheckOut{prog: out, diags: c.diags}
}

fn ck_func(c PxCk, prog PxProgram, f PxPFunc) PxTFunc {
	c.file = f.file
	ptys := make([]int, 0)
	for t in f.ptys { append(ptys, ck_type(c, t)) }
	ret := ck_type(c, f.ret)
	tf := PxTFunc{name: f.name, params: f.params, ptys: ptys, ret: ret, fallible: f.fallible, body: [], file: f.file, pos: f.pos, is_test: f.is_test, test_name: f.test_name, is_ext: f.is_ext, dll: f.dll, sym: f.sym, nslots: len(f.params), slot_types: ptys, assigned: []}
	if f.is_ext { return tf }
	c.scopes = [make(map[str]int)]
	c.nslots = 0
	c.slot_types = make([]int, 0)
	c.assigned = make([]int, 0)
	c.slot_names = make([]str, 0)
	c.holder = make([]int, 0)
	c.held = make([]int, 0)
	c.edge_pos = make([]int, 0)
	c.ret = ret
	c.fallible = f.fallible
	c.loops = 0
	c.is_test = f.is_test
	for k, p in f.params { ck_declare(c, p, ptys[k], f.pos) }
	cv := PxConv{ids: prog.parses[f.file].ids, notes: prog.parses[f.file].notes}
	body := ck_block_noscope(c, cv_block(cv, f.body))
	if ret != TY_VOID && !ck_diverges(body) { ck_error(c, f.pos, "E030", "function '${px_plain(f.name)}' must return ${ck_show(c, ret)} on every path", "end the function with `return value` or `fail \"message\"`") }
	ck_cycles(c)
	c.scopes = []
	tf.body = body
	tf.nslots = c.nslots
	tf.slot_types = c.slot_types
	tf.assigned = c.assigned
	return tf
}

fn ck_stable(c PxCk, s int) bool {
	return !contains(c.assigned, s) && tt_counted(c.tt, c.slot_types[s])
}

// Reference counting cannot free values that refer to each other. Report the cycles that
// are certain: two locals that are never reassigned, each stored inside the other.
fn ck_cycles(c PxCk) {
	hs := make([]int, 0)
	ds := make([]int, 0)
	ps := make([]int, 0)
	for k, a in c.holder {
		b := c.held[k]
		if a != b && ck_stable(c, a) && ck_stable(c, b) {
			append(hs, a)
			append(ds, b)
			append(ps, c.edge_pos[k])
		}
	}
	for i, holder in hs {
		reached := [ds[i]]
		k := 0
		while k < len(reached) {
			for j in 0..i {
				if hs[j] == reached[k] && !contains(reached, ds[j]) { append(reached, ds[j]) }
			}
			k += 1
		}
		if contains(reached, holder) {
			a := c.slot_names[holder]
			b := c.slot_names[ds[i]]
			ck_error(c, ps[i], "E030", "this stores '${b}' inside '${a}', but '${a}' is already stored inside '${b}': values in a cycle are never freed", "keep one direction as an index or an id (for example a field `parent_id int`) instead of a reference")
		}
	}
}
