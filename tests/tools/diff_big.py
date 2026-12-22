"""Differential test of std/big against Python's int and fractions.Fraction.

    python tests/tools/diff_big.py [--seed N] [--cases N]

Sizes gather where std/big changes its way of working (one and two limbs of 30
bits, 48 for Karatsuba, 80 for division in halves, 700 for transforms), and the
numbers have long runs of ones and zeros, where carries and borrows travel far.
"""
import fractions
import math
import random
import sys

import lychdiff

PROGRAM = r'''
import "std/big"
import "std/fs"

fn frac_from(s str) Frac {
	return frac_parse(s) or frac(0, 1)
}

fn answer(p []str) !str {
	op := p[0]
	if op == "text" { return big_text(big_parse(p[1])?) }
	if op == "parse" { return big_text(big_parse(p[1]) or big(7)) }
	if op == "int" { return "${big_int(big(p[1])) or 7}" }
	if op == "float" { return str(big_float(big(p[1]))) }
	if op == "ffloat" { return str(frac_float(frac_from(p[1]))) }
	if starts_with(op, "f") {
		x := frac_from(p[1])
		if op == "fpow" { return frac_text(frac_pow(x, parse_int(p[2])?)) }
		if op == "ffloor" { return big_text(frac_floor(x)) }
		y := frac_from(p[2])
		if op == "fadd" { return frac_text(frac_add(x, y)) }
		if op == "fsub" { return frac_text(frac_sub(x, y)) }
		if op == "fmul" { return frac_text(frac_mul(x, y)) }
		if op == "fdiv" { return frac_text(frac_div(x, y)) }
		if op == "fcmp" { return "${frac_cmp(x, y)} ${x == y}" }
	}
	a := big(p[1])
	if op == "pow" { return big_text(big_pow(a, parse_int(p[2])?)) }
	if op == "shl" { return big_text(big_shl(a, parse_int(p[2])?)) }
	if op == "shr" { return big_text(big_shr(a, parse_int(p[2])?)) }
	if op == "sqrt" { return "${big_text(big_isqrt(a))} ${big_bits(a)}" }
	b := big(p[2])
	if op == "add" { return big_text(big_add(a, b)) }
	if op == "sub" { return big_text(big_sub(a, b)) }
	if op == "mul" { return big_text(big_mul(a, b)) }
	if op == "divmod" {
		d := big_divmod(a, b)
		return "${big_text(d.quo)} ${big_text(d.rem)} ${big_text(big_mod(a, b))}"
	}
	if op == "gcd" { return big_text(big_gcd(a, b)) }
	if op == "inv" { return big_text(big_inv_mod(a, b)) }
	if op == "cmp" { return "${big_cmp(a, b)} ${a == b} ${big_less(a, b)}" }
	if op == "powmod" { return big_text(big_pow_mod(a, b, big(p[3]))) }
	fail "no such operation: ${op}"
}

fn main() ! {
	for line in split(read_file(args()[0])?, "\n") { println(answer(split(line, " "))?) }
}
'''

SIZES = [0, 1, 1, 1, 2, 2, 3, 4, 5, 10, 24, 25, 46, 47, 48, 49, 50, 79, 80, 81, 95, 96, 97, 119, 120, 121, 159, 160, 161, 200, 239, 240, 241, 320, 400]
LONG = [699, 700, 701, 1023, 1024, 1025, 1399, 1400, 1401, 2048, 3000, 5000, 9000]


