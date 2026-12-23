"""Compares fma of std/math with exact arithmetic, and the instruction with the function in Lychee.

    python tests/tools/fuzz_fma.py [--cases N] [--seed S] [--interp] [--wasm]

The numbers are made to be difficult: sums that nearly cancel, that fall on a half of the last
place or right beside it, that end below the smallest normal number, and that overflow. One
program computes them all with the instruction and without (LYCHEE_OPT=floats), prints a digest
of a million results and the first ones in full, which are checked here with fractions.
"""

import argparse
import os
import struct
import subprocess
import sys
from fractions import Fraction

import wasm

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LYCHEE = os.path.join(ROOT, "target", "release", "lychee" + (".exe" if os.name == "nt" else ""))
NAN = 0x7FF0000000000001
PROGRAM = '''import "std/math"


struct Dice { state int }

fn roll(d Dice) int {
	d.state = d.state ^ d.state << 13
	d.state = d.state ^ d.state >> 7 & 144115188075855871
	d.state = d.state ^ d.state << 17
	return d.state
}

fn below(d Dice, n int) int { return (roll(d) >> 20 & 1073741823) % n }

// A float with a few bits set, all of them, or any.
fn number(d Dice, low int, high int) float {
	m := roll(d) & 4503599627370495
	kind := below(d, 5)
	if kind == 0 { m = 0 }
	if kind == 1 { m = m & (m << 7) & (m << 21) }
	if kind == 2 { m = 4503599627370495 ^ (1 << below(d, 52)) }
	if kind == 3 { m = 1 << below(d, 52) }
	e := low + below(d, high - low + 1)
	return float_from_bits((roll(d) & (1 << 63)) | (min(max(e, 0), 2046) << 52) | m)
}

fn triple(d Dice, out []float) {
	kind := below(d, 8)
	a := number(d, 900, 1150)
	b := number(d, 900, 1150)
	c := number(d, 700, 1350)
	if kind == 0 {
		a = number(d, 0, 2046)
		b = number(d, 0, 2046)
		c = number(d, 0, 2046)
	} else if kind == 1 {
		// near the smallest numbers
		a = number(d, 400, 600)
		b = number(d, 400, 600)
		c = number(d, 0, 60)
	} else if kind == 2 {
		// near the largest
		a = number(d, 1500, 1560)
		b = number(d, 1500, 1535)
		c = number(d, 1980, 2046)
	} else if kind < 6 {
		// nearly the same size, of either sign, with a few last places between them
		c = -(a * b)
		c = float_from_bits(float_bits(c) + below(d, 9) - 4)
		if kind == 4 { c = c * float_from_bits((1023 + below(d, 115) - 57) << 52) }
		if kind == 5 { c = -c * float_from_bits((1023 + below(d, 230) - 115) << 52) }
	} else if kind == 6 {
		special := [0.0, -0.0, 1.0 / 0.0, -1.0 / 0.0, 0.0 / 0.0, 5e-324, 1.0, -1.7976931348623157e308]
		a = special[below(d, 8)]
		if below(d, 2) == 0 { b = special[below(d, 8)] }
		if below(d, 2) == 0 { c = special[below(d, 8)] }
	}
	out[0] = a
	out[1] = b
	out[2] = c
}

fn bits(x float) int {
	if x != x { return 9218868437227405313 }
	return float_bits(x)
}

fn main() {
	d := Dice{state: SEED}
	t := [0.0, 0.0, 0.0]
	xs := make([]float, 64)
	ys := make([]float, 64)
	zs := make([]float, 64)
	digest := 0
	for n in 0..CASES / 64 {
		for i in 0..64 {
			triple(d, t)
			xs[i] = t[0]
			ys[i] = t[1]
			zs[i] = t[2]
		}
		one := fma(xs[n % 64], ys[n % 64], zs[n % 64])
		if n < SHOWN / 64 {
			for i in 0..64 { println("${bits(xs[i])} ${bits(ys[i])} ${bits(zs[i])} ${bits(fma(xs[i], ys[i], zs[i]))}") }
		}
		for i in 0..64 { zs[i] = fma(xs[i], ys[i], zs[i]) }
		if bits(one) != bits(zs[n % 64]) { println("a loop gives another result") }
		for z in zs { digest = (digest ^ bits(z)) << 5 ^ digest >> 11 ^ bits(z) }
	}
	println("digest ${digest}")
}
'''


