struct Token {
	kind str
	text str
	pos int
	num int
}

// Node: kind is "num", "var", "neg", or one of "+", "-", "*", "/"
struct Node {
	kind str
	value int
	name str
	left int
	right int
}

struct Parser {
	tokens []Token
	nodes []Node
	cur int
}

fn tokenize(src str) ![]Token {
	toks := make([]Token, 0)
	i := 0
	while i < len(src) {
		c := src[i]
		if c == ' ' {
			i = i + 1
		} else if c >= '0' && c <= '9' {
			start := i
			n := 0
			while i < len(src) && src[i] >= '0' && src[i] <= '9' {
				n = n * 10 + int(src[i]) - 48
				i = i + 1
			}
			toks = append(toks, Token{kind: "num", text: src[start..i], pos: start, num: n})
		} else if (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_' {
			start := i
			while i < len(src) && ((src[i] >= 'a' && src[i] <= 'z') || (src[i] >= 'A' && src[i] <= 'Z') || src[i] == '_' || (src[i] >= '0' && src[i] <= '9')) {
				i = i + 1
			}
			toks = append(toks, Token{kind: "name", text: src[start..i], pos: start, num: 0})
		} else if c == '+' || c == '-' || c == '*' || c == '/' || c == '(' || c == ')' {
			toks = append(toks, Token{kind: chr(int(c)), text: chr(int(c)), pos: i, num: 0})
			i = i + 1
		} else {
			fail "syntax error at position ${i}: unexpected character '${chr(int(c))}'"
		}
	}
	toks = append(toks, Token{kind: "end", text: "", pos: len(src), num: 0})
	return toks
}

fn add_node(p Parser, n Node) int {
	p.nodes = append(p.nodes, n)
	return len(p.nodes) - 1
}

fn peek(p Parser) Token {
	return p.tokens[p.cur]
}

fn parse_primary(p Parser) !int {
	t := peek(p)
	if t.kind == "num" {
		p.cur = p.cur + 1
		return add_node(p, Node{kind: "num", value: t.num, name: "", left: -1, right: -1})
	}
	if t.kind == "name" {
		p.cur = p.cur + 1
		return add_node(p, Node{kind: "var", value: 0, name: t.text, left: -1, right: -1})
	}
	if t.kind == "(" {
		p.cur = p.cur + 1
		inner := parse_sum(p)?
		if peek(p).kind != ")" { fail "syntax error at position ${peek(p).pos}: expected ')'" }
		p.cur = p.cur + 1
		return inner
	}
	if t.kind == "end" { fail "syntax error at position ${t.pos}: unexpected end of input" }
	fail "syntax error at position ${t.pos}: unexpected '${t.text}'"
}

fn parse_unary(p Parser) !int {
	if peek(p).kind == "-" {
		p.cur = p.cur + 1
		operand := parse_unary(p)?
		return add_node(p, Node{kind: "neg", value: 0, name: "", left: operand, right: -1})
	}
	return parse_primary(p)?
}

fn parse_product(p Parser) !int {
	left := parse_unary(p)?
	while peek(p).kind == "*" || peek(p).kind == "/" {
		op := peek(p).kind
		p.cur = p.cur + 1
		right := parse_unary(p)?
		left = add_node(p, Node{kind: op, value: 0, name: "", left: left, right: right})
	}
	return left
}

fn parse_sum(p Parser) !int {
	left := parse_product(p)?
	while peek(p).kind == "+" || peek(p).kind == "-" {
		op := peek(p).kind
		p.cur = p.cur + 1
		right := parse_product(p)?
		left = add_node(p, Node{kind: op, value: 0, name: "", left: left, right: right})
	}
	return left
}

// Parses the whole text into a tree; returns the root index into p.nodes.
fn parse(src str) !Parser {
	p := Parser{tokens: tokenize(src)?, nodes: make([]Node, 0), cur: 0}
	parse_sum(p)?
	if peek(p).kind != "end" { fail "syntax error at position ${peek(p).pos}: unexpected '${peek(p).text}'" }
	return p
}

fn eval_node(p Parser, idx int, names []str, vals []int) !int {
	n := p.nodes[idx]
	if n.kind == "num" { return n.value }
	if n.kind == "var" {
		for i, name in names {
			if name == n.name { return vals[i] }
		}
		fail "unknown variable ${n.name}"
	}
	if n.kind == "neg" {
		return 0 - eval_node(p, n.left, names, vals)?
	}
	a := eval_node(p, n.left, names, vals)?
	b := eval_node(p, n.right, names, vals)?
	if n.kind == "+" { return a + b }
	if n.kind == "-" { return a - b }
	if n.kind == "*" { return a * b }
	if b == 0 { fail "division by zero" }
	return a / b
}

// Parses and evaluates src with variables names/vals.
fn evaluate(src str, names []str, vals []int) !int {
	p := parse(src)?
	root := p.nodes[len(p.nodes) - 1]
	return eval_node(p, len(p.nodes) - 1, names, vals)?
}

fn err_of(src str, names []str, vals []int) str {
	msg := ""
	evaluate(src, names, vals) catch e { msg = e }
	return msg
}

fn main() {
	names := ["x", "y"]
	vals := [5, 2]
	println("2 + 3 * (x - 1) = ${evaluate("2 + 3 * (x - 1)", names, vals) or -1}")
	println("-x * y + 10 / 3 = ${evaluate("-x * y + 10 / 3", names, vals) or -1}")
	println("(x + y) * (x - y) = ${evaluate("(x + y) * (x - y)", names, vals) or -1}")
}

test "precedence with variable" {
	assert evaluate("2 + 3 * (x - 1)", ["x"], [5])? == 14
}

test "unary minus and parentheses" {
	assert evaluate("-(3 - 5) * 4", make([]str, 0), make([]int, 0))? == 8
}

test "left associative subtraction and division" {
	assert evaluate("10 - 4 - 3", make([]str, 0), make([]int, 0))? == 3
	assert evaluate("20 / 3 / 2", make([]str, 0), make([]int, 0))? == 3
}

test "syntax error reports position" {
	assert find(err_of("2 + * 3", make([]str, 0), make([]int, 0)), "position 4") >= 0
}

test "missing closing parenthesis" {
	assert find(err_of("(1 + 2", make([]str, 0), make([]int, 0)), "expected ')'") >= 0
}

test "unknown variable" {
	assert find(err_of("a + 1", ["x"], [1]), "unknown variable a") >= 0
}

test "division by zero" {
	assert find(err_of("4 / (2 - 2)", make([]str, 0), make([]int, 0)), "division by zero") >= 0
}

test "unexpected character" {
	assert find(err_of("2 $ 3", make([]str, 0), make([]int, 0)), "position 2") >= 0
}
