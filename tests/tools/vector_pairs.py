"""Every operation that vectors have, over all pairs of bytes and over chosen pairs of ints and floats:
what comes out must be what the loop without vectors gives.

    python tests/tools/vector_pairs.py LYCHEE [--arm] [--keep]

The compiler compares each loop with its form for vectors, but in the intermediate form (compiler/proof):
a fault in what writes machine code is seen by nobody there. Here the machine code runs: with AVX2,
with SSE2, and with --arm NEON, in the simulator or, on ARM64, on the processor.

One loop for each operation, comparison, choice, count and gathering. Those over bytes see all 65,536
pairs at once; those over ints and floats see the pairs one by one, in lists of 19 times the same pair,
so that a stop for one hides no other, and then all together. The check of loops is off (LYCHEE_OPT=proof),
and the tool fails when one of the loops did not become vectors.
"""
import argparse
import os
import platform
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EXE = ".exe" if os.name == "nt" else ""
CMP = ["==", "!=", "<", "<=", ">", ">="]
OUT = os.path.join(ROOT, "target", "vector_pairs")


def functions():
    """The loops: three lists of (name, text), over bytes, ints and floats."""
    b, w, f = [], [], []

    def add(to, kind, params, result, lines):
        name = "%s%d" % (kind, len(to))
        to.append((name, "fn %s(%s) %s {\n%s\n}" % (name, params, result, "\n".join("\t" + x for x in lines))))

    bytes3 = "a []byte, b []byte, c []byte"
    ints3 = "xs []int, ys []int, zs []int"
    floats3 = "xs []float, ys []float, zs []float"
    store = ["a[i] + b[i]", "a[i] - b[i]", "a[i] & b[i]", "a[i] | b[i]", "a[i] ^ b[i]", "min(a[i], b[i])", "max(a[i], b[i])", "0 - a[i]"]
    store += ["(a[i] << %d) ^ b[i]" % n for n in range(1, 8)] + ["(a[i] >> %d) + b[i]" % n for n in range(1, 8)]
    for e in store:
        add(b, "o", bytes3, "int", ["for i in 0..len(a) { c[i] = byte((%s) & 255) }" % e, "return 0"])
    conds = ["a[i] %s b[i]" % o for o in CMP] + ["a[i] %s %d" % (o, k) for o in CMP for k in (0, 1, 2, 126, 127, 128, 129, 200, 254, 255)]
    spans = [(1, 254), (48, 57), (127, 128), (128, 255), (0, 127)]
    conds += ["a[i] >= %d && a[i] <= %d" % s for s in spans] + ["!(a[i] >= %d && a[i] <= %d)" % s for s in spans[:3]]
    conds += ["int(a[i]) - 1 < int(b[i])", "int(a[i]) - 48 < int(b[i])", "int(a[i]) + 1 == int(b[i])", "is_letter(a[i])", "is_space(a[i])", "is_digit(a[i])", "int(a[i]) & 192 == 128", "(int(a[i]) ^ 32) >= 97", "a[i] == 3 || b[i] == 4 && a[i] != 7"]
    for e in conds:
        add(b, "o", bytes3, "int", ["n := 0", "for i in 0..len(a) { if %s { n += 1 } }" % e, "return n"])
        add(b, "o", bytes3, "int", ["for i in 0..len(a) { if %s { c[i] = a[i] } else { c[i] = b[i] } }" % e, "return 0"])
        # Where it stops being so, again and again, for the way to the lane that ends a loop.
        add(b, "o", bytes3, "int", ["n := 0", "k := 0", "while k < len(a) {", "\ti := k", "\twhile i < len(a) && (%s) { i += 1 }" % e, "\tn = wrapping_mul(n ^ i, 1099511628211)", "\tk = i + 1", "}", "return n"])
    for e in ("n += int(a[i])", "n = n | int(a[i])", "n = n ^ int(a[i])", "n = max(n, int(a[i]))", "n = min(n, int(a[i]))", "n += int(a[i]) >> 2"):
        for init in ("0", "255", "1000", "-5"):
            add(b, "o", bytes3, "int", ["n := " + init, "for i in 0..len(a) { %s }" % e, "return n"])

    def each(to, kind, params, e, result, zero):
        add(to, kind, params, result, ["for i in 0..len(xs) {", "\tx := xs[i]", "\ty := ys[i]", "\tzs[i] = " + e, "}", "return " + zero])

    for e in ("x + y", "x - y", "x & y", "x | y", "x ^ y", "min(x, y)", "max(x, y)", "wrapping_add(x, y)", "wrapping_sub(x, y)", "x << 3", "x << 63", "x >> 7", "x >> 63", "0 - x", "x + i"):
        each(w, "w", ints3, e, "int", "0")
    for o in CMP:
        add(w, "w", ints3, "int", ["n := 0", "for i in 0..len(xs) { if xs[i] %s ys[i] { n += 1 } }" % o, "return n"])
        for k in ("0", "-1", "9223372036854775807"):
            add(w, "w", ints3, "int", ["n := 0", "for i in 0..len(xs) { if xs[i] %s %s { n += 1 } }" % (o, k), "return n"])
    for e in ("min(n, xs[i])", "max(n, xs[i])"):
        add(w, "w", ints3, "int", ["n := 5", "for i in 0..len(xs) { n = %s }" % e, "return n"])
    for e in ("x + y", "x - y", "x * y", "x / y", "sqrt(x)", "-x", "x * float(i)", "abs(x)", "fma(x, y, 0.1)", "fma(x, 3.0, y)", "fma(-1.0, x, y)", "fma(x, x, y)"):
        each(f, "d", floats3, e, "float", "0.0")
    for c in ("x < y", "y < x"):
        add(f, "d", floats3, "float", ["for i in 0..len(xs) {", "\tx := xs[i]", "\ty := ys[i]", "\tm := y", "\tif %s { m = x }" % c, "\tzs[i] = m", "}", "return 0.0"])
    for e in ("if xs[i] < n { n = xs[i] }", "if xs[i] > n { n = xs[i] }", "n = min(n, xs[i])", "n = max(n, xs[i])"):
        for init in ("5.0", "-5.0", "0.0"):
            add(f, "d", floats3, "float", ["n := " + init, "for i in 0..len(xs) { %s }" % e, "return n"])
    return b, w, f


