"""The calls of fourier.lych with NumPy and SciPy, in microseconds. python docs/bench/fourier.py"""
import time

import numpy as np
from scipy import signal


def bench(name, f):
    best = 1e18
    for _ in range(5):
        t = time.perf_counter()
        turns = 0
        while time.perf_counter() - t < 0.06:
            f()
            turns += 1
        best = min(best, (time.perf_counter() - t) * 1e6 / turns)
    print("%-34s%10.1f" % (name, best))


r = np.random.default_rng(1)
for n in (16, 64, 1000, 1009, 1024, 4096, 44100, 65536, 1000000, 1000003, 1048576):
    x = r.random(n) - 0.5
    z = x + 1j * r.random(n)
    bench("fft %d" % n, lambda: np.fft.fft(z))
    bench("rfft %d" % n, lambda: np.fft.rfft(x))
a = r.random(100000) - 0.5
for m in (9, 50, 200, 5000):
    b = r.random(m)
    bench("convolve 100000 with %d" % m, lambda: signal.convolve(a, b))
bench("welch 100000 by 1024", lambda: signal.welch(a, 1, nperseg=1024))
bench("lfilter 100000, order 4", lambda: signal.lfilter([1, 2, 3, 2, 1], [1, 0.1, 0.2, 0.1, 0.05], a))
