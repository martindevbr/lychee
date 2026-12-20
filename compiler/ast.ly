// Syntax tree of a Lychee file, as built by parser.ly and printed by printer.ly.
//
// The tree holds the canonical form of the program: foreign spellings the compiler
// accepts (`let`, `->`, `x.f(a)`, `for cond { }`, `x++`, `nil`, ...) are already
// rewritten by the parser. It also holds what a formatter needs and a compiler does not:
// literals as written, parentheses, comments, blank lines and whether a block or list
// was written on one line. It holds no positions: every expression, statement, arm and
// item has an `id`, an index into the position table of the parse (PxIds), so that two
// parses of the same program give equal trees even when the layout differs.
// No node refers to its parent, so reference counting frees the whole tree.

import "lexer.ly"

enum PxType {
	// int float byte bool str ptr i32, or a struct or enum name
	TyName(str)
	TyList(PxType)
	TyOpt(PxType)
	TyMap(PxType, PxType)
	// fn(params) result, fallible
	TyFn([]PxType, PxType, bool)
	// no return value
	TyVoid
}

struct PxExpr {
	id int
	k PxEk
}

enum PxEk {
	// value and spelling as written: 42, 0xFF, 1_000, 'a'
	ExInt(int, str)
	// spelling as written: 1.5, 2e9
	ExFloat(str)
	ExStr([]PxPart)
	ExBool(bool)
	ExNone
	ExIdent(str)
	ExCall(PxCall)
	ExField(PxExpr, str)
	ExIndex(PxExpr, PxExpr)
	// x[lo..hi], either bound may be left out
	ExSlice(PxExpr, ?PxExpr, ?PxExpr)
	// Name{field: value}
	ExStruct(str, []PxFieldInit, PxItems)
	// [a, b]
	ExList([]PxExpr, PxItems)
	// "-" or "!"
	ExUnary(str, PxExpr)
	ExBinary(str, PxExpr, PxExpr)
	// call()?
	ExTry(PxExpr)
	// value or default
	ExOr(PxExpr, PxExpr)
	// call() catch name { body }
	ExCatch(PxExpr, str, PxBlock)
	// make(type) or make(type, n)
	ExMake(PxType, ?PxExpr)
	ExParen(PxExpr)
}

// A call. A struct, so that the parser can still change a method-syntax call once it
// knows the functions and struct fields of the file.
struct PxCall {
	name str
	args []PxExpr
	lay PxItems
	// printed as `args[0].name(rest)`: a call through a function stored in a field
	method bool
}

// Layout of the items of a list, call, parameter list or struct literal, one entry per
// item: whether a line break precedes it, the comment lines above it, the comment after
// it on its line. Then the comments above the closing bracket, and whether that bracket
// starts a line.
struct PxItems {
	breaks []bool
	leads [][]str
	trails []str
	tail []str
	close_nl bool
}

// A piece of a string literal: text exactly as written between the quotes, or ${expr}
// with the comments written inside the braces.
enum PxPart {
	PtLit(str)
	PtCode(PxExpr, []str)
}

struct PxFieldInit {
	name str
	value PxExpr
}

// Comments and blank lines are kept on statements, arms, members and items:
// `lead` holds the lines above (a comment, or "" for one blank line) and `trail`
// the comment at the end of the line.
struct PxStmt {
	id int
	k PxSk
	lead []str
	trail str
}

enum PxSk {
	// name, declared type (var x T = v), value
	StLet(str, ?PxType, PxExpr)
	StAssign(PxExpr, PxExpr)
	// x += v: the operator without '='
	StOpAssign(str, PxExpr, PxExpr)
	StExpr(PxExpr)
	// bound name of `if v := opt` or "", condition, then, else
	StIf(str, PxExpr, PxBlock, PxElse)
	StWhile(PxExpr, PxBlock)
	// for i in lo..hi
	StForRange(str, PxExpr, PxExpr, PxBlock)
	// for [index,] name in collection; index is "" when absent
	StForEach(str, str, PxExpr, PxBlock)
	// subject, arms in written order, comments before the closing brace
	StMatch(PxExpr, []PxArm, []str)
	StReturn(?PxExpr)
	StFail(PxExpr)
	StBreak
	StContinue
	StAssert(PxExpr)
}

enum PxElse {
	ElNone
	ElBlock(PxBlock)
	ElIf(PxStmt)
}

struct PxBlock {
	stmts []PxStmt
	// written on one line: `{ a; b }`
	inline bool
	// comment right after '{'
	open str
	// comments and blank lines before '}'
	tail []str
}

struct PxArm {
	id int
	// the catch-all `else { }` arm
	is_else bool
	variant str
	binds []str
	body PxBlock
	lead []str
	trail str
}

struct PxParam {
	name str
	ty PxType
}

struct PxFunc {
	name str
	params []PxParam
	params_lay PxItems
	ret PxType
	fallible bool
	// none for extern functions
	body ?PxBlock
	is_extern bool
	// for extern: the DLL, and the exported symbol when it differs from the name ("" if not)
	dll str
	sym str
}

// A struct field (one type) or an enum variant (its payload types).
struct PxMember {
	name str
	types []PxType
	lead []str
	trail str
}

struct PxItem {
	id int
	k PxIk
	lead []str
	trail str
}

enum PxIk {
	ItFn(PxFunc)
	// name, fields, comments before the closing brace
	ItStruct(str, []PxMember, []str)
	ItEnum(str, []PxMember, []str)
	// path as written between the quotes
	ItImport(str)
	ItConst(str, PxExpr)
	ItGlobal(str, PxType)
	// name as written between the quotes
	ItTest(str, PxBlock)
}

struct PxUnit {
	items []PxItem
	// comments and blank lines at the end of the file
	tail []str
}

// Position of every node, indexed by its id.
struct PxIds {
	lines []int
	cols []int
}

// What the parser rewrote at a node, for the checker, which needs the program as the
// Rust parser sees it: kind 1 is a call written with method syntax `x.name(a)` (name as
// written, the receiver is the first argument); kind 2 is `E.name(a)` with the receiver
// name E dropped; kind 3 is `E.name` read as the name. recv, line and col give the
// dropped receiver of kinds 2 and 3.
struct PxNote {
	kind int
	name str
	recv str
	line int
	col int
}

struct PxParsed {
	file str
	unit PxUnit
	ids PxIds
	diags []PxDiag
	// notes by node id
	notes map[int]PxNote
}