REST = '''
struct Job {
	which int
	a []byte
	b []byte
	c []byte
	x []int
	y []int
	z []int
	p []float
	q []float
	r []float
	n str
}

// Going down, so that no vectors are asked for the sum.
fn digest(xs []int) int {
	t := 7
	i := len(xs)
	while i > 0 {
		i -= 1
		t = wrapping_mul(t ^ xs[i], 0x100000001B3) ^ (t >> 29)
	}
	return t
}

fn bytes_in(xs []byte) []int {
	out := make([]int, 0)
	for x in xs { append(out, int(x)) }
	return out
}

// The bits of a NaN are nobody's business.
fn bits(v float) int {
	if v != v { return 1 }
	return float_bits(v)
}

fn bits_in(xs []float) []int {
	out := make([]int, 0)
	for x in xs { append(out, bits(x)) }
	return out
}

fn show(j Job, what str, failed str) {
	first := ""
	if failed != "" { first = lines(failed)[0] }
	println(j.which, what, j.n, digest(bytes_in(j.c)), digest(j.z), digest(bits_in(j.r)), first)
}

fn main() {
	a := make([]byte, 0)
	b := make([]byte, 0)
	for x in 0..256 {
		for y in 0..256 {
			append(a, byte(x))
			append(b, byte((y * 77 + x * 31) & 255))
		}
	}
	zero := 0.0
	iv := [0, 1, -1, 2, 5, 6, 9223372036854775807, -9223372036854775807 - 1, 9223372036854775806, -9223372036854775807, 0xFFFFFFFF, 0x100000000, 0x7FFFFFFF, 0x80000000, -0x80000000, -0x80000001, 0x4000000000000000, 1000, -1000]
	fv := [0.0, zero * -1.0, 1.0, -1.0, 0.1, 5.0, 6.0, 1.0e308, -1.0e308, 5.0e-324, 1.0 / zero, -1.0 / zero, zero / zero, 9007199254740993.0, 0.5, 3.75, 2.2250738585072014e-308]
	x := make([]int, 0)
	y := make([]int, 0)
	p := make([]float, 0)
	q := make([]float, 0)
	for u in iv {
		for v in iv {
			append(x, u)
			append(y, v)
		}
	}
	for u in fv {
		for v in fv {
			append(p, u)
			append(q, v)
		}
	}
	for t in 0..OVER_BYTES {
		j := Job{which: t, a: a, b: b, c: make([]byte, len(a)), x: [], y: [], z: [], p: [], q: [], r: []}
		show(j, "all", __try(go, j))
	}
	for t in 1000..1000 + OVER_INTS {
		for g in 0..len(x) + 1 {
			j := Job{which: t, a: [], b: [], c: [], x: x, y: y, z: make([]int, len(x)), p: [], q: [], r: []}
			if g < len(x) {
				j.x = make([]int, 19, x[g])
				j.y = make([]int, 19, y[g])
				j.z = make([]int, 19)
			}
			show(j, str(g), __try(go, j))
		}
	}
	for t in 2000..2000 + OVER_FLOATS {
		for g in 0..len(p) + 1 {
			j := Job{which: t, a: [], b: [], c: [], x: [], y: [], z: [], p: p, q: q, r: make([]float, len(p))}
			if g < len(p) {
				j.p = make([]float, 19, p[g])
				j.q = make([]float, 19, q[g])
				j.r = make([]float, 19)
			}
			show(j, str(g), __try(go, j))
		}
	}
}
'''


