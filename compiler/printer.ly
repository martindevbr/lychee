// Syntax tree back to canonical Lychee source. The rules are listed in docs/SELFHOST.md.
// Printing a tree and parsing the text again gives an equal tree.

import "ast.ly"

struct PxPr {
	buf []byte
	// indentation, in tabs, of the line being written
	ind int
}

fn px_print(u PxUnit) str {
	pr := PxPr{buf: make([]byte, 0), ind: 0}
	for it in u.items {
		px_lead(pr, it.lead)
		px_item_text(pr, it.k)
		px_trail(pr, it.trail)
		push(pr.buf, "\n")
	}
	px_lead(pr, u.tail)
	return str(pr.buf)
}

fn px_w(pr PxPr, s str) {
	push(pr.buf, s)
}

fn px_tabs(pr PxPr) {
	for k in 0..pr.ind { append(pr.buf, '\t') }
}

// Comment lines above a node; "" stands for a blank line.
fn px_lead(pr PxPr, lead []str) {
	for c in lead {
		if c != "" {
			px_tabs(pr)
			push(pr.buf, c)
		}
		push(pr.buf, "\n")
	}
}

fn px_trail(pr PxPr, c str) {
	if c != "" {
		push(pr.buf, " ")
		push(pr.buf, c)
	}
}

// ---- items ----

fn px_item_text(pr PxPr, k PxIk) {
	match k {
		ItFn(f) { px_func_text(pr, f) }
		ItStruct(name, fields, tail) {
			px_w(pr, "struct ${name} ")
			px_members(pr, fields, tail, true)
		}
		ItEnum(name, variants, tail) {
			px_w(pr, "enum ${name} ")
			px_members(pr, variants, tail, false)
		}
		ItImport(path) { px_w(pr, "import \"${path}\"") }
		ItConst(name, e) {
			px_w(pr, "const ${name} = ")
			px_expr_text(pr, e)
		}
		ItGlobal(name, t) { px_w(pr, "global ${name} ${px_type_text(t)}") }
		ItTest(name, body) {
			px_w(pr, "test \"${name}\" ")
			px_block_text(pr, body)
		}
	}
}

fn px_func_text(pr PxPr, f PxFunc) {
	if f.is_extern {
		px_w(pr, "extern \"${f.dll}\" ")
		if f.sym != "" { px_w(pr, "\"${f.sym}\" ") }
	}
	px_w(pr, "fn ${f.name}(")
	n := len(f.params)
	deeper := px_items_open(pr, f.params_lay)
	for k, prm in f.params {
		px_item_before(pr, f.params_lay, k)
		px_w(pr, "${prm.name} ${px_type_text(prm.ty)}")
		px_item_after(pr, f.params_lay, k, n)
	}
	px_items_end(pr, f.params_lay, deeper)
	push(pr.buf, ")")
	push(pr.buf, px_result_text(f.ret, f.fallible))
	if b := f.body {
		push(pr.buf, " ")
		px_block_text(pr, b)
	}
}

// Struct fields or enum variants, one per line.
fn px_members(pr PxPr, ms []PxMember, tail []str, fields bool) {
	if len(ms) == 0 && len(tail) == 0 {
		push(pr.buf, "{ }")
		return
	}
	push(pr.buf, "{\n")
	pr.ind += 1
	for m in ms {
		px_lead(pr, m.lead)
		px_tabs(pr)
		push(pr.buf, m.name)
		if fields {
			px_w(pr, " ${px_type_text(m.types[0])}")
		} else if len(m.types) > 0 {
			ts := make([]str, 0)
			for t in m.types { append(ts, px_type_text(t)) }
			px_w(pr, "(${join(ts, ", ")})")
		}
		px_trail(pr, m.trail)
		push(pr.buf, "\n")
	}
	px_lead(pr, tail)
	pr.ind -= 1
	px_tabs(pr)
	push(pr.buf, "}")
}

fn px_type_text(t PxType) str {
	match t {
		TyName(n) { return n }
		TyList(e) { return "[]${px_type_text(e)}" }
		TyOpt(e) { return "?${px_type_text(e)}" }
		TyMap(k, v) { return "map[${px_type_text(k)}]${px_type_text(v)}" }
		TyFn(ps, r, fallible) {
			ts := make([]str, 0)
			for t2 in ps { append(ts, px_type_text(t2)) }
			return "fn(${join(ts, ", ")})${px_result_text(r, fallible)}"
		}
		TyVoid { return "" }
	}
}

// The result after a parameter list: " int", " !int", " !" or "".
fn px_result_text(r PxType, fallible bool) str {
	if fallible { return " !${px_type_text(r)}" }
	if r == TyVoid { return "" }
	return " ${px_type_text(r)}"
}

// ---- bracketed items ----

// Items stay on the lines they were written on. When any item or the closing bracket
// starts a line, items on new lines are indented one level deeper, each item but the
// last is followed by a comma, and the last one too when the bracket starts a line.

