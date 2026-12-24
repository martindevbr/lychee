"""Random programs over lists of objects, with and without borrowed references.

    python tests/tools/fuzz_refs.py [--seed N] [--programs N] [--lychee PATH]

A local that receives values read from elements, fields and the payload of enums uses the
reference of the place they come from when nothing can change that place meanwhile, an
argument read from such a place is lent, and the last use of a local hands its reference on
(compiler/lower/borrow.lych). The programs here do take elements out, replace them, write fields, share
lists and hand values around, directly, through calls and through function values, and walk
chains and trees while they change them. They run as tests, where freed memory is overwritten
and lost objects are counted, and must print the same as a build with LYCHEE_OPT=borrow, in
which every local has its own reference.
"""
import argparse
import os
import random
import subprocess
import sys
import tempfile

import arm
import chip
import wasm

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LYCHEE = os.path.join(ROOT, "target", "release", "lychee.exe" if os.name == "nt" else "lychee")

HEAD = """struct N {
	v int
	name str
	kids []N
}
struct H {
	xs []N
	last ?N
	top N
}
// `id` and `low` never change after the literal; `up` does.
struct B {
	id N
	low ?B
	up ?B
}
enum E {
	Nil
	One(N)
	Two(E, N, E)
}
fn node(v int) N { return N{v: v, name: "n${v}", kids: []} }
fn nodes(n int, k int) []N {
	xs := make([]N, 0)
	for i in 0..n { append(xs, node(i * k + 1)) }
	return xs
}
fn show(xs []N) str {
	t := ""
	for x in xs { t = t + "${x.v}${x.name}/${len(x.kids)} " }
	return t
}
fn cut(xs []N) { if len(xs) > 1 { remove(xs, 0) } }
fn put(xs []N, v int) { if len(xs) > 0 { xs[v % len(xs)] = node(v) } }
fn grow(xs []N, x N) { if len(xs) < 12 { append(xs, x) } }
fn first(xs []N) N { return xs[0] }
fn pick(xs []N, i int) N {
	a := xs[i % len(xs)]
	b := xs[(i + 1) % len(xs)]
	if a.v > b.v { return a }
	return b
}
fn total(xs []N) int {
	t := 0
	for x in xs {
		t += x.v + len(x.name)
		for k in x.kids { t += k.v }
	}
	return t
}
fn each(xs []N, f fn(N) int) int {
	t := 0
	for x in xs { t += f(x) }
	return t
}
fn keep(xs []N) []N { return filter(xs, x => x.v % 2 == 1) }
// The value lent to these can lose the place it was read from before it is used.
fn usurp(x N, h H) str {
	h.top = node(x.v + 1)
	h.last = none
	return "${x.name}${x.v}"
}
fn gone(x N, xs []N) str {
	while len(xs) > 0 { remove(xs, 0) }
	return "${x.name}${x.v}"
}
fn shed(x B, b B) str {
	b.up = none
	return "${x.id.name}${depth(x)}"
}
fn call(f fn() int, x N) str {
	n := f()
	return "${x.name}${x.v + n}"
}
fn kick(h H) int {
	h.xs = nodes(3, 4)
	for x in h.xs { append(x.kids, node(x.v + 1)) }
	return 0
}
fn both(x N, t str) str { return x.name + t }
fn two(a N, b N) []N { return [a, b] }
fn wrap(n N) B { return B{id: n, low: none, up: none} }
fn over(n N, b B) B { return B{id: n, low: b, up: none} }
fn hang(b B, v int) int {
	b.up = wrap(node(v))
	return v
}
fn drop_up(b B) int {
	b.up = none
	return 1
}
fn depth(b B) int {
	t := 1
	if l := b.low { t += depth(l) }
	if u := b.up { t += 10 * depth(u) }
	return t
}
fn walk(b B) str {
	var cur ?B = b
	t := ""
	while cur != none {
		if c := cur {
			t = t + c.id.name
			if u := c.up { t = t + "^" + u.id.name }
			cur = c.low
		}
	}
	return t
}
fn strip(b ?B) str {
	t := ""
	while b != none {
		if c := b {
			u := c.up
			c.up = none
			if w := u { t = t + w.id.name }
			b = c.low
		}
	}
	return t
}
fn bottom(b B) B {
	while true {
		l := b.low
		if m := l { b = m } else { return b }
	}
	return b
}
fn tell(e E) str {
	match e {
		Nil { return "." }
		One(n) { return n.name }
		Two(l, n, r) { return "(" + tell(l) + n.name + tell(r) + ")" }
	}
}
fn turned(e E) E {
	match e {
		Two(l, n, r) { return Two(turned(r), n, turned(l)) }
		else { return e }
	}
}
fn left(e E) E {
	while true {
		match e {
			Two(l, n, r) { e = l }
			else { return e }
		}
	}
	return e
}
fn inner(e E, n N) N {
	match e {
		Nil { return n }
		One(m) { return m }
		Two(l, m, r) {
			if n.v % 2 == 0 { return inner(l, m) }
			return m
		}
	}
}
// Ways out of a branch that hand locals on.
fn pack(n N, b B) str {
	a := node(n.v + 7)
	c := over(n, b)
	if n.v % 2 == 0 { return walk(over(a, c)) }
	if n.v % 3 == 0 {
		d := B{id: a, low: c, up: none}
		return walk(d) + c.id.name
	}
	for x in [a, n] {
		if x.v % 5 == 0 { return walk(wrap(x)) }
	}
	return a.name + walk(c)
}
fn maybe(n N) !N {
	if n.v % 3 == 0 { fail "no " + n.name }
	return n
}
"""


