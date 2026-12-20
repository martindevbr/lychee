// The typed, lowered program that check.ly produces for the code generator, following
// what src/check.rs leaves in the Rust syntax tree after checking.
//
// Types are interned in a table (PxTypes) and named by their index, so that comparing two
// types is comparing two ints. Expressions carry their type and their position, packed as
// line << 24 | col; a function knows its file. Names are resolved: locals are slots,
// globals are indexes, struct fields and enum variants carry their index, and the sugar
// (interpolation, text operators, builtins, map operations, `assert`, method syntax,
// foreign spellings) is lowered to plain calls of the prelude's `__` functions.

// Fixed type ids.
const TY_INT = 0
const TY_FLOAT = 1
const TY_BYTE = 2
const TY_BOOL = 3
const TY_STR = 4
// no value
const TY_VOID = 5
// raw address, extern parameters only
const TY_PTR = 6
// 32-bit result, extern returns only
const TY_I32 = 7
// the `none` literal before it meets an optional
const TY_NONE = 8
// the `[]` literal before it meets a list type
const TY_EMPTY = 9
// poison type after an error
const TY_ERR = 10

// Kinds of types.
const TYK_BASE = 0
const TYK_LIST = 1
const TYK_OPT = 2
const TYK_MAP = 3
const TYK_FN = 4
// a struct or an enum, by name
const TYK_NAMED = 5

struct PxTypes {
	kind []int
	// element of a list or optional, key of a map, result of a function
	a []int
	// value of a map
	b []int
	fallible []bool
	params [][]int
	name []str
	index map[str]int
}

fn tt_new() PxTypes {
	tt := PxTypes{kind: make([]int, 0), a: make([]int, 0), b: make([]int, 0), fallible: make([]bool, 0), params: make([][]int, 0), name: make([]str, 0), index: make(map[str]int)}
	for n in ["int", "float", "byte", "bool", "str", "nothing", "ptr", "i32", "none", "[]", "?"] { tt_add(tt, n, TYK_BASE, 0, 0, false, make([]int, 0), n) }
	return tt
}

fn tt_add(tt PxTypes, key str, kind int, a int, b int, fallible bool, params []int, name str) int {
	if has(tt.index, key) { return tt.index[key] }
	id := len(tt.kind)
	append(tt.kind, kind)
	append(tt.a, a)
	append(tt.b, b)
	append(tt.fallible, fallible)
	append(tt.params, params)
	append(tt.name, name)
	tt.index[key] = id
	return id
}

fn tt_list(tt PxTypes, e int) int {
	return tt_add(tt, "L${e}", TYK_LIST, e, 0, false, make([]int, 0), "")
}

fn tt_opt(tt PxTypes, e int) int {
	return tt_add(tt, "O${e}", TYK_OPT, e, 0, false, make([]int, 0), "")
}

fn tt_map(tt PxTypes, k int, v int) int {
	return tt_add(tt, "M${k},${v}", TYK_MAP, k, v, false, make([]int, 0), "")
}

fn tt_fn(tt PxTypes, ps []int, r int, fallible bool) int {
	key := "F${fallible}${r}"
	for p in ps { key = "${key},${p}" }
	return tt_add(tt, key, TYK_FN, r, 0, fallible, ps, "")
}

fn tt_named(tt PxTypes, n str) int {
	return tt_add(tt, "S${n}", TYK_NAMED, 0, 0, false, make([]int, 0), n)
}

// The type as the Rust checker prints it in messages.
fn tt_show(tt PxTypes, t int) str {
	k := tt.kind[t]
	if k == TYK_BASE || k == TYK_NAMED { return tt.name[t] }
	if k == TYK_LIST { return "[]${tt_show(tt, tt.a[t])}" }
	if k == TYK_OPT { return "?${tt_show(tt, tt.a[t])}" }
	if k == TYK_MAP { return "map[${tt_show(tt, tt.a[t])}]${tt_show(tt, tt.b[t])}" }
	ps := make([]str, 0)
	for p in tt.params[t] { append(ps, tt_show(tt, p)) }
	s := "fn(${join(ps, ", ")})"
	if tt.fallible[t] { s = "${s} !" }
	if tt.a[t] != TY_VOID {
		if !tt.fallible[t] { s = "${s} " }
		s = "${s}${tt_show(tt, tt.a[t])}"
	}
	return s
}

