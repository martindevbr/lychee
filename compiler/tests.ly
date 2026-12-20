// Tests of the Lychee front end written in Lychee. Run from the repository root:
//   lychee test compiler/tests.ly

import "std/fs"
import "parser.ly"
import "printer.ly"

// Collects the .ly files under dir into w.files.
struct PxtWalk {
	files []str
}

fn pxt_walk(dir str, w PxtWalk) {
	names := list_dir(dir) catch e { return }
	for n in names {
		path := "${dir}/${n}"
		// Listing a file fails, so any other name is tried as a directory.
		if ends_with(n, ".ly") {
			append(w.files, path)
		} else {
			pxt_walk(path, w)
		}
	}
}

fn pxt_repo_files() []str {
	w := PxtWalk{files: make([]str, 0)}
	for d in ["std", "examples", "tests", "docs"] { pxt_walk(d, w) }
	return w.files
}

fn pxt_format(src str, file str) str {
	r := px_parse(src, file)
	if len(r.diags) > 0 { return "error: ${px_diag_text(r.diags[0])}" }
	return px_print(r.unit)
}

fn pxt_comments(src str) int {
	n := 0
	for t in px_lex(src, "c.ly").toks {
		if t.kind == TK_COMMENT { n += 1 }
	}
	return n
}

test "every repository file lexes and parses" {
	files := pxt_repo_files()
	assert len(files) >= 35
	for f in files {
		src := read_file(f)?
		lx := px_lex(src, f)
		assert len(lx.diags) == 0
		r := px_parse(src, f)
		for d in r.diags { println(px_diag_text(d)) }
		assert len(r.diags) == 0
		assert len(r.unit.items) > 0
	}
}

test "printing then parsing gives an equal tree" {
	for f in pxt_repo_files() {
		r := px_parse(read_file(f)?, f)
		r2 := px_parse(px_print(r.unit), f)
		assert len(r2.diags) == 0
		if r2.unit != r.unit { println("tree differs after printing: ${f}") }
		assert r2.unit == r.unit
		assert len(r2.ids.lines) == len(r.ids.lines)
	}
}

test "formatting is idempotent" {
	for f in pxt_repo_files() {
		once := pxt_format(read_file(f)?, f)
		twice := pxt_format(once, f)
		if once != twice { println("not idempotent: ${f}") }
		assert once == twice
	}
}

test "formatting keeps every comment" {
	for f in pxt_repo_files() {
		src := read_file(f)?
		assert pxt_comments(pxt_format(src, f)) == pxt_comments(src)
	}
}

test "canonical files come out unchanged" {
	for f in pxt_repo_files() {
		// habits.ly tests foreign forms; std/math.ly has two blank lines in a row.
		if starts_with(f, "docs/") || f == "tests/habits.ly" || f == "std/math.ly" { continue }
		src := read_file(f)?
		if pxt_format(src, f) != src { println("changed by formatting: ${f}") }
		assert pxt_format(src, f) == src
	}
}

test "the front end formats itself unchanged" {
	for f in ["compiler/lexer.ly", "compiler/ast.ly", "compiler/parser.ly", "compiler/printer.ly", "compiler/fmt.ly", "compiler/tests.ly"] {
		src := read_file(f)?
		assert pxt_format(src, f) == src
	}
}

test "foreign forms become canonical" {
	src := "enum Shape { Circle(f64), Dot }\nstruct Bag { items: []string, owner: ?Point }\nfn half(n: i64) -> !int {\n\tlet mut b: int = 2\n\tlet a = 1\n\tvar c = 3\n\tconst d = 4\n\tb++\n\tc--\n\tfor b < 5 { b += 1 }\n\tfor { break }\n\tvar p ?Point = nil\n\tp = null\n\tok := a > 0 and not (b < 0)\n\ts := Shape.Circle(2.0)\n\tt := Shape.Dot\n\tn := xs.len() + \"ab\".trim().size() + (a).to_string().length()\n\txs.push(1); xs.push_back(2)\n\tif m.contains_key(\"k\") && s.includes(\"x\") { return 1 }\n\telse { return 2 }\n}\n"
	want := "enum Shape {\n\tCircle(float)\n\tDot\n}\nstruct Bag {\n\titems []str\n\towner ?Point\n}\nfn half(n int) !int {\n\tvar b int = 2\n\ta := 1\n\tc := 3\n\td := 4\n\tb += 1\n\tc -= 1\n\twhile b < 5 { b += 1 }\n\twhile true { break }\n\tvar p ?Point = none\n\tp = none\n\tok := a > 0 && !(b < 0)\n\ts := Circle(2.0)\n\tt := Dot\n\tn := len(xs) + len(trim(\"ab\")) + len(str(a))\n\tpush(xs, 1)\n\tappend(xs, 2)\n\tif has(m, \"k\") && contains(s, \"x\") { return 1 } else { return 2 }\n}\n"
	got := pxt_format(src, "f.ly")
	if got != want { println(got) }
	assert got == want
	// The canonical text parses to the same tree as the foreign one.
	assert px_parse(want, "f.ly").unit == px_parse(src, "f.ly").unit
}

