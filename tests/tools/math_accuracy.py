"""Accuracy of std/math against mpmath, in units in the last place (ulp).

    python tests/tools/math_accuracy.py                 20,000 random inputs per function
    python tests/tools/math_accuracy.py --n 100000 --seed 3
    python tests/tools/math_accuracy.py --only sin,cos

Every function is run in one Lychee program on random inputs over several ranges and on
edge inputs (zeros, infinities, NaN, subnormals, limits of the domain). The result bits are
compared with the correctly rounded value from mpmath (pip install mpmath). Prints, per
function, the largest error in ulp and the input that gives it, and the edge inputs whose
result is wrong. Exit status 1 when an error is above --limit ulp or an edge is wrong.
"""
import argparse
import math
import os
import random
import struct
import subprocess
import sys

import mpmath as mp

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
WORK = os.path.join(ROOT, "target", "difftest")
mp.mp.prec = 400
INF = math.inf
NAN = math.nan
AUTO = None   # an edge input measured like the random ones


def bits(x):
    return struct.unpack("<q", struct.pack("<d", x))[0]


def unbits(b):
    return struct.unpack("<d", struct.pack("<q", b))[0]


def anyf(rng):
    """A finite float with a random exponent and sign."""
    return unbits((rng.getrandbits(63) % (0x7FF << 52)) - (rng.getrandbits(1) << 63))


def pos(rng):
    return abs(anyf(rng)) or 1.0


def near(rng, c, rel):
    return c * (1.0 + rng.uniform(-rel, rel))


def step(x, n):
    for _ in range(abs(n)):
        x = math.nextafter(x, INF if n > 0 else -INF)
    return x


def trig_arg(rng):
    r = rng.random()
    if r < 0.25:
        return rng.uniform(-math.pi, math.pi)
    if r < 0.4:
        return rng.uniform(-100, 100)
    if r < 0.55:
        return rng.uniform(-1e6, 1e6)
    if r < 0.7:
        return step(rng.randint(-10**6, 10**6) * (math.pi / 2), rng.randint(-3, 3))
    if r < 0.8:
        return rng.uniform(-1, 1) * 10.0 ** rng.randint(-300, -1)
    if r < 0.9:
        return rng.uniform(-1, 1) * 10.0 ** rng.randint(6, 30)
    return anyf(rng)


def exp_arg(rng):
    r = rng.random()
    if r < 0.5:
        return rng.uniform(-745.2, 709.8)
    if r < 0.8:
        return rng.uniform(-1, 1)
    return rng.uniform(-1, 1) * 10.0 ** rng.randint(-20, 0)


def log_arg(rng):
    r = rng.random()
    if r < 0.4:
        return pos(rng)
    if r < 0.6:
        return near(rng, 1.0, 10.0 ** rng.randint(-12, -1))
    if r < 0.8:
        return rng.uniform(0, 100)
    return 2.0 ** rng.randint(-1074, 1023) * rng.choice([1.0, 1.0, rng.uniform(1, 2)])


def pow_args(rng):
    r = rng.random()
    if r < 0.35:
        return (10.0 ** rng.uniform(-3, 3), rng.uniform(-60, 60))
    if r < 0.5:
        return (near(rng, 1.0, 1e-3), rng.uniform(-1e5, 1e5))
    if r < 0.6:
        return (-(10.0 ** rng.uniform(-2, 2)), float(rng.randint(-40, 40)))
    if r < 0.7:
        return (pos(rng), rng.choice([0.5, -0.5, 2.0, 3.0, -1.0, 1.0 / 3, 10.0, 0.1]))
    if r < 0.85:
        return (rng.uniform(0, 20), rng.uniform(-300, 300))
    return (float(rng.randint(1, 20)), float(rng.randint(-30, 60)))


def unit(rng):
    r = rng.random()
    if r < 0.6:
        return rng.uniform(-1, 1)
    if r < 0.8:
        return math.copysign(1 - 10.0 ** rng.uniform(-16, -1), rng.uniform(-1, 1))
    return rng.uniform(-1, 1) * 10.0 ** rng.randint(-30, 0)


def wide(rng):
    r = rng.random()
    if r < 0.4:
        return rng.uniform(-10, 10)
    if r < 0.6:
        return rng.uniform(-1, 1) * 10.0 ** rng.randint(-30, 30)
    return anyf(rng)


def hyper(rng):
    r = rng.random()
    if r < 0.4:
        return rng.uniform(-711, 711)
    if r < 0.8:
        return rng.uniform(-2, 2)
    return rng.uniform(-1, 1) * 10.0 ** rng.randint(-30, 0)


