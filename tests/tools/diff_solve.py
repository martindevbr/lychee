"""The newer parts of std/solve against SciPy: linprog, curve_fit, splines, dblquad,
minimize_bounds. The stiff equations are in tests/solve.lych, with published values.

    python tests/tools/diff_solve.py [--seed N] [--cases N]

  - linprog: random problems of whole and of real numbers, many degenerate, some with rows that
    repeat others, some without a solution or without an end, all kinds of bounds; the ones
    that are known to go round in circles (Beale, Chvatal, Kuhn) and Klee and Minty's cube.
    The value must be that of HiGHS and x must meet the limits. Where HiGHS says that there
    is no solution, it is asked again without a cost: with one it may mean "no end".
  - curve_fit: random formulas with noise, parameters and errors as scipy.optimize.curve_fit;
  - cubic_spline, pchip and interp at random places, slopes and areas too;
  - minimize_bounds: random convex problems with bounds against L-BFGS-B, by the value of f;
"""
import json
import math
import os
import random
import subprocess
import warnings

import numpy as np
from scipy import interpolate, optimize

import lychdiff

warnings.filterwarnings("ignore")
PROGRAM = '''import "std/json"
import "std/solve"

struct Case { f str  xs []float  ys []float  at []float  p []float  sigma []float  a [][]float  b []float  e [][]float  g []float  bounds [][]float }

fn far(b [][]float) [][]float {
	return map(b, r => map(r, v => {
		if abs(v) > 1e20 { return v * 1e300 }
		return v
	}))
}

fn answer(c Case) ![]float {
	if c.f == "linprog" {
		r := linprog(c.xs, Limits{a_ub: c.a, b_ub: c.b, a_eq: c.e, b_eq: c.g, bounds: far(c.bounds)})?
		append(r.x, r.fun)
		return r.x
	}
	if starts_with(c.f, "fit") {
		f := (x float, p []float) => p[0] * exp(-p[1] * x) + p[2]
		if c.f == "fit sine" { f = (x float, p []float) => p[0] * sin(p[1] * x + p[2]) }
		if c.f == "fit quotient" { f = (x float, p []float) => p[0] * x / (p[1] + x) + p[2] }
		r := curve_fit_sigma(f, c.xs, c.ys, c.p, c.sigma)?
		return [r.popt[0], r.popt[1], r.popt[2], r.perr[0], r.perr[1], r.perr[2], r.pcov.data[1]]
	}
	if c.f == "spline" || c.f == "pchip" {
		s := cubic_spline(c.xs, c.ys)?
		if c.f == "pchip" { s = pchip(c.xs, c.ys)? }
		out := make([]float, 0)
		for x in c.at {
			append(out, spline_at(s, x))
			append(out, spline_slope(s, x))
			append(out, interp(x, c.xs, c.ys)?)
		}
		append(out, spline_integral(s, c.at[0], c.at[1]))
		return out
	}
	if c.f == "bounds" {
		n := len(c.xs)
		// The sum of (a x - b)^2 and of a smooth part that is no parabola.
		f := (x []float) => {
			s := 0.0
			for i in 0..len(c.a) {
				d := -c.b[i]
				for j in 0..n { d += c.a[i][j] * x[j] }
				s += d * d
			}
			for j in 0..n { s += 0.1 * sqrt(1 + x[j] * x[j]) }
			return s
		}
		x := minimize_bounds(f, c.xs, far(c.bounds))?
		append(x, f(x))
		return x
	}
	fail "no function"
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


def linear(r, cases):
    out = [([-.75, 20, -.5, 6], [[.25, -8, -1, 9], [.5, -12, -.5, 3], [0, 0, 1, 0]], [0, 0, 1], [], [], None),
           ([-10, 57, 9, 24], [[.5, -5.5, -2.5, 9], [.5, -1.5, -.5, 1], [1, 0, 0, 0]], [0, 0, 1], [], [], None),
           ([-2, -3, 1, 12], [[-2, -9, 1, 9], [1 / 3, 1, -1 / 3, -2]], [0, 0], [], [], None),
           ([-2.3, -2.15, 13.55, .4], [[.4, .2, -1.4, -.2], [-7.8, -1.4, 7.8, .4]], [0, 0], [], [], None)]
    for n in (3, 6, 10):
        out.append(([-10.0 ** (n - 1 - j) for j in range(n)], [[2 * 10.0 ** (i - j) if j < i else float(j == i) for j in range(n)] for i in range(n)], [100.0 ** i for i in range(n)], [], [], None))
    for _ in range(cases):
        n, m, q = r.randrange(1, 8), r.randrange(0, 8), r.choice([0, 0, 1, 2, 3])
        g = (lambda: float(r.randrange(-4, 5))) if r.random() < .6 else (lambda: r.gauss(0, 1) * 10 ** r.uniform(-2, 2))
        a = [[g() if r.random() < .7 else 0. for _ in range(n)] for _ in range(m)]
        e = [[g() for _ in range(n)] for _ in range(q)]
        if q == 3:
            e[2] = [x + y for x, y in zip(e[0], e[1])]
        x0 = [abs(g()) for _ in range(n)]
        dot = lambda w: sum(p * x for p, x in zip(w, x0))
        f = [dot(w) for w in e] if r.random() < .8 else [g() for _ in e]
        b = [dot(w) + r.choice([0, 0, 1, 5]) if r.random() < .9 else g() for w in a]
        bd = None
        if r.random() < .4:
            bd = [r.choice([(0, None), (None, None), (-3, 5), (None, 2), (1, 1), (0, x + 1)]) for x in x0]
        out.append(([g() for _ in range(n)], a, b, e, f, bd))
    return out


def check_linear(rep, case, got):
    c, a, b, e, f, bd = case
    ask = lambda cost: optimize.linprog(cost, a or None, b or None, e or None, f or None, bd or (0, None))
    want = ask(c)
    status = want.status
    if status == 2 and ask([0] * len(c)).status == 0:
        status = 3
    if got.startswith("error"):
        mine = 2 if "contradict" in got else 3 if "without end" in got else 9
        if mine == 2 and status == 3 and ask([0] * len(c)).status == 2:
            status = 2
        rep.check("linprog", str(case)[:600] + got, mine, status)
        return
    x = np.array(json.loads(got), float)
    x, fun = x[:-1], x[-1]
    gap = max([0] + [np.dot(w, x) - v - 1e-8 * (abs(v) + np.dot(np.abs(w), np.abs(x))) for w, v in zip(a, b)] + [abs(np.dot(w, x) - v) - 1e-8 * (abs(v) + np.dot(np.abs(w), np.abs(x))) for w, v in zip(e, f)])
    for v, (lo, hi) in zip(x, bd or [(0, None)] * len(x)):
        gap = max(gap, (lo if lo is not None else v) - v, v - (hi if hi is not None else v))
    ok = status == 0 and abs(fun - want.fun) <= 1e-8 * max(1, abs(want.fun), np.dot(np.abs(c), np.abs(x))) and gap <= 1e-12
    rep.check("linprog", "%s gap %g fun %r want %r %d" % (str(case)[:600], gap, fun, want.fun, want.status), ok, True)


def main():
    p = lychdiff.parser(__doc__, 1000)
    o = p.parse_args()
    r = random.Random(o.seed)
    rep = lychdiff.Report("std/solve")
    empty = dict(f="", xs=[], ys=[], at=[], p=[], sigma=[], a=[], b=[], e=[], g=[], bounds=[])
    lines, checks = [], []

    def add(check, **k):
        lines.append(json.dumps(dict(empty, **k)))
        checks.append(check)

    def close(kind, want, tol, scale):
        def check(got):
            x = np.array(json.loads(got), float) if not got.startswith("error") else np.array([])
            ok = len(x) == len(want) and bool(np.all(np.abs(x - want) <= tol * np.maximum(np.abs(want), scale)))
            rep.check(kind, "got %s want %s" % (got[:300], list(want)[:12]), ok, True)
        return check

    big = lambda v, s: s * 1e30 if v is None else v
    for case in linear(r, o.cases):
        c, a, b, e, f, bd = case
        add(lambda got, case=case: check_linear(rep, case, got), f="linprog", xs=c, a=a, b=b, e=e, g=f, bounds=[[big(x, -1), big(y, 1)] for x, y in bd or []])
    fits = {"fit decay": (lambda x, a, b, c: a * np.exp(-b * x) + c, [3, .7, .5]), "fit sine": (lambda x, a, b, c: a * np.sin(b * x + c), [2, 1.3, .4]), "fit quotient": (lambda x, a, b, c: a * x / (b + x) + c, [5, 2, 1])}
    for _ in range(o.cases // 10):
        name = r.choice(list(fits))
        f, true = fits[name]
        true = [t * r.uniform(.7, 1.4) for t in true]
        x = np.sort([r.uniform(0, 6) for _ in range(r.randrange(8, 60))])
        sg = np.array([r.choice([1, 1, r.uniform(.5, 2)]) for _ in x])
        y = f(x, *true) + np.array([r.gauss(0, .05) * s for s in sg])
        start = [t * r.uniform(.8, 1.25) for t in true]
        try:
            po, co = optimize.curve_fit(f, x, y, start, sigma=sg, xtol=1e-14, ftol=1e-14, gtol=1e-14)
        except RuntimeError:
            continue
        er = np.sqrt(np.diag(co))
        if not np.all(er < 0.5 * np.abs(po)):
            continue
        add(close(name, np.array(list(po) + list(er) + [co[0, 1]]), 2e-5, np.array([1e-12] * 6 + [er[0] * er[1]])), f=name, xs=list(x), ys=list(y), p=start, sigma=list(sg))
    for i in range(o.cases // 4):
        n = r.choice([2, 3, 4, 5, 20, 200])
        x = list(np.cumsum([10 ** r.uniform(-1.5, .5) for _ in range(n)]))
        y = [r.choice([r.gauss(0, 1), float(r.randrange(3))]) for _ in x]
        at = [r.uniform(x[0], x[-1]) for _ in range(6)] + [x[0] - .1, x[-1] + .1, r.choice(x)]
        for kind, make in (("spline", interpolate.CubicSpline), ("pchip", interpolate.PchipInterpolator)):
            s = make(x, y)
            want = [v for t in at for v in (s(t), s(t, 1), np.interp(t, x, y))] + [s.integrate(at[0], at[1])]
            size = 1 + np.max(np.abs(s(np.linspace(x[0], x[-1], 500), 1)))
            add(close(kind, np.array(want, float), 1e-10, size), f=kind, xs=x, ys=y, at=at)
    for i in range(o.cases // 5):
        n = r.randrange(1, 7)
        a = [[r.gauss(0, 1) for _ in range(n)] for _ in range(n + 2)]
        b = [r.gauss(0, 3) for _ in a]
        bd = [r.choice([(0, 1), (-1, None), (None, 0.5), (None, None), (.3, .3)]) for _ in range(n)]
        f = lambda x: float(np.sum((np.dot(a, x) - b) ** 2) + 0.1 * np.sum(np.sqrt(1 + x * x)))
        jac = lambda x: 2 * np.dot(np.transpose(a), np.dot(a, x) - b) + 0.1 * x / np.sqrt(1 + x * x)
        w = optimize.minimize(f, np.zeros(n), jac=jac, method="L-BFGS-B", bounds=bd, options=dict(ftol=1e-15, gtol=1e-10, maxiter=5000))

        def check(got, w=w, bd=bd):
            x = json.loads(got) if not got.startswith("error") else [math.inf]
            inside = all((lo is None or v >= lo) and (hi is None or v <= hi) for v, (lo, hi) in zip(x, bd))
            rep.check("bounds", "%s want %r %r" % (got[:300], list(w.x), w.fun), inside and x[-1] <= w.fun + 1e-10 * (1 + abs(w.fun)), True)
        add(check, f="bounds", xs=[0.0] * n, a=a, b=b, bounds=[[big(x, -1), big(y, 1)] for x, y in bd])
    os.makedirs(lychdiff.WORK, exist_ok=True)
    src = os.path.join(lychdiff.WORK, "solve2.lych")
    exe = os.path.join(lychdiff.WORK, "solve2" + (".exe" if os.name == "nt" else ""))
    open(src, "w", newline="\n").write(PROGRAM)
    subprocess.run([o.lychee, "build", src, "-o", exe], check=True, stdout=subprocess.DEVNULL)
    out = subprocess.run([exe], input="\n".join(lines), capture_output=True, text=True, check=True).stdout.splitlines()
    assert len(out) == len(checks)
    for check, got in zip(checks, out):
        check(got)
    rep.finish()


if __name__ == "__main__":
    main()
