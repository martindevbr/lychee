"""Random loops over bytes and flags, with vectors and without: every bit must be the same.

    python tests/tools/fuzz_bytes.py [--seed N] [--cases N] [--ways LIST] [--keep]

Each case is a function with one loop over lists of bytes and bools and a text. A turn has
conditions, `break`, `return` and `continue`, stores under conditions, counts, sums, the smallest
and the largest, flags that stay from turn to turn, and at times an index outside of the list. Every
case runs with 0 to 100 turns, and with 160, 300 and 700, from odd and even places. The lists end with the last bytes of their
memory, behind which nothing can be read: a program that looks further stops with a fault, which
is an error here. With --plant N a fault is written into the lists' contents of one way, to see
that a difference is found.

Nearly half of the loops are about what a program for vectors may forget, because it does not need it itself:
checked operations whose result nobody reads, sums that nobody reads and that overflow at any lane,
bytes of the last turn and of the one before it that are read behind the loop, and flags that compare
with the turn before; several of them in one loop.

    usual   as it is       avx    with what every x86-64 processor has     none   without any pass
    raw     without the check of each loop in the compiler (compiler/proof): only the pass itself; rawavx
            the same with what every processor has
    alone   no other pass for loops     off    without this pass; the others are compared with it
    check   the interpreter that checks memory     wasm   WebAssembly in node     arm   Linux on ARM64

For every way it counts the loops that the pass took there, and fails when they are few. The interpreter
and WebAssembly have no such vectors: they say what the loops as written give.
"""
import argparse
import os
import random
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EXE = ".exe" if os.name == "nt" else ""
# `sums` would turn the pass off as well (compiler/back/back.lych).
OPT = {"usual": "", "avx": "avx", "none": "0", "alone": "reuse,ranges,guards,select,strides,unroll,thread,states,vectors,floats", "raw": "proof", "rawavx": "avx,proof", "off": "bytes", "check": "", "wasm": "", "arm": ""}
# These run every loop as it was written, to compare with.
PLAIN = {"off", "none", "check", "wasm"}
FIRST = ["'a'", "'b'", "' '", "0", "9", "10", "32", "48", "57", "97", "122", "127", "128", "200", "255"]