test "a function of the file keeps its method-call name" {
	src := "fn size(x int) int {\n\treturn x\n}\n\nfn g() int {\n\treturn 3.size() + \"a\".length()\n}\n"
	want := "fn size(x int) int {\n\treturn x\n}\n\nfn g() int {\n\treturn size(3) + len(\"a\")\n}\n"
	assert pxt_format(src, "f.ly") == want
}

test "function types and calls through fields" {
	src := "struct Counter {\n\tstep fn(int) -> int\n\tcheck fn(str) !int\n\tdone fn()\n}\n\nfn pick(name str) fn(int) int {\n\treturn double\n}\n\nfn own(c Counter) int {\n\treturn 1\n}\n\nfn g(c Counter, r Route, xs []int) {\n\tc.total = c.step(c.total)\n\tr.handler(\"ana\")\n\tn := xs.len() + c.own() + xs.size()\n\tm := routes[0].handler(\"x\")\n\ts := \"\\x41\\x7e\"\n}\n"
	want := "struct Counter {\n\tstep fn(int) int\n\tcheck fn(str) !int\n\tdone fn()\n}\n\nfn pick(name str) fn(int) int {\n\treturn double\n}\n\nfn own(c Counter) int {\n\treturn 1\n}\n\nfn g(c Counter, r Route, xs []int) {\n\tc.total = c.step(c.total)\n\tr.handler(\"ana\")\n\tn := len(xs) + own(c) + len(xs)\n\tm := handler(routes[0], \"x\")\n\ts := \"\\x41\\x7e\"\n}\n"
	got := pxt_format(src, "f.ly")
	if got != want { println(got) }
	assert got == want
	assert pxt_format(want, "f.ly") == want
	assert px_parse(want, "f.ly").unit == px_parse(src, "f.ly").unit
}

test "layout rules" {
	src := "// file comment\n\n\nfn f(a int,\n  b int) {   // opens\n\tx := [1,\n\t\t2]\n\tt := [\n\t\t1, 2, 3,  // first row\n\t\t// second row\n\t\t4, 5, 6\n\t]\n\tz := P{\n\t\ta: 1, // the a\n\t\tb: g(x, \"\${y // why\n}\"),\n\t}\n\n\n\t// about w\n\tw := 1;  v := 2 // trailing\n\tif x { a; b }\n\tif y {\n\t}\n\tif z { c }\n\telse { d }\n\t// last\n}\n// end\n"
	want := "// file comment\n\nfn f(a int,\n\tb int) { // opens\n\tx := [1,\n\t\t2]\n\tt := [\n\t\t1, 2, 3, // first row\n\t\t// second row\n\t\t4, 5, 6,\n\t]\n\tz := P{\n\t\ta: 1, // the a\n\t\tb: g(x, \"\${y // why}\"),\n\t}\n\n\t// about w\n\tw := 1\n\tv := 2 // trailing\n\tif x { a; b }\n\tif y { }\n\tif z { c } else { d }\n\t// last\n}\n// end\n"
	got := pxt_format(src, "f.ly")
	if got != want { println(got) }
	assert got == want
	assert pxt_format(want, "f.ly") == want
}

test "literals keep their spelling" {
	src := "const A = 0xFF + 1_000 + 'a' + '\\n'\nconst B = 1.5e3\nconst C = \"tab\\t \\\${x} \${a + b} \\\"q\\\"\"\nconst D = - -1\n"
	assert pxt_format(src, "f.ly") == src
}