def number(rng, limbs, signed=True):
    bits = limbs * 30
    kind = rng.randint(0, 9)
    if bits == 0:
        return 0
    if kind < 4:
        n = rng.getrandbits(bits - rng.randint(0, 29))
    elif kind == 4:
        n = (1 << bits) - 1 - rng.choice([0, 1, 1 << rng.randint(0, bits - 1)])
    elif kind == 5:
        n = 1 << rng.randint(0, bits - 1)
    elif kind == 6:
        n = (1 << rng.randint(1, bits)) + rng.choice([-1, 1])
    else:
        # Runs of equal limbs, most of them all ones or all zeros.
        n = 0
        left = limbs
        while left > 0:
            run = rng.randint(1, left)
            limb = rng.choice([0, 0, 0x3FFFFFFF, 0x3FFFFFFF, 1, 0x20000000, rng.getrandbits(30)])
            for _ in range(run):
                n = n << 30 | limb
            left -= run
    if signed and rng.random() < 0.4:
        n = -n
    return n


def trunc(a, b):
    q = abs(a) // abs(b)
    if (a < 0) != (b < 0):
        q = -q
    return q, a - q * b


def main():
    sys.set_int_max_str_digits(0)
    args = lychdiff.parser(__doc__.split("\n")[0], 60000).parse_args()
    rng = random.Random(args.seed)
    rep = lychdiff.Report("std/big")
    lines, want = [], []

    def add(line, answer):
        lines.append(line)
        want.append(answer)

    def pair(long):
        if long:
            a, b = rng.choice(LONG), rng.choice(LONG + SIZES)
        else:
            a, b = rng.choice(SIZES), rng.choice(SIZES)
            if rng.random() < 0.3:
                b = max(0, a - rng.randint(0, 2))
        a, b = number(rng, a), number(rng, b)
        return (b, a) if rng.random() < 0.3 else (a, b)

    def fraction(limbs):
        return fractions.Fraction(number(rng, limbs), number(rng, max(1, limbs), False) or 1)

    for i in range(args.cases):
        long = i % 60 == 0
        a, b = pair(long)
        op = rng.randint(0, 19)
        if op == 0:
            add("add %d %d" % (a, b), str(a + b))
        elif op == 1:
            add("sub %d %d" % (a, b), str(a - b))
        elif op in (2, 3, 4):
            if op == 4:
                b = a
            add("mul %d %d" % (a, b), str(a * b))
        elif op in (5, 6, 7):
            if op == 7:
                # A quotient or a remainder at its limit.
                q = number(rng, rng.choice(SIZES))
                a = b * q + rng.choice([0, 1, -1, abs(b) - 1])
            b = b or 3
            q, r = trunc(a, b)
            add("divmod %d %d" % (a, b), "%d %d %d" % (q, r, a % b))
        elif op == 8:
            g = number(rng, rng.choice(SIZES[:12]))
            add("gcd %d %d" % (a * g, b * g), str(math.gcd(a * g, b * g)))
        elif op == 9:
            x = number(rng, rng.choice(SIZES[:14]))
            n = rng.randint(0, 12) if abs(x) > 50 else rng.randint(0, 300)
            add("pow %d %d" % (x, n), str(x**n))
        elif op == 10:
            m = number(rng, rng.choice([1, 1, 2, 3, 5, 9, 18]), False) or 1
            e = number(rng, rng.choice([0, 1, 1, 2, 3]), False)
            add("powmod %d %d %d" % (a, e, m), str(pow(a, e, m)))
        elif op == 11:
            m = number(rng, rng.choice(SIZES[:14]), False)
            if m < 2:
                m = 2
            try:
                x = pow(a, -1, m)
            except ValueError:
                x = 0
            add("inv %d %d" % (a, m), str(x))
        elif op == 12:
            x = abs(a)
            if rng.random() < 0.5:
                x = max(0, x * x + rng.choice([-1, 0, 1]))
            add("sqrt %d" % x, "%d %d" % (math.isqrt(x), x.bit_length()))
        elif op == 13:
            if rng.random() < 0.3:
                b = a + rng.choice([0, 1, -1])
            add("cmp %d %d" % (a, b), "%d %s %s" % ((a > b) - (a < b), str(a == b).lower(), str(a < b).lower()))
        elif op == 14:
            n = rng.choice([0, 1, 29, 30, 31, 60, rng.randint(0, 400)])
            add("shl %d %d" % (a, n), str(a << n))
            add("shr %d %d" % (a, n), str(a >> n))
        elif op == 15:
            x = rng.choice([a, (1 << 63) + rng.randint(-2, 2), -(1 << 63) + rng.randint(-2, 2), rng.getrandbits(62)])
            add("int %d" % x, str(x if -(1 << 63) <= x < 1 << 63 else 7))
        elif op == 16:
            s = str(a)
            k = rng.randint(0, 5)
            if k == 0:
                s = "-" + "0" * rng.randint(0, 30) + s.lstrip("-")
            elif k == 1:
                j = rng.randint(0, len(s))
                s = s[:j] + rng.choice("+-.x_\xb2") + s[j:]
            elif k == 2:
                s = rng.choice(["", "-", "+5", "--1", "-0", "00", "0x1", "1e5"])
            ok = s[1:] if s.startswith("-") else s
            good = ok != "" and all(c in "0123456789" for c in ok)
            add("parse " + s, str(int(s)) if good else "7")
        else:
            k = rng.choice([1, 1, 1, 2, 3, 12, 60])
            x, y = fraction(k), fraction(rng.choice([1, 1, k]))
            if rng.random() < 0.2:
                y = x
            f = rng.randint(0, 6)
            if f == 0:
                add("fadd %s %s" % (x, y), str(x + y))
            elif f == 1:
                add("fsub %s %s" % (x, y), str(x - y))
            elif f == 2:
                add("fmul %s %s" % (x, y), str(x * y))
            elif f == 3 and y != 0:
                add("fdiv %s %s" % (x, y), str(x / y))
            elif f == 4:
                add("fcmp %s %s" % (x, y), "%d %s" % ((x > y) - (x < y), str(x == y).lower()))
            elif f == 5 and x != 0:
                n = rng.randint(-6, 6)
                add("fpow %s %d" % (x, n), str(x**n))
            else:
                add("ffloor %s" % x, str(math.floor(x)))
    got = lychdiff.run_lychee(args.lychee, "big", PROGRAM, lines)
    lychdiff.compare(rep, "big", [s[:200] for s in lines], got, want)

    # Floats: the text of a Lychee float reads back as the same float.
    lines, want = [], []
    for _ in range(args.cases // 3):
        k = rng.randint(0, 5)
        if k == 0:
            x = rng.getrandbits(rng.randint(1, 1030)) * rng.choice([1, -1])
            add("float %d" % x, x)
        elif k == 1:
            # Halfway between two floats, or next to it.
            m = rng.getrandbits(53) | 1 << 52
            x = ((2 * m + 1) << rng.randint(1, 1000)) + rng.choice([-1, 0, 1])
            add("float %d" % x, x)
        elif k == 2:
            x = fractions.Fraction(rng.getrandbits(rng.randint(1, 300)), rng.getrandbits(rng.randint(1, 1300)) | 1)
            add("ffloat %s" % x, x)
        elif k == 3:
            # Below the normal floats, near the middle of two.
            x = fractions.Fraction(2 * rng.getrandbits(rng.randint(1, 53)) + 1, 1 << 1075) * (1 + fractions.Fraction(rng.choice([-1, 0, 1]), 1 << 200))
            add("ffloat %s" % x, x)
        else:
            x = fractions.Fraction(rng.randint(-10**6, 10**6), rng.randint(1, 10**6))
            add("ffloat %s" % x, x)

    def value(x):
        try:
            return float(x)
        except OverflowError:
            return math.inf if x > 0 else -math.inf

    got = lychdiff.run_lychee(args.lychee, "bigf", PROGRAM, lines)
    lychdiff.compare(rep, "to float", [s[:200] for s in lines], [float(g).hex() for g in got], [value(x).hex() for x in want])
    rep.finish()


if __name__ == "__main__":
    main()