class Gen:
    def __init__(self, rng):
        self.r = rng
        # i counts from 0 and the lists are read at m + i, or i counts from m
        self.far = rng.random() < 0.3
        self.exits = rng.random() < 0.45
        self.stores = rng.random() < 0.4
        self.flags = ["f0", "f1"][: rng.choice([0, 0, 1, 1, 2])]
        self.two = rng.random() < 0.2
        # Loops as people write them: one or two short statements that nearly always become vectors.
        self.plain = rng.random() < 0.45
        self.owed = rng.random() < 0.45

    def index(self, store=False):
        r = self.r
        base = "m + i" if self.far else "i"
        if self.two and r.random() < 0.4:
            return "j"
        k = 0 if self.plain and r.random() < 0.95 else r.randint(0, 19)
        if k < 16 or store and k < 18:
            return base
        return "%s %s %d" % (base, r.choice("+-"), r.choice([1, 1, 1, 2, 3, 16, 31, 32, 33]))

    def item(self):
        r = self.r
        return "%s[%s]" % (r.choice(["a", "a", "a", "b", "s", "c"]), self.index())

    def value(self, d):
        """An int."""
        r = self.r
        k = r.randint(0, 15)
        if d == 0 or k < 4:
            return r.choice(["int(%s)" % self.item()] * 6 + ["c0", "int(k)", "int(k)", "big", r.choice(["1", "3", "32", "48", "127", "255", "256", "-1"])])
        x, y = self.value(d - 1), self.value(d - 1)
        if k < 7:
            return "(%s %s %s)" % (x, r.choice("+-"), y)
        if k < 10:
            return "(%s %s %s)" % (x, r.choice("&|^"), y)
        if k == 10:
            return "(%s & %d)" % (x, r.choice([1, 7, 15, 31, 127, 128, 240, 255]))
        if k == 11:
            return "(%s %s %d)" % (x, r.choice(["<<", ">>"]), r.choice([1, 2, 3, 4, 6, 7, 8]))
        if k == 12:
            return "%s(%s, %s)" % (r.choice(["min", "max"]), x, y)
        if k == 13:
            return "wrapping_%s(%s, %s)" % (r.choice(["add", "sub"]), x, y)
        if k == 14:
            return "(0 - %s)" % x
        return x

    def cond(self, d=2):
        r = self.r
        k = r.randint(0, 15) if not self.plain else r.choice([0, 6, 7, 9, 10, 13, 14, 15])
        if d and k < 5:
            return "(%s %s %s)" % (self.cond(d - 1), r.choice(["&&", "||"]), self.cond(d - 1))
        if k < 6:
            return "!%s[%s]" % (r.choice("pq"), self.index())
        if k < 8:
            return "%s[%s]" % (r.choice("pq"), self.index())
        if k < 9 and self.flags:
            return r.choice(["", "!"]) + r.choice(self.flags)
        if k < 10:
            return "%s(%s)" % (r.choice(["is_space", "is_digit", "is_letter"]), self.item())
        if k < 11:
            return "%s %s %s" % (self.item(), r.choice(["==", "!=", "<", "<=", ">", ">="]), self.item())
        if k < 12:
            return "%s %s %s" % (self.value(1), r.choice(["==", "!=", "<", "<=", ">", ">="]), self.value(1))
        if k < 13:
            return "%s %s last" % (self.item(), r.choice(["==", "!="])) if "last" in self.names else "%s == k" % self.item()
        return "%s %s %s" % (self.item(), r.choice(["==", "==", "==", "!=", "<", "<=", ">", ">="]), r.choice(FIRST))

    def one(self, d):
        """The lines of one statement."""
        r = self.r
        k = r.randint(0, 25) if not self.plain else r.choice([0, 6, 10, 12, 14, 16, 17, 20, 22, 23, 23, 24, 25])
        if k == 22 and self.stores:
            # A value that a condition changes, and a place not far from the one that is read.
            to = self.index(True) if r.random() < 0.5 else "%s %s %d" % ("m + i" if self.far else "i", r.choice("+-"), r.choice([1, 2, 5, 15, 16, 17, 31, 32, 33]))
            return ["v = %s" % self.value(1), "if %s { v = %s }" % (self.cond(1), r.choice(["v + 3", "v - 32", "v ^ 32", self.value(1)])), "%s[%s] = byte(v & 255)" % (r.choice("abc"), to)]
        if k == 23:
            return ["if %s { %s }" % (self.cond(1), r.choice(["hi = max(hi, int(%s))", "lo = min(lo, int(%s))", "mix = mix ^ int(%s)"]) % self.item())]
        if k == 24:
            return ["if int(%s) %s %s { n1 += 1 }" % (self.item(), r.choice(["==", "<", ">=", "!="]), r.choice(["big", "c0", "c0"]))]
        if k == 25:
            return ["if %s { n0 += int(%s) }" % (self.cond(1), self.item())]
        if k < 6 and d:
            out = ["if %s {" % self.cond()] + ["\t" + s for s in self.body(d - 1)]
            if r.random() < 0.35:
                out += ["} else {"] + ["\t" + s for s in self.body(d - 1)]
            return out + ["}"]
        if k < 10:
            n = r.choice(["n0", "n1"])
            return ["%s += %s" % (n, r.choice(["1", "1", "1", "int(%s)" % self.item(), "2", "(%s)" % self.value(1)]))]
        if k < 14 and self.stores:
            return r.choice([["%s[%s] = byte(%s & 255)" % (r.choice("abc"), self.index(True), self.value(r.randint(0, 2)))],
                             ["%s[%s] = %s" % (r.choice("abc"), self.index(True), r.choice([self.item(), "k", "'x'"]))],
                             ["%s[%s] = %s" % (r.choice("pq"), self.index(True), self.cond(1))]])
        if k < 16 and self.flags:
            return ["%s = %s" % (r.choice(self.flags), r.choice(["true", "false", "true", "false", self.cond(1)]))]
        if k < 17:
            return [r.choice(["hi = max(hi, int(%s))", "lo = min(lo, int(%s))", "mix = mix ^ int(%s)", "mix = mix | int(%s)", "if int(%s) > hi { hi = 7 }"]) % self.item()]
        if k < 19 and self.exits:
            return ["if %s { %s }" % (self.cond(1), r.choice(["break", "break", "return i", "continue" if not self.hand else "break"]))]
        if k == 19 and "last" in self.names:
            return ["last = %s" % self.item()]
        return ["n0 += 1"] if r.random() < 0.3 else ["if %s { n1 += 1 }" % self.cond()]

    def moving(self):
        """Copies between two lists that may be one, some places apart, with or without a change."""
        r = self.r
        base = "m + i" if self.far else "i"
        near = lambda: "%s %s %d" % (base, r.choice("+-"), r.choice([1, 2, 5, 15, 16, 17, 31, 32, 33]))
        x, y = r.sample("abc", 2)
        v = "%s[%s]" % (y, r.choice([base, near()]))
        out = ["%s[%s] = %s" % (x, r.choice([base, near()]), r.choice([v, v, "byte((int(%s) + 1) & 255)" % v, "byte(int(%s) ^ int(%s[%s]))" % (v, r.choice("abc"), base)]))]
        if r.random() < 0.3:
            out = ["if %s {" % self.cond(1), "\t" + out[0], "}"]
        if r.random() < 0.3:
            out.insert(r.choice([0, len(out)]), "n0 += int(%s[%s])" % (r.choice("abc"), base))
        return out

    def debts(self):
        """Statements whose effect shows only in a stop, or in a value behind the loop."""
        r = self.r
        x = self.item
        out = []
        for _ in range(r.choice([1, 2, 2, 3])):
            k = r.randint(0, 30)
            if k < 3:
                out.append("u = big %s int(%s)" % (r.choice("+-"), x()))
            elif k == 3:
                out.append(r.choice(["u = int(%s) - int(%s)" % (x(), x()), "u = c0 + int(%s)" % x()]))
            elif k < 6:
                out.append("t += %s" % r.choice(["1", "int(%s)" % x(), "int(%s)" % x()]))
            elif k == 6:
                out.append("if %s { t += int(%s) }" % (self.cond(0), x()))
            elif k > 28:
                # Two or three in a turn: more than a byte holds.
                n = r.choice(["n0", "n1", "st"])
                out += ["%s += int(%s)" % (n, x()) for _ in range(r.choice([2, 2, 3]))] if r.random() < 0.6 else ["%s += int(%s) + int(%s)" % (n, x(), x())]
            elif k > 26:
                # Only some lanes count, or none, for a start that no byte is.
                out.append("if %s { %s }" % (self.cond(0), r.choice(["hi = max(hi, int(%s))", "lo = min(lo, int(%s))", "mix = mix | int(%s)", "mix = mix ^ int(%s)"]) % x()))
            elif k > 23:
                # An int that a byte or a flag could be, and is not: a counter that is compared, a state.
                n = r.choice(["n0", "n1", "st", "t"])
                out.append("if %s && %s %s %s { %s += %s }" % (self.cond(0), n, r.choice(["<", "<", "!=", "<=", "==", ">"]), r.choice(["3", "1", "60", "255", "256", "300", "c0"]), n, r.choice(["1", "1", "int(%s)" % x()])))
            elif k > 21:
                a, b = r.sample([0, 1, 1, 2, 3, 255, 256], 2)
                out.append("if st %s %d && %s { st = %d }" % (r.choice(["==", "==", "!=", "<", ">"]), a, self.cond(0), b))
            elif k > 19:
                out.append(r.choice(["if st == 1 { st = 0 } else if %s { st = 1 }", "if %s { st = 1 - st }", "if f0 && %s { st = 2 }", "st = max(st, int(" + x() + ")) %% 7", "if %s { st = st ^ 1 }", "if st != 0 && %s { n0 += 1 }"]) .replace("%s", self.cond(0)).replace("%% 7", "% 7"))
            elif k > 18:
                out.append(r.choice(["u = st", "last2 = byte(st & 255)", "f1 = st == %d" % r.choice([0, 1, 2, 256]), "st = int(last)", "last = byte(min(st, 200) & 255)"]))
            elif k > 16:
                out += ["f1 = f0", "f0 = int(%s) %s %s" % (x(), r.choice(["==", "==", "!=", "<"]), r.choice(["big", "c0"]))]
            elif k == 7 or k > 13:
                out.append("f0 = %s %s %s" % (x(), r.choice(["==", "!=", "<", ">="]), r.choice(["last", "last2"])))
            elif k == 8:
                out.append("if %s == %s { f1 = false } else { f1 = true }" % (x(), r.choice(["last", "last2"])))
            elif k == 9:
                out.append("if %s { f0 = false } else if !f0 { f0 = true }" % self.cond(0))
            elif k == 10:
                out.append("if %s != last { n0 += 1 }" % x())
            elif k == 11:
                out.append("n1 += int(%s)" % x())
            elif k == 12:
                out.append("if %s == k { n0 += 1 }" % x())
            else:
                out += ["u = big - int(%s)" % x(), "%s[%s] = byte(u & 255)" % (r.choice("abc"), self.index(True))]
        if self.exits and r.random() < 0.3:
            out.insert(r.randint(0, len(out)), "if %s { %s }" % (self.cond(0), r.choice(["break", "return i"])))
        if r.random() < 0.4:
            out.append("last2 = last")
        if r.random() < 0.7:
            out.append("last = %s" % x())
        return out

    def body(self, d):
        out = []
        if d == 2 and self.owed:
            return self.debts()
        if d == 2 and self.r.random() < 0.15:
            return self.moving()
        for _ in range(self.r.choice([1, 1, 1, 2, 2, 3]) if not self.plain else self.r.choice([1, 1, 2])):
            out += self.one(d)
        return out

    def function(self, k):
        r = self.r
        self.names = ["last"] if r.random() < 0.3 and not self.owed else []
        self.hand = r.random() < 0.4
        lines = ["fn f%d(a []byte, b []byte, c []byte, p []bool, q []bool, s str, k byte, c0 int, big int, m int, n int, out []int) int {" % k,
                 "\tn0 := 0", "\tn1 := %s" % r.choice(["0", "0", "5", "200", "250", "9223372036854775000"]), "\tlo := %s" % r.choice(["1000", "300", "100", "-5"]), "\thi := %s" % r.choice(["-1", "-9", "0", "300", "-1000"]),
                 "\tmix := %s" % r.choice(["0", "0", "77", "-1"]), "\tf0 := false", "\tf1 := %s" % r.choice(["true", "false"]), "\tlast := byte(%d)" % r.randint(0, 99), "\tv := 0", "\tj := m",
                 "\tlast2 := byte(%d)" % r.choice([0, 32, 97]), "\tu := 0", "\tst := %s" % r.choice(["0", "0", "1", "2", "3", "256", "-1", "c0", "big", "m & 3"]), "\tt := %s" % r.choice(["0", "9223372036854775807 - %d" % r.randint(0, 9000), "big"])]
        lo, hi = ("0", "n - m") if self.far else ("m", "n")
        hi = r.choice([hi] * 5 + [hi + " + 1", hi + " - 1", "min(len(a), %s)" % hi, "min(%s, big)" % hi])
        body = self.body(2)
        if "last" in self.names and r.random() < 0.7:
            body.append("last = a[%s]" % ("m + i" if self.far else "i"))
        if self.two:
            body.append("j += 1")
        if self.hand:
            head = "i < %s" % hi
            if self.exits and r.random() < 0.6:
                head += " && " + self.cond(1)
            lines += ["\ti := %s" % lo, "\twhile %s {" % head] + ["\t\t" + b for b in body + ["i += 1"]] + ["\t}", "\tappend(out, i)"]
        else:
            lines += ["\tfor i in %s..%s {" % (lo, hi)] + ["\t\t" + b for b in body] + ["\t}"]
        return "\n".join(lines + ["\tfor v in [n0, n1, lo, hi, mix, int(last), int(last2), j, st] { append(out, v) }", "\tif f0 { append(out, 1) }", "\tif f1 { append(out, 2) }", "\treturn -1", "}"])


