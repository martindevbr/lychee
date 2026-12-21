"""The calls of solve.lych with SciPy, in microseconds. python docs/bench/solve.py"""
import math
import time

import numpy as np
from scipy import integrate, optimize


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
