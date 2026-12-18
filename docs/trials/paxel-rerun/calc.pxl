// Arithmetic expression evaluator: tokenizer, recursive descent parser, evaluator

struct Tok {
	kind str
	text str
	num int
	pos int
}

struct Parser {
	toks []Tok
	at int
}

enum Expr {
	Num(int)
	Var(str)
	Neg([]Expr)
	Bin(str, []Expr)
}

fn is_digit(c int) bool {
	return c >= '0' && c <= '9'
}

fn is_letter(c int) bool {
	return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_'
}

fn tokenize(s str) ![]Tok {
	toks := make([]Tok, 0)
	i := 0
	while i < len(s) {
		c := int(s[i])
		if c == ' ' || c == '\t' {
			i += 1
		} else if is_digit(c) {
			start := i
			n := 0
			while i < len(s) && is_digit(int(s[i])) {
				n = n * 10 + int(s[i]) - '0'
				i += 1
			}
			toks = append(toks, Tok{kind: "num", text: s[start..i], num: n, pos: start})
		} else if is_letter(c) {
			start := i
			while i < len(s) && (is_letter(int(s[i])) || is_digit(int(s[i]))) {
				i += 1
			}
			toks = append(toks, Tok{kind: "id", text: s[start..i], num: 0, pos: start})
		} else if c == '+' || c == '-' || c == '*' || c == '/' || c == '(' || c == ')' {
			kind := "op"
			if c == '(' { kind = "(" }
			if c == ')' { kind = ")" }
			toks = append(toks, Tok{kind: kind, text: s[i..i+1], num: 0, pos: i})
			i += 1
		} else {
			fail "unexpected character '${s[i..i+1]}' at position ${i}"
		}
	}
	toks = append(toks, Tok{kind: "end", text: "", num: 0, pos: len(s)})
	return toks
}

fn describe(t Tok) str {
	if t.kind == "end" { return "end of input" }
	return "'${t.text}'"
}

fn is_op(p Parser, op str) bool {
	t := p.toks[p.at]
	return t.kind == "op" && t.text == op
}

fn parse_expr(p Parser) !Expr {
	left := parse_term(p)?
	while is_op(p, "+") || is_op(p, "-") {
		op := p.toks[p.at].text
		p.at += 1
		right := parse_term(p)?
		left = Bin(op, [left, right])
	}
	return left
}

fn parse_term(p Parser) !Expr {
	left := parse_unary(p)?
	while is_op(p, "*") || is_op(p, "/") {
		op := p.toks[p.at].text
		p.at += 1
		right := parse_unary(p)?
		left = Bin(op, [left, right])
	}
	return left
}

fn parse_unary(p Parser) !Expr {
	if is_op(p, "-") {
		p.at += 1
		inner := parse_unary(p)?
		return Neg([inner])
	}
	return parse_primary(p)?
}

fn parse_primary(p Parser) !Expr {
	t := p.toks[p.at]
	if t.kind == "num" {
		p.at += 1
		return Num(t.num)
	}
	if t.kind == "id" {
		p.at += 1
		return Var(t.text)
	}
	if t.kind == "(" {
		p.at += 1
		inner := parse_expr(p)?
		close := p.toks[p.at]
		if close.kind != ")" {
			fail "syntax error at position ${close.pos}: expected ')' but found ${describe(close)}"
		}
		p.at += 1
		return inner
	}
	fail "syntax error at position ${t.pos}: expected a number, a name or '(' but found ${describe(t)}"
}

fn parse(s str) !Expr {
	toks := tokenize(s)?
	p := Parser{toks: toks, at: 0}
	tree := parse_expr(p)?
	t := p.toks[p.at]
	if t.kind != "end" {
		fail "syntax error at position ${t.pos}: unexpected ${describe(t)}"
	}
	return tree
}

fn eval(e Expr, vars map[str]int) !int {
	match e {
		Num(n) {
			return n
		}
		Var(name) {
			if !has(vars, name) { fail "unknown variable ${name}" }
			return vars[name]
		}
		Neg(xs) {
			v := eval(xs[0], vars)?
			return 0 - v
		}
		Bin(op, xs) {
			a := eval(xs[0], vars)?
			b := eval(xs[1], vars)?
			if op == "+" { return a + b }
			if op == "-" { return a - b }
			if op == "*" { return a * b }
			if b == 0 { fail "division by zero" }
			return a / b
		}
	}
	return 0
}

fn evaluate(s str, vars map[str]int) !int {
	tree := parse(s)?
	return eval(tree, vars)?
}

fn show(s str, vars map[str]int) {
	v := evaluate(s, vars) catch e {
		println("${s} => error: ${e}")
		return
	}
	println("${s} => ${v}")
}

fn main() {
	vars := make(map[str]int)
	vars["x"] = 5
	show("2 + 3 * (x - 1)", vars)
	show("-x * 2 + 10 / 3", vars)
	show("x * x - 7 / (x - 5)", vars)
}

test "precedence with variable" {
	vars := make(map[str]int)
	vars["x"] = 5
	v := evaluate("2 + 3 * (x - 1)", vars)?
	assert v == 14
}

test "left associative" {
	vars := make(map[str]int)
	assert evaluate("10 - 3 - 2", vars)? == 5
	assert evaluate("8 / 2 / 2", vars)? == 2
}

test "unary minus" {
	vars := make(map[str]int)
	assert evaluate("-3 * -2", vars)? == 6
	assert evaluate("- (2 + 3)", vars)? == -5
	assert evaluate("4 - -1", vars)? == 5
}

test "syntax error with position" {
	vars := make(map[str]int)
	msg := ""
	evaluate("2 + * 3", vars) catch e { msg = e }
	assert msg == "syntax error at position 4: expected a number, a name or '(' but found '*'"
}

test "missing closing paren" {
	vars := make(map[str]int)
	msg := ""
	evaluate("(1 + 2", vars) catch e { msg = e }
	assert msg == "syntax error at position 6: expected ')' but found end of input"
}

test "trailing tokens" {
	vars := make(map[str]int)
	msg := ""
	evaluate("2 3", vars) catch e { msg = e }
	assert msg == "syntax error at position 2: unexpected '3'"
}

test "unknown variable" {
	vars := make(map[str]int)
	vars["x"] = 1
	msg := ""
	evaluate("y + x", vars) catch e { msg = e }
	assert msg == "unknown variable y"
}

test "division by zero" {
	vars := make(map[str]int)
	vars["x"] = 5
	msg := ""
	evaluate("4 / (x - 5)", vars) catch e { msg = e }
	assert msg == "division by zero"
}

test "unexpected character" {
	vars := make(map[str]int)
	msg := ""
	evaluate("2 $ 3", vars) catch e { msg = e }
	assert msg == "unexpected character '$' at position 2"
}