def sizes():
    """Structs, enums, lists and function literals of every size around those of the heap's
    blocks. The last field of a struct can fail, which leaves an object half made."""
    kinds = [("int", "n.v + {i}"), ("N", "n"), ("str", 'n.name + "{i}"'), ("[]int", "[n.v, {i}]"), ("?N", "none")]
    o = []
    for k in range(1, 18):
        fs = [kinds[(i * 2 + k) % 5] for i in range(k)]
        o.append(f"struct W{k} {{\n" + "".join(f"\tf{i} {t}\n" for i, (t, _) in enumerate(fs)) + "\tend N\n}")
        lit = ", ".join(f"f{i}: " + v.replace("{i}", str(i)) for i, (_, v) in enumerate(fs))
        o.append(f"fn wide{k}(n N) !W{k} {{ return W{k}{{{lit}, end: maybe(n)?}} }}")
        o.append(f"enum V{k} {{\n\tP{k}({', '.join(t for t, _ in fs)})\n\tQ{k}\n}}")
        ints = ", ".join(str(i * 3 + 1) for i in range(k))
        caught = "\n".join(f"\tc{i} := n.v + {i}" for i in range(k))
        o.append(f"""fn size{k}(n N) str {{
	w := opt{k}(n)
	t := "${{w}}"
	v := P{k}({", ".join(v.replace("{i}", str(i)) for i, (_, v) in enumerate(fs))})
	u := "${{v}}"
	xs := [{ints}]
	ys := [{", ".join(["n"] * k)}]
	zs := make([]int, {k})
	bs := bytes(repeat("x", {k * 2 - 1}))
	for i in 0..{k + 3} {{
		append(xs, i)
		append(ys, node(i))
		append(zs, i)
		append(bs, 'y')
	}}
{caught}
	f := () => {" + ".join(f"c{i}" for i in range(k))}
	// Both compilers of a comparison share the heap, so what it must hold is checked here.
	fresh := {k}
	for i in 0..{k} {{
		if zs[i] == 0 {{ fresh -= 1 }}
	}}
	if t != "${{w}}" || u != "${{v}}" || fresh != 0 || xs[..{k}] != [{ints}] || len(ys) != {2 * k + 3} || ys[{2 * k + 2}].v != {k + 2} ||
		str(bs) != repeat("x", {k * 2 - 1}) + repeat("y", {k + 3}) || f() != {k} * n.v + {k * (k - 1) // 2} {{ println("BROKEN BLOCK {k}") }}
	return "${{t}} ${{v}} ${{xs}} ${{total(ys)}} ${{zs}} ${{str(bs)}} ${{f()}}"
}}
fn opt{k}(n N) ?W{k} {{ return wide{k}(n) catch e {{ return none }} }}""")
    return "\n".join(o) + "\n"


