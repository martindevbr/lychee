"""The calls of solve.lych with SciPy, in microseconds. python docs/bench/solve.py"""
import math
import time

import numpy as np
from scipy import integrate, interpolate, optimize


def bench(name, reps, f):
    best = 1e18
    for _ in range(5):
        t = time.perf_counter()
        for _ in range(reps):
            f()
        best = min(best, (time.perf_counter() - t) * 1e6 / reps)
    print(name, "%.2f" % best)


def lorenz(t, y):
    return [10 * (y[1] - y[0]), y[0] * (28 - y[2]) - y[1], y[0] * y[1] - 8 / 3 * y[2]]


def rosen(v):
    return 100 * (v[1] - v[0] ** 2) ** 2 + (1 - v[0]) ** 2


poly = [1.0] + [float(i * 7 % 11) - 5.0 for i in range(20)]
bench("solve_ivp(Lorenz to 20, tol 1e-9)", 1, lambda: integrate.solve_ivp(lorenz, [0, 20], [1, 1, 1], rtol=1e-9, atol=1e-9))
bench("quad(exp(-x*x), 0, 2)", 2000, lambda: integrate.quad(lambda x: math.exp(-x * x), 0, 2))
bench("brentq(cos(x) - x)", 10000, lambda: optimize.brentq(lambda x: math.cos(x) - x, 0, 1))
bench("fsolve(2 equations)", 500, lambda: optimize.fsolve(lambda v: [v[0] ** 2 + v[1] ** 2 - 4, v[0] * v[1] - 1], [2, 0]))
bench("roots(degree 20)", 200, lambda: np.roots(poly))
bench("minimize(Rosenbrock)", 20, lambda: optimize.minimize(rosen, [-1.2, 1]))
bench("minimize_bounds(Rosenbrock)", 20, lambda: optimize.minimize(rosen, [-1.2, 1], bounds=[(-2, 0.5), (-2, 2)]))


def robertson(t, y):
    return [-0.04 * y[0] + 1e4 * y[1] * y[2], 0.04 * y[0] - 1e4 * y[1] * y[2] - 3e7 * y[1] ** 2, 3e7 * y[1] ** 2]


def vdp(t, y):
    return [y[1], 1000 * (1 - y[0] ** 2) * y[1] - y[0]]


bench("solve_ivp Radau (Robertson to 4e10, 1e-8)", 1, lambda: integrate.solve_ivp(robertson, [0, 4e10], [1, 0, 0], method="Radau", rtol=1e-8, atol=1e-8))
bench("solve_ivp Radau (van der Pol, 1e-6)", 1, lambda: integrate.solve_ivp(vdp, [0, 3000], [2, 0], method="Radau", rtol=1e-6, atol=1e-6))
r = np.random.default_rng(1)
for n in (20, 100, 300):
    a, b, c = r.integers(0, 4, (n // 2, n)), 100.0 + r.integers(0, 100, n // 2), -r.random(n)
    bench("linprog(%d variables, %d limits)" % (n, n // 2), 3, lambda: optimize.linprog(c, a, b))
xs = np.sort(r.random(1000))
bench("cubic_spline(1000 points)", 200, lambda: interpolate.CubicSpline(xs, xs))
s = interpolate.CubicSpline(xs, xs)
bench("spline_at, 1000 times", 500, lambda: s(xs))
ys = 3 * np.exp(-2 * xs) + 0.01 * r.random(1000)
bench("curve_fit(1000 points, 2 parameters)", 50, lambda: optimize.curve_fit(lambda x, a, b: a * np.exp(-b * x), xs, ys, [1, 1]))
bench("dblquad(exp(-x*x - y*y), square)", 20, lambda: integrate.dblquad(lambda y, x: math.exp(-x * x - y * y), 0, 1, 0, 1))
