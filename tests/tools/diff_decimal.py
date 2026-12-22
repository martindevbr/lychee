"""Differential test of std/decimal against Python's decimal module.

    python tests/tools/diff_decimal.py [--seed N] [--cases N]

Python works with a precision that rounds nothing by itself, so its sums and
products are exact, as those of std/decimal are. Many cases lie on the limit of
a rounding: a 5 after the last place kept, or a digit beside it.
"""
import decimal
import random
import re

import lychdiff

PROGRAM = r'''
import "std/decimal"
import "std/fs"

fn mode(s str) Rounding {
	for m in [HalfUp, HalfEven, HalfDown, RoundUp, RoundDown, RoundCeil, RoundFloor] {
		if s == str(m) { return m }
	}
	return HalfUp
}

fn answer(p []str) !str {
	op := p[0]
	if op == "parse" {
		x := dec_parse(p[1]) catch e { return "err" }
		return dec_text(x)
	}
	a := dec(p[1])
	if op == "round" { return dec_text(dec_round(a, parse_int(p[2])?, mode(p[3]))) }
	if op == "fmt" { return dec_fmt(a, parse_int(p[2])?) }
	if op == "group" { return dec_group(a, parse_int(p[2])?, ",", ".") }
	if op == "pow" { return dec_text(dec_pow(a, parse_int(p[2])?)) }
	if op == "units" { return "${dec_units(a, parse_int(p[2])?) or -7}" }
	if op == "float" { return str(dec_float(a)) }
	if op == "split" {
		parts := dec_split(a, parse_int(p[2])?, 2)
		return "${dec_sum(parts) == a} ${join(map(parts, dec_text), " ")}"
	}
	b := dec(p[2])
	if op == "add" { return dec_text(dec_add(a, b)) }
	if op == "sub" { return dec_text(dec_sub(a, b)) }
	if op == "mul" { return dec_text(dec_mul(a, b)) }
	if op == "div" { return dec_text(dec_div(a, b, parse_int(p[3])?, mode(p[4]))) }
	if op == "cmp" { return "${dec_cmp(a, b)} ${a == b} ${dec_less(a, b)}" }
	fail "no such operation: ${op}"
}

fn main() ! {
	for line in split(read_file(args()[0])?, "\n") { println(answer(split(line, " "))?) }
}
'''

MODES = {
    "HalfUp": decimal.ROUND_HALF_UP, "HalfEven": decimal.ROUND_HALF_EVEN, "HalfDown": decimal.ROUND_HALF_DOWN,
    "RoundUp": decimal.ROUND_UP, "RoundDown": decimal.ROUND_DOWN, "RoundCeil": decimal.ROUND_CEILING, "RoundFloor": decimal.ROUND_FLOOR,
}
D = decimal.Decimal
CTX = decimal.Context(prec=100000, Emax=decimal.MAX_EMAX, Emin=decimal.MIN_EMIN)
FORM = re.compile(r"-?[0-9]+(\.[0-9]+)?([eE][+-]?[0-9]+)?")