class Gen:
    def __init__(self, r):
        self.r, self.k = r, 0
        self.bs, self.es, self.own = ["p1", "p2"], ["q1"], ["p1"]
        # A local that a literal captures cannot be assigned to: h is one or the other.
        self.captures = r.random() < 0.5

    def lst(self):
        return self.r.choice(["a", "a", "b", "h.xs"])

    def new(self, p):
        self.k += 1
        return f"{p}{self.k}"

    def value(self, ns):
        """An expression of type N read from somewhere."""
        r = self.r
        n, b, e = r.choice(ns), r.choice(self.bs), r.choice(self.es)
        if r.randrange(6) == 0:
            return self.chosen(ns, n, b, e)
        return r.choice([n, n, "h.top", f"{b}.id", f"bottom({b}).id", f"inner({e}, {n})", f"node({r.randrange(60)})", f"(h.last or {n})", f"(maybe({n}) or {b}.id)", f"two({n}, h.top)[{r.randrange(2)}]"])

    def chosen(self, ns, n, b, e):
        """An `if` or `match` as a value, whose branches declare, change and hand on."""
        r, v, w = self.r, self.new("k"), self.new("k")
        x, y = self.value(ns), self.value(ns)
        first = r.choice([x, f"{v} := {x}; {v}", f"h.top = {x}; {n}", f"p1 = wrap({x}); {n}", f"{b}.up = none; {x}", f"{v} := {x}; if {v}.v % 2 == 0 {{ {v} }} else {{ {n} }}"])
        return r.choice([f"(if {n}.v % 3 != 0 {{ {first} }} else {{ {y} }})", f"(if {n}.v % 3 != 0 {{ {first} }} else if len(h.xs) > 2 {{ {n} }} else {{ {y} }})",
                         f"(if {w} := {b}.up {{ {r.choice([f'{w}.id', f'h.top = {w}.id; {n}', first])} }} else {{ {y} }})",
                         f"(match {e} {{ One({w}) {{ {w} }} Two(_, {w}, _) {{ {r.choice([w, first])} }} Nil {{ {y} }} }})"])

    def more(self, ns, ind, out):
        """A statement about fields, chains, enums and last uses."""
        r, t = self.r, "\t" * ind
        n, l, b, e = r.choice(ns), self.lst(), r.choice(self.bs), r.choice(self.es)
        k = r.randrange(38)
        if k < 2:
            v = self.new("n")
            out.append(f"{t}{v} := {self.value(ns)}")
            ns.append(v)
        elif k == 2:
            v = self.new("b")
            out.append(f"{t}{v} := {r.choice([f'wrap({self.value(ns)})', f'over({self.value(ns)}, {b})', f'bottom({b})', b, f'({b}.up or {b})', f'({b}.low or wrap({n}))', f'B{{id: {n}, low: {b}, up: none}}'])}")
            self.bs.append(v)
        elif k == 3:
            v = self.new("e")
            out.append(f"{t}{v} := {r.choice([f'One({self.value(ns)})', f'Two({e}, {self.value(ns)}, {r.choice(self.es)})', f'turned({e})', f'left({e})', e])}")
            self.es.append(v)
        elif k == 4:
            out.append(f"{t}h.top = {self.value(ns)}")
        elif k == 5:
            out.append(f"{t}{b}.up = {r.choice(['none', f'wrap({self.value(ns)})', f'{b}.low'])}")
        elif k == 6:
            out.append(f"{t}println(usurp({r.choice(['h.top', 'h.top', n, f'{b}.id'])}, h))")
        elif k == 7:
            out.append(f"{t}if len({l}) > 0 {{ println(gone({l}[{r.randrange(5)} % len({l})], {r.choice([l, 'a', 'b'])})) }}")
        elif k == 8:
            c = r.choice(self.bs)
            u = self.new("u")
            out.append(f"{t}if {u} := {b}.{r.choice(['up', 'up', 'low'])} {{")
            out.append(f"{t}\tprintln({r.choice([f'shed({u}, {c})', f'both({u}.id, {chr(34)}${{drop_up({c})}}{chr(34)})', f'walk({u})', f'hang({c}, 3)'])}, {u}.id.name)")
            self.bs.append(u)
            if ind < 4:
                self.stmts(ns, [], ind + 1, out)
            self.bs.remove(u)
            out.append(f"{t}\tprintln({u}.id.v)\n{t}}}")
        elif k == 9:
            out.append(f"{t}println(walk({b}), depth({b}))")
        elif k == 10:
            out.append(f"{t}println(strip({b}))")
        elif k == 11:
            x, y, z = self.new("l"), self.new("m"), self.new("r")
            out.append(f"{t}match {r.choice([e, e, f'turned({e})', f'left({e})'])} {{\n{t}\tTwo({x}, {y}, {z}) {{")
            self.es += [x, z]
            if ind < 4:
                self.stmts(ns + [y], [], ind + 1, out)
            self.es.remove(x)
            self.es.remove(z)
            out.append(f"{t}\t\tprintln(tell({x}), {y}.name)\n{t}\t}}")
            out.append(f"{t}\tOne({y}) {{\n{t}\t\tappend({l}, {y})\n{t}\t}}\n{t}\tNil {{ }}\n{t}}}")
        elif k == 12:
            out.append(f"{t}println(tell({e}), tell(turned({e})))")
        elif k == 13:
            # A last use, straight, in a branch, and in a condition that may not be reached.
            v = self.new("n")
            out.append(f"{t}{v} := {self.value(ns)}")
            out.append(t + r.choice([f"append({l}, {v})", f"h.top = {v}", f"if len({l}) % 2 == 0 {{ append({l}, {v}) }}", f"if {n}.v > 20 && len(two({v}, {v})) == 2 {{ println(1) }}",
                                     f"println(len(two({n}, h.last or {v})))", f"h.last = {v}", f"for q in 0..2 {{ append({l}, {v}) }}"]))
        elif k == 14:
            v = self.new("i")
            out.append(f"{t}{v} := 0\n{t}while {v} < 3 {{\n{t}\tk{v} := {self.value(ns)}\n{t}\tappend({l}, k{v})\n{t}\t{v} += 1\n{t}}}")
        elif k == 15:
            v = self.new("c")
            out.append(f"{t}{v} := {b}.{r.choice(['up', 'low'])}")
            out.append(f"{t}{r.choice([f'{b}.up = none', f'hang({b}, 5)', f'h.top = {n}'])}")
            out.append(f"{t}if x{v} := {v} {{ println(x{v}.id.name, walk(x{v})) }}")
        elif k == 16:
            # A literal copies what it uses, and p1 is assigned to.
            b = b if b != "p1" else "p2"
            out.append(f"{t}println(call(() => {r.choice([f'drop_up({b})', f'hang({b}, 4)', *([f'len(usurp({n}, h))', f'len(gone({n}, h.xs))'] if self.captures else [])])}, {r.choice(['h.top', f'{b}.id', n])}))")
        elif k == 17:
            v = self.new("d")
            out.append(f"{t}{v} := maybe({self.value(ns)}) catch err {{\n{t}\tprintln(err)\n{t}\t{r.choice([n, 'h.top', f'{b}.id'])}\n{t}}}")
            ns.append(v)
        elif k == 18:
            v = self.new("t")
            out.append(f"{t}var {v} ?B = {b}\n{t}while {v} != none {{\n{t}\tif y{v} := {v} {{\n{t}\t\t{r.choice([f'drop_up(y{v})', f'hang({b}, 6)', f'println(y{v}.id.name)', f'h.top = y{v}.id'])}\n{t}\t\t{v} = y{v}.{r.choice(['low', 'low', 'up'])}\n{t}\t\tprintln(y{v}.id.v)\n{t}\t}}\n{t}}}")
        elif k == 19:
            v = self.new("g")
            out.append(f"{t}{v} := {r.choice([f'{b}.id.name', 'h.top.name', f'{n}.name'])}\n{t}{r.choice([f'h.top = node(3)', f'{n}.name = {chr(34)}z{chr(34)}', f'{b}.up = none'])}\n{t}println({v})")
        elif k == 20:
            v = self.new("j")
            out.append(f"{t}for {v} in h.top.kids {{\n{t}\t{r.choice(['h.top = node(9)', f'println(usurp({v}, h))', f'append({l}, {v})', f'{n}.v += 1'])}\n{t}\tprintln({v}.name)\n{t}}}")
        elif k == 21:
            out.append(f"{t}if {n}.v % 5 == 2 {{\n{t}\tprintln(show(two({n}, {self.value(ns)})))\n{t}\treturn\n{t}}}")
        elif k == 22:
            out.append(f"{t}println({r.choice([f'pack({n}, {b})', f'pack({self.value(ns)}, {b})'])})")
        elif k == 23:
            out.append(f"{t}{b} = {r.choice([f'over({n}, {b})', f'bottom({b})', f'wrap(h.top)', r.choice(self.bs)])}" if b in self.own else f"{t}println(depth({b}))")
        elif k == 24:
            v = self.new("a")
            out.append(f"{t}{v} := {n}\n{t}{v} = {self.value(ns)}\n{t}println({v}.name)\n{t}{v} = {self.value(ns)}\n{t}append({l}, {v})")
        elif k in (35, 36):
            out.append(f"{t}println(size{r.randrange(1, 18)}({self.value(ns)}))")
        elif k == 28:
            # The local that keeps a value alive is used for the last time before the value is.
            v, w, x = self.new("o"), self.new("w"), self.new("x")
            out.append(f"{t}{v} := over(node({r.randrange(50)}), {b})\n{t}{w} := {v}.id\n{t}{x} := {v}\n{t}{x} = wrap({n})\n{t}println({w}.name, {x}.id.name)")
        elif k == 29:
            v = self.new("o")
            # The first use gives it to a value that is gone before the second one.
            out.append(f"{t}{v} := {r.choice([self.value(ns), 'node(33)'])}\n{t}println({r.choice([f'show([{v}, {v}])', f'walk(B{{id: {v}, low: none, up: none}}) + {v}.name'])})")
        elif k == 30:
            # Evaluating the index replaces the list being read.
            v = self.new("j")
            out.append(f"{t}if len(h.xs) > 0 {{\n{t}\tfor {v} in h.xs[kick(h)].kids {{ println({v}.name) }}\n{t}}}")
        elif k == 31:
            v = self.new("u")
            out.append(f"{t}if {v} := {b}.up {{\n{t}\t{v} = wrap({n})\n{t}\tprintln(walk({v}))\n{t}}}\n{t}println(walk({b}))")
        elif k in (32, 33, 34):
            # A list that nothing else can reach gives up an element that is still in use.
            v, w = self.new("z"), self.new("y")
            use = r.choice([f"{w} := {v}[0]\n{t}remove({v}, 0)\n{t}println({w}.name)",
                            f"for {w} in {v} {{\n{t}\tremove({v}, 0)\n{t}\tprintln({w}.name)\n{t}}}",
                            f"for {w} in {v}[0].kids {{\n{t}\tremove({v}, 0)\n{t}\tprintln({w}.name)\n{t}\tbreak\n{t}}}"])
            out.append(f"{t}{v} := make([]N, 0)\n{t}append({v}, node(8))\n{t}append({v}[0].kids, node(4))\n{t}append({v}, node(9))\n{t}{use}")
        elif k == 27:
            # A value from an inner block outlives the local that had it there.
            v, w = self.new("o"), self.new("w")
            if r.random() < 0.5:
                out.append(f"{t}{v} := {b}\n{t}if len({l}) % 3 != 1 {{\n{t}\t{w} := over({n}, {b})\n{t}\t{v} = {w}\n{t}}}\n{t}println(walk({v}))")
            else:
                out.append(f"{t}{v} := {n}\n{t}for q in 0..2 {{\n{t}\t{w} := node(q + 5)\n{t}\t{v} = {w}\n{t}\tprintln({w}.name)\n{t}}}\n{t}println({v}.name)")
        elif k == 25:
            out.append(f"{t}println(both({self.value(ns)}, usurp({self.value(ns)}, h)))")
        else:
            out.append(f"{t}append(h.top.kids, node({r.randrange(9)}))\n{t}if len(h.top.kids) > 0 {{ println(usurp(h.top.kids[0], h)) }}")

    def stmts(self, ns, ss, ind, out):
        r, t = self.r, "\t" * ind
        ns, ss = list(ns), list(ss)
        bs, es = list(self.bs), list(self.es)
        self.body(ns, ss, ind, out)
        self.bs, self.es = bs, es

    def body(self, ns, ss, ind, out):
        r, t = self.r, "\t" * ind
        for _ in range(r.randrange(2, 6)):
            if len(out) > 250:
                return
            if r.random() < 0.5:
                self.more(ns, ind, out)
                continue
            k, l, n = r.randrange(24), self.lst(), r.choice(ns)
            if k == 0:
                out.append(f"{t}cut({l})")
            elif k == 1:
                out.append(f"{t}put({l}, {r.randrange(9)})")
            elif k == 2:
                out.append(f"{t}if len({l}) > 0 {{ {l}[{r.randrange(4)} % len({l})] = {n} }}")
            elif k == 3:
                out.append(f"{t}{r.choice([f'grow({l}, {n})', f'grow({l}, {n})', f'if len({l}) < 9 {{ append({l}, {self.lst()}...) }}', f'append({l}, keep(b)[..min(1, len(b))]...)'])}")
            elif k == 4:
                out.append(f"{t}{r.choice(['a = b', 'b = a', 'h.xs = a', 'a = h.xs', 'a = keep(b)', 'b = nodes(4, 3)', f'a = a[..]', 'h.xs = b' if self.captures else f'h = H{{xs: b, last: none, top: {n}}}', 'sort_by(a, x => 0 - x.v)'])}")
            elif k == 5:
                v = self.new("n")
                out.append(f"{t}{v} := {r.choice([f'node({r.randrange(50)})', n, f'pick(nodes(3, 2), {r.randrange(5)})'])}")
                ns.append(v)
            elif k < 9:
                v = self.new("n")
                out.append(f"{t}if len({l}) == 0 {{ append({l}, node(7)) }}")
                out.append(f"{t}{v} := {r.choice([f'{l}[{r.randrange(6)} % len({l})]', f'{l}[len({l}) - 1]', f'first({l})', f'pick({l}, {r.randrange(6)})'])}")
                ns.append(v)
            elif k < 12 and ind < 4:
                v = self.new("x")
                out.append(f"{t}for {v} in {r.choice([l, l, l, f'keep({l})', f'{n}.kids', f'{l}[..]'])} {{")
                out.append(f"{t}\tcount += 1\n{t}\tif count > 400 {{ return }}")
                self.stmts(ns + [v], ss, ind + 1, out)
                if r.random() < 0.3:
                    out.append(f"{t}\tif {v}.v % 3 == 1 {{ {r.choice(['break', 'continue', 'return'])} }}")
                out.append(f"{t}}}")
            elif k == 12:
                out.append(f"{t}h.last = {n}")
            elif k == 13:
                out.append(f"{t}if z := h.last {{ println(z.name, z.v) }}")
            elif k == 14:
                out.append(f"{t}{n}.v += {r.randrange(1, 4)}")
            elif k == 15:
                out.append(f"{t}if len({n}.kids) < 3 {{ append({n}.kids, node({r.randrange(9)})) }}")
            elif k == 16:
                v = self.new("s")
                out.append(f"{t}{v} := {n}.name")
                ss.append(v)
            elif k == 17:
                out.append(f"{t}{n}.name = {n}.name + \"!\"")
            elif k == 18:
                out.append(f"{t}println(each({l}, x => x.v + {n}.v), total({l}))")
            elif k == 19:
                v = self.new("w")
                out.append(f"{t}for {v} in split({n}.name + \",x\", \",\") {{ println({v}, len({v})) }}")
            elif k == 20:
                out.append(f"{t}if len({l}) > 2 {{ {l} = remove({l}, {r.randrange(3)}) }}")
            elif ss and k == 21:
                out.append(f"{t}println({r.choice(ss)})")
            else:
                out.append(f"{t}println({n}.name, {n}.v, len({n}.kids))")