// Values stored as a pointer to heap data.
fn tt_is_ref(tt PxTypes, t int) bool {
	k := tt.kind[t]
	return t == TY_STR || k == TYK_LIST || k == TYK_NAMED || k == TYK_MAP
}

fn tt_is_list(tt PxTypes, t int) bool {
	return tt.kind[t] == TYK_LIST
}

fn tt_is_opt(tt PxTypes, t int) bool {
	return tt.kind[t] == TYK_OPT
}

fn tt_is_map(tt PxTypes, t int) bool {
	return tt.kind[t] == TYK_MAP
}

fn tt_is_fn(tt PxTypes, t int) bool {
	return tt.kind[t] == TYK_FN
}

fn tt_is_named(tt PxTypes, t int) bool {
	return tt.kind[t] == TYK_NAMED
}

// Reference counted values, and optionals of them.
fn tt_counted(tt PxTypes, t int) bool {
	return tt_is_ref(tt, t) || tt_is_opt(tt, t)
}

fn tt_intlike(t int) bool {
	return t == TY_INT || t == TY_BYTE || t == TY_ERR
}

// ---- typed tree ----

struct PxTE {
	k PxTk
	ty int
	// line << 24 | col
	pos int
}

enum PxTk {
	TeInt(int)
	// decimal text of the value, as written without '_', or an int's digits
	TeFloat(str)
	TeStr(str)
	TeBool(bool)
	TeNone
	TeLocal(int)
	TeGlobal(int)
	TeCall(str, []PxTE)
	// a named function as a value
	TeFuncRef(str)
	TeCallValue(PxTE, []PxTE)
	// object, field name, field index
	TeField(PxTE, str, int)
	TeIndex(PxTE, PxTE)
	// struct name, then per field its name, index and value
	TeStruct(str, []str, []int, []PxTE)
	TeList([]PxTE)
	TeUnary(str, PxTE)
	TeBinary(str, PxTE, PxTE)
	TeTry(PxTE)
	// call, error name, its slot, block
	TeCatch(PxTE, str, int, []PxTS)
	// value, default, whether the value is a fallible call
	TeOr(PxTE, PxTE, bool)
	// variant tag and payload
	TeEnum(int, []PxTE)
	// `m[k] or default`: a call giving the address of the value or 0, and the default
	TeMapOr(PxTE, PxTE)
	TeLen(PxTE)
	TeCast(PxTE)
	// address of the first element of a str or list, for extern calls
	TeDataPtr(PxTE)
}

struct PxTS {
	k PxTsk
	pos int
}

enum PxTsk {
	// name, value, slot
	TsLet(str, PxTE, int)
	TsAssign(PxTE, PxTE)
	TsIf(PxTE, []PxTS, []PxTS)
	// name, slot, optional value, then, else
	TsIfLet(str, int, PxTE, []PxTS, []PxTS)
	TsWhile(PxTE, []PxTS)
	// name, slot, lo, hi, slot of the cached upper bound, body
	TsForRange(str, int, PxTE, PxTE, int, []PxTS)
	// index name or "", element name, collection, slots [index, element, collection], body
	TsForEach(str, str, PxTE, []int, []PxTS)
	TsReturn(?PxTE)
	TsFail(PxTE)
	TsBreak
	TsContinue
	TsExpr(PxTE)
	// subject, arms, whether there is an else arm, its body, slot holding the subject
	TsMatch(PxTE, []PxTArm, bool, []PxTS, int)
}

struct PxTArm {
	variant str
	tag int
	// names bound to the payload and their slots; `_` ignores a value
	binds []str
	slots []int
	body []PxTS
	pos int
}

struct PxTFunc {
	name str
	params []str
	ptys []int
	ret int
	fallible bool
	body []PxTS
	file int
	pos int
	is_test bool
	test_name str
	is_ext bool
	// for extern functions: the DLL and the exported symbol
	dll str
	sym str
	nslots int
	// type of every slot, for reference counting
	slot_types []int
	// parameter slots that the body assigns to
	assigned []int
}