def number(bits):
    return struct.unpack("<d", struct.pack("<q", bits))[0]


def exact(a, b, c):
    """The bits of a * b + c, NAN for NaN."""
    if not all(x - x == 0 for x in (a, b)) or not c - c == 0 or a == 0 or b == 0:
        r = c if (a - a == 0 and b - b == 0 and c - c != 0) else a * b + c
    else:
        r = Fraction(a) * Fraction(b) + Fraction(c)
        if r == 0:
            r = 0.0
        else:
            negative = r < 0
            try:
                r = float(abs(r))
            except OverflowError:
                r = float("inf")
            r = -r if negative else r
    return NAN if r != r else struct.unpack("<q", struct.pack("<d", r))[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", type=int, default=2000000)
    ap.add_argument("--shown", type=int, default=64000, help="how many are checked with fractions")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--interp", action="store_true")
    ap.add_argument("--wasm", action="store_true")
    ap.add_argument("--arm", action="store_true", help="for Linux on ARM64 as well, on the processor or in the simulator")
    args = ap.parse_args()
    where = os.path.join(ROOT, "target", "fuzz_fma")
    os.makedirs(where, exist_ok=True)
    path = os.path.join(where, "s%d.lych" % args.seed)
    text = PROGRAM.replace("SEED", str(args.seed * 2654435761 + 88172645463325252))
    text = text.replace("CASES", str(args.cases)).replace("SHOWN", str(min(args.shown, args.cases)))
    with open(path, "w", newline="\n") as f:
        f.write(text)
    runs = [("the instruction", {}, "run"), ("the function", {"LYCHEE_OPT": "floats"}, "run"),
            ("the instruction, no vectors", {"LYCHEE_OPT": "vectors"}, "run")]
    if args.interp:
        runs.append(("the interpreter", {"LYCHEE_INTERP": "1"}, "run"))
    if args.wasm:
        runs.append(("WebAssembly", {}, "wasm"))
    if args.arm:
        runs += [("ARM64", {}, "arm"), ("ARM64, no vectors", {"LYCHEE_OPT": "vectors"}, "arm")]
    outs = []
    for name, env, how in runs:
        e = dict(os.environ, **env)
        if how == "wasm":
            out = path[:-5] + ".wasm"
            problem = wasm.build(path, out)
            if problem:
                sys.exit(problem)
            cmd = wasm.command(out)
        elif how == "arm":
            import arm
            out = path[:-5] + ".arm"
            problem = arm.build(path, out, "linux-arm64", opt=env.get("LYCHEE_OPT", ""))
            if problem:
                sys.exit(problem)
            cmd = [*arm.simulator(), out]
        else:
            cmd = [LYCHEE, "run", path]
        r = subprocess.run(cmd, capture_output=True, text=True, env=e)
        if r.returncode != 0:
            sys.exit("%s: exit code %d\n%s" % (name, r.returncode, r.stderr[:2000]))
        outs.append((name, r.stdout.split("\n")))
    bad = 0
    first = outs[0][1]
    for name, out in outs[1:]:
        for x, y in zip(first, out):
            if x != y:
                print("%s and %s differ:\n  %s\n  %s" % (outs[0][0], name, x, y))
                bad += 1
                break
    checked = 0
    for line in first:
        w = line.split()
        if line.startswith("a loop"):
            print(line)
            bad += 1
        if len(w) != 4:
            continue
        a, b, c, r = (int(x) for x in w)
        want = exact(*(number(x) for x in (a, b, c)))
        checked += 1
        if want != r:
            bad += 1
            if bad < 6:
                print("fma(%r, %r, %r) is %r, not %r" % (number(a), number(b), number(c), number(r), number(want)))
    if bad or not checked:
        sys.exit("%d differences" % bad)
    print("seed %d: %d results the same in %d ways, %d of them checked with fractions" % (args.seed, args.cases, len(outs), checked))


if __name__ == "__main__":
    main()