// Returns whether the items are indented one level deeper.
fn px_items_open(pr PxPr, lay PxItems) bool {
	deeper := lay.close_nl || contains(lay.breaks, true)
	if deeper { pr.ind += 1 }
	return deeper
}

fn px_item_before(pr PxPr, lay PxItems, k int) {
	if lay.breaks[k] {
		push(pr.buf, "\n")
		px_lead(pr, lay.leads[k])
		px_tabs(pr)
	} else if k > 0 {
		push(pr.buf, " ")
	}
}

fn px_item_after(pr PxPr, lay PxItems, k int, n int) {
	if k < n - 1 || lay.close_nl { push(pr.buf, ",") }
	px_trail(pr, lay.trails[k])
}

fn px_items_end(pr PxPr, lay PxItems, deeper bool) {
	if lay.close_nl {
		push(pr.buf, "\n")
		px_lead(pr, lay.tail)
	}
	if deeper { pr.ind -= 1 }
	if lay.close_nl { px_tabs(pr) }
}

// ---- statements ----

// A block, starting at the current position; its closing brace goes on a line
// indented like the line that opened it.
fn px_block_text(pr PxPr, b PxBlock) {
	if b.inline {
		if len(b.stmts) == 0 {
			push(pr.buf, "{ }")
			return
		}
		push(pr.buf, "{ ")
		for k, s in b.stmts {
			if k > 0 { push(pr.buf, "; ") }
			px_stmt_text(pr, s.k)
		}
		push(pr.buf, " }")
		return
	}
	push(pr.buf, "{")
	px_trail(pr, b.open)
	push(pr.buf, "\n")
	pr.ind += 1
	for s in b.stmts {
		px_lead(pr, s.lead)
		px_tabs(pr)
		px_stmt_text(pr, s.k)
		px_trail(pr, s.trail)
		push(pr.buf, "\n")
	}
	px_lead(pr, b.tail)
	pr.ind -= 1
	px_tabs(pr)
	push(pr.buf, "}")
}

fn px_stmt_text(pr PxPr, k PxSk) {
	match k {
		StLet(name, t, e) {
			if ty := t {
				px_w(pr, "var ${name} ${px_type_text(ty)} = ")
			} else {
				px_w(pr, "${name} := ")
			}
			px_expr_text(pr, e)
		}
		StAssign(a, b) {
			px_expr_text(pr, a)
			push(pr.buf, " = ")
			px_expr_text(pr, b)
		}
		StOpAssign(op, a, b) {
			px_expr_text(pr, a)
			px_w(pr, " ${op}= ")
			px_expr_text(pr, b)
		}
		StExpr(e) { px_expr_text(pr, e) }
		StIf(bind, c, then, els) { px_if_text(pr, bind, c, then, els) }
		StWhile(c, body) {
			push(pr.buf, "while ")
			px_expr_text(pr, c)
			push(pr.buf, " ")
			px_block_text(pr, body)
		}
		StForRange(name, lo, hi, body) {
			px_w(pr, "for ${name} in ")
			px_expr_text(pr, lo)
			push(pr.buf, "..")
			px_expr_text(pr, hi)
			push(pr.buf, " ")
			px_block_text(pr, body)
		}
		StForEach(idx, name, coll, body) {
			push(pr.buf, "for ")
			if idx != "" { px_w(pr, "${idx}, ") }
			px_w(pr, "${name} in ")
			px_expr_text(pr, coll)
			push(pr.buf, " ")
			px_block_text(pr, body)
		}
		StMatch(subject, arms, tail) {
			push(pr.buf, "match ")
			px_expr_text(pr, subject)
			push(pr.buf, " {\n")
			pr.ind += 1
			for a in arms {
				px_lead(pr, a.lead)
				px_tabs(pr)
				if a.is_else {
					push(pr.buf, "else")
				} else {
					push(pr.buf, a.variant)
					if len(a.binds) > 0 { px_w(pr, "(${join(a.binds, ", ")})") }
				}
				push(pr.buf, " ")
				px_block_text(pr, a.body)
				px_trail(pr, a.trail)
				push(pr.buf, "\n")
			}
			px_lead(pr, tail)
			pr.ind -= 1
			px_tabs(pr)
			push(pr.buf, "}")
		}
		StReturn(v) {
			push(pr.buf, "return")
			if e := v {
				push(pr.buf, " ")
				px_expr_text(pr, e)
			}
		}
		StFail(e) {
			push(pr.buf, "fail ")
			px_expr_text(pr, e)
		}
		StBreak { push(pr.buf, "break") }
		StContinue { push(pr.buf, "continue") }
		StAssert(e) {
			push(pr.buf, "assert ")
			px_expr_text(pr, e)
		}
	}
}

