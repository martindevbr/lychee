"""Random types and random graphs of them: what is in use stays as it was, and nothing is left.

    python tests/tools/fuzz_cycle_graphs.py [--programs N] [--seed N] [--iters N] [--check]
                                            [--steps small|whole|own] [--jobs N] [--lychee PATH] [--keep DIR]

Each program has 2 to 5 structs whose fields hold each other in optionals, lists, lists of lists, maps,
enum values, function literals, Deque, Heap and generic structs, of all sizes, some with more than 63
fields. Functions that call each other build, change and drop such graphs, with garbage made in the
middle: while a list is sorted or gone through, between the parts of an expression, while only a
value that is on its way holds something, before a `fail`. Every object has a number and a sum. A
model of numbers says what each field must hold. All that can be reached is compared with it from
time to time, and in the end no object may be left. The same runs in three threads at once. Values of
an enum with ten variants, which can be part of no cycle, take the blocks of objects that were freed.

--steps small (the usual) builds with a copy of std/ in which the search does one or a few references
at every place where memory is asked for, with pauses, and with looks at a few objects in between.
whole does a search in one go at many of these places, which is what --check needs (the checking mode of
the interpreter, on Linux). own leaves the library as it is.
"""
import argparse
import concurrent.futures
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile

import children

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