struct PxTStruct {
	name str
	fields []str
	ftys []int
	file int
	pos int
}

struct PxTEnum {
	name str
	variants []str
	vtys [][]int
	file int
	pos int
}

struct PxTProg {
	types PxTypes
	funcs []PxTFunc
	structs []PxTStruct
	enums []PxTEnum
	const_names []str
	const_vals []PxTE
	global_names []str
	global_tys []int
	files []str
	trusted []bool
}

fn px_pos(line int, col int) int {
	return (line << 24) | col
}

fn px_pos_line(pos int) int {
	return pos >> 24
}

fn px_pos_col(pos int) int {
	return pos & 16777215
}

// ---- text form, for `lyc dump` and tests ----

struct PxDump {
	tt PxTypes
	lines []str
}

// A string as a literal with escapes.
fn px_quote(s str) str {
	out := make([]byte, 0)
	append(out, '"')
	for c in s {
		if c == '"' || c == '\\' || c == '$' {
			append(out, '\\')
			append(out, c)
		} else if c == '\n' {
			push(out, "\\n")
		} else if c == '\t' {
			push(out, "\\t")
		} else if c < 32 || c > 126 {
			h := "0123456789abcdef"
			push(out, "\\x")
			append(out, h[c >> 4])
			append(out, h[c & 15])
		} else {
			append(out, c)
		}
	}
	append(out, '"')
	return str(out)
}

fn te_list_text(d PxDump, es []PxTE) str {
	parts := make([]str, 0)
	for e in es { append(parts, te_text(d, e)) }
	return join(parts, " ")
}

// One expression on one line: (head children...):type
fn te_text(d PxDump, e PxTE) str {
	s := ""
	match e.k {
		TeInt(v) { s = "${v}" }
		TeFloat(v) { s = "${v}f" }
		TeStr(v) { s = px_quote(v) }
		TeBool(v) { s = "${v}" }
		TeNone { s = "none" }
		TeLocal(slot) { s = "$${slot}" }
		TeGlobal(i) { s = "(global ${i})" }
		TeCall(n, args) {
			s = "(${n}"
			if len(args) > 0 { s = "${s} ${te_list_text(d, args)}" }
			s = "${s})"
		}
		TeFuncRef(n) { s = "(fnref ${n})" }
		TeCallValue(f, args) { s = "(callv ${te_text(d, f)} ${te_list_text(d, args)})" }
		TeField(o, n, i) { s = "(field ${te_text(d, o)} ${n} ${i})" }
		TeIndex(o, i) { s = "(index ${te_text(d, o)} ${te_text(d, i)})" }
		TeStruct(n, names, idx, vals) {
			s = "(struct ${n}"
			for k, v in vals { s = "${s} ${names[k]}#${idx[k]}=${te_text(d, v)}" }
			s = "${s})"
		}
		TeList(items) { s = "(list ${te_list_text(d, items)})" }
		TeUnary(op, x) { s = "(${op} ${te_text(d, x)})" }
		TeBinary(op, l, r) { s = "(${op} ${te_text(d, l)} ${te_text(d, r)})" }
		TeTry(x) { s = "(try ${te_text(d, x)})" }
		TeCatch(x, n, slot, body) {
			inner := PxDump{tt: d.tt, lines: make([]str, 0)}
			for st in body { ts_dump(inner, st, "") }
			s = "(catch ${te_text(d, x)} ${n}=$${slot} {${join(inner.lines, "; ")}})"
		}
		TeOr(x, y, fallible) {
			s = "(or ${te_text(d, x)} ${te_text(d, y)})"
			if fallible { s = "(or! ${te_text(d, x)} ${te_text(d, y)})" }
		}
		TeEnum(tag, items) {
			s = "(enum ${tag}"
			if len(items) > 0 { s = "${s} ${te_list_text(d, items)}" }
			s = "${s})"
		}
		TeMapOr(x, y) { s = "(mapor ${te_text(d, x)} ${te_text(d, y)})" }
		TeLen(x) { s = "(len ${te_text(d, x)})" }
		TeCast(x) { s = "(cast ${te_text(d, x)})" }
		TeDataPtr(x) { s = "(dataptr ${te_text(d, x)})" }
	}
	return "${s}:${tt_show(d.tt, e.ty)}"
}