test "lexer: newline rule, comments, interpolation" {
	lx := px_lex("x := f(a,\n\tb) // note\n\n// own\ny := \"v=\${x}!\"\n", "f.ly")
	kinds := make([]str, 0)
	for t in lx.toks {
		if t.kind == TK_NL {
			append(kinds, "NL")
		} else if t.kind == TK_EOF {
			append(kinds, "EOF")
		} else if t.kind == TK_STR {
			append(kinds, "STR")
		} else {
			append(kinds, t.text)
		}
	}
	assert join(kinds, " ") == "x := f ( a , b ) // note NL // own y := STR NL EOF"
	note := lx.toks[8]
	own := lx.toks[10]
	assert !note.own_line && own.own_line && own.blank && own.line == 4 && own.col == 1
	s := lx.toks[13]
	assert len(s.parts) == 3 && s.parts[0].raw == "v=" && s.parts[1].code && s.parts[2].raw == "!"
	code := s.parts[1].toks
	assert code[0].text == "x" && code[0].line == 5 && code[0].col == 11
}

test "node ids give positions" {
	r := px_parse("fn f() {\n\tx := a + b\n}\n", "f.ly")
	match r.unit.items[0].k {
		ItFn(f) {
			if b := f.body {
				s := b.stmts[0]
				assert r.ids.lines[s.id] == 2 && r.ids.cols[s.id] == 2
				match s.k {
					StLet(name, t, e) { assert r.ids.lines[e.id] == 2 && r.ids.cols[e.id] == 9 }
					else { assert false }
				}
			}
		}
		else { assert false }
	}
}

fn pxt_error_sources() []str {
	return [
		"fn main() {\n\tx := 1 2\n}\n",
		"func main() {\n}\n",
		"let x = 1\n",
		"class A {\n}\n",
		"enum E {\n\tA(x: int)\n}\n",
		"enum E {\n\tA { }\n}\n",
		"fn f() {\n\tswitch x {\n\t}\n}\n",
		"fn f() {\n\tfor (i = 0; i < 3; i++) { }\n}\n",
		"fn f() {\n\tmatch x {\n\t\tcase A { }\n\t}\n}\n",
		"fn f() {\n\tmatch x {\n\t\tA => { }\n\t}\n}\n",
		"fn f() {\n\tx := if a { 1 } else { 2 }\n}\n",
		"fn f() {\n\ts := \"abc\n}\n",
		"fn f() {\n\tc := 'ab'\n}\n",
		"fn f() {\n\ts := \"a\\qb\"\n}\n",
		"fn f() {\n\tx := 99999999999999999999\n}\n",
		"fn f() {\n\tx := a[1:2]\n}\n",
		"fn f() {\n\tp := P{x 1}\n}\n",
		"fn f(p *int) {\n}\n",
		"fn f() {\n\tx.y := 1\n}\n",
		"fn f() {\n\telif x { }\n}\n",
		"fn f() {\n\tx : int = 1\n}\n",
		"fn f() {\n\tfor i, x in 0..3 { }\n}\n",
		"fn f() {\n\ts := \"a \${x y} b\"\n}\n",
		"fn f() {\n\tx := 1 # 2\n}\n",
		"fn f() {\n\tx := (1\n}\n\nfn g() {\n\ty := ]\n}\n",
		"fn f() {\n\tx := 1\n",
		"fn f() {\n\tfor i, x { }\n}\n",
		"extern \"k.dll\" Sleep(ms int)\n",
		"import std\n",
		"fn f() {\n\telse { }\n}\n",
		"fn f(a !int) {\n}\n",
		"fn f() {\n\tx := &y\n}\n",
		"fn f() {\n\tx := 0x11112222333344445\n}\n",
		"fn f() {\n\ts := \"\${\"\n}\n",
		"fn f() {\n\tx := 1 +\n}\n",
		"struct P {\n\tx int\n\ty\n}\n",
		"fn f() {\n\tmatch x {\n\t\t_ { }\n\t}\n}\n",
		"test name {\n}\n",
		"fn f() {\n\tvar x int 1\n}\n",
		"fn f() {\n\tlet x 1\n}\n",
		"fn f() {\n\tif x { } else y\n}\n",
		"fn f() {\n\tx := 'a\n}\n",
		"fn f() {\n\tx := f(1, 2\n}\n",
		"fn f() {\n\tx := [1, 2\n\ty := 3\n}\n",
		"fn f() {\n\tx := \"\${1 +}\"\n}\n",
		"fn f() int ! {\n}\n",
		"fn f() {\n\tx := g(1.50 2.0)\n}\n",
		"fn f() {\n\tx := [1 1_0.2_5e-3]\n\ty := [1 2.5e2]\n}\n\nfn g() {\n\tz := [1 0.0]\n}\n",
		"fn f() {\n\tx := é\n}\n",
		"fn f() {\n\tShape.Dot := 1\n}\n",
		"fn apply(f fn(n int) int) int {\n\treturn f(1)\n}\n",
		"fn f() {\n\ts := \"a\\x4\"\n}\n",
		"struct S {\n\tf fn(a: int)\n}\n\nfn g() {\n\tc := 'x'\n\td := '\\x41'\n}\n",
		"fn f() {\n\tmatch x {\n\t\telse { }\n\t\telse { }\n\t}\n}\n",
	]
}