class Graphs:
    def __init__(s, seed, iters=400, depth=3):
        s.r = random.Random(seed); s.seed = seed; s.iters = iters; s.depth = depth
        s.o = []; s.nt = s.r.randint(2, 5)
        s.fields = []          # per type: [(what holds it, type)]
        kinds = ["opt", "list", "optlist", "mapint", "mapstr", "lists", "maplist", "clos", "enum", "deque", "heap", "closlist", "generic", "liststr"]
        s.r.shuffle(kinds); use = kinds[:s.r.randint(3, 9)]
        if "opt" not in use and s.r.random() < .7: use.append("opt")
        for t in range(s.nt):
            s.fields.append([(s.r.choice(use), s.r.randrange(s.nt)) for _ in range(s.r.randint(1, 4))])
        s.pads = [s.r.choice([0, 0, 1, 2, 3, 5, 9, 30, 50, 70, 130]) for _ in range(s.nt)]
    def w(s, t): s.o.append(t)
    def ty(s, k, j):
        T = "T%d" % j
        return {"opt": "?"+T, "list": "[]"+T, "optlist": "[]?"+T, "mapint": "map[int]"+T, "mapstr": "map[str]"+T, "lists": "[][]"+T,
                "maplist": "map[str][]"+T, "clos": "?fn(int) "+T, "enum": "E%d" % j, "deque": "Deque[%s]" % T, "heap": "Heap[int, %s]" % T,
                "closlist": "[]fn(int) "+T, "generic": "?Pair[int, %s]" % T, "liststr": "?Pair[str, []%s]" % T}[k]
    def types(s):
        w = s.w
        w('import "std/deque"\nimport "std/heap"\nimport "std/big"\n')
        w("struct Pair[A, B] { a A  b B }")
        # Values that cannot be part of a cycle, of many sizes and variants: they take the blocks of freed ones.
        w("enum Dull { D0, D1(int), D2(str), D3(int, int), D4(int, int, int), D5(int, int, int, int), D6([]int), D7(str, int, str), D8(Flat), D9(int, int, int, int, int, int) }")
        w("struct Flat { a int  b str  c []str  d ?str  e float }")
        for t in range(s.nt):
            f = "".join("  f%d %s" % (i, s.ty(k, j)) for i, (k, j) in enumerate(s.fields[t]))
            w("struct T%d { id int  chk int%s%s }" % (t, "".join("  p%d int" % i for i in range(s.pads[t])), f))
            w("enum E%d { E%da, E%db(int), E%dc(T%d), E%dd(int, T%d, T%d), E%de([]T%d), E%df(int, int, int, ?T%d) }" % (t, t, t, t, t, t, t, t, t, t, t, t))
        w("struct Work { " + "  ".join("s%d []T%d" % (t, t) for t in range(s.nt)) + "  seen map[int]bool }")
        w('''struct W { next int  r int  sh map[int][]int  dull []Dull  sum int }
fn rnd(w W, n int) int {
	w.r = (w.r * 1103515245 + 12345) & 0xFFFFFFFF
	return ((w.r >> 8) & 0xFFFFFF) % n
}
fn sh(w W, id int, f int) []int {
	k := id * 8 + f
	if !has(w.sh, k) { w.sh[k] = [] }
	return w.sh[k]
}
fn put(w W, id int, f int, l []int) { w.sh[id * 8 + f] = l }
fn bad(t str, a int, b int) {
	println("BAD ${t} ${a} ${b}")
	exit(7)
}
fn same(w W, t str, id int, f int, got []int) {
	l := sh(w, id, f)
	if len(l) != len(got) { bad("${t} length of field ${f}", len(l), len(got)) }
	for i, x in l { if x != got[i] { bad("${t} field ${f} place ${i}", x, got[i]) } }
}
fn dull(w W) {
	k := rnd(w, 12)
	x := w.r
	d := D0
	if k == 1 { d = D1(x) }
	if k == 2 { d = D2("t${x}") }
	if k == 3 { d = D3(x, 0x7777777777777777) }
	if k == 4 { d = D4(x, 0x7777777777777777, 0x5555555555555555) }
	if k == 5 { d = D5(0x7777777777777777, x, 1, 2) }
	if k == 6 { d = D6([x, x, x]) }
	if k == 7 { d = D7("a${x}", x, "b${x}") }
	if k == 8 { d = D8(Flat{a: x, b: "f${x}", c: ["a${x}", "b"], d: "opt${x}"}) }
	if k == 9 { d = D9(x, 0x7777777777777777, 3, 0x7777777777777777, 5, x) }
	if k == 10 && x > 0 {
		b := big_mul(big(x), big(x + 1))
		if big_text(big_div(b, big(x))) != "${x + 1}" { bad("big", x, 0) }
	}
	if len(w.dull) < 64 { append(w.dull, d) } else {
		i := rnd(w, 64)
		check_dull(w.dull[i])
		w.dull[i] = d
	}
}
fn check_dull(d Dull) {
	match d {
		D2(s) { if s[0] != 't' { bad("dull", 2, 0) } }
		D3(a, b) { if b != 0x7777777777777777 { bad("dull", 3, b) } }
		D4(a, b, c) { if b != 0x7777777777777777 || c != 0x5555555555555555 { bad("dull", 4, b) } }
		D5(a, b, c, e) { if a != 0x7777777777777777 || c != 1 || e != 2 { bad("dull", 5, a) } }
		D6(l) { if len(l) != 3 || l[0] != l[2] { bad("dull", 6, 0) } }
		D7(a, n, b) { if a != "a${n}" || b != "b${n}" { bad("dull", 7, n) } }
		D8(f) { if f.b != "f${f.a}" || f.c[0] != "a${f.a}" || (f.d or "") != "opt${f.a}" { bad("dull", 8, f.a) } }
		D9(a, b, c, e, f, g) { if a != g || b != e || c != 3 || f != 5 { bad("dull", 9, a) } }
		else { }
	}
}''')
        for t in range(s.nt):
            lit = ", ".join(["id: w.next", "chk: w.next * 7919 + %d" % t] + ["p%d: w.next + %d" % (i, i) for i in range(s.pads[t])] +
                            ["f%d: E%da" % (i, j) for i, (k, j) in enumerate(s.fields[t]) if k == "enum"] +
                            ["f%d: %s{}" % (i, s.ty(k, j)) for i, (k, j) in enumerate(s.fields[t]) if k in ("deque", "heap")])
            w("fn new%d(w W) T%d {\n\tw.next += 1" % (t, t))
            for i, (k, j) in enumerate(s.fields[t]):
                if k == "enum": w("\tput(w, w.next, %d, [0])" % i)
            if s.r.random() < .5: w("\tif rnd(w, 3) == 0 { dull(w) }")
            w("\treturn T%d{%s}\n}" % (t, lit))
            w("fn ok%d(o T%d, id int) T%d {" % (t, t, t))
            w("\tif o.id != id || o.chk != id * 7919 + %d { bad(\"T%d\", id, o.id) }" % (t, t))
            for i in range(s.pads[t]):
                if i % 7 == 0: w("\tif o.p%d != id + %d { bad(\"T%d pad\", id, o.p%d) }" % (i, i, t, i))
            w("\treturn o\n}")
        # The check: goes through all that an object leads to, beside the model.
        for t in range(s.nt):
            w("fn look%d(w W, k Work, o T%d) {" % (t, t))
            w("\tif has(k.seen, o.id) { return }\n\tk.seen[o.id] = true\n\tok%d(o, o.id)" % t)
            for i, (k, j) in enumerate(s.fields[t]):
                g, f = "g%d" % i, "o.f%d" % i
                w("\t%s := make([]int, 0)" % g)
                P = lambda x: "append(%s, %s.id)\n append(k.s%d, %s)" % (g, x, j, x)
                if k == "opt": w("\tif x := %s { %s }" % (f, P("x")))
                elif k == "list": w("\tfor x in %s { %s }" % (f, P("x")))
                elif k == "optlist": w("\tfor y in %s { if x := y { %s } else { append(%s, -1) } }" % (f, P("x"), g))
                elif k in ("mapint",): w("\tfor q, x in %s { append(%s, q)\n %s }" % (f, g, P("x")))
                elif k == "mapstr": w("\tfor q, x in %s { append(%s, parse_int(q[1..]) or -5)\n %s }" % (f, g, P("x")))
                elif k == "lists": w("\tfor l in %s { append(%s, -2)\n for x in l { %s } }" % (f, g, P("x")))
                elif k == "maplist": w("\tfor q, l in %s { append(%s, -2 - (parse_int(q[1..]) or 0))\n for x in l { %s } }" % (f, g, P("x")))
                elif k == "clos": w("\tif c := %s { x := c(1)\n %s }" % (f, P("x")))
                elif k == "closlist": w("\tfor c in %s { x := c(1)\n %s }" % (f, P("x")))
                elif k == "enum":
                    w("\tmatch %s {\n\t\tE%da { append(%s, 0) }\n\t\tE%db(n) { append(%s, 1) }" % (f, j, g, j, g))
                    w("\t\tE%dc(x) { append(%s, 2)\n %s }" % (j, g, P("x")))
                    w("\t\tE%dd(n, x, y) { append(%s, 3)\n %s\n %s }" % (j, g, P("x"), P("y")))
                    w("\t\tE%de(l) { append(%s, 4)\n for x in l { %s } }" % (j, g, P("x")))
                    w("\t\tE%df(a, b, c, y) { append(%s, 5)\n if x := y { %s } }\n\t}" % (j, g, P("x")))
                elif k == "deque": w("\tfor q in 0..deque_len(%s) { x := deque_get(%s, q)\n %s }" % (f, f, P("x")))
                elif k == "heap":
                    # As a set: the order inside is that of the library.
                    w("\tfor x in %s.items { %s }\n\tsort_ints(%s)" % (f, P("x"), g))
                elif k == "generic": w("\tif y := %s { x := y.b\n %s }" % (f, P("x")))
                elif k == "liststr": w("\tif y := %s { if y.a != \"pair${len(y.b)}\" { bad(\"pair\", 0, 0) }\n for x in y.b { %s } }" % (f, P("x")))
                if k == "heap": w("\tm%d := sh(w, o.id, %d)[..]\n\tsort_ints(m%d)\n\tif m%d != %s { bad(\"heap\", len(m%d), len(%s)) }" % (i, i, i, i, g, i, g))
                else: w("\tsame(w, \"T%d\", o.id, %d, %s)" % (t, i, g))
            w("}")
        w("fn walk(w W, k Work) {\n\tn := 0\n\twhile true {")
        for t in range(s.nt):
            w("\t\tif len(k.s%d) > 0 {\n\t\t\tlook%d(w, k, pop(k.s%d))\n\t\t\tn += 1\n\t\t\tif n > 3000 { return }\n\t\t\tcontinue\n\t\t}" % (t, t, t))
        w("\t\treturn\n\t}\n}")
        # Going on to a neighbour, and changes to one object.
        for t in range(s.nt):
            for i, (k, j) in enumerate(s.fields[t]):
                s.change(t, i, k, j)
        for t in range(s.nt):
            w("fn change%d(w W, a T%d, %s) {\n\tq := rnd(w, %d)" % (t, t, s.pars(), len(s.fields[t])))
            for i, (k, j) in enumerate(s.fields[t]): w("\tif q == %d { ch%d_%d(w, a, v%d) }" % (i, t, i, j))
            w("}")
    def pars(s): return ", ".join("v%d T%d" % (t, t) for t in range(s.nt))
    def change(s, t, i, k, j):
        w = s.w; r = s.r
        w("fn ch%d_%d(w W, a T%d, b T%d) {\n\tm := sh(w, a.id, %d)\n\tz := rnd(w, 10)" % (t, i, t, j, i))
        f = "a.f%d" % i
        N = "new%d(w)" % j
        def case(z, code): w("\tif z == %d {\n%s\n\treturn }" % (z, code))
        w("\tb2 := b\n\tif z == 9 { b2 = %s }" % N)
        if k == "opt":
            case(0, "%s = none\n put(w, a.id, %d, [])" % (f, i)); case(1, "if x := %s { ok%d(x, m[0])\n %s = %s\n ok%d(x, m[0])\n put(w, a.id, %d, [w.next]) }" % (f, j, f, N, j, i))
            w("\t%s = b2\n\tput(w, a.id, %d, [b2.id])" % (f, i))
        elif k in ("list", "optlist"):
            case(0, "if len(m) > 0 { p := rnd(w, len(m))\n remove(%s, p)\n remove(m, p) }" % f)
            if k == "list":
                case(1, "if len(m) > 0 { x := pop(%s)\n ok%d(x, pop(m))\n junk(w)\n ok%d(x, x.id) }" % (f, j, j))
                case(2, "sort_by(%s, x => { junk(w)\n return -x.id })\n sort_by(m, x => -x)" % f)
                case(3, "sort(%s, (x, y) => { if rnd(w, 4) == 0 { junk(w) }\n return ok%d(x, x.id).id < y.id })\n sort_ints(m)" % (f, j))
                case(4, "c := 0\n for x in %s { junk(w)\n ok%d(x, m[c])\n c += 1 }" % (f, j))
                case(5, "%s = filter(map(%s, x => { junk(w)\n return x }), x => x.id %% 3 != 0)\n put(w, a.id, %d, filter(m, x => x %% 3 != 0))" % (f, f, i))
                case(6, "reverse(%s)\n reverse(m)\n if len(m) > 1 { swap(%s, 0, len(m) - 1)\n swap(m, 0, len(m) - 1) }" % (f, f))
                case(7, "append(%s, b, %s, b)\n append(m, b.id, w.next, b.id)" % (f, N))
            else:
                case(1, "append(%s, none)\n append(m, -1)" % f)
                case(2, "x := make([]?T%d, 130)\n l := make([]int, 130, -1)\n for e in 0..3 { x[e * 60] = b\n l[e * 60] = b.id }\n %s = x\n put(w, a.id, %d, l)" % (j, f, i))
            case(8, "if len(m) > 0 { p := rnd(w, len(m))\n %s[p] = b\n m[p] = b.id }" % f)
            w("\tif len(m) > 40 && len(m) != 130 { %s = []\n put(w, a.id, %d, [])\n return }" % (f, i))
            w("\tappend(%s, b2)\n\tappend(m, b2.id)" % f)
        elif k in ("mapint", "mapstr"):
            key = "q" if k == "mapint" else '"k${q}"'
            w("\tq := rnd(w, 30)\n\tat := -1\n\tfor e in 0..len(m) / 2 { if m[e * 2] == q { at = e * 2 } }")
            case(0, "delete(%s, %s)\n if at >= 0 { remove(m, at)\n remove(m, at) }" % (f, key))
            case(1, "c := 0\n for e, x in %s { junk(w)\n ok%d(x, m[c * 2 + 1])\n c += 1 }" % (f, j))
            case(2, "x := %s[%s] or b\n if at >= 0 { ok%d(x, m[at + 1]) } else { ok%d(x, b.id) }" % (f, key, j, j))
            case(3, "if len(m) > 40 { %s = make(%s)\n put(w, a.id, %d, []) }" % (f, s.ty(k, j), i))
            w("\t%s[%s] = b2\n\tif at >= 0 { m[at + 1] = b2.id } else { append(m, q, b2.id) }" % (f, key))
        elif k == "lists":
            case(0, "if len(%s) > 6 { %s = []\n put(w, a.id, %d, []) }" % (f, f, i))
            case(1, "if len(%s) > 0 { l := %s[len(%s) - 1]\n append(l, b)\n append(m, b.id) }" % (f, f, f))
            w("\tappend(%s, [b2, b])\n\tappend(m, -2, b2.id, b.id)" % f)
        elif k == "maplist":
            case(0, "if len(m) > 40 { %s = make(map[str][]T%d)\n put(w, a.id, %d, []) }" % (f, j, i))
            w("\tq := len(%s)\n\tif q > 0 && z < 6 { append(%s[\"k${q - 1}\"], b2)\n append(m, b2.id) } else { %s[\"k${q}\"] = [b, b2]\n append(m, -2 - q, b.id, b2.id) }" % (f, f, f))
        elif k == "clos":
            case(0, "%s = none\n put(w, a.id, %d, [])" % (f, i))
            case(1, "if c := %s { junk(w)\n ok%d(c(2), m[0]) }" % (f, j))
            case(2, "l := [b, b2]\n %s = q => l[q %% 2]\n put(w, a.id, %d, [b2.id])" % (f, i))
            w("\t%s = q => b2\n\tput(w, a.id, %d, [b2.id])" % (f, i))
        elif k == "closlist":
            case(0, "if len(m) > 0 { p := rnd(w, len(m))\n remove(%s, p)\n remove(m, p) }" % f)
            case(1, "for e, c in %s { junk(w)\n ok%d(c(e), m[e]) }" % (f, j))
            w("\tif len(m) > 20 { %s = []\n put(w, a.id, %d, [])\n return }" % (f, i))
            w("\tid := b2.id\n\tappend(%s, q => { if b2.id != id { bad(\"captured\", id, b2.id) }\n return b2 })\n\tappend(m, id)" % f)
        elif k == "enum":
            case(0, "%s = E%da\n put(w, a.id, %d, [0])" % (f, j, i)); case(1, "%s = E%db(5)\n put(w, a.id, %d, [1])" % (f, j, i))
            case(2, "%s = E%dc(b)\n put(w, a.id, %d, [2, b.id])" % (f, j, i)); case(3, "%s = E%dd(z, b, %s)\n put(w, a.id, %d, [3, b.id, w.next])" % (f, j, N, i))
            case(4, "%s = E%de([b, b])\n put(w, a.id, %d, [4, b.id, b.id])" % (f, j, i)); case(5, "%s = E%df(1, 2, 3, b)\n put(w, a.id, %d, [5, b.id])" % (f, j, i))
            w("\tmatch %s {\n\t\tE%dd(n, x, y) { %s = E%da\n put(w, a.id, %d, [0])\n junk(w)\n ok%d(x, m[1])\n ok%d(y, m[2]) }" % (f, j, f, j, i, j, j))
            w("\t\tE%de(l) { %s = E%dc(b)\n put(w, a.id, %d, [2, b.id])\n for e, x in l { junk(w)\n ok%d(x, m[e + 1]) } }\n\t\telse { }\n\t}" % (j, f, j, i, j))
        elif k == "deque":
            case(0, "if len(m) > 0 { x := pop_front(%s)\n junk(w)\n ok%d(x, m[0])\n remove(m, 0) }" % (f, j))
            case(1, "if len(m) > 0 { ok%d(pop_back(%s), pop(m)) }" % (j, f)); case(2, "push_front(%s, b)\n l := [b.id]\n for x in m { append(l, x) }\n put(w, a.id, %d, l)" % (f, i))
            w("\tif len(m) > 40 { %s = Deque[T%d]{}\n put(w, a.id, %d, [])\n return }" % (f, j, i))
            w("\tpush_back(%s, b2)\n\tappend(m, b2.id)" % f)
        elif k == "heap":
            case(0, "if len(m) > 0 { x := heap_pop(%s)\n junk(w)\n lo := m[0]\n p := 0\n for e, y in m { if y %% 97 < lo %% 97 { lo = y\n p = e } }\n if x.id %% 97 != lo %% 97 { bad(\"heap order\", x.id, lo) }\n for e, y in m { if y == x.id { p = e } }\n if m[p] != x.id { bad(\"heap item\", x.id, 0) }\n remove(m, p) }" % f)
            w("\tif len(m) > 40 { %s = Heap[int, T%d]{}\n put(w, a.id, %d, [])\n return }" % (f, j, i))
            w("\theap_push(%s, b2.id %% 97, b2)\n\tappend(m, b2.id)" % f)
        elif k == "generic":
            case(0, "%s = none\n put(w, a.id, %d, [])" % (f, i)); w("\t%s = Pair{a: z, b: b2}\n\tput(w, a.id, %d, [b2.id])" % (f, i))
        elif k == "liststr":
            case(0, "%s = none\n put(w, a.id, %d, [])" % (f, i)); w("\tl := [b, b2]\n\t%s = Pair{a: \"pair${len(l)}\", b: l}\n\tput(w, a.id, %d, [b.id, b2.id])" % (f, i))
        w("}")
    def bodies(s):
        w = s.w; r = s.r
        w("fn junk(w W) {\n\tz := rnd(w, 6)\n\tif z < 3 { dull(w)\n return }\n\tif w.next > 400000 { return }")
        for t in range(s.nt):
            if s.fields[t]:
                w("\tif z == %d || w.r %% %d == 0 {" % (3 + t % 3, s.nt + 2)); vs = ", ".join("new%d(w)" % q for q in range(s.nt))
                w("\t\tx := new%d(w)" % t)
                w("\t\tchange%d(w, x, %s)" % (t, ", ".join("x" if q == t else "new%d(w)" % q for q in range(s.nt))))
                w("\t\tif rnd(w, 40) == 0 { change%d(w, x, %s) }\n\t\tok%d(x, x.id)\n\t}" % (t, ", ".join("x" if q == t else "new%d(w)" % q for q in range(s.nt)), t))
        w("}")
        s.temps = []
        for t in range(s.nt):
            for i, (k, j) in enumerate(s.fields[t]):
                f = {"opt": "x.f%d = y", "list": "append(x.f%d, y, y)", "generic": "x.f%d = Pair{a: 1, b: y}", "mapint": "x.f%d[3] = y", "clos": "x.f%d = q => y", "enum": "x.f%d = E%dd(1, y, y)", "closlist": "append(x.f%d, q => y)", "lists": "append(x.f%d, [y, y])"}.get(k)
                if not f: continue
                f = f % ((i, j) if k == "enum" else i)
                # x leads to y, and y back to x where one of its fields can.
                back = [(bi, bk) for bi, (bk, bj) in enumerate(s.fields[j]) if bj == t and bk in ("opt", "list", "optlist", "mapint")]
                g = "" 
                if back:
                    bi, bk = s.r.choice(back)
                    g = {"opt": "y.f%d = x", "list": "append(y.f%d, x)", "optlist": "append(y.f%d, x)", "mapint": "y.f%d[1] = x"}[bk] % bi
                w("fn loop%d_%d(w W) T%d {\n\tx := new%d(w)\n\ty := %s\n\t%s\n\t%s\n\treturn x\n}" % (t, i, t, t, "x" if t == j and not back else "new%d(w)" % j, f, g))
                w("fn part%d_%d(w W, y T%d, n int) T%d {\n\tid := y.id\n\tfor q in 0..n { junk(w) }\n\treturn ok%d(y, id)\n}" % (t, i, j, j, j))
                L = "loop%d_%d(w)" % (t, i); J = "junk(w)\n junk(w)\n"; K = "ok%d(y, y.id)" % j; P = "part%d_%d(w, %%s, rnd(w, 9))" % (t, i); D = "new%d(w)" % j
                if k == "opt": s.temps += ["if y := %s.f%d { %s %s }" % (L, i, J, K), "y := %s\n %s %s" % (P % ("%s.f%d or %s" % (L, i, D)), J, K)]
                if k == "list": s.temps += ["for y in %s.f%d { %s %s }" % (L, i, J, K), "y := %s\n %s %s" % (P % ("%s.f%d[1]" % (L, i)), J, K), "l := %s.f%d\n %s y := pop(l)\n %s %s" % (L, i, J, J, K),
                    "l := map(%s.f%d, y => { %s return %s })\n %s for y in l { %s }" % (L, i, J, K, J, K), "for y in %s.f%d[..1] { %s %s }" % (L, i, J, K)]
                if k == "generic": s.temps += ["if z_ := %s.f%d { %s y := z_.b\n %s %s }" % (L, i, J, J, K)]
                if k == "mapint": s.temps += ["y := %s\n %s %s" % (P % ("%s.f%d[3]" % (L, i)), J, K), "for q, y in %s.f%d { %s %s }" % (L, i, J, K)]
                if k == "clos": s.temps += ["if c := %s.f%d { %s y := c(1)\n %s %s }" % (L, i, J, J, K)]
                if k == "closlist": s.temps += ["y := %s\n %s %s" % (P % ("%s.f%d[0](4)" % (L, i)), J, K)]
                if k == "lists": s.temps += ["for l in %s.f%d { for y in l { %s %s } }" % (L, i, J, K)]
                if k == "enum": s.temps += ["match %s.f%d {\n E%dd(n, y, y2) { %s %s\n ok%d(y2, y2.id) }\n else { }\n }" % (L, i, j, J, K, j)]
        nb = 3
        for b in range(nb):
            rt = r.randrange(s.nt)
            w("fn body%d(w W, d int, %s) !T%d {" % (b, s.pars(), rt))
            loc = []
            for t in range(s.nt):
                for c in range(r.randint(1, 3)):
                    n = "x%d_%d" % (t, c); loc.append((n, t))
                    w("\t%s := %s\n\tm%s := %s.id" % (n, "v%d" % t if c == 0 else "new%d(w)" % t, n, n))
            by = {t: [n for n, q in loc if q == t] for t in range(s.nt)}
            args = lambda: ", ".join(r.choice(by[t]) if r.random() < .85 else "new%d(w)" % t for t in range(s.nt))
            st = []
            for t in range(s.nt):
                for _ in range(4): st.append("change%d(w, %s, %s)" % (t, r.choice(by[t]), args()))
                n = r.choice(by[t]); st.append("%s = new%d(w)\n m%s = w.next" % (n, t, n))
                n, n2 = r.choice(by[t]), r.choice(by[t]); st.append("%s = %s\n m%s = m%s" % (n, n2, n, n2))
                for i, (k, j) in enumerate(s.fields[t]):
                    a, x = r.choice(by[t]), r.choice(by[j]); f = "%s.f%d" % (a, i)
                    if k == "opt": st.append("y := %s or %s\n junk(w)\n ok%d(y, y.id)\n %s = y\n m%s = y.id" % (f, x, j, x, x))
                    if k == "opt": st.append("if y := %s { ok%d(y, sh(w, m%s, %d)[0])\n %s = none\n put(w, m%s, %d, [])\n junk(w)\n ok%d(y, y.id) }" % (f, j, a, i, f, a, i, j))
                    if k == "list": st.append("if len(%s) > 0 { p := rnd(w, len(%s))\n %s = %s[p]\n m%s = sh(w, m%s, %d)[p] }" % (f, f, x, f, x, a, i) if a != x else "junk(w)")
                    if k == "list": st.append("l := %s\n %s = []\n put(w, m%s, %d, [])\n for y in l { junk(w)\n ok%d(y, y.id) }" % (f, f, a, i, j))
                    if k in ("clos",): st.append("if c := %s { %s = none\n put(w, m%s, %d, [])\n junk(w)\n y := c(1)\n ok%d(y, y.id) }" % (f, f, a, i, j))
            st += s.r.sample(s.temps, min(8, len(s.temps)))
            for q in range(3):
                bb = r.randrange(nb)
                st.append("if d > 0 && w.next < 300000 && rnd(w, 6) == 0 { CALL%d }" % bb)
            st.append("if rnd(w, 20) == 0 && d < %d { fail \"stop\" }" % s.depth)
            st.append("junk(w)"); st.append("junk(w)")
            st.append("for _ in 0..rnd(w, 60) { junk(w) }")
            st.append("big_ := make([]int, 0)\n for q in 0..rnd(w, 9000) { append(big_, q) }\n w.sum += len(big_)")
            r.shuffle(st)
            w("\tfor it in 0..%d {\n\t\tz := rnd(w, %d)" % (s.iters, len(st)))
            for q, c in enumerate(st): w("\t\tif z == %d {\n%s\n\t\t}" % (q, c))
            w("\t\tif it %% %d == 0 {" % r.choice([5, 11, 23]))
            for n, t in loc: w("\t\t\tok%d(%s, m%s)" % (t, n, n))
            w("\t\t}\n\t\tif it %% %d == 0 {\n\t\t\tk := Work{}" % r.choice([37, 53, 101]))
            for n, t in loc: w("\t\t\tappend(k.s%d, %s)" % (t, n))
            w("\t\t\twalk(w, k)\n\t\t}\n\t}")
            w("\treturn %s\n}" % r.choice(by[rt]))
            s.o.append(("RT", b, rt, by))
    def finish(s):
        rts = {e[1]: e for e in s.o if isinstance(e, tuple)}
        out = []; cur = None
        text = [e for e in s.o if not isinstance(e, tuple)]
        t = "\n".join(text)
        for b in range(3):
            rt = rts[b][2]
            for _ in range(20):
                if "CALL%d }" % b not in t: break
                args = ", ".join("new%d(w)" % q if s.r.random() < .3 else "x%d_0" % q for q in range(s.nt))
                t = t.replace("CALL%d }" % b, "y := body%d(w, d - 1, %s) catch e { new%d(w) }\n ok%d(y, y.id)\n x%d_0 = y\n mx%d_0 = y.id }" % (b, args, rt, rt, rt, rt), 1)
        a = ", ".join("new%d(w)" % q for q in range(s.nt))
        t += '''
fn all_(seed int) int {
	w := W{r: seed}
	for q in 0..2 {
		x := body0(w, %d, %s) catch e { new%d(w) }
		junk(w)
		ok%d(x, x.id)
	}
	return w.next
}
fn thread(c chan int, seed int) { send(c, all_(seed)) }
fn threads(n int) int {
	c := make(chan int)
	ts := map(make([]int, n), _ => 0)
	for i in 0..n { ts[i] = spawn(thread, c, i * 77 + %d) }
	t := all_(4)
	for _ in 0..n { t += recv(c) or 0 }
	for x in ts { wait(x) }
	return t
}
fn main() {
	before := live_objects()
	n := 0
	for i in 0..(parse_int(args()[0]) or 1) { n += all_(i * 1001 + %d) }
	if len(args()) > 1 { n += threads(3) }
	after := live_objects()
	if after > before + 1 { bad("left", before, after) }
	println("ok ${n}")
}
test "all" {
	assert all_(%d) > 0
	threads(2)
}
''' % (s.depth, a, rts[0][2], rts[0][2], s.seed + 1, s.seed + 5, s.seed + 9)
        return t