def mp_pow(x, y):
    if x < 0:
        r = mp.power(-x, y)
        return -r if int(y) % 2 else r
    return mp.power(x, y)


# name: (number of arguments, input generator, mpmath reference)
FUNCS = {
    "sqrt": (1, lambda r: pos(r), lambda x: mp.sqrt(x)),
    "exp": (1, exp_arg, lambda x: mp.exp(x)),
    "expm1": (1, exp_arg, lambda x: mp.expm1(x)),
    "ln": (1, log_arg, lambda x: mp.log(x)),
    "log2": (1, log_arg, lambda x: mp.log(x, 2)),
    "log10": (1, log_arg, lambda x: mp.log10(x)),
    "pow": (2, pow_args, mp_pow),
    "sin": (1, trig_arg, lambda x: mp.sin(x)),
    "cos": (1, trig_arg, lambda x: mp.cos(x)),
    "tan": (1, trig_arg, lambda x: mp.tan(x)),
    "asin": (1, unit, lambda x: mp.asin(x)),
    "acos": (1, unit, lambda x: mp.acos(x)),
    "atan": (1, wide, lambda x: mp.atan(x)),
    "atan2": (2, lambda r: (wide(r), wide(r)), lambda y, x: mp.atan2(y, x)),
    "sinh": (1, hyper, lambda x: mp.sinh(x)),
    "cosh": (1, hyper, lambda x: mp.cosh(x)),
    "tanh": (1, hyper, lambda x: mp.tanh(x)),
    "hypot": (2, lambda r: (wide(r), wide(r)), lambda x, y: mp.sqrt(mp.mpf(x) ** 2 + mp.mpf(y) ** 2)),
    "cbrt": (1, wide, lambda x: -mp.cbrt(-x) if x < 0 else mp.cbrt(x)),
}