def program(r, n):
    src = [HEAD, sizes()]
    for i in range(n):
        g, out = Gen(r), []
        g.stmts(["seed"], [], 1, out)
        g.stmts(["seed"], [], 1, out)
        src.append(f"fn case{i}(a0 []N, b0 []N) {{\n\ta := a0\n\tb := b0\n\th := H{{xs: nodes(3, 5), last: none, top: node(40)}}\n\tseed := node(100)\n\tp1 := over(node(61), over(node(62), wrap(node(63))))\n\tp2 := wrap(seed)\n\tq1 := Two(One(node(71)), node(72), Two(Nil, seed, One(node(73))))\n\tcount := 0\n" + "\n".join(out) +
                   "\n\tprintln(show(a), show(b), show(h.xs), count)\n}\n")
        src.append(f'test "case {i}" {{\n\tprintln("case {i}")\n\txs := nodes({r.randrange(1, 6)}, 2)\n\tcase{i}(xs, nodes(3, 1))\n\tprintln(show(xs))\n\tcase{i}(xs, xs)\n\tprintln(show(xs))\n}}\n')
    return "\n".join(src)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=random.randrange(1 << 30))
    ap.add_argument("--programs", type=int, default=100)
    ap.add_argument("--lychee", default=LYCHEE, help="path of the compiler")
    ap.add_argument("--wasm", action="store_true", help="native against WebAssembly in node")
    ap.add_argument("--chip", action="store_true", help="native against a chip in the simulator: CHIP_TARGET, else the ESP32-C3")
    ap.add_argument("--board", action="store_true", help="native against a real ESP32-S3 (board.py), for few cases")
    ap.add_argument("--arm", action="store_true", help="native against Linux on ARM64, on the processor or in the simulator")
    a = ap.parse_args()
    if a.board:
        a.chip = True
        chip.on_board()
    print("seed", a.seed, flush=True)
    r = random.Random(a.seed)
    lines = 0
    with tempfile.TemporaryDirectory() as d:
        for _ in range(a.programs):
            src = program(r, 12)
            path = os.path.join(d, "p.lych")
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(src)
            got = [subprocess.run([a.lychee, "test", path], capture_output=True, text=True, errors="replace", timeout=60, env={**os.environ, "LYCHEE_OPT": o}) for o in ([""] if a.wasm or a.chip or a.arm else ["", "borrow"])]
            if a.arm:
                got.append(arm.result(path, test=True))
            if a.chip:
                got.append(chip.result(path, test=True))
            if a.wasm:
                got.append(wasm.result(path, os.path.join(d, "p.wasm"), test=True))
            if " E0" in got[1].stderr:
                print(got[1].stderr[:1200])
                sys.exit("the generator wrote a program that does not compile")
            same = (got[0].returncode, got[0].stdout, got[0].stderr) == (got[1].returncode, got[1].stdout, got[1].stderr)
            if not same or got[1].returncode or "leaked" in got[0].stdout or "BROKEN" in got[0].stdout:
                keep = os.path.join(ROOT, "target", "fuzz_refs_fail.lych")
                with open(keep, "w", encoding="utf-8", newline="\n") as f:
                    f.write(src)
                for x, y in zip(got[0].stdout.splitlines(), got[1].stdout.splitlines()):
                    if x != y:
                        print("native:  " if a.wasm else "borrowed:", ascii(x[:300]), "\nwasm:     " if a.wasm else "\nowned:   ", ascii(y[:300]))
                        break
                print(got[0].stdout[-200:], got[0].stderr[-300:])
                sys.exit(f"{'DIFFERENT' if not same else 'BOTH FAIL'}, exit codes {got[0].returncode} and {got[1].returncode}, program in {keep}")
            lines += got[0].stdout.count("\n")
    print(f"{a.programs} programs, {lines} lines: the same {'native and as WebAssembly' if a.wasm else 'native and on ARM64' if a.arm else 'native and on the chip' if a.chip else 'with and without borrowing'}, nothing lost or used after it was freed")


if __name__ == "__main__":
    main()