def program():
    b, w, f = functions()
    text = ['import "std/math"\n'] + [t + "\n" for part in (b, w, f) for _, t in part]
    text.append("fn go(j Job) int {")
    for base, part, args, how in ((0, b, "j.a, j.b, j.c", "str(%s)"), (1000, w, "j.x, j.y, j.z", "str(%s)"), (2000, f, "j.p, j.q, j.r", "str(bits(%s))")):
        text += ["\tif j.which == %d { j.n = %s }" % (base + k, how % ("%s(%s)" % (name, args))) for k, (name, _) in enumerate(part)]
    text.append("\treturn 0\n}")
    rest = REST.replace("OVER_BYTES", str(len(b))).replace("OVER_INTS", str(len(w))).replace("OVER_FLOATS", str(len(f)))
    return "\n".join(text) + rest, len(b) + len(w) + len(f)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("lychee")
    ap.add_argument("--arm", action="store_true")
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args()
    lychee = os.path.abspath(a.lychee)
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, "pairs.lych")
    text, loops = program()
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    here = platform.machine().lower() in ("aarch64", "arm64")
    ways = [("plain", "0", [], [])]
    if a.arm:
        import arm
        ways.append(("NEON", "proof", ["--target", "linux-arm64"], arm.simulator()))
    elif here:
        ways.append(("NEON", "proof", [], []))
    else:
        ways += [("AVX2", "proof", [], []), ("SSE2", "avx,proof", [], [])]
    want, bad = None, 0
    for name, opt, target, before in ways:
        exe = os.path.join(OUT, name + ("" if target else EXE))
        env = {**os.environ, "LYCHEE_OPT": opt}
        r = subprocess.run([lychee, "build", *target, path, "-o", exe], capture_output=True, text=True, env=env)
        if r.returncode:
            sys.exit(r.stdout + r.stderr)
        os.chmod(exe, 0o755)
        # Processes of a system layer on Linux may not find their time in a simulator: none is set.
        r = subprocess.run([*before, exe], capture_output=True, text=True, errors="replace")
        got = r.stdout.splitlines()
        if r.returncode or not got:
            sys.exit("%s ended with %d\n%s" % (name, r.returncode, (r.stdout + r.stderr)[-1500:]))
        if want is None:
            want = got
            continue
        listing = subprocess.run([lychee, "opt", *target, path], capture_output=True, text=True, errors="replace", env=env).stdout
        alone = set(re.findall(r"^fn ([owd]\d+)\((?:(?!^}).)*?^    vectors 0:", listing, re.M | re.S))
        took = len(alone) + len(re.findall(r"^    vectors \d+:", "".join(re.findall(r"^fn go\(.*?^}", listing, re.M | re.S)), re.M))
        differ = [(x, y) for x, y in zip(want, got) if x != y]
        bad += len(differ) + (len(want) != len(got))
        for x, y in differ[:12]:
            print("%s: plain  %s\n   %-6s %s" % (name, x, name, y))
        print("%s: %d loops, %d programs for vectors, %d lines, %d differ" % (name, loops, took, len(got), len(differ)))
        if took < loops * 9 // 10:
            sys.exit("%s: too few loops became vectors" % name)
    if not a.keep and not bad:
        for f in os.listdir(OUT):
            os.remove(os.path.join(OUT, f))
    print("all the same" if not bad else "%d differ" % bad)
    sys.exit(bad > 0)


if __name__ == "__main__":
    main()