// The diagnostics of the Rust compiler (`lychee check`) for the sources above, one case
// per entry, several diagnostics separated by a newline.
fn pxt_error_texts() []str {
	return [
		"t.ly:2:9 E001 unexpected number 2 after statement | fix: put each statement on its own line",
		"t.ly:1:1 E001 unexpected 'func' at top level | fix: functions start with `fn`: fn name(a int) int { ... }",
		"t.ly:1:1 E001 unexpected 'let' at top level | fix: no global variables; use `const name = value` or pass values as parameters",
		"t.ly:1:1 E001 unexpected 'class' at top level | fix: data is `struct Name { field type }` or `enum Name { A, B(int) }`; behavior is plain functions",
		"t.ly:2:4 E001 variant values have no names | fix: write `A(int, str)` with types only",
		"t.ly:2:4 E001 variant values go in parentheses | fix: write `A(int, str)`",
		"t.ly:2:2 E001 there is no switch | fix: use `match value { Variant { } else { } }` for enums, or `if / else if` for other types",
		"t.ly:2:6 E001 C-style for loops do not exist | fix: write `for i in 0..n { }` or `while cond { }`",
		"t.ly:3:3 E001 arms are written `Variant(x) { ... }` | fix: remove `case`; the catch-all arm is `else { ... }`",
		"t.ly:3:5 E001 no arrow or colon after the pattern | fix: write `A { ... }`",
		"t.ly:2:7 E001 expected an expression, found keyword 'if' | fix: `if` and `match` are statements: declare the variable first, then assign it inside each branch",
		"t.ly:2:7 E001 unterminated string | fix: close the string with \"",
		"t.ly:2:7 E001 malformed character literal | fix: write one byte between single quotes: 'a', '\\n', '\\\\' for a backslash, '\\'' for a quote",
		"t.ly:2:7 E001 unknown escape '\\q' | fix: valid escapes: \\n \\t \\r \\0 \\\\ \\\" \\' \\$",
		"t.ly:2:7 E001 integer literal does not fit in 64 bits",
		"t.ly:2:10 E001 slices use '..' | fix: write `s[a..b]`",
		"t.ly:2:11 E001 struct fields are written `name: value` | fix: write `P{x: value}`",
		"t.ly:1:8 E001 no pointer or borrow types | fix: struct, slice and str values are already references; write the plain type",
		"t.ly:2:2 E001 left side of `:=` must be a new variable name | fix: use `=` to assign to a field or element",
		"t.ly:2:2 E001 unknown keyword | fix: write `else if`",
		"t.ly:2:4 E001 unexpected ':' | fix: typed declaration is `var name <type> = value`; untyped is `name := value`",
		"t.ly:2:19 E001 a range loop has a single variable | fix: write `for i in 0..n { }`",
		"t.ly:2:14 E001 unexpected text inside \${ } | fix: put a single expression inside \${ }",
		"t.ly:2:9 E001 unexpected character '#'",
		"t.ly:3:1 E001 expected ')', found '}'\nt.ly:6:7 E001 expected an expression, found ']'",
		"t.ly:3:1 E001 missing '}'",
		"t.ly:2:11 E001 `for` iterates with 'in'; it does not take a condition | fix: a loop with a condition is `while cond { }`; iteration is `for x in items { }`, `for i, x in items { }` or `for i in 0..n { }`",
		"t.ly:1:16 E001 expected 'fn' after the DLL name | fix: extern \"kernel32.dll\" fn Sleep(ms int)",
		"t.ly:1:8 E001 expected a path, like import \"std/http\"",
		"t.ly:2:2 E001 `else` without a matching `if` | fix: put `else` on the same line as the closing '}' of the if block",
		"t.ly:1:8 E001 '!' is only allowed on a function return type | fix: write `fn f() !int`",
		"t.ly:2:7 E001 no address-of or dereference operators | fix: struct, slice and str values are already references; use the value directly",
		"t.ly:2:7 E001 integer literal does not fit in 64 bits",
		"t.ly:2:7 E001 unterminated string | fix: close the string with \"",
		"t.ly:3:1 E001 expected an expression, found '}'",
		"t.ly:3:3 E001 expected a type, found end of line | fix: types: int byte bool str []T ?T StructName",
		"t.ly:3:3 E001 arms are written `Variant(x) { ... }` | fix: remove `case`; the catch-all arm is `else { ... }`",
		"t.ly:1:6 E001 expected a test name, like test \"adds\" { assert 1 + 1 == 2 }",
		"t.ly:2:12 E001 expected '=', found number 1",
		"t.ly:2:8 E001 expected ':=', found number 1",
		"t.ly:2:16 E001 expected '{', found 'y' | fix: blocks always use braces",
		"t.ly:2:7 E001 malformed character literal | fix: write one byte between single quotes: 'a', '\\n', '\\\\' for a backslash, '\\'' for a quote",
		"t.ly:3:1 E001 expected ')', found '}'",
		"t.ly:3:2 E001 expected ']', found 'y'",
		"t.ly:2:13 E001 expected an expression, found end of file",
		"t.ly:1:12 E001 expected '{', found '!' | fix: blocks always use braces",
		"t.ly:2:14 E001 expected ')', found number 2",
		"t.ly:2:10 E001 expected ']', found number 10.2\nt.ly:7:10 E001 expected ']', found number 0",
		"t.ly:2:7 E001 unexpected character 'Ã'",
		"t.ly:2:2 E001 left side of `:=` must be a new variable name | fix: use `=` to assign to a field or element",
		"t.ly:1:15 E001 a function type lists types only | fix: write `fn(int, str) bool`, without parameter names",
		"t.ly:2:7 E001 \\x needs two hex digits | fix: write a byte as \\x41",
		"t.ly:7:7 E001 unknown escape '\\x' | fix: valid escapes: \\n \\t \\r \\0 \\\\ \\\" \\' \\$",
		"t.ly:4:3 E001 a match has only one `else` arm | fix: merge the two `else` blocks into one",
	]
}