fn px_if_text(pr PxPr, bind str, c PxExpr, then PxBlock, els PxElse) {
	push(pr.buf, "if ")
	if bind != "" { px_w(pr, "${bind} := ") }
	px_expr_text(pr, c)
	push(pr.buf, " ")
	px_block_text(pr, then)
	match els {
		ElNone { }
		ElBlock(b) {
			push(pr.buf, " else ")
			px_block_text(pr, b)
		}
		ElIf(s) {
			push(pr.buf, " else ")
			px_stmt_text(pr, s.k)
		}
	}
}

// ---- expressions ----

// Expressions keep the parentheses that were written, so the tree shape needs no
// precedence rules to print.
fn px_expr_text(pr PxPr, e PxExpr) {
	match e.k {
		ExInt(v, raw) { push(pr.buf, raw) }
		ExFloat(raw) { push(pr.buf, raw) }
		ExStr(parts) {
			push(pr.buf, "\"")
			for part in parts {
				match part {
					PtLit(raw) { push(pr.buf, raw) }
					PtCode(x, notes) {
						push(pr.buf, "\${")
						px_expr_text(pr, x)
						for k, c in notes {
							if k == 0 {
								push(pr.buf, " ")
							} else {
								push(pr.buf, "\n")
							}
							push(pr.buf, c)
						}
						push(pr.buf, "}")
					}
				}
			}
			push(pr.buf, "\"")
		}
		ExBool(b) {
			if b {
				push(pr.buf, "true")
			} else {
				push(pr.buf, "false")
			}
		}
		ExNone { push(pr.buf, "none") }
		ExIdent(n) { push(pr.buf, n) }
		ExCall(c) {
			if c.method {
				// A call through a function stored in a field: `x.f(a)`.
				px_expr_text(pr, c.args[0])
				px_w(pr, ".${c.name}(")
				rest := c.args[1..]
				lay := PxItems{breaks: c.lay.breaks[1..], leads: c.lay.leads[1..], trails: c.lay.trails[1..], tail: c.lay.tail, close_nl: c.lay.close_nl}
				px_list_text(pr, rest, lay)
			} else {
				px_w(pr, "${c.name}(")
				px_list_text(pr, c.args, c.lay)
			}
			push(pr.buf, ")")
		}
		ExField(x, name) {
			px_expr_text(pr, x)
			px_w(pr, ".${name}")
		}
		ExIndex(x, i) {
			px_expr_text(pr, x)
			push(pr.buf, "[")
			px_expr_text(pr, i)
			push(pr.buf, "]")
		}
		ExSlice(x, lo, hi) {
			px_expr_text(pr, x)
			push(pr.buf, "[")
			if l := lo { px_expr_text(pr, l) }
			push(pr.buf, "..")
			if h := hi { px_expr_text(pr, h) }
			push(pr.buf, "]")
		}
		ExStruct(name, fields, lay) {
			px_w(pr, "${name}{")
			n := len(fields)
			deeper := px_items_open(pr, lay)
			for k, f in fields {
				px_item_before(pr, lay, k)
				px_w(pr, "${f.name}: ")
				px_expr_text(pr, f.value)
				px_item_after(pr, lay, k, n)
			}
			px_items_end(pr, lay, deeper)
			push(pr.buf, "}")
		}
		ExList(items, lay) {
			push(pr.buf, "[")
			px_list_text(pr, items, lay)
			push(pr.buf, "]")
		}
		ExUnary(op, x) {
			push(pr.buf, op)
			// `- -x` must not become the `--` operator.
			if op == "-" {
				match x.k {
					ExUnary(op2, y) {
						if op2 == "-" { push(pr.buf, " ") }
					}
					else { }
				}
			}
			px_expr_text(pr, x)
		}
		ExBinary(op, a, b) {
			px_expr_text(pr, a)
			px_w(pr, " ${op} ")
			px_expr_text(pr, b)
		}
		ExTry(x) {
			px_expr_text(pr, x)
			push(pr.buf, "?")
		}
		ExOr(a, b) {
			px_expr_text(pr, a)
			push(pr.buf, " or ")
			px_expr_text(pr, b)
		}
		ExCatch(x, name, body) {
			px_expr_text(pr, x)
			px_w(pr, " catch ${name} ")
			px_block_text(pr, body)
		}
		ExMake(t, n) {
			px_w(pr, "make(${px_type_text(t)}")
			if x := n {
				push(pr.buf, ", ")
				px_expr_text(pr, x)
			}
			push(pr.buf, ")")
		}
		ExParen(x) {
			push(pr.buf, "(")
			px_expr_text(pr, x)
			push(pr.buf, ")")
		}
	}
}

// Arguments or list items, between brackets the caller writes.
fn px_list_text(pr PxPr, items []PxExpr, lay PxItems) {
	n := len(items)
	deeper := px_items_open(pr, lay)
	for k, x in items {
		px_item_before(pr, lay, k)
		px_expr_text(pr, x)
		px_item_after(pr, lay, k, n)
	}
	px_items_end(pr, lay, deeper)
}
