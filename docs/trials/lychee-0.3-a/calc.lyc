struct Token {
	kind str
	text str
	pos int
}

struct Node {
	kind str
	val int
	name str
	a int
	b int
}

struct Parsed {
	nodes []Node
	root int
}

struct Parser {
	toks []Token
	pos int
	nodes []Node
}

fn is_alpha(c byte) bool {
	return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_'
}

fn is_digit(c byte) bool {
	return c >= '0' && c <= '9'
}

fn tokenize(s str) ![]Token {
	toks := make([]Token, 0)
	i := 0
	while i < len(s) {
		c := s[i]
		if c == ' ' {
			i += 1
		} else if is_digit(c) {
			start := i
			while i < len(s) && is_digit(s[i]) {
				i += 1
			}
			toks = append(toks, Token{kind: "num", text: s[start..i], pos: start})
		} else if is_alpha(c) {
			start := i
			while i < len(s) && (is_alpha(s[i]) || is_digit(s[i])) {
				i += 1
			}
			toks = append(toks, Token{kind: "id", text: s[start..i], pos: start})
		} else if contains("+-*/()", chr(c)) {
			toks = append(toks, Token{kind: chr(c), text: chr(c), pos: i})
			i += 1
		} else {
			fail "syntax error at position ${i}: unexpected '${chr(c)}'"
		}
	}
	toks = append(toks, Token{kind: "end", text: "", pos: len(s)})
	return toks
}

fn at(t Token) str {
	if t.kind == "end" {
		return "end of input"
	}
	return "'${t.text}'"
}

fn peek(p Parser) Token {
	return p.toks[p.pos]
}

fn advance(p Parser) {
	p.pos += 1
}

fn mk(p Parser, kind str, val int, name str, a int, b int) int {
	p.nodes = append(p.nodes, Node{kind: kind, val: val, name: name, a: a, b: b})
	return len(p.nodes) - 1
}

fn parse_expr(p Parser) !int {
	left := parse_term(p)?
	while peek(p).kind == "+" || peek(p).kind == "-" {
		op := peek(p).kind
		advance(p)
		right := parse_term(p)?
		left = mk(p, op, 0, "", left, right)
	}
	return left
}

fn parse_term(p Parser) !int {
	left := parse_unary(p)?
	while peek(p).kind == "*" || peek(p).kind == "/" {
		op := peek(p).kind
		advance(p)
		right := parse_unary(p)?
		left = mk(p, op, 0, "", left, right)
	}
	return left
}

fn parse_unary(p Parser) !int {
	if peek(p).kind == "-" {
		advance(p)
		a := parse_unary(p)?
		return mk(p, "neg", 0, "", a, 0)
	}
	return parse_primary(p)
}

fn parse_primary(p Parser) !int {
	t := peek(p)
	if t.kind == "num" {
		advance(p)
		return mk(p, "num", parse_int(t.text)?, "", 0, 0)
	}
	if t.kind == "id" {
		advance(p)
		return mk(p, "var", 0, t.text, 0, 0)
	}
	if t.kind == "(" {
		advance(p)
		e := parse_expr(p)?
		if peek(p).kind != ")" {
			fail "syntax error at position ${peek(p).pos}: expected ')' but found ${at(peek(p))}"
		}
		advance(p)
		return e
	}
	fail "syntax error at position ${t.pos}: unexpected ${at(t)}"
}

fn parse_text(s str) !Parsed {
	toks := tokenize(s)?
	p := Parser{toks: toks, pos: 0, nodes: make([]Node, 0)}
	root := parse_expr(p)?
	if peek(p).kind != "end" {
		fail "syntax error at position ${peek(p).pos}: unexpected ${at(peek(p))}"
	}
	return Parsed{nodes: p.nodes, root: root}
}

fn eval_node(nodes []Node, i int, vars map[str]int) !int {
	n := nodes[i]
	if n.kind == "num" {
		return n.val
	}
	if n.kind == "var" {
		if !has(vars, n.name) {
			fail "unknown variable: ${n.name}"
		}
		return vars[n.name]
	}
	if n.kind == "neg" {
		v := eval_node(nodes, n.a, vars)?
		return 0 - v
	}
	l := eval_node(nodes, n.a, vars)?
	r := eval_node(nodes, n.b, vars)?
	if n.kind == "+" {
		return l + r
	}
	if n.kind == "-" {
		return l - r
	}
	if n.kind == "*" {
		return l * r
	}
	if r == 0 {
		fail "division by zero"
	}
	return l / r
}

fn evaluate(s str, vars map[str]int) !int {
	pr := parse_text(s)?
	return eval_node(pr.nodes, pr.root, vars)?
}

fn show(s str, vars map[str]int) {
	v := evaluate(s, vars) catch e {
		println("${s} -> error: ${e}")
		return
	}
	println("${s} = ${v}")
}

fn main() {
	x := make(map[str]int)
	x["x"] = 5
	show("2 + 3 * (x - 1)", x)
	show("-(x + 2) * 4", x)
	show("10 / (x - 5)", x)
}

fn run_err(s str, vars map[str]int) str {
	evaluate(s, vars) catch e {
		return e
	}
	return "no error"
}

test "precedence with variable" {
	x := make(map[str]int)
	x["x"] = 5
	assert evaluate("2 + 3 * (x - 1)", x)? == 14
}

test "precedence and associativity" {
	v := make(map[str]int)
	assert evaluate("2 + 3 * 4", v)? == 14
	assert evaluate("10 - 4 - 3", v)? == 3
	assert evaluate("8 / 2 / 2", v)? == 2
}

test "unary minus" {
	v := make(map[str]int)
	assert evaluate("-3 + 5", v)? == 2
	assert evaluate("-(2 + 3)", v)? == -5
	assert evaluate("2 * -3", v)? == -6
}

test "syntax error with position" {
	v := make(map[str]int)
	assert run_err("2 + * 3", v) == "syntax error at position 4: unexpected '*'"
	assert run_err("(1 + 2", v) == "syntax error at position 6: expected ')' but found end of input"
	assert run_err("1 $ 2", v) == "syntax error at position 2: unexpected '$'"
}

test "unknown variable" {
	v := make(map[str]int)
	assert run_err("q + 1", v) == "unknown variable: q"
}

test "division by zero" {
	v := make(map[str]int)
	assert run_err("4 / (2 - 2)", v) == "division by zero"
}

test "variables resolve" {
	v := make(map[str]int)
	v["a"] = 10
	v["b"] = 4
	assert evaluate("(a + b) / 2 - 7", v)? == 0
}