HEAD = '''// So large a list has pages of its own; this one uses all of them, up to the last byte but one.
const SIZE = 2097063

struct Call {
	which int
	a []byte
	b []byte
	c []byte
	p []bool
	q []bool
	s str
	k byte
	big int
	m int
	n int
	out []int
}

fn next(s int) int {
	return (s * 1103515245 + 12345) % 2147483648
}

// Other contents for the last bytes: any at all, or some letters, of which most are the same.
fn fill(c Call, seed int) {
	s := next(seed)
	kind := s / 64 % 4
	usual := " a0z\\xFF\\x80"[s / 1024 % 6]
	from := max(c.m - 40, 0)
	for xs in [c.a, c.b, c.c] {
		for i in from..len(xs) {
			s = next(s)
			v := s / 64
			if kind == 0 { xs[i] = byte(v % 256) } else if v % (kind * 13) == 0 { xs[i] = " a0z\\"\\\\\\n\\x80\\xFF"[v / 64 % 9] } else { xs[i] = usual }
		}
	}
	for xs in [c.p, c.q] {
		for i in from..len(xs) {
			s = next(s)
			xs[i] = s / 64 % (1 + kind * 9) == 0
		}
	}
	if kind == 3 && len(c.b) == len(c.a) {
		for i in from..len(c.b) { c.b[i] = c.a[i] }
	}
}

fn mix(h int, v int) int {
	return wrapping_mul(h ^ v, 1099511628211) ^ (h >> 29)
}

fn show(c Call, failed str) {
	h := 0
	for xs in [c.a, c.b, c.c] {
		for i in max(c.m - 40, 0)..len(xs) { h = mix(h, int(xs[i])) }
	}
	for xs in [c.p, c.q] {
		for i in max(c.m - 40, 0)..len(xs) {
			if xs[i] { h = mix(h, i) }
		}
	}
	for v in c.out { h = mix(h, v) }
	println(c.which, c.n - c.m, h, lines(failed + "-")[0])
}
'''


