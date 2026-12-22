"""The calls of stats.lych with NumPy and SciPy, in nanoseconds. python docs/bench/stats.py"""
import time

import numpy as np
from scipy import special, stats


def bench(name, n, f):
    best = 1e18
    for _ in range(7):
        t = time.perf_counter()
        turns = 0
        while time.perf_counter() - t < 0.06:
            f()
            turns += 1
        best = min(best, (time.perf_counter() - t) * 1e9 / (n * turns))
    print("%-34s%9.1f" % (name, best))


n = 1000000
r = np.random.default_rng(1)
xs = r.normal(10, 3, n)
ys = 2 * xs + r.random(n)
bench("mean", n, lambda: xs.mean())
bench("stdev", n, lambda: xs.std(ddof=1))
bench("median", n, lambda: np.median(xs))
bench("percentile 99", n, lambda: np.percentile(xs, 99))
bench("histogram, 50 bins", n, lambda: np.histogram(xs, 50))
bench("correlation", n, lambda: np.corrcoef(xs, ys))
bench("linregress", n, lambda: stats.linregress(xs, ys))
bench("rankdata", n, lambda: stats.rankdata(xs))
part = xs[:10000]
us = r.random(10000)
n = 10000
bench("erf", n, lambda: special.erf(part - 10))
bench("gamma", n, lambda: special.gamma(part))
bench("lgamma", n, lambda: special.gammaln(part))
bench("normal cdf", n, lambda: special.ndtr((part - 10) / 3))
bench("normal ppf", n, lambda: special.ndtri(us))
bench("t cdf", n, lambda: special.stdtr(7, part - 10))
bench("t ppf", n, lambda: special.stdtrit(7, us))
bench("gamma cdf", n, lambda: special.gammainc(3, part / 3))
bench("gamma ppf", n, lambda: special.gammaincinv(3, us))
bench("binomial cdf", n, lambda: special.bdtr(part, 1000, 0.01))
bench("normal random", n, lambda: r.normal(10, 3, n))
bench("gamma random", n, lambda: r.gamma(3, 3, n))
bench("binomial random", n, lambda: r.binomial(1000, 0.01, n))
bench("poisson random, mu 300", n, lambda: r.poisson(300, n))
d = stats.norm(10, 3)
print("one call of stats.norm(10, 3).cdf(x)")
bench("", 1, lambda: d.cdf(12.0))
