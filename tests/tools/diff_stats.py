"""Differential test of std/stats against Python's statistics, NumPy and SciPy.

    python tests/tools/diff_stats.py [--seed N] [--cases N]

Random samples of many kinds: small and large, far from 0, with ties, whole numbers, very
unequal sizes. mean, stdev and the like are compared with the exact fractions of Python's
statistics module, which every Python has; the rest with NumPy and SciPy when they are
installed. Random numbers are compared with the exact distribution by a test of
Kolmogorov-Smirnov or chi-square. The accuracy of the distributions themselves is measured
by special_accuracy.py.
"""
import json
import math
import os
import random
import statistics
import subprocess
from fractions import Fraction

import lychdiff

try:
    import numpy as np
    import scipy.stats as st
except ImportError:
    np = st = None

PROGRAM = '''import "std/json"
import "std/stats"

struct Case { f str  xs []float  ys []float  q float }

fn test_result(t TestResult) []float {
	return [t.statistic, t.pvalue, t.df]
}

fn answer(c Case) ![]float {
	f := c.f
	if f == "one" { return [mean(c.xs)?, median(c.xs)?, percentile(c.xs, c.q)?, pvariance(c.xs)?, pstdev(c.xs)?] }
	if f == "two" { return [variance(c.xs)?, stdev(c.xs)?] }
	if f == "describe" {
		s := describe(c.xs)?
		return [s.n, s.mean, s.stdev, s.min, s.p25, s.median, s.p75, s.max]
	}
	if f == "running" {
		a := Running{}
		b := Running{}
		for i, x in c.xs { if i % 3 == 0 { running_add(a, x) } else { running_add(b, x) } }
		r := running_merge(a, b)
		return [r.n, r.mean, r.min, r.max, running_stdev(r)?]
	}
	if f == "average" { return [average(c.xs, c.ys)?] }
	if f == "histogram" {
		h := histogram(c.xs, int(c.q))?
		return map(range(len(h.counts) * 2 + 1), i => {
			if i < len(h.counts) { return float(h.counts[i]) }
			return h.edges[i - len(h.counts)]
		})
	}
	if f == "pair" { return [covariance(c.xs, c.ys)?, correlation(c.xs, c.ys)?] }
	if f == "linregress" {
		r := linregress(c.xs, c.ys)?
		return [r.slope, r.intercept, r.rvalue, r.pvalue, r.stderr, r.intercept_stderr]
	}
	if f == "rankdata" { return rankdata(c.xs) }
	if f == "pearsonr" { return test_result(pearsonr(c.xs, c.ys)?)[..2] }
	if f == "spearmanr" { return test_result(spearmanr(c.xs, c.ys)?)[..2] }
	if f == "ttest_1samp" { return test_result(ttest_1samp(c.xs, c.q)?) }
	if f == "student" { return test_result(ttest_ind(c.xs, c.ys, true)?) }
	if f == "welch" { return test_result(ttest_ind(c.xs, c.ys, false)?) }
	if f == "ttest_rel" { return test_result(ttest_rel(c.xs, c.ys)?) }
	if f == "mannwhitneyu" { return test_result(mannwhitneyu(c.xs, c.ys)?)[..2] }
	if f == "chisquare" { return test_result(chisquare(c.xs, c.ys)?)[..2] }
	if f == "contingency" { return test_result(chi2_contingency([c.xs, c.ys])?) }
	if f == "mean_ci" {
		i := mean_ci(c.xs, c.q)?
		return [i.low, i.high]
	}
	if f == "proportion_ci" {
		i := proportion_ci(int(c.xs[0]), int(c.xs[1]), c.q)?
		return [i.low, i.high]
	}
	random_seed(int(c.q))
	if f == "norm" { return norm_dist(c.xs[0], c.xs[1])?.rvs(20000) }
	if f == "t" { return t_dist(c.xs[0])?.rvs(20000) }
	if f == "chi2" { return chi2_dist(c.xs[0])?.rvs(20000) }
	if f == "f" { return f_dist(c.xs[0], c.xs[1])?.rvs(20000) }
	if f == "gamma" { return gamma_dist(c.xs[0], c.xs[1])?.rvs(20000) }
	if f == "expon" { return expon_dist(c.xs[0])?.rvs(20000) }
	if f == "beta" { return beta_dist(c.xs[0], c.xs[1])?.rvs(20000) }
	if f == "binom" { return binom_dist(int(c.xs[0]), c.xs[1])?.rvs(20000) }
	if f == "poisson" { return poisson_dist(c.xs[0])?.rvs(20000) }
	fail "no function ${f}"
}

fn range(n int) []int {
	out := make([]int, n)
	for i in 0..n { out[i] = i }
	return out
}

fn main() ! {
	for line in lines(read_all()) {
		c := json_decode[Case](line)?
		got := answer(c) catch e {
			println("error ${e}")
			continue
		}
		println(json_encode(got))
	}
}
'''