fn ts_block(d PxDump, body []PxTS, ind str) {
	for st in body { ts_dump(d, st, "${ind}\t") }
}

fn ts_dump(d PxDump, s PxTS, ind str) {
	at := "${px_pos_line(s.pos)}:${px_pos_col(s.pos)}"
	match s.k {
		TsLet(n, e, slot) { append(d.lines, "${ind}let ${n}=$${slot} ${te_text(d, e)}  @${at}") }
		TsAssign(t, e) { append(d.lines, "${ind}set ${te_text(d, t)} ${te_text(d, e)}  @${at}") }
		TsIf(c, a, b) {
			append(d.lines, "${ind}if ${te_text(d, c)}  @${at}")
			ts_block(d, a, ind)
			if len(b) > 0 {
				append(d.lines, "${ind}else")
				ts_block(d, b, ind)
			}
		}
		TsIfLet(n, slot, e, a, b) {
			append(d.lines, "${ind}iflet ${n}=$${slot} ${te_text(d, e)}  @${at}")
			ts_block(d, a, ind)
			if len(b) > 0 {
				append(d.lines, "${ind}else")
				ts_block(d, b, ind)
			}
		}
		TsWhile(c, b) {
			append(d.lines, "${ind}while ${te_text(d, c)}  @${at}")
			ts_block(d, b, ind)
		}
		TsForRange(n, slot, lo, hi, hs, b) {
			append(d.lines, "${ind}for ${n}=$${slot} ${te_text(d, lo)} .. ${te_text(d, hi)} hi=$${hs}  @${at}")
			ts_block(d, b, ind)
		}
		TsForEach(i, n, e, slots, b) {
			append(d.lines, "${ind}foreach ${i}=$${slots[0]} ${n}=$${slots[1]} in ${te_text(d, e)} tmp=$${slots[2]}  @${at}")
			ts_block(d, b, ind)
		}
		TsReturn(e) {
			if v := e {
				append(d.lines, "${ind}return ${te_text(d, v)}  @${at}")
			} else {
				append(d.lines, "${ind}return  @${at}")
			}
		}
		TsFail(e) { append(d.lines, "${ind}fail ${te_text(d, e)}  @${at}") }
		TsBreak { append(d.lines, "${ind}break  @${at}") }
		TsContinue { append(d.lines, "${ind}continue  @${at}") }
		TsExpr(e) { append(d.lines, "${ind}${te_text(d, e)}  @${at}") }
		TsMatch(e, arms, has_else, els, slot) {
			append(d.lines, "${ind}match $${slot} ${te_text(d, e)}  @${at}")
			for a in arms {
				bs := make([]str, 0)
				for k, b in a.binds { append(bs, "${b}=$${a.slots[k]}") }
				append(d.lines, "${ind}  ${a.variant}#${a.tag}(${join(bs, ", ")})")
				ts_block(d, a.body, ind)
			}
			if has_else {
				append(d.lines, "${ind}  else")
				ts_block(d, els, ind)
			}
		}
	}
}

// The text form of one function.
fn px_dump_func(tt PxTypes, f PxTFunc) str {
	d := PxDump{tt: tt, lines: make([]str, 0)}
	ps := make([]str, 0)
	for k, p in f.params { append(ps, "${p} ${tt_show(tt, f.ptys[k])}") }
	head := "fn ${f.name}(${join(ps, ", ")})"
	if f.is_test { head = "test ${px_quote(f.test_name)} as ${f.name}" }
	if f.fallible { head = "${head} !" }
	if f.ret != TY_VOID { head = "${head} ${tt_show(tt, f.ret)}" }
	st := make([]str, 0)
	for t in f.slot_types { append(st, tt_show(tt, t)) }
	append(d.lines, "${head}  slots[${join(st, ", ")}] assigned${f.assigned}")
	ts_block(d, f.body, "")
	return "${join(d.lines, "\n")}\n"
}