def program(seed, **k):
    g = Graphs(seed, **k); g.types(); g.bodies(); t = g.finish()
    # The functions and types in any order.
    at = t.index("struct Pair")
    parts = re.split(r"\n(?=(?:fn|struct|enum|test) )", t[at:])
    if seed % 2: random.Random(seed).shuffle(parts)
    return t[:at] + "\n".join(parts) + "\n"


# ---- a library that searches all the time ----

HOOK = """// ---- a step at every place where memory is asked for ----
global __fuzz_x int
global __fuzz_pause int

fn __fuzz_step() {
	if !__cyclic() { return }
	s := __cyc_state()
	if s == 0 || __ld(s + __CS_BUSY) != 0 { return }
	__fuzz_x = __wadd(__wmul(__fuzz_x, 6364136223846793005), 1442695040888963407)
	r := (__fuzz_x >> 40) & 1023
	if __fuzz_pause > 0 {
		__fuzz_pause -= 1
		return
	}
	__st(s + __CS_BUSY, 1)
	if __ld(s + __CS_STEP) != 0 {
		__cyc_work(s, STEP)
	} else if r < PAUSES {
		__fuzz_pause = (__fuzz_x >> 20) & 255
	} else if r < PAUSES + 160 {
		for _ in 0..4 {
			p := __cyc_pick(s)
			if p != 0 { __cyc_try(s, p) }
		}
	} else {
		__cyc_begin(s, r & 1)
	}
	__st(s + __CS_BUSY, 0)
}

"""