def text(x):
    """The shortest plain text, as dec_text gives it."""
    s = format(x, "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def quantize(x, places, mode):
    return x.quantize(D(1).scaleb(-places), rounding=MODES[mode], context=CTX)


def ratio(a, b, places, mode):
    """a / b rounded once, from whole numbers: Python's division would round before quantize."""
    fa, fb = a.as_integer_ratio(), b.as_integer_ratio()
    n, d = fa[0] * fb[1], fa[1] * fb[0]
    if places >= 0:
        n *= 10**places
    else:
        d *= 10**-places
    neg = (n < 0) != (d < 0)
    q, r = divmod(abs(n), abs(d))
    half = (2 * r > abs(d)) - (2 * r < abs(d))
    up = r != 0 and {"HalfUp": half >= 0, "HalfEven": half > 0 or half == 0 and q % 2 == 1, "HalfDown": half > 0,
                     "RoundUp": True, "RoundDown": False, "RoundCeil": not neg, "RoundFloor": neg}[mode]
    q += up
    return D(-q if neg else q).scaleb(-places, context=CTX)


def number(rng):
    kind = rng.randint(0, 9)
    if kind < 5:
        n, p = rng.randint(-10**rng.randint(1, 9), 10**rng.randint(1, 9)), rng.randint(0, 4)
    elif kind < 7:
        n, p = rng.randint(-10**rng.randint(1, 60), 10**rng.randint(1, 60)), rng.randint(0, 50)
    elif kind == 7:
        n, p = rng.choice([1, -1]) * 10**rng.randint(0, 40) + rng.randint(-1, 1), rng.randint(0, 40)
    elif kind == 8:
        n, p = rng.randint(-99, 99) * 10**rng.randint(0, 20) + rng.choice([5, 50, 500, 499, 501]), rng.randint(0, 25)
    else:
        n, p = rng.randint(-1, 1), rng.randint(0, 3)
    return D(n).scaleb(-p, context=CTX)


def main():
    args = lychdiff.parser(__doc__.split("\n")[0], 100000).parse_args()
    decimal.setcontext(CTX)
    rng = random.Random(args.seed)
    rep = lychdiff.Report("std/decimal")
    lines, want = [], []

    def add(line, answer):
        lines.append(line)
        want.append(answer)

    for _ in range(args.cases):
        a, b = number(rng), number(rng)
        fa, fb = format(a, "f"), format(b, "f")
        mode = rng.choice(list(MODES))
        op = rng.randint(0, 12)
        if op == 0:
            add("add %s %s" % (fa, fb), text(a + b))
        elif op == 1:
            add("sub %s %s" % (fa, fb), text(a - b))
        elif op == 2:
            add("mul %s %s" % (fa, fb), text(a * b))
        elif op in (3, 4):
            p = rng.choice([0, 1, 2, 2, 2, 3, 10, 30, -1, -3])
            if rng.random() < 0.3:
                # A tie: a is b times a number that ends in 5 one place too far.
                a = b * (D(rng.randint(-1000, 1000) * 10 + 5).scaleb(-p - 1))
                fa = format(a, "f")
            if b != 0:
                add("div %s %s %d %s" % (fa, fb, p, mode), text(ratio(a, b, p, mode)))
        elif op in (5, 6):
            p = rng.randint(-3, 8)
            add("round %s %d %s" % (fa, p, mode), text(quantize(a, p, mode)))
        elif op == 7:
            p = rng.randint(0, 6)
            q = quantize(a, p, "HalfEven")
            q = abs(q) if q == 0 else q
            add("fmt %s %d" % (fa, p), format(q, "f"))
            add("group %s %d" % (fa, p), format(q, ",f"))
        elif op == 8:
            if rng.random() < 0.3:
                b = a
                fb = fa + ("0" if "." in fa else ".0")
            add("cmp %s %s" % (fa, fb), "%d %s %s" % ((a > b) - (a < b), str(a == b).lower(), str(a < b).lower()))
        elif op == 9:
            n = rng.randint(0, 6)
            add("pow %s %d" % (fa, n), text(a**n) if n else "1")
            p = rng.randint(0, 6)
            u = a.scaleb(p)
            add("units %s %d" % (fa, p), str(int(u)) if u == u.to_integral_value() and abs(u) < 2**63 else "-7")
        elif op == 10:
            t = quantize(D(rng.randint(-10**8, 10**8)).scaleb(-2), 2, "HalfUp")
            n = rng.randint(1, 13)
            cents = abs(int(t * 100))
            parts = [cents // n + (i < cents % n) for i in range(n)]
            add("split %s %d" % (t, n), "true " + " ".join(text(D(-c if t < 0 else c).scaleb(-2)) for c in parts))
        elif op == 11:
            s = rng.choice([fa, "%s%s%d" % (fa, rng.choice("eE"), rng.randint(-60, 60)), "%se+%d" % (fa, rng.randint(0, 9)), repr(float(a)), "1e10001", "1e-10001", "0e10000"])
            if rng.random() < 0.5:
                i = rng.randint(0, len(s))
                s = s[:i] + rng.choice(["", "-", "+", ".", "e", "E", "0", ",", "_", "x", "\xb2"]) + s[i + rng.randint(0, 1):]
            ok = FORM.fullmatch(s) and (not re.search("[eE]", s) or abs(int(re.split("[eE]", s)[1])) <= 10000)
            add("parse " + s, text(D(s)) if ok else "err")
        else:
            add("float " + fa, float(a).hex())
    got = lychdiff.run_lychee(args.lychee, "decimal", PROGRAM, lines)
    got = [float(g).hex() if s.startswith("float") else g for s, g in zip(lines, got)]
    lychdiff.compare(rep, "decimal", [s[:200] for s in lines], got, want)
    rep.finish()


if __name__ == "__main__":
    main()
