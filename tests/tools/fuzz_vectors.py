"""Random loops over lists, with vectors and without: every bit must be the same.

    python tests/tools/fuzz_vectors.py [--seed N] [--cases N] [--interp] [--keep]

Each case is a function with one loop over lists of floats and ints that reads and writes near
element i, gathers a smallest, a largest or a count, and sometimes leaves the lists. It is called
with lists of many lengths, with the same list in several places, and with numbers at the limits:
NaN, infinities, -0.0, the ends of int. The program is built three times: as usual, with
LYCHEE_OPT=avx (only what every processor has) and with LYCHEE_OPT=vectors (none). What they
print, the bits of all lists and the error that stopped a call, must be equal. --interp runs it in
the interpreter as well. The tool also counts how many loops became vectors.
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

    def index(self):
        r = self.r
        k = r.randint(0, 9)
        if k < 6:
            return "i"
        if k < 9:
            o = r.choice([1, 1, 2, 3, 4, 5, 8])
            return "i %s %d" % (r.choice("+-"), o)
        return "m + i"

    def f(self, d):
        r = self.r
        k = r.randint(0, 12)
        if d == 0 or k < 3:
            return r.choice(["%s[%s]" % (r.choice(FLOATS), self.index())] * 4 + ["k", "0.5", "2.0", "float(i)", "-1.25e10"])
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
            return r.choice(["%s[%s]" % (r.choice(INTS), self.index())] * 4 + ["m", "7", "-3", "i", "1000000007"])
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

    def function(self, k):
        r = self.r
        body = []
        for _ in range(r.choice([1, 1, 1, 2, 2, 3])):
            t = r.randint(0, 9)
            if t < 4:
                body.append("%s[%s] = %s" % (r.choice(FLOATS), self.index(), self.f(r.randint(1, 3))))
            elif t < 5:
                body.append("%s[%s] += %s" % (r.choice(FLOATS), "i", self.f(2)))
            elif t < 7:
                body.append("%s[%s] = %s" % (r.choice(INTS), self.index(), self.n(r.randint(1, 2))))
            elif t == 7 and r.random() < 0.5:
                e = r.choice(["%s[i]", "abs(%s[i])", "%s[i] * k"]) % r.choice(FLOATS)
                body.append(r.choice(["if %s > fhi { fhi = %s }" % (e, e), "if %s < flo { flo = %s }" % (e, e), "fhi = max(fhi, %s)" % e, "flo = min(flo, %s)" % e, "fhi = max(%s, fhi)" % e]))
            elif t < 8:
                v, op = r.choice([("lo", "<"), ("hi", ">")])
                e = "%s[i]" % r.choice(INTS)
                body.append("if %s %s %s { %s = %s }" % (e, op, v, v, e))
            elif t < 9:
                body.append("if %s[i] %s %s { count += 1 }" % (r.choice(INTS), r.choice(["<", "<=", ">", ">=", "==", "!="]), r.choice(["m", "0", "5", INTS[0] + "[i]"])))
            else:
                body.append("total += %s[i]" % r.choice(INTS))
        lo = r.choice(["0", "0", "1", "5", "m"])
        hi = r.choice(["n", "n", "n - 5", "len(a)", "len(a) - 8", "n + 1"])
        lines = ["fn f%d(a []float, b []float, c []float, x []int, y []int, z []int, k float, m int, n int, out []int) {" % k,
                 "\tlo := 9223372036854775807", "\thi := -lo", "\tcount := 0", "\ttotal := 0", "\tflo := %s" % r.choice(["a[0]", "1e300", "0.0", "0.0 / 0.0"]), "\tfhi := %s" % r.choice(["b[0]", "-1e300", "-0.0", "0.0"])]
        if r.random() < 0.2:
            lines += ["\ti := %s" % lo, "\twhile i < %s {" % hi] + ["\t\t" + b for b in body] + ["\t\ti += 1", "\t}"]
        else:
            lines += ["\tfor i in %s..%s {" % (lo, hi)] + ["\t\t" + b for b in body] + ["\t}"]
        return "\n".join(lines + ["\tappend(out, lo)", "\tappend(out, hi)", "\tappend(out, count)", "\tappend(out, total)", "\tappend(out, bits(flo))", "\tappend(out, bits(fhi))", "}"])


HEAD = '''import "std/math"

struct Call {
	which int
	n int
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
	odd := [0.0, -0.0, 1.0 / 0.0, -1.0 / 0.0, 0.0 / 0.0, 1e308, 5e-324, -2.5]
	out := make([]float, n)
	for i in 0..n {
		s = next(s)
		v := s / 7
		if v % 11 == 0 { out[i] = odd[v / 11 % 8] } else { out[i] = float(v % 2000 - 1000) / 8.0 }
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
	if c.same & 1 == 1 { c.b = c.a }
	if c.same & 2 == 2 { c.c = c.b }
	if c.same & 4 == 4 { c.y = c.x }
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
    calls = "\n".join("\tif c.which == %d { f%d(c.a, c.b, c.c, c.x, c.y, c.z, 1.5, %d, c.n, c.out) }" % (k, k, rng.choice([0, 1, 2, 3])) for k in range(cases))
    return HEAD + "\n" + "\n\n".join(fs) + "\n\nfn one(c Call) int {\n" + calls + "\n\treturn 0\n}\n" + '''
fn main() {
	for which in 0..%d {
		for n in [0, 1, 7, 8, 9, 11, 13, 16, 17, 23, 40, 129] {
			for same in 0..8 {
				if same > 0 && n %% 4 != which %% 4 { continue }
				c := Call{which: which, n: n, same: same, seed: which * 1000 + n * 10 + same}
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
    ap.add_argument("--lychee", default=os.path.join(ROOT, "target", "release", "lychee" + EXE))
    a = ap.parse_args()
    work = os.path.join(ROOT, "target", "fuzz_vectors")
    os.makedirs(work, exist_ok=True)
    vectors = bad = calls = stopped = 0
    for start in range(0, a.cases, a.batch):
        rng = random.Random(a.seed * 1000003 + start)
        path = os.path.join(work, "v%d.lych" % start)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(program(rng, min(a.batch, a.cases - start)))
        outs, differs = [], False
        ways = [("", {}), ("avx", {}), ("vectors", {})]
        if a.interp:
            ways.append(("", {"LYCHEE_INTERP": "1"}))
        for opt, extra in ways:
            env = {**os.environ, "LYCHEE_OPT": opt, **extra}
            r = subprocess.run([a.lychee, "run", path], capture_output=True, text=True, errors="replace", env=env)
            if r.returncode:
                sys.exit("%s with LYCHEE_OPT=%s ended with %d\n%s" % (path, opt, r.returncode, (r.stdout + r.stderr)[-1500:]))
            outs.append(r.stdout.splitlines())
        if a.wasm:
            js = os.path.join(work, "v.wasm")
            subprocess.run([a.lychee, "build", "--target", "wasm", path, "-o", js], check=True, capture_output=True)
            r = subprocess.run([os.environ.get("NODE", "node"), js[:-5] + ".js"], capture_output=True, text=True, errors="replace")
            ways.append(("wasm", {}))
            outs.append(r.stdout.splitlines())
        if a.arm:
            import arm
            for name, opt in (("arm64", ""), ("arm64, no vectors", "vectors")):
                exe = os.path.join(work, "v.arm")
                err = arm.build(path, exe, "linux-arm64", opt=opt)
                if err:
                    sys.exit(err)
                code, out = arm.run([*arm.simulator(), exe])
                if code:
                    sys.exit("%s ended with %d\n%s" % (name, code, out[-1500:]))
                ways.append((name, {}))
                outs.append(out.splitlines())
        code = subprocess.run([a.lychee, "code", path], capture_output=True, text=True, errors="replace").stdout
        vectors += len(re.findall(r"^    vectors \d+:", code, re.M))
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
    print("seed %d: %d loops, %d with vectors, %d calls, %d of them stopped with an error: %s" % (a.seed, a.cases, vectors, calls, stopped, "all the same" if not bad else "%d differ" % bad))
    sys.exit(bad > 0)


if __name__ == "__main__":
    main()