BIG = 1.7976931348623157e308
TINY = 5e-324
PI = math.pi
# Edge inputs and the exact result each must give (nan matches any nan; zeros match in sign).
EDGES = {
    "sqrt": [((0.0,), 0.0), ((-0.0,), -0.0), ((INF,), INF), ((-1.0,), NAN), ((NAN,), NAN), ((4.0,), 2.0), ((TINY,), AUTO)],
    "exp": [((0.0,), 1.0), ((-0.0,), 1.0), ((INF,), INF), ((-INF,), 0.0), ((NAN,), NAN), ((710.0,), INF), ((-746.0,), 0.0), ((1.0,), AUTO),
            ((709.782712893384,), AUTO), ((-745.1332191019411,), AUTO), ((-708.0,), AUTO)],
    "expm1": [((0.0,), 0.0), ((-0.0,), -0.0), ((INF,), INF), ((-INF,), -1.0), ((NAN,), NAN), ((710.0,), INF), ((1e-300,), 1e-300), ((-50.0,), -1.0)],
    "ln": [((1.0,), 0.0), ((0.0,), -INF), ((-0.0,), -INF), ((-1.0,), NAN), ((INF,), INF), ((-INF,), NAN), ((NAN,), NAN), ((math.e,), AUTO)],
    "log2": [((1.0,), 0.0), ((0.0,), -INF), ((-1.0,), NAN), ((INF,), INF), ((NAN,), NAN), ((8.0,), 3.0), ((2.0 ** -1074,), -1074.0), ((2.0 ** 1023,), 1023.0)],
    "log10": [((1.0,), 0.0), ((0.0,), -INF), ((-1.0,), NAN), ((INF,), INF), ((NAN,), NAN), ((1000.0,), 3.0), ((1e-5,), -5.0), ((1e22,), 22.0), ((1e300,), 300.0)],
    "pow": [((0.0, 0.0), 1.0), ((NAN, 0.0), 1.0), ((1.0, NAN), 1.0), ((2.0, 10.0), 1024.0), ((-2.0, 3.0), -8.0), ((-2.0, 2.0), 4.0), ((-2.0, 0.5), NAN),
            ((0.0, -1.0), INF), ((-0.0, -1.0), -INF), ((-0.0, -2.0), INF), ((0.0, 3.0), 0.0), ((-0.0, 3.0), -0.0), ((INF, -1.0), 0.0), ((-INF, 3.0), -INF),
            ((-INF, 2.0), INF), ((2.0, INF), INF), ((0.5, INF), 0.0), ((2.0, -INF), 0.0), ((-1.0, INF), 1.0), ((2.0, 1024.0), INF), ((2.0, -1080.0), 0.0),
            ((10.0, 2.0), 100.0), ((10.0, -2.0), AUTO), ((2.0, 0.5), math.sqrt(2.0)), ((-8.0, 1.0 / 3), NAN), ((NAN, 1.0), NAN), ((3.0, 2.0), 9.0),
            ((2.0, -1074.0), 5e-324), ((10.0, 308.0), AUTO), ((10.0, 22.0), 1e22), ((5.0, 3.0), 125.0)],
    "sin": [((0.0,), 0.0), ((-0.0,), -0.0), ((INF,), NAN), ((-INF,), NAN), ((NAN,), NAN), ((1e22,), -0.8522008497671888), ((TINY,), TINY), ((PI,), 1.2246467991473532e-16)],
    "cos": [((0.0,), 1.0), ((INF,), NAN), ((NAN,), NAN), ((1e22,), AUTO), ((PI / 2,), 6.123233995736766e-17), ((BIG,), -0.9999876894265599)],
    "tan": [((0.0,), 0.0), ((-0.0,), -0.0), ((INF,), NAN), ((NAN,), NAN), ((1e22,), AUTO), ((PI / 2,), 1.633123935319537e16)],
    "asin": [((0.0,), 0.0), ((-0.0,), -0.0), ((1.0,), PI / 2), ((-1.0,), -PI / 2), ((1.0000000000000002,), NAN), ((NAN,), NAN), ((0.5,), AUTO)],
    "acos": [((1.0,), 0.0), ((-1.0,), PI), ((0.0,), PI / 2), ((2.0,), NAN), ((NAN,), NAN), ((0.5,), AUTO)],
    "atan": [((0.0,), 0.0), ((-0.0,), -0.0), ((INF,), PI / 2), ((-INF,), -PI / 2), ((NAN,), NAN), ((1.0,), PI / 4), ((BIG,), PI / 2)],
    "atan2": [((0.0, 0.0), 0.0), ((-0.0, 0.0), -0.0), ((0.0, -0.0), PI), ((-0.0, -0.0), -PI), ((0.0, 1.0), 0.0), ((0.0, -1.0), PI), ((-0.0, -1.0), -PI),
              ((1.0, 0.0), PI / 2), ((-1.0, 0.0), -PI / 2), ((1.0, -0.0), PI / 2), ((INF, INF), PI / 4), ((INF, -INF), 3 * PI / 4), ((-INF, -INF), -3 * PI / 4),
              ((1.0, INF), 0.0), ((1.0, -INF), PI), ((-1.0, -INF), -PI), ((INF, 1.0), PI / 2), ((NAN, 1.0), NAN), ((1.0, NAN), NAN), ((1.0, 1.0), PI / 4)],
    "sinh": [((0.0,), 0.0), ((-0.0,), -0.0), ((INF,), INF), ((-INF,), -INF), ((NAN,), NAN), ((711.0,), INF), ((-711.0,), -INF), ((710.4,), AUTO)],
    "cosh": [((0.0,), 1.0), ((INF,), INF), ((-INF,), INF), ((NAN,), NAN), ((711.0,), INF), ((710.4,), AUTO)],
    "tanh": [((0.0,), 0.0), ((-0.0,), -0.0), ((INF,), 1.0), ((-INF,), -1.0), ((NAN,), NAN), ((1000.0,), 1.0), ((TINY,), TINY)],
    "hypot": [((3.0, 4.0), 5.0), ((0.0, 0.0), 0.0), ((INF, NAN), INF), ((NAN, -INF), INF), ((NAN, 1.0), NAN), ((1e200, 1e200), AUTO),
              ((BIG, BIG), INF), ((TINY, TINY), AUTO), ((1e-200, 1e-200), AUTO), ((-5.0, 12.0), 13.0)],
    "cbrt": [((0.0,), 0.0), ((-0.0,), -0.0), ((INF,), INF), ((-INF,), -INF), ((NAN,), NAN), ((27.0,), 3.0), ((-8.0,), -2.0), ((1e-300,), AUTO), ((TINY,), AUTO)],
}

PROGRAM = '''import "std/math"
import "std/fs"

fn call(f int, a float, b float) float {
%s	return 0.0
}

fn main() {
	a := args()
	data := read_file(a[len(a) - 1]) or ""
	out := make([]byte, 0)
	for line in split(data, "\\n") {
		p := split(line, " ")
		if len(p) < 3 { continue }
		x := float_from_bits(parse_int(p[1]) or 0)
		y := float_from_bits(parse_int(p[2]) or 0)
		push(out, str(float_bits(call(parse_int(p[0]) or 0, x, y))))
		push(out, "\\n")
	}
	print(str(out))
}
'''