test "syntax errors match the Rust parser" {
	srcs := pxt_error_sources()
	texts := pxt_error_texts()
	assert len(srcs) == len(texts)
	for k, src in srcs {
		r := px_parse(src, "t.ly")
		got := make([]str, 0)
		for d in r.diags { append(got, px_diag_text(d)) }
		if join(got, "\n") != texts[k] { println("case ${k}: ${join(got, "\n")}") }
		assert join(got, "\n") == texts[k]
	}
}

test "at most ten syntax errors" {
	src := ""
	for k in 0..12 { src = "${src}fn f${k}() {\n\tx := )\n}\n" }
	r := px_parse(src, "t.ly")
	assert len(r.diags) == 10
	assert r.diags[9].line == 29
}

test "parsing a large file frees its memory" {
	src := read_file("std/prelude.ly")?
	before := live_objects()
	for k in 0..3 {
		r := px_parse(src, "std/prelude.ly")
		assert len(r.unit.items) > 50
		text := px_print(r.unit)
		assert len(text) == len(src)
	}
	assert live_objects() == before
	// Error paths free what they built too.
	assert pxt_diag_count("${src}\nfn broken( {\n") == 1
	assert pxt_diag_count("${src}\nconst X = \"open\n") == 1
	assert pxt_diag_count("") == 0
	assert live_objects() == before
}

fn pxt_diag_count(src str) int {
	return len(px_parse(src, "t.ly").diags)
}

test "speed of lexing and parsing the prelude" {
	src := read_file("std/prelude.ly")?
	// time_ms() advances in steps of about 16 ms, so time many rounds.
	rounds := 200
	t0 := time_ms()
	ntok := 0
	for k in 0..rounds { ntok = len(px_lex(src, "p").toks) }
	t1 := time_ms()
	nodes := 0
	for k in 0..rounds { nodes = len(px_parse(src, "p").ids.lines) }
	t2 := time_ms()
	u := px_parse(src, "p").unit
	size := 0
	for k in 0..rounds { size = len(px_print(u)) }
	t3 := time_ms()
	per := float(rounds)
	println("prelude: ${len(src)} bytes, ${ntok} tokens, ${nodes} nodes")
	println("per run: lex ${fmt(float(t1 - t0) / per, 2)} ms, lex+parse ${fmt(float(t2 - t1) / per, 2)} ms, print ${fmt(float(t3 - t2) / per, 2)} ms")
	assert ntok > 5000 && size == len(src)
}
