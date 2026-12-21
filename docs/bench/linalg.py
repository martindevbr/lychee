"""std/linalg (linalg.lych) next to NumPy on one thread.

    python docs/bench/linalg.py [rounds]

The two programs take turns; the table has the best time of each, in microseconds.
"""
import os
import pathlib
import subprocess
import sys
import time

for v in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[v] = "1"
import numpy as np

HERE = pathlib.Path(__file__).parent
ROOT = HERE.parent.parent
EXE = ".exe" if os.name == "nt" else ""


def bench(out, name, n, f):
    reps, best, r = 1, 1e18, 0
    while r < 9:
        t = time.perf_counter()
        for _ in range(reps):
            f()
        d = time.perf_counter() - t
        if d < 0.03 and r == 0:
            reps *= 4
            continue
        best = min(best, d * 1e6 / reps)
        r += 1
    out[name, n] = min(best, out.get((name, n), 1e18))


def numpy_side(out):
    g = np.random.default_rng(1)
    la = np.linalg
    for n in (4, 10, 30, 100, 300, 1000):
        a, b = g.random((n, n)) - 0.5, g.random((n, n)) - 0.5
        bench(out, "matmul", n, lambda: a @ b)
    for n in (100, 1000, 100000):
        x, y = g.random(n), g.random(n)
        bench(out, "dot", n, lambda: np.dot(x, y))
    for n in (4, 30, 100, 300, 1000):
        a, b = g.random((n, n)) - 0.5, g.random(n)
        bench(out, "solve", n, lambda: la.solve(a, b))
    for n in (100, 500):
        a = g.random((n, n)) - 0.5
        s, p = a + a.T, a.T @ a
        bench(out, "inv", n, lambda: la.inv(a))
        bench(out, "cholesky", n, lambda: la.cholesky(p))
        bench(out, "qr", n, lambda: la.qr(a))
        bench(out, "eigh", n, lambda: la.eigh(s))
    for n in (30, 100, 300):
        a = g.random((n, n)) - 0.5
        bench(out, "svd", n, lambda: la.svd(a, full_matrices=False))


def main():
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    exe = ROOT / "target" / ("linalg_bench" + EXE)
    subprocess.run([str(ROOT / "target" / "release" / ("lychee" + EXE)), "build", str(HERE / "linalg.lych"), "-o", str(exe)], check=True)
    ly, py = {}, {}
    for _ in range(rounds):
        for line in subprocess.run([str(exe)], capture_output=True, text=True, check=True).stdout.splitlines():
            name, n, us = line.split()
            ly[name, int(n)] = min(float(us), ly.get((name, int(n)), 1e18))
        numpy_side(py)
    print("NumPy", np.__version__)
    print("| Operation | Size | Lychee | NumPy | Lychee / NumPy |\n|---|---|---|---|---|")
    for k, v in ly.items():
        print(f"| {k[0]} | {k[1]} | {v:.4g} us | {py[k]:.4g} us | {v / py[k]:.2f} |")


main()
