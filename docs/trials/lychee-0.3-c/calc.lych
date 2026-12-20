// Arithmetic evaluator: integers, variables, + - * /, unary minus, parentheses

struct Token {
	kind str     // "num", "id", "op", "lp", "rp", "end"
	text str
	pos int      // byte offset in the source
}

// Node: kind "num" (val), "var" (name), "neg" (a), or "bin" (op, a, b)
struct Node {
	kind str
	val int
	name str
	op str
	a ?Node
	b ?Node
}

struct Parser {
	toks []Token
	i int
}

fn tokenize(src str) ![]Token {
	out := make([]Token, 0)
	i := 0
	while i < len(src) {
		c := src[i]
		if c == ' ' {
			i += 1
			continue
		}
		if c >= '0' && c <= '9' {
			start := i
			while i < len(src) && src[i] >= '0' && src[i] <= '9' { i += 1 }
			append(out, Token{kind: "num", text: src[start..i], pos: start})
			continue
		}
		if (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') {
			start := i
			while i < len(src) && ((src[i] >= 'a' && src[i] <= 'z') || (src[i] >= 'A' && src[i] <= 'Z')) { i += 1 }
			append(out, Token{kind: "id", text: src[start..i], pos: start})
			continue
		}
		if c == '+' || c == '-' || c == '*' || c == '/' {
			append(out, Token{kind: "op", text: str(chr(c)), pos: i})
			i += 1
			continue
		}
		if c == '(' {
			append(out, Token{kind: "lp", text: "(", pos: i})
			i += 1
			continue
		}
		if c == ')' {
			append(out, Token{kind: "rp", text: ")", pos: i})
			i += 1
			continue
		}
		fail "syntax error at position ${i}: unexpected character '${chr(c)}'"
	}
	append(out, Token{kind: "end", text: "end of input", pos: len(src)})
	return out
}

fn peek(p Parser) Token {
	return p.toks[p.i]
}

fn advance(p Parser) Token {
	t := p.toks[p.i]
	p.i += 1
	return t
}

fn parse_expr(p Parser) !Node {
	left := parse_term(p)?
	while peek(p).kind == "op" && (peek(p).text == "+" || peek(p).text == "-") {
		op := advance(p).text
		right := parse_term(p)?
		left = Node{kind: "bin", val: 0, name: "", op: op, a: left, b: right}
	}
	return left
}

fn parse_term(p Parser) !Node {
	left := parse_unary(p)?
	while peek(p).kind == "op" && (peek(p).text == "*" || peek(p).text == "/") {
		op := advance(p).text
		right := parse_unary(p)?
		left = Node{kind: "bin", val: 0, name: "", op: op, a: left, b: right}
	}
	return left
}

fn parse_unary(p Parser) !Node {
	if peek(p).kind == "op" && peek(p).text == "-" {
		advance(p)
		inner := parse_unary(p)?
		return Node{kind: "neg", val: 0, name: "", op: "", a: inner, b: none}
	}
	return parse_atom(p)
}

fn parse_atom(p Parser) !Node {
	t := advance(p)
	if t.kind == "num" {
		v := parse_int(t.text)?
		return Node{kind: "num", val: v, name: "", op: "", a: none, b: none}
	}
	if t.kind == "id" {
		return Node{kind: "var", val: 0, name: t.text, op: "", a: none, b: none}
	}
	if t.kind == "lp" {
		inner := parse_expr(p)?
		close := advance(p)
		if close.kind != "rp" {
			fail "syntax error at position ${close.pos}: expected ')' but found ${close.text}"
		}
		return inner
	}
	fail "syntax error at position ${t.pos}: unexpected ${t.text}"
}

fn parse(src str) !Node {
	toks := tokenize(src)?
	p := Parser{toks: toks, i: 0}
	tree := parse_expr(p)?
	t := peek(p)
	if t.kind != "end" {
		fail "syntax error at position ${t.pos}: unexpected ${t.text}"
	}
	return tree
}

fn eval(n Node, vars map[str]int) !int {
	if n.kind == "num" { return n.val }
	if n.kind == "var" {
		if !has(vars, n.name) { fail "unknown variable ${n.name}" }
		return vars[n.name]
	}
	if n.kind == "neg" {
		v := eval(n.a or n, vars)?
		return 0 - v
	}
	l := eval(n.a or n, vars)?
	r := eval(n.b or n, vars)?
	if n.op == "+" { return l + r }
	if n.op == "-" { return l - r }
	if n.op == "*" { return l * r }
	if r == 0 { fail "division by zero" }
	return l / r
}

fn calc(src str, vars map[str]int) !int {
	tree := parse(src)?
	return eval(tree, vars)?
}

fn main() {
	vars := make(map[str]int)
	vars["x"] = 5
	vars["y"] = 2
	samples := ["2 + 3 * (x - 1)", "-(x + y) * 3 / 2", "x / (y - 2) + 1"]
	for s in samples {
		v := calc(s, vars) catch e {
			println(s, "=> error:", e)
			continue
		}
		println(s, "=", v)
	}
}

test "precedence with variable" {
	vars := make(map[str]int)
	vars["x"] = 5
	assert calc("2 + 3 * (x - 1)", vars)? == 14
}

test "unary minus and parens" {
	vars := make(map[str]int)
	assert calc("-(2 + 3) * 2", vars)? == -10
	assert calc("2 - -3", vars)? == 5
}

test "left associative division" {
	vars := make(map[str]int)
	assert calc("100 / 10 / 5", vars)? == 2
	assert calc("10 - 3 - 2", vars)? == 5
}

test "unknown variable" {
	vars := make(map[str]int)
	assert contains(err_of("y + 1", vars), "unknown variable y")
}

test "division by zero" {
	vars := make(map[str]int)
	assert contains(err_of("4 / (2 - 2)", vars), "division by zero")
}

test "syntax error has position" {
	vars := make(map[str]int)
	assert contains(err_of("2 + * 3", vars), "position 4")
	assert contains(err_of("(1 + 2", vars), "position 6")
	assert contains(err_of("1 $ 2", vars), "position 2")
}

fn err_of(src str, vars map[str]int) str {
	calc(src, vars) catch e { return e }
	return ""
}