def ulp_of(x):
    x = abs(x)
    if x >= BIG:
        return math.ulp(BIG)
    return math.ulp(x)


def error_ulp(got, ref):
    """Distance from the exact result `ref` (an mpf) in ulps of the rounded reference."""
    try:
        r = float(ref)
    except OverflowError:
        r = math.copysign(INF, ref)
    if math.isinf(r):
        # The exact result rounds to infinity: the largest float is still within an ulp.
        return 0.0 if got == r else (1.0 if abs(got) == BIG and (got > 0) == (r > 0) else INF)
    if got != got or math.isinf(got):
        return INF
    return float(abs(mp.mpf(got) - ref) / ulp_of(r))


def same(got, want):
    if want != want:
        return got != got
    return bits(got) == bits(want)


def main():
    ap = argparse.ArgumentParser(description="Accuracy of std/math against mpmath, in ulp.")
    ap.add_argument("--n", type=int, default=20000, help="random inputs per function")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--only", default="", help="comma separated function names")
    ap.add_argument("--limit", type=float, default=2.0, help="largest error accepted, in ulp")
    ap.add_argument("--lychee", default=os.path.join(ROOT, "target", "release", "lychee.exe" if os.name == "nt" else "lychee"))
    a = ap.parse_args()
    names = [n for n in FUNCS if not a.only or n in a.only.split(",")]
    rng = random.Random(a.seed)
    cases = []
    for k, name in enumerate(names):
        nargs, gen, _ = FUNCS[name]
        for args, want in EDGES.get(name, []):
            cases.append((k, args, want))
        for _ in range(a.n):
            v = gen(rng)
            cases.append((k, v if nargs == 2 else (v,), None))
    arms = ""
    for k, name in enumerate(names):
        arms += "\tif f == %d { return %s(%s) }\n" % (k, name, "a, b" if FUNCS[name][0] == 2 else "a")
    os.makedirs(WORK, exist_ok=True)
    prog = os.path.join(WORK, "math_accuracy.lych")
    data = os.path.join(WORK, "math_accuracy.in")
    with open(prog, "w", newline="\n") as f:
        f.write(PROGRAM % arms)
    with open(data, "w", newline="\n") as f:
        for k, args, _ in cases:
            f.write("%d %d %d\n" % (k, bits(args[0]), bits(args[1]) if len(args) > 1 else 0))
    r = subprocess.run([a.lychee, "run", prog, data], capture_output=True, timeout=3600)
    if r.returncode != 0:
        sys.exit("the Lychee program failed:\n" + r.stdout.decode()[-1500:] + r.stderr.decode()[-1500:])
    got = [unbits(int(t)) for t in r.stdout.decode().split()]
    if len(got) != len(cases):
        sys.exit("%d results for %d cases" % (len(got), len(cases)))
    worst = {n: (0.0, None) for n in names}
    over = {n: 0 for n in names}
    count = {n: 0 for n in names}
    wrong = []
    for (k, args, want), g in zip(cases, got):
        name = names[k]
        if want is not None:
            if not same(g, want):
                wrong.append("%s%s = %r, expected %r" % (name, args, g, want))
            continue
        try:
            ref = FUNCS[name][2](*args)
        except (ValueError, ZeroDivisionError, OverflowError):
            continue
        if not isinstance(ref, mp.mpf):
            if isinstance(ref, mp.mpc):
                if g == g:
                    wrong.append("%s%s = %r, expected nan" % (name, args, g))
                continue
            ref = mp.mpf(ref)
        if mp.isnan(ref):
            if g == g:
                wrong.append("%s%s = %r, expected nan" % (name, args, g))
            continue
        e = error_ulp(g, ref)
        count[name] += 1
        if e > 1.0:
            over[name] += 1
        if e > worst[name][0]:
            worst[name] = (e, (args, g))
    print("%-7s %8s %10s %8s  %s" % ("func", "inputs", "max ulp", "> 1 ulp", "worst input"))
    bad = bool(wrong)
    for n in names:
        e, at = worst[n]
        print("%-7s %8d %10.3f %8d  %s" % (n, count[n], e, over[n], "" if at is None else "%r -> %r" % at))
        bad = bad or e > a.limit
    for w in wrong:
        print("EDGE " + w)
    print("%d edge inputs wrong" % len(wrong))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