def library(base, steps):
    std = os.path.join(base, "std")
    shutil.copytree(os.path.join(ROOT, "std"), std)

    def before(file, mark, text):
        path = os.path.join(std, file)
        with open(path, encoding="utf-8", newline="") as f:
            old = f.read()
        if old.count(mark) != 1:
            sys.exit(f"{file} has {old.count(mark)} places with: {mark}")
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(old.replace(mark, text))

    small = steps == "small"
    hook = HOOK.replace("STEP)\n", "1 + (r & 1) * (r & 3))\n" if small else "1 << 40)\n").replace("PAUSES", "40" if small else "700")
    mark = "// ---- free blocks ----"
    before("prelude_cycles.lych", mark, hook + mark)
    for head in ["fn __new32(head int) int {\n", "fn __new48(head int) int {\n", "fn __block(n int) int {\n", "fn __text(n int) int {\n"]:
        before("prelude_heap.lych", head, head + "\t__fuzz_step()\n")
    return std


# ---- running ----

def one(a, base, seed, env):
    """What is wrong with the program of a seed, or ""."""
    path = os.path.join(base, f"graph{seed}.lych")
    exe = os.path.join(base, f"graph{seed}.exe")
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(program(seed, iters=a.iters))

    def run(words, seconds):
        try:
            r = subprocess.run(words, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=seconds, preexec_fn=children.WITH_ME)
        except subprocess.TimeoutExpired:
            return 1, "takes too long"
        return r.returncode, (r.stdout + r.stderr).strip()

    faults = []
    if not a.check:
        code, out = run([a.lychee, "build", path, "-o", exe], 120)
        if code == 0:
            code, out = run([exe, "2", "threads"], a.timeout)
        if code != 0 or not out.startswith("ok"):
            faults.append(f"exit code {code}: {out[:600]}")
    # As a test freed memory is overwritten, and objects that are left are counted.
    code, out = run([a.lychee, "test", path], a.timeout)
    if code != 0 or "leaked" in out or "1 passed" not in out:
        faults.append(f"as a test, exit code {code}: {out[:600]}")
    if faults and a.keep:
        os.makedirs(a.keep, exist_ok=True)
        shutil.copy(path, a.keep)
    for p in (path, exe):
        if os.path.exists(p):
            os.remove(p)
    return "\n".join(faults)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--programs", type=int, default=40)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--iters", type=int, default=0, help="turns of the loop of each function; 120, with --check 12")
    p.add_argument("--steps", choices=["small", "whole", "own"], default=None)
    p.add_argument("--check", action="store_true")
    p.add_argument("--jobs", type=int, default=2)
    p.add_argument("--timeout", type=int, default=240)
    p.add_argument("--keep", help="a directory for programs that show a fault")
    p.add_argument("--lychee", default=os.path.join(ROOT, "target", "release", "lychee.exe" if os.name == "nt" else "lychee"))
    a = p.parse_args()
    children.end_with_me()
    a.lychee = os.path.abspath(a.lychee)
    a.iters = a.iters or (12 if a.check else 120)
    a.steps = a.steps or ("whole" if a.check else "small")
    if a.check and a.steps == "small":
        sys.exit("--check needs --steps whole: small steps look at blocks that may be free by now")
    env = dict(os.environ, LYCHEE_HOST="127.0.0.1")
    if a.check:
        env["LYCHEE_INTERP"] = "check"
    bad = 0
    with tempfile.TemporaryDirectory() as base:
        if a.steps != "own":
            env["LYCHEE_STD"] = library(base, a.steps)
        with concurrent.futures.ThreadPoolExecutor(a.jobs) as pool:
            seeds = range(a.seed, a.seed + a.programs)
            for seed, fault in zip(seeds, pool.map(lambda s: one(a, base, s, env), seeds)):
                if fault:
                    print(f"seed {seed}: {fault}", flush=True)
                    bad += 1
    print(f"{a.programs} programs, faults: {bad}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
