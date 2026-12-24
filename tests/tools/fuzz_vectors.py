"""Random loops over lists, with vectors and without: every bit must be the same.

    python tests/tools/fuzz_vectors.py [--seed N] [--cases N] [--interp] [--keep]

Each case is a function with one loop over lists of floats and ints that reads and writes near
element i, gathers a smallest, a largest or a count, and sometimes leaves the lists. It is called
with lists of many lengths, with the same list in several places, and with numbers at the limits:
NaN, infinities, -0.0, the ends of int. One list has several names: another parameter, a field of a
struct, a row of a list of lists. Half of the loops gather several values beside a store that they may
read, 1 to 9 places before or behind, and some start and end at the limits of int. The program is built three times: as usual, with
LYCHEE_OPT=avx (only what every processor has) and with LYCHEE_OPT=vectors (none). What they
print, the bits of all lists and the error that stopped a call, must be equal. --interp runs it in
the interpreter as well, which has no vectors. For every way the tool counts how many loops became vectors.
"""
import argparse
import os
import random
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EXE = ".exe" if os.name == "nt" else ""
FLOATS, INTS = ["a", "b", "c"], ["x", "y", "z"]


class Gen:
    def __init__(self, rng):
        self.r = rng
        # How often a list is reached by another name than its parameter.
        self.other = rng.choice([0, 0, 0.3, 0.6])

    def list(self, names):
        """A list by one of its names."""
        v = self.r.choice(names)
        if self.r.random() >= self.other:
            return v
        return self.r.choice(["h.%s" % v, "%s[%d]" % ("fg" if names is FLOATS else "ig", names.index(v))])

    def index(self):
        r = self.r
        k = r.randint(0, 9)
        if k < 6:
            return "i"
        if k < 9:
            o = r.choice([1, 1, 2, 3, 4, 5, 6, 7, 8, 8, 9])
            return "i %s %d" % (r.choice("+-"), o)
        return "m + i"

    def f(self, d):
        r = self.r
        k = r.randint(0, 12)
        if d == 0 or k < 3:
            return r.choice(["%s[%s]" % (self.list(FLOATS), self.index())] * 4 + ["k", "0.5", "2.0", "float(i)", "-1.25e10"])
        if k < 9:
            return "(%s %s %s)" % (self.f(d - 1), r.choice("++--**/"), self.f(d - 1))
        if k == 9:
            return "sqrt(%s)" % self.f(d - 1)
        if k == 10:
            return "(-(%s))" % self.f(d - 1)
        if k == 12:
            return "fma(%s, %s, %s)" % (self.f(d - 1), self.f(d - 1), self.f(d - 1))
        return r.choice(["min", "max"]) + "(%s, %s)" % (self.f(d - 1), self.f(d - 1)) if r.random() < 0.6 else "abs(%s)" % self.f(d - 1)

    def n(self, d):
        r = self.r
        k = r.randint(0, 13)
        if d == 0 or k < 3:
            return r.choice(["%s[%s]" % (self.list(INTS), self.index())] * 4 + ["m", "7", "-3", "i", "1000000007"])
        a, b = self.n(d - 1), self.n(d - 1)
        if k < 8:
            return "(%s %s %s)" % (a, r.choice("++-&|^"), b)
        if k == 8:
            return "(%s %s %d)" % (a, r.choice(["<<", ">>"]), r.choice([1, 2, 7, 31, 63]))
        if k == 9:
            return "wrapping_%s(%s, %s)" % (r.choice(["add", "sub"]), a, b)
        if k == 10:
            return "%s / %d" % (a, r.choice([2, 4, 8]))
        if k == 11:
            return "%s(%s, %s)" % (r.choice(["min", "max"]), a, b)
        return a

    def gathering(self):
        """Several gathered values and a store, in any order, most of them of the same few places."""
        r = self.r
        body = []
        places = ["%s[%s]" % (self.list(INTS), self.index()) for _ in range(2)] + ["%s[i]" % self.list(INTS)]
        for v in r.sample(["lo", "hi", "count", "least", "most"], r.choice([2, 2, 3])):
            e = r.choice(places)
            if v == "count":
                body.append("if %s %s %s { count += 1 }" % (e, r.choice(["<", ">", "==", "!="]), r.choice(["m", "5", "0"])))
            else:
                op = "<" if v in ("lo", "least") else ">"
                body.append("if %s %s %s { %s = %s }" % (e, op, v, v, e))
        for _ in range(r.choice([1, 1, 1, 2])):
            to = r.choice(places + ["%s[i]" % self.list(INTS)])
            body.append("%s = %s" % (to, r.choice(["5", "m", "i", self.n(1), "%s ^ 3" % r.choice(places)])))
        r.shuffle(body)
        return body

    def debts(self):
        """What a program for vectors may forget: checked sums that nobody reads, and stores beside a
        smallest or largest float, whose program may go back to its first turn."""
        r = self.r
        x = lambda names: "%s[%s]" % (self.list(names), r.choice(["i", "i", "i", self.index()]))
        # Said the other way around, so that a NaN takes the place of what was gathered.
        turned = lambda e: r.choice(["if !(fhi > %s) { fhi = %s }", "if !(flo < %s) { flo = %s }"]) % (e, e)
        k = r.random()
        if k < 0.12:
            # Alone, as most people write it: this one surely gets vectors.
            e = "%s[i]" % r.choice(FLOATS)
            return [r.choice(["fhi = max(fhi, %s)", "fhi = max(%s, fhi)", "flo = min(flo, %s)", "flo = min(%s, flo)"]) % e if r.random() < 0.6 else turned(e)]
        if k < 0.3:
            # What the last turn leaves for the code behind the loop, and the smallest and largest over a
            # start on the other side of zero.
            body = [r.choice(["g = %s" % x(FLOATS), "g = %s" % self.f(1), "e = %s" % x(INTS), "e = %s ^ %s" % (x(INTS), x(INTS)), "fhi = max(fhi, %s)" % x(FLOATS), "flo = min(flo, %s)" % x(FLOATS), turned(x(FLOATS)), turned(x(FLOATS)), "low = max(low, %s)" % x(INTS), "if %s > low { low = %s }" % ((x(INTS),) * 2)]) for _ in range(r.choice([1, 2, 2]))]
            if r.random() < 0.5:
                body.append("%s = %s" % (x(FLOATS), self.f(1)))
        elif k < 0.55:
            body = ["w = %s %s %s" % (x(INTS), r.choice("+-"), x(INTS)) for _ in range(r.choice([1, 1, 2]))]
            if r.random() < 0.4:
                body.append(r.choice(["w += 1", "if %s > m { count += 1 }" % x(INTS), "%s[i] = 5" % self.list(INTS), "if %s > hi { hi = 3 }" % x(INTS)]))
        else:
            e = x(FLOATS)
            body = [r.choice(["fhi = max(fhi, %s)", "flo = min(flo, %s)", "fhi = max(%s, fhi)", "if %s > fhi { fhi = " + e + " }"]) % e]
            for _ in range(r.choice([1, 1, 2])):
                body.append(r.choice(["%s = %s + 1.0" % (e, e), "%s = %s" % (x(FLOATS), self.f(1)), "%s = %s + 1" % (("%s[i]" % self.list(INTS),) * 2), "if %s > m { count += 1 }" % x(INTS)]))
        r.shuffle(body)
        return body

    def function(self, k):
        r = self.r
        body = []
        several = r.random() < 0.5
        owed = r.random() < 0.35
        if owed:
            several = True
            body = self.debts()
        elif several:
            body = self.gathering()
        for _ in range(0) if several else range(r.choice([1, 1, 1, 2, 2, 3])):
            t = r.randint(0, 9)
            if t < 4:
                body.append("%s[%s] = %s" % (self.list(FLOATS), self.index(), self.f(r.randint(1, 3))))
            elif t < 5:
                body.append("%s[%s] += %s" % (self.list(FLOATS), "i", self.f(2)))
            elif t < 7:
                body.append("%s[%s] = %s" % (self.list(INTS), self.index(), self.n(r.randint(1, 2))))
            elif t == 7 and r.random() < 0.5:
                e = r.choice(["%s[i]", "abs(%s[i])", "%s[i] * k"]) % self.list(FLOATS)
                body.append(r.choice(["if %s > fhi { fhi = %s }" % (e, e), "if %s < flo { flo = %s }" % (e, e), "fhi = max(fhi, %s)" % e, "flo = min(flo, %s)" % e, "fhi = max(%s, fhi)" % e]))
            elif t < 8:
                v, op = r.choice([("lo", "<"), ("hi", ">")])
                e = "%s[i]" % self.list(INTS)
                body.append("if %s %s %s { %s = %s }" % (e, op, v, v, e))
            elif t < 9:
                body.append("if %s[i] %s %s { count += 1 }" % (self.list(INTS), r.choice(["<", "<=", ">", ">=", "==", "!="]), r.choice(["m", "0", "5", INTS[0] + "[i]"])))
            else:
                body.append("total += %s[i]" % self.list(INTS))
        lo = r.choice(["0", "0", "1", "5", "m"])
        hi = r.choice(["n", "n", "n - 5", "len(a)", "len(a) - 8", "n + 1"])
        look = []
        if r.random() < 0.25:
            # Any start and end, and one look that settles the checks of every list.
            lo, hi = "from", "to"
            if r.random() < 0.6:
                body = [re.sub(r"\[i [+-] \d\]", "[i]", b) for b in body[:2]]
            used = sorted(set(re.findall(r"(\w+(?:\.\w|\[\d\])?)\[(?=i|m)", " ".join(body))))
            look = ["\tif %s || from < %d { return }" % (" || ".join("to > len(%s)" % x for x in used + ["a"]), r.choice([0, 1, 9]))]
        lines = ["fn f%d(a []float, b []float, c []float, x []int, y []int, z []int, k float, m int, n int, out []int, h Call, fg [][]float, ig [][]int, from int, to int) {" % k,
                 "\tlo := 9223372036854775807", "\thi := -lo", "\tcount := 0", "\ttotal := 0", "\tw := 0", "\tg := 0.5", "\te := 7", "\tlow := -9000", "\tleast := 50", "\tmost := -50", "\tflo := %s" % r.choice(["a[0]", "1e300", "0.0", "0.0 / 0.0"]), "\tfhi := %s" % r.choice(["b[0]", "-1e300", "-0.0", "0.0"])]
        lines += look
        if r.random() < (0.6 if look else 0.2):
            lines += ["\ti := %s" % lo, "\twhile i < %s {" % hi] + ["\t\t" + b for b in body] + ["\t\ti += 1", "\t}"]
        else:
            lines += ["\tfor i in %s..%s {" % (lo, hi)] + ["\t\t" + b for b in body] + ["\t}"]
        if r.random() < 0.2:
            # In a small function of its own, which comes into this one: the only way to vectors for some.
            lines += [r.choice(["\tfhi = top(%s, fhi)", "\tflo = low_of(%s, flo)", "\tfhi = top_turned(%s, fhi)"]) % r.choice(FLOATS)]
        return "\n".join(lines + ["\tappend(out, lo)", "\tappend(out, hi)", "\tappend(out, count)", "\tappend(out, total)", "\tappend(out, least)", "\tappend(out, most)", "\tappend(out, bits(flo))", "\tappend(out, bits(fhi))", "\tappend(out, bits(g))", "\tappend(out, e)", "\tappend(out, low)", "}"])


