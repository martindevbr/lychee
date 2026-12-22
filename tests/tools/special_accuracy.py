"""Accuracy of std/special and of the distributions of std/stats against mpmath.

    python tests/tools/special_accuracy.py                 400 random inputs per function
    python tests/tools/special_accuracy.py --n 5000 --seed 3 --only gammainc,betainc

Every function runs in one Lychee program on random inputs over its whole domain, tails
included, and the result is compared with the one of mpmath (pip install mpmath). Prints, per
function, the largest and the median relative error and the input of the largest. Exit status
1 when an error is above the limit of the function.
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
mp.mp.prec = 200


def bits(x):
    return struct.unpack("<q", struct.pack("<d", x))[0]


def unbits(b):
    return struct.unpack("<d", struct.pack("<q", b))[0]


def log(r, a, b):
    return 10 ** r.uniform(a, b)


def around(r, m, sd):
    """A point within 6 deviations of the mean most of the time, or anywhere."""
    if r.random() < 0.8:
        return max(m + sd * r.uniform(-6, 6), m * log(r, -3, 0))
    return m * log(r, -4, 2)


def gamma_args(top):
    def make(r):
        a = log(r, -3, top)
        return a, around(r, a, math.sqrt(a))
    return make


def beta_args(top):
    def make(r):
        a, b = log(r, -2, top), log(r, -2, top)
        m = a / (a + b)
        x = around(r, m, math.sqrt(m * (1 - m) / (a + b + 1)))
        if not 0 < x < 1:
            x = r.random()
        return a, b, x
    return make


def P(a, x):
    """The series of the lower part, whose terms are all positive."""
    term = total = mp.mpf(1)
    n = 0
    while term > total * mp.eps:
        n += 1
        term *= x / (a + n)
        total += term
    return total * mp.exp(a * mp.log(x) - x - mp.loggamma(a + 1))


def digits(front):
    """The bits for 1 - (a part), when what is left may be as small as front."""
    return 260 + max(0, -int(mp.log(front, 2))) if front > 0 else 5000


def Q(a, x):
    x = mp.mpf(x)
    with mp.workprec(digits(mp.exp(a * mp.log(x) - x - mp.loggamma(a + 1))) if x > a else 260):
        return 1 - P(a, x)


def I(a, b, x):
    a, b, x = mp.mpf(a), mp.mpf(b), mp.mpf(x)
    if x > a / (a + b):
        front = mp.exp(a * mp.log(x) + b * mp.log1p(-x) + mp.loggamma(a + b) - mp.loggamma(a) - mp.loggamma(b + 1))
        with mp.workprec(digits(front)):
            return 1 - I_low(b, a, 1 - x)
    return I_low(a, b, x)


def I_low(a, b, x):
    front = mp.exp(a * mp.log(x) + b * mp.log1p(-x) + mp.loggamma(a + b) - mp.loggamma(a + 1) - mp.loggamma(b))
    term = total = mp.mpf(1)
    n = 0
    while term > total * mp.eps:
        term *= x * (a + b + n) / (a + 1 + n)
        total += term
        n += 1
    return front * total


# name: (random arguments, exact value, largest relative error allowed)
FUNCS = {
    "erf": (lambda r: (r.choice([r.uniform(-6, 6), log(r, -300, 0)]),), mp.erf, 4e-16),
    "erfc": (lambda r: (r.uniform(-6, 26.5),), mp.erfc, 1e-15),
    "erfinv": (lambda r: (r.choice([r.uniform(-1, 1), log(r, -20, 0), 1 - log(r, -16, 0)]),), lambda y: mp.erfinv(y), 2e-15),
    "gamma": (lambda r: (r.choice([r.uniform(-170, 171), r.uniform(-5, 20), log(r, -300, 0)]),), mp.gamma, 4e-15),
    "lgamma": (lambda r: (r.choice([r.uniform(0, 5), log(r, -300, 300), r.uniform(1, 200)]),), mp.loggamma, 2e-15),
    "beta": (lambda r: (log(r, -3, 2.5), log(r, -3, 2.5)), mp.beta, 1e-13),
    "betaln": (lambda r: (log(r, -3, 6), log(r, 0.5, 6)), lambda a, b: mp.loggamma(a) + mp.loggamma(b) - mp.loggamma(mp.mpf(a) + b), 1e-13),
    "gammainc": (gamma_args(3.5), P, 2e-12),
    "gammaincc": (gamma_args(3.5), Q, 2e-12),
    "betainc": (beta_args(2), I, 2e-12),
    "betainc_wide": (beta_args(4), I, 2e-12),
}


def norm_low(x):
    return mp.erfc(-x / mp.sqrt(2)) / 2


def t_low(df, x):
    both = I(df / 2, mp.mpf(0.5), df / (df + x * x)) / 2
    return both if x < 0 else 1 - both


def binom_low(n, p, k):
    return sum(mp.binomial(n, i) * p ** i * (1 - p) ** (n - i) for i in range(int(k) + 1))


def binom_args(r):
    n = int(log(r, 0, 3))
    p = r.random()
    return n, p, min(n, max(0, int(around(r, n * p + 0.5, math.sqrt(n * p * (1 - p))))))


def poisson_args(r):
    mu = log(r, -2, 3)
    return mu, float(int(around(r, mu, math.sqrt(mu))))


def t_args(r):
    return log(r, -1, 5), r.choice([r.uniform(-10, 10), -log(r, -3, 3)])


def f_args(r):
    return log(r, -0.5, 3), log(r, -0.5, 3), log(r, -2, 2)


def tail(r):
    return r.choice([r.random(), log(r, -250, 0)])


# Distributions: the text of the call instead of a name.
CALLS = {
    "norm cdf": ("norm_dist(0, 1)?.cdf(a)", lambda r: (r.uniform(-37, 8),), norm_low, 1e-15),
    "norm pdf": ("norm_dist(0, 1)?.pdf(a)", lambda r: (r.uniform(-37, 37),), lambda x: mp.npdf(x), 1e-15),
    "norm ppf": ("norm_dist(0, 1)?.ppf(a)", lambda r: (tail(r),), lambda p: -mp.sqrt(2) * mp.erfinv(1 - 2 * p) if p > 1e-30 else mp.findroot(lambda x: mp.log(norm_low(x) / p), -mp.sqrt(-2 * mp.log(p))), 2e-15),
    "t cdf": ("t_dist(a)?.cdf(b)", t_args, t_low, 1e-12),
    "t pdf": ("t_dist(a)?.pdf(b)", t_args, lambda n, x: mp.gamma((n + 1) / 2) / mp.gamma(n / 2) / mp.sqrt(n * mp.pi) * (1 + x * x / n) ** (-(n + 1) / 2), 1e-12),
    "f cdf": ("f_dist(a, b)?.cdf(c)", f_args, lambda m, n, x: I(m / 2, n / 2, m * x / (m * x + n)), 1e-12),
    "f sf": ("f_dist(a, b)?.sf(c)", f_args, lambda m, n, x: I(n / 2, m / 2, n / (m * x + n)), 1e-12),
    "binom cdf": ("binom_dist(int(a), b)?.cdf(c)", binom_args, binom_low, 1e-12),
    "binom pmf": ("binom_dist(int(a), b)?.pmf(c)", binom_args, lambda n, p, k: mp.binomial(n, k) * p ** k * (1 - p) ** (n - k), 1e-12),
    "poisson cdf": ("poisson_dist(a)?.cdf(b)", poisson_args, lambda mu, k: Q(k + 1, mu), 1e-12),
    "poisson sf": ("poisson_dist(a)?.sf(b)", poisson_args, lambda mu, k: P(k + 1, mu), 1e-12),
    "poisson pmf": ("poisson_dist(a)?.pmf(b)", poisson_args, lambda mu, k: mp.exp(-mu + k * mp.log(mu) - mp.loggamma(k + 1)), 1e-12),
}
# The inverses, checked by what the exact function gives at the result.
BACK = {
    "gamma ppf": ("gammaincinv(a, b)", lambda r: (log(r, -2, 4), tail(r)), lambda x, a, p: P(a, x), lambda x, a, p: mp.exp(a * mp.log(x) - x - mp.loggamma(a)), 1e-12),
    "beta ppf": ("betaincinv(a, b, c)", lambda r: (log(r, -1, 3), log(r, -1, 3), tail(r)), lambda x, a, b, p: I(a, b, x), lambda x, a, b, p: x ** a * (1 - x) ** (b - 1) / mp.beta(a, b), 1e-12),
    "t ppf": ("t_dist(a)?.ppf(b)", lambda r: (log(r, -0.3, 5), r.choice([r.random(), log(r, -100, 0)])), lambda x, n, p: t_low(n, x), lambda x, n, p: abs(x) * mp.gamma((n + 1) / 2) / mp.gamma(n / 2) / mp.sqrt(n * mp.pi) * (1 + x * x / n) ** (-(n + 1) / 2), 1e-12),
}
FUNCS["gammainc_wide"] = (lambda r: (lambda a: (a, a + math.sqrt(a) * r.uniform(-20, 3)))(log(r, 4, 7)), P, 2e-12)
FUNCS["gammaincc_wide"] = (lambda r: (lambda a: (a, a + math.sqrt(a) * r.uniform(-3, 20)))(log(r, 4, 7)), Q, 2e-12)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--n", type=int, default=400)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--only", default="", help="parts of names, with commas")
    p.add_argument("--lychee", default=os.path.join(ROOT, "target", "release", "lychee.exe" if os.name == "nt" else "lychee"))
    o = p.parse_args()
    jobs = {}
    for n, (make, exact, limit) in FUNCS.items():
        args = {1: "a", 2: "a, b", 3: "a, b, c"}[len(make(random.Random(1)))]
        jobs[n] = ("%s(%s)" % (n.split("_")[0], args), make, exact, None, limit)
    for n, (call, make, exact, limit) in CALLS.items():
        jobs[n] = (call, make, exact, None, limit)
    for n, (call, make, back, slope, limit) in BACK.items():
        jobs[n] = (call, make, back, slope, limit)
    names = [n for n in jobs if not o.only or any(w in n for w in o.only.split(","))]
    rng = random.Random(o.seed)
    cases = [(n, tuple(float(x) for x in jobs[n][1](rng))) for n in names for _ in range(o.n)]
    out = ['import "std/stats"', "", "fn main() ! {", "\tfor line in lines(read_all()) {", '\t\tw := split(line, " ")', "\t\ta := float_from_bits(parse_int(w[1])?)",
           "\t\tb := float_from_bits(parse_int(w[2])?)", "\t\tc := float_from_bits(parse_int(w[3])?)", "\t\tr := 0.0", "\t\tn := parse_int(w[0])?"]
    out += ["\t\tif n == %d { r = %s }" % (i, jobs[n][0]) for i, n in enumerate(names)]
    out += ["\t\tprintln(float_bits(r))", "\t}", "}", ""]
    os.makedirs(WORK, exist_ok=True)
    src = os.path.join(WORK, "special_accuracy.lych")
    exe = os.path.join(WORK, "special_accuracy" + (".exe" if os.name == "nt" else ""))
    with open(src, "w", newline="\n") as f:
        f.write("\n".join(out))
    subprocess.run([o.lychee, "build", src, "-o", exe], check=True, stdout=subprocess.DEVNULL)
    text = "\n".join("%d %s" % (names.index(n), " ".join(str(bits(x)) for x in (v + (0.0, 0.0))[:3])) for n, v in cases)
    got = subprocess.run([exe], input=text, capture_output=True, text=True, check=True).stdout.split()
    bad = False
    at = 0
    for n in names:
        errs = []
        call, make, exact, slope, limit = jobs[n]
        for _ in range(o.n):
            v = cases[at][1]
            y = unbits(int(got[at]))
            at += 1
            m = [mp.mpf(x) for x in v]
            if slope:
                # y is an x: its error is that of the exact function there, over the slope.
                if y == 0 or abs(y) < 1e-290 or abs(y) > 1e290 or y == 1:
                    continue
                want = m[-1]
                err = abs((exact(mp.mpf(y), *m) - want) / slope(mp.mpf(y), *m))
            else:
                want = exact(*m)
                if abs(want) < 1e-290 or abs(want) > 1e300:
                    continue
                err = abs(y / want - 1) if y == y else mp.inf
            errs.append((float(err), v, y, mp.nstr(want, 17)))
        errs.sort(key=lambda e: e[0])
        worst = errs[-1]
        bad = bad or worst[0] > limit
        print("%-16s largest %.1e  median %.1e  %s %r gives %r (%s)" % (n, worst[0], errs[len(errs) // 2][0], "ABOVE the limit" if worst[0] > limit else "", worst[1], worst[2], worst[3]))
        sys.stdout.flush()
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
