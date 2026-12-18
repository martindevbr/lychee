struct Token {
	kind str
	text str
	pos int
}

struct Node {
	kind str
	op str
	val int
	name str
	left int
	right int
}

struct Parser {
	toks []Token
	i int
	nodes []Node
}

fn is_digit(c byte) bool {
	return c >= '0' && c <= '9'
}

fn is_alpha(c byte) bool {
	return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_'
}

fn tokenize(src str) ![]Token {
	toks := make([]Token, 0)
	i := 0
	while i < len(src) {
		c := src[i]
		if c == ' ' {
			i += 1
		} else if is_digit(c) {
			start := i
			while i < len(src) && is_digit(src[i]) { i += 1 }
			append(toks, Token{kind: "num", text: src[start..i], pos: start})
		} else if is_alpha(c) {
			start := i
			while i < len(src) && (is_alpha(src[i]) || is_digit(src[i])) { i += 1 }
			append(toks, Token{kind: "id", text: src[start..i], pos: start})
		} else if c == '(' || c == ')' {
			append(toks, Token{kind: chr(c), text: chr(c), pos: i})
			i += 1
		} else if c == '+' || c == '-' || c == '*' || c == '/' {
			append(toks, Token{kind: "op", text: chr(c), pos: i})
			i += 1
		} else {
			fail "syntax error at position ${i}: unexpected character '${chr(c)}'"
		}
	}
	append(toks, Token{kind: "end", text: "", pos: len(src)})
	return toks
}

fn peek(p Parser) Token {
	return p.toks[p.i]
}

fn advance(p Parser) {
	p.i += 1
}

fn add_node(p Parser, n Node) int {
	append(p.nodes, n)
	return len(p.nodes) - 1
}

fn is_op(t Token, s str) bool {
	return t.kind == "op" && t.text == s
}

fn parse_expr(p Parser) !int {
	left := parse_term(p)?
	while is_op(peek(p), "+") || is_op(peek(p), "-") {
		op := peek(p).text
		advance(p)
		right := parse_term(p)?
		left = add_node(p, Node{kind: "bin", op: op, val: 0, name: "", left: left, right: right})
	}
	return left
}

fn parse_term(p Parser) !int {
	left := parse_unary(p)?
	while is_op(peek(p), "*") || is_op(peek(p), "/") {
		op := peek(p).text
		advance(p)
		right := parse_unary(p)?
		left = add_node(p, Node{kind: "bin", op: op, val: 0, name: "", left: left, right: right})
	}
	return left
}

fn parse_unary(p Parser) !int {
	if is_op(peek(p), "-") {
		advance(p)
		inner := parse_unary(p)?
		return add_node(p, Node{kind: "neg", op: "", val: 0, name: "", left: inner, right: 0})
	}
	return parse_primary(p)
}

fn parse_primary(p Parser) !int {
	t := peek(p)
	if t.kind == "num" {
		advance(p)
		v := parse_int(t.text)?
		return add_node(p, Node{kind: "num", op: "", val: v, name: "", left: 0, right: 0})
	}
	if t.kind == "id" {
		advance(p)
		return add_node(p, Node{kind: "var", op: "", val: 0, name: t.text, left: 0, right: 0})
	}
	if t.kind == "(" {
		advance(p)
		inner := parse_expr(p)?
		if peek(p).kind != ")" { fail "syntax error at position ${peek(p).pos}: expected ')'" }
		advance(p)
		return inner
	}
	if t.kind == "end" { fail "syntax error at position ${t.pos}: unexpected end of expression" }
	fail "syntax error at position ${t.pos}: unexpected '${t.text}'"
}

fn evaluate(nodes []Node, idx int, vars map[str]int) !int {
	n := nodes[idx]
	if n.kind == "num" { return n.val }
	if n.kind == "var" {
		if !has(vars, n.name) { fail "unknown variable: ${n.name}" }
		return vars[n.name]
	}
	if n.kind == "neg" {
		v := evaluate(nodes, n.left, vars)?
		return 0 - v
	}
	a := evaluate(nodes, n.left, vars)?
	b := evaluate(nodes, n.right, vars)?
	if n.op == "+" { return a + b }
	if n.op == "-" { return a - b }
	if n.op == "*" { return a * b }
	if b == 0 { fail "division by zero" }
	return a / b
}

fn calc(src str, vars map[str]int) !int {
	toks := tokenize(src)?
	p := Parser{toks: toks, i: 0, nodes: make([]Node, 0)}
	root := parse_expr(p)?
	if peek(p).kind != "end" { fail "syntax error at position ${peek(p).pos}: unexpected '${peek(p).text}'" }
	return evaluate(p.nodes, root, vars)
}

fn main() {
	vars := make(map[str]int)
	vars["x"] = 5
	vars["y"] = 2
	for src in ["2 + 3 * (x - 1)", "-(x * 2) + 10 / 3", "(x + y) * 2"] {
		v := calc(src, vars) catch e {
			println(src, "error:", e)
			continue
		}
		println(src, "=", v)
	}
}

fn eval_x(src str, x int) !int {
	vars := make(map[str]int)
	vars["x"] = x
	return calc(src, vars)
}

fn err_x(src str) str {
	vars := make(map[str]int)
	vars["x"] = 5
	calc(src, vars) catch e { return e }
	return "no error"
}

test "precedence with variable" {
	v := eval_x("2 + 3 * (x - 1)", 5)?
	assert v == 14
}

test "unary minus and division" {
	v := eval_x("-(x * 2) + 10 / 3", 5)?
	assert v == -7
}

test "left associative subtraction" {
	v := eval_x("10 - 4 - 3", 0)?
	assert v == 3
}

test "syntax error with position" {
	assert contains(err_x("2 + "), "syntax error at position 4")
}

test "unknown variable" {
	assert contains(err_x("y + 1"), "unknown variable: y")
}

test "division by zero" {
	assert contains(err_x("1 / (x - 5)"), "division by zero")
}

test "unclosed parenthesis" {
	assert contains(err_x("(1 + 2"), "expected ')'")
}

test "trailing token" {
	assert contains(err_x("1 2"), "position 2")
}

test "unexpected character" {
	assert contains(err_x("2 # 3"), "unexpected character '#'")
}