HEAD = '''import "std/math"

struct Call {
	which int
	n int
	from int
	to int
	same int
	seed int
	out []int
	a []float
	b []float
	c []float
	x []int
	y []int
	z []int
}

fn next(s int) int {
	return (s * 1103515245 + 12345) % 2147483648
}

fn floats(n int, s int) []float {
	// Many that are odd in some lists: NaN, and zeros of both signs.
	seldom := [11, 11, 3, 400][s % 4]
	odd := [0.0, -0.0, 1.0 / 0.0, -1.0 / 0.0, 0.0 / 0.0, 1e308, 5e-324, -2.5]
	out := make([]float, n)
	for i in 0..n {
		s = next(s)
		v := s / 7
		if v % seldom == 0 { out[i] = odd[v / 400 % 8] } else { out[i] = float(v % 2000 - 1000) / 8.0 }
	}
	return out
}

fn ints(n int, s int) []int {
	out := make([]int, n)
	for i in 0..n {
		s = next(s)
		v := s / 7
		out[i] = v % 200 - 100
		if s % 3 == 0 { out[i] = v % 7 }
		if v % 97 == 0 { out[i] = 9223372036854775807 - v % 5 }
		if v % 89 == 0 { out[i] = v % 5 - 9223372036854775807 }
	}
	return out
}

fn fill(c Call) {
	c.a = floats(c.n, c.seed)
	c.b = floats(c.n, c.seed + 1)
	c.c = floats(c.n + 3, c.seed + 2)
	c.x = ints(c.n, c.seed + 3)
	c.y = ints(c.n, c.seed + 4)
	c.z = ints(c.n + 3, c.seed + 5)
	if c.seed / 3 % 4 < 2 {
		// None above zero, or none below: the largest or the smallest one is a zero of either sign.
		s := 1.0
		if c.seed / 3 % 4 == 0 { s = -1.0 }
		for xs in [c.a, c.b, c.c] {
			for i, v in xs { xs[i] = s * abs(v) }
		}
	}
	if c.same & 1 == 1 { c.b = c.a }
	if c.same & 2 == 2 { c.c = c.b }
	if c.same & 4 == 4 { c.y = c.x }
}

fn top(xs []float, m float) float {
	for i in 0..len(xs) { m = max(m, xs[i]) }
	return m
}

fn low_of(xs []float, m float) float {
	for i in 0..len(xs) { m = min(m, xs[i]) }
	return m
}

fn top_turned(xs []float, m float) float {
	for i in 0..len(xs) { if !(m > xs[i]) { m = xs[i] } }
	return m
}

fn bits(x float) int {
	if x != x { return 1 }
	return float_bits(x)
}

fn show(c Call, failed str) {
	h := 0
	for xs in [c.a, c.b, c.c] {
		for v in xs {
			b := float_bits(v)
			// The bits of a NaN are not part of a result.
			if v != v { b = 1 }
			h = wrapping_mul(h ^ b, 1099511628211) ^ (h >> 29)
		}
	}
	for xs in [c.x, c.y, c.z, c.out] {
		for v in xs { h = wrapping_mul(h ^ v, 1099511628211) ^ (h >> 29) }
	}
	println(c.which, c.n, c.same, h, lines(failed + "-")[0])
}
'''