def program(rng, cases, first):
    fs = [Gen(rng).function(k) for k in range(cases)]
    calls = "\n".join("\tif c.which == %d { append(c.out, f%d(c.a, c.b, c.c, c.p, c.q, c.s, c.k, %d, c.big, c.m, c.n, c.out)) }" % (k, k, rng.choice([0, 5, 97, 1000])) for k in range(cases))
    return HEAD + "\n" + "\n\n".join(fs) + "\n\nfn one(c Call) int {\n" + calls + "\n\treturn 0\n}\n" + '''
fn main() {
	a := make([]byte, SIZE)
	b := make([]byte, SIZE)
	d := make([]byte, SIZE)
	// One that ends earlier: an index outside of it stops the loop in the middle.
	short := make([]byte, SIZE - 23)
	p := make([]bool, SIZE)
	q := make([]bool, SIZE)
	for which in 0..%d {
		first := Call{which: which, a: a, b: b, c: d, p: p, q: q, k: 0, m: SIZE - 100, n: SIZE}
		fill(first, which + 77)
		text := str(a)
		for turn in 0..104 {
			turns := turn
			// A few long ones, for what counts beyond a byte.
			if turn > 100 { turns = [160, 300, 700][turn - 101] }
			seed := %d + which * 1000 + turns
			c := Call{which: which, a: a, b: b, c: d, p: p, q: q, s: text, k: "a z\\x80"[seed %% 4], big: [97, 3, -5, 9223372036854775807, -9223372036854775807, 353, 9223372036854775807 - 200, -9223372036854775807 + 110][seed %% 8], m: SIZE - turns, n: SIZE}
			// Now and then the same list twice, and an end before that of the list.
			if seed %% 3 == 1 { c.b = a }
			if seed %% 4 == 0 { c.c = c.b }
			if seed %% 7 == 1 && seed %% 4 != 0 { c.c = short }
			if seed %% 3 == 0 {
				c.m -= seed %% 35
				c.n -= seed %% 35
			}
			if seed %% 8 == 3 {
				// Short lists from their start, where a place before i may be none.
				c.a = make([]byte, turns)
				c.b = make([]byte, turns)
				c.c = make([]byte, turns)
				c.p = make([]bool, turns)
				c.q = make([]bool, turns)
				c.m = 0
				c.n = turns
			}
			fill(c, seed)
			show(c, __try(one, c))
		}
	}
}
''' % (cases, first)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--cases", type=int, default=400)
    ap.add_argument("--batch", type=int, default=40)
    ap.add_argument("--ways", default="usual,avx,none,alone")
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--lychee", default=os.environ.get("LYC") or os.path.join(ROOT, "target", "release", "lychee" + EXE))
    a = ap.parse_args()
    work = os.path.join(ROOT, "target", "fuzz_bytes")
    os.makedirs(work, exist_ok=True)
    bad = calls = stopped = few = faults = 0
    took = {}
    for start in range(0, a.cases, a.batch):
        rng = random.Random(a.seed * 1000003 + start)
        path = os.path.join(work, "b%d-%d.lych" % (a.seed, start))
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(program(rng, min(a.batch, a.cases - start), rng.randint(0, 9999)))
        outs, differs = [], False
        ways = ["off"] + a.ways.split(",")
        for way in ways:
            env = {**os.environ, "LYCHEE_OPT": OPT[way]}
            if way == "check":
                env["LYCHEE_INTERP"] = "check"
            if way == "wasm":
                js = os.path.join(work, "b%d.wasm" % a.seed)
                subprocess.run([os.path.abspath(a.lychee), "build", "--target", "wasm", path, "-o", js], check=True, capture_output=True, timeout=300)
                r = subprocess.run([os.environ.get("NODE", "node"), js[:-5] + ".js"], capture_output=True, text=True, errors="replace", timeout=300)
                code, out = r.returncode, r.stdout
            elif way == "arm":
                import arm
                exe = os.path.join(work, "b%d.arm" % a.seed)
                err = arm.build(path, exe, "linux-arm64", opt=OPT["arm"])
                if err:
                    sys.exit(err)
                code, out = arm.run([*arm.simulator(), exe])
            else:
                r = subprocess.run([os.path.abspath(a.lychee), "run", path], capture_output=True, text=True, errors="replace", env=env, timeout=300)
                code, out = r.returncode, r.stdout + (r.stderr if r.returncode else "")
            if code:
                print("%s, %s: ended with %d\n%s" % (path, way, code, out[-900:]))
                sys.exit(1)
            outs.append(out.splitlines())
        for way in ways:
            if way in PLAIN:
                continue
            target = ["--target", "linux-arm64"] if way == "arm" else []
            c = subprocess.run([os.path.abspath(a.lychee), "opt", *target, path], capture_output=True, text=True, errors="replace", timeout=300, env={**os.environ, "LYCHEE_OPT": (OPT[way] + ",+proof").strip(",")})
            code = c.stdout
            for line in c.stderr.splitlines():
                # What the check in the compiler finds is a fault of the pass, though the program is right.
                if line.startswith("proof: ") and (" inputs " in line or "made no turn" in line):
                    few += way != "avx"
                elif line.startswith("proof: "):
                    faults += 1
                    differs = True
                    print("%s: %s" % (path, line[:400]))
            took[way] = took.get(way, 0) + sum("\n    vectors 0:" in x for x in re.findall(r"^fn f\d+\(.*?^}", code, re.M | re.S))
        calls += len(outs[0])
        stopped += sum(not l.endswith(" -") for l in outs[0])
        for k, o in enumerate(outs[1:], 1):
            if len(o) != len(outs[0]):
                sys.exit("%s, %s: %d lines and %d" % (path, ways[k], len(outs[0]), len(o)))
            for p, q in zip(o, outs[0]):
                if p != q:
                    bad += 1
                    differs = True
                    print("%s: off    %s\n   %-9s %s" % (path, q, ways[k], p))
                    if bad > 8:
                        sys.exit(1)
        if not a.keep and not differs:
            os.remove(path)
    print("seed %d: %d loops, with vectors %s, %d calls each way, %d of them stopped with an error: %s" % (a.seed, a.cases, ", ".join("%d %s" % (n, w) for w, n in took.items()) or "none", calls, stopped, "all the same" if not bad else "%d differ" % bad))
    if few or faults:
        print("the check in the compiler turned down %d loops for want of inputs, and %d as wrong" % (few, faults))
    if faults:
        sys.exit(1)
    for way, n in took.items():
        if a.cases >= 200 and n * 8 < a.cases:
            sys.exit("too few with vectors: " + way)
    sys.exit(bad > 0)


if __name__ == "__main__":
    main()