def sample(r, n=None):
    n = n or r.choice([1, 2, 3, 5, 8, 20, 100, 1000])
    kind = r.randrange(6)
    if kind == 0:
        return [r.gauss(0, 1) for _ in range(n)]
    if kind == 1:
        return [1e9 + r.random() for _ in range(n)]
    if kind == 2:
        return [float(r.randrange(6)) for _ in range(n)]
    if kind == 3:
        return [r.choice([-1, 1]) * 10 ** r.uniform(-12, 12) for _ in range(n)]
    if kind == 4:
        return [1e15 + r.randrange(100) for _ in range(n)]
    return [r.expovariate(0.01) for _ in range(n)]


def close(a, b, tol, scale=0.0):
    if a is None or (isinstance(a, float) and math.isnan(a)):
        return b is None or math.isnan(b)
    return abs(a - b) <= tol * max(abs(b), scale)


def main():
    p = lychdiff.parser(__doc__, 1500)
    a = p.parse_args()
    r = random.Random(a.seed)
    cases = []

    def add(f, xs, ys=(), q=0.0, want=None, tol=1e-13, scales=None):
        cases.append((dict(f=f, xs=[float(x) for x in xs], ys=[float(y) for y in ys], q=float(q)), want, tol, scales))

    for i in range(a.cases):
        xs = sample(r)
        n = len(xs)
        ex = [Fraction(x) for x in xs]
        m = sum(ex) / n
        pv = sum((x - m) ** 2 for x in ex) / n
        top = max(map(abs, xs))
        q = r.choice([0, 100, 50, 90, r.uniform(0, 100)])
        s = sorted(ex)
        at = Fraction(n - 1) * Fraction(q) / 100
        k = int(at)
        pc = s[k] + (s[min(k + 1, n - 1)] - s[k]) * (at - k)
        add("one", xs, q=q, want=[float(m), statistics.median(xs), float(pc), float(pv), math.sqrt(pv)], tol=4e-15, scales=[0, 0, top, 0, 0])
        if n > 1:
            add("two", xs, want=[float(pv * n / (n - 1)), statistics.stdev(xs)], tol=4e-15)
            v = statistics.variance(ex)
            add("running", xs, want=[n, float(m), min(xs), max(xs), math.sqrt(v)], tol=1e-9 if top > 1e8 else 1e-12, scales=[0, top, 0, 0, top * 1e-3])
        ws = [r.choice([0.0, 1.0, r.random()]) for _ in xs]
        if sum(ws):
            w = [Fraction(x) for x in ws]
            add("average", xs, ws, want=[float(sum(x * y for x, y in zip(ex, w)) / sum(w))], tol=1e-15 * 4, scales=[top])
        if not st:
            continue
        x = np.array(xs)
        if n > 1:
            add("describe", xs, want=[n, x.mean(), x.std(ddof=1), x.min(), np.percentile(x, 25), np.median(x), np.percentile(x, 75), x.max()], tol=1e-12, scales=[top] * 8)
        bins = r.randrange(1, 12)
        if top < 1e8:
            c, e = np.histogram(x, bins)
            add("histogram", xs, q=bins, want=[float(v) for v in c] + list(e), tol=1e-14, scales=[0] * bins + [top] * (bins + 1))
        add("rankdata", xs, want=list(st.rankdata(x)), tol=0)
        # Two samples: SciPy loses digits far from 0, so these are near it.
        n = r.choice([3, 5, 8, 9, 30, 300])
        kind = r.randrange(3)
        x = [r.gauss(2, 1), r.expovariate(1), r.randrange(9)][kind]
        make = [lambda: r.gauss(0, 1), lambda: r.expovariate(1), lambda: float(r.randrange(9))][kind]
        slope = r.choice([0, 0, 1, 30])
        xs = [make() for _ in range(n)]
        ys = [make() + slope * v for v in xs]
        x, y = np.array(xs), np.array(ys)
        if x.std() == 0 or y.std() == 0 or (x - y).std() == 0:
            continue
        add("pair", xs, ys, want=[np.cov(x, y)[0, 1], np.corrcoef(x, y)[0, 1]], tol=1e-12, scales=[1, 1])
        g = st.linregress(x, y)
        if abs(g.rvalue) < 1 - 1e-8:
            add("linregress", xs, ys, want=[g.slope, g.intercept, g.rvalue, g.pvalue, g.stderr, g.intercept_stderr], tol=1e-6 if abs(g.rvalue) > .99 else 1e-10, scales=[1, 1, 1, 0, 0, 0])
            g = st.pearsonr(x, y)
            add("pearsonr", xs, ys, want=[g.statistic, g.pvalue], tol=1e-6 if abs(g.statistic) > .99 else 1e-10, scales=[1, 1e-200])
            g = st.spearmanr(x, y)
            if abs(g.statistic) < 1 - 1e-12:
                add("spearmanr", xs, ys, want=[g.statistic, g.pvalue], tol=1e-9, scales=[1, 1e-200])
        g = st.ttest_1samp(x, 0.5)
        add("ttest_1samp", xs, q=0.5, want=[g.statistic, g.pvalue, n - 1], tol=1e-10, scales=[1, 0, 0])
        for f, eq in (("student", True), ("welch", False)):
            g = st.ttest_ind(x, y, equal_var=eq)
            add(f, xs, ys, want=[g.statistic, g.pvalue, g.df], tol=1e-9, scales=[1, 0, 0])
        g = st.ttest_rel(x, y)
        add("ttest_rel", xs, ys, want=[g.statistic, g.pvalue, n - 1], tol=1e-9, scales=[1, 0, 0])
        ys = ys[:r.randrange(1, n + 1)]
        g = st.mannwhitneyu(x, ys)
        add("mannwhitneyu", xs, ys, want=[g.statistic, g.pvalue], tol=1e-10)
        o = [float(r.randrange(1, 60)) for _ in range(r.randrange(2, 9))]
        g = st.chisquare(o)
        add("chisquare", o, want=[g.statistic, g.pvalue], tol=1e-12, scales=[1, 0])
        o2 = [float(r.randrange(1, 60)) for _ in o]
        g = st.chi2_contingency([o, o2])
        add("contingency", o, o2, want=[g.statistic, g.pvalue, g.dof], tol=1e-11, scales=[1, 0, 0])
        conf = r.choice([0.9, 0.95, 0.99, r.random()])
        lo, hi = st.t.interval(conf, n - 1, loc=x.mean(), scale=st.sem(x))
        add("mean_ci", xs, q=conf, want=[lo, hi], tol=1e-11, scales=[10, 10])
        cnt = r.randrange(1, 500)
        k = r.randrange(cnt + 1)
        g = st.binomtest(k, cnt).proportion_ci(conf, "wilson")
        add("proportion_ci", [k, cnt], q=conf, want=[g.low, g.high], tol=1e-11, scales=[1, 1])
    draws = []
    if st:
        for i in range(max(1, a.cases // 100)):
            u = lambda lo, hi: 10 ** r.uniform(lo, hi)
            for f, ps, d in (
                ("norm", (3, 2), lambda m, s: st.norm(m, s)), ("t", (u(0, 2),), st.t), ("chi2", (u(-1, 3),), st.chi2),
                ("f", (u(0, 2), u(0, 2)), st.f), ("gamma", (u(-1.5, 3), u(-2, 2)), lambda k, s: st.gamma(k, scale=s)),
                ("expon", (u(-2, 2),), lambda s: st.expon(scale=s)), ("beta", (u(-1, 2), u(-0.4, 2)), st.beta),
                ("binom", (r.choice([1, 7, 60, 5000, 10 ** 7]), r.random()), st.binom), ("poisson", (u(-1, 5),), st.poisson)):
                draws.append((f, ps, d(*ps)))
                cases.append((dict(f=f, xs=[float(v) for v in ps], ys=[], q=float(r.randrange(10 ** 9))), None, 0, None))
    rep = lychdiff.Report("std/stats")
    os.makedirs(lychdiff.WORK, exist_ok=True)
    src = os.path.join(lychdiff.WORK, "stats.lych")
    exe = os.path.join(lychdiff.WORK, "stats" + (".exe" if os.name == "nt" else ""))
    open(src, "w", newline="\n").write(PROGRAM)
    subprocess.run([a.lychee, "build", src, "-o", exe], check=True, stdout=subprocess.DEVNULL)
    text = "\n".join(json.dumps(c[0]) for c in cases)
    out = subprocess.run([exe], input=text, capture_output=True, text=True, check=True).stdout.splitlines()
    assert len(out) == len(cases), (len(out), len(cases))
    di = 0
    worst = {}
    for (c, want, tol, scales), line in zip(cases, out):
        label = {k: v for k, v in c.items() if v}
        if line.startswith("error"):
            rep.check(c["f"], str(label)[:300], line, "a result")
            continue
        got = json.loads(line)
        if want is None:
            f, ps, d = draws[di]
            di += 1
            x = np.sort(np.array(got))
            if f in ("binom", "poisson"):
                # Kolmogorov-Smirnov is on the safe side for counts.
                k, c1 = np.unique(x, return_counts=True)
                gap = np.max(np.abs(np.cumsum(c1) / len(x) - d.cdf(k)))
                pv = st.kstwobign.sf(gap * math.sqrt(len(x)))
            else:
                pv = st.kstest(x, d.cdf).pvalue
            rep.check(f, "%s %s p = %.2g" % (f, ps, pv), pv > 1e-6, True)
            continue
        ok = len(got) == len(want) and all(close(g, float(w), tol, (scales or [0] * len(want))[i]) for i, (g, w) in enumerate(zip(got, want)))
        rep.check(c["f"], "%s want %s got %s" % (str(label)[:300], [float(w) for w in want][:9], got[:9]), ok, True)
    rep.finish()


if __name__ == "__main__":
    main()