def program(rng, cases):
    fs = [Gen(rng).function(k) for k in range(cases)]
    calls = "\n".join("\tif c.which == %d { f%d(c.a, c.b, c.c, c.x, c.y, c.z, 1.5, %d, c.n, c.out, c, [c.a, c.b, c.c], [c.x, c.y, c.z], c.from, c.to) }" % (k, k, rng.choice([0, 1, 2, 3])) for k in range(cases))
    return HEAD + "\n" + "\n\n".join(fs) + "\n\nfn one(c Call) int {\n" + calls + "\n\treturn 0\n}\n" + '''
fn main() {
	least := -9223372036854775807 - 1
	for which in 0..%d {
		for n in [0, 1, 7, 8, 9, 11, 13, 16, 17, 23, 40, 129] {
			for same in 0..8 {
				if same > 0 && n < 11 { continue }
				seed := which * 1000 + n * 10 + same
				c := Call{which: which, n: n, same: same, seed: seed, from: [0, 1, 9, 12, 9223372036854775807, least, 4][seed %% 7], to: [n, n, n - 1, least, least + 1, least + 9, -1, 0][(seed / 7 + same) %% 8]}
				fill(c)
				failed := __try(one, c)
				show(c, failed)
			}
		}
	}
}
''' % cases


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--cases", type=int, default=400)
    ap.add_argument("--batch", type=int, default=40)
    ap.add_argument("--interp", action="store_true")
    ap.add_argument("--wasm", action="store_true", help="in node as well (NODE names it)")
    ap.add_argument("--arm", action="store_true", help="for Linux on ARM64 as well, on the processor or in the simulator")
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--lychee", default=os.environ.get("LYC") or os.path.join(ROOT, "target", "release", "lychee" + EXE))
    a = ap.parse_args()
    work = os.path.join(ROOT, "target", "fuzz_vectors")
    os.makedirs(work, exist_ok=True)
    bad = calls = stopped = few = faults = 0
    took = {}
    for start in range(0, a.cases, a.batch):
        rng = random.Random(a.seed * 1000003 + start)
        path = os.path.join(work, "v%d-%d.lych" % (a.seed, start))
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(program(rng, min(a.batch, a.cases - start)))
        outs, differs = [], False
        # VPROOF=off: without the check of each loop in the compiler, to test the pass alone.
        usual = "proof" if os.environ.get("VPROOF") == "off" else ""
        ways = [(usual, {}), (("avx," + usual).strip(","), {}), ("vectors", {})]
        if a.interp:
            ways.append(("", {"LYCHEE_INTERP": "1"}))
        for opt, extra in ways:
            env = {**os.environ, "LYCHEE_OPT": opt, **extra}
            r = subprocess.run([os.path.abspath(a.lychee), "run", path], capture_output=True, text=True, errors="replace", env=env)
            if r.returncode:
                sys.exit("%s with LYCHEE_OPT=%s ended with %d\n%s" % (path, opt, r.returncode, (r.stdout + r.stderr)[-1500:]))
            outs.append(r.stdout.splitlines())
        if a.wasm:
            js = os.path.join(work, "v%d.wasm" % a.seed)
            subprocess.run([os.path.abspath(a.lychee), "build", "--target", "wasm", path, "-o", js], check=True, capture_output=True)
            r = subprocess.run([os.environ.get("NODE", "node"), js[:-5] + ".js"], capture_output=True, text=True, errors="replace")
            ways.append(("wasm", {}))
            outs.append(r.stdout.splitlines())
        if a.arm:
            import arm
            for name, opt in (("arm64", ""), ("arm64, no vectors", "vectors")):
                exe = os.path.join(work, "v%d.arm" % a.seed)
                err = arm.build(path, exe, "linux-arm64", opt=opt)
                if err:
                    sys.exit(err)
                code, out = arm.run([*arm.simulator(), exe])
                if code:
                    sys.exit("%s ended with %d\n%s" % (name, code, out[-1500:]))
                ways.append((name, {}))
                outs.append(out.splitlines())
        for name, opt, target in [("usual", "", []), ("avx", "avx", [])] + [("arm64", "", ["--target", "linux-arm64"])] * a.arm:
            c = subprocess.run([os.path.abspath(a.lychee), "opt", *target, path], capture_output=True, text=True, errors="replace", env={**os.environ, "LYCHEE_OPT": (opt + ",+proof").strip(",")})
            code = c.stdout
            for line in c.stderr.splitlines() if name == "usual" else []:
                # What the check in the compiler finds is a fault of the pass, though the program is right.
                if line.startswith("proof: ") and (" inputs " in line or "made no turn" in line):
                    few += 1
                elif line.startswith("proof: ") and usual == "":
                    faults += 1
                    differs = True
                    print("%s: %s" % (path, line[:400]))
            took[name] = took.get(name, 0) + sum("\n    vectors 0:" in x for x in re.findall(r"^fn f\d+\(.*?^}", code, re.M | re.S))
        calls += len(outs[0])
        stopped += sum(not l.endswith(" -") for l in outs[0])
        for k, o in enumerate(outs[1:], 1):
            for p, q in zip(o, outs[0]):
                if p != q:
                    bad += 1
                    differs = True
                    print("%s: usual     %s\n   %-9s %s" % (path, q, ways[k][0] or "interp", p))
                    if bad > 8:
                        sys.exit(1)
            if len(o) != len(outs[0]):
                sys.exit("%s: %d lines and %d" % (path, len(outs[0]), len(o)))
        if not a.keep and not differs:
            os.remove(path)
    print("seed %d: %d loops, with vectors %s, %d calls, %d of them stopped with an error: %s" % (a.seed, a.cases, ", ".join("%d %s" % (n, w) for w, n in took.items()), calls, stopped, "all the same" if not bad else "%d differ" % bad))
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
