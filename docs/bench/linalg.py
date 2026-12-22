"""std/linalg (linalg.lych) next to NumPy.

    python docs/bench/linalg.py [rounds]             both held to one processor
    python docs/bench/linalg.py [rounds] threads     both with all of them, large sizes only

The two programs take turns; the table has the best time of each, in microseconds.
"""
import os
import pathlib
import subprocess
import sys
import time

LARGE = "threads" in sys.argv
if not LARGE:
    for v in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
        os.environ[v] = "1"
    # std/linalg starts as many threads as there are processors that it may use. Programs
    # started from here inherit the choice.
    if os.name == "nt":
        import ctypes

        k = ctypes.WinDLL("kernel32")
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.SetProcessAffinityMask(ctypes.c_void_p(k.GetCurrentProcess()), ctypes.c_size_t(1 << (os.cpu_count() - 2)))
    else:
        os.sched_setaffinity(0, {max(os.sched_getaffinity(0))})
import numpy as np

HERE = pathlib.Path(__file__).parent
ROOT = HERE.parent.parent
EXE = ".exe" if os.name == "nt" else ""


def bench(out, name, n, f):
    reps, best, r, rounds = 1, 1e18, 0, 9
    while r < rounds:
        t = time.perf_counter()
        for _ in range(reps):
            f()
        d = time.perf_counter() - t
        if d < 0.03 and r == 0:
            reps *= 4
            continue
        best = min(best, d * 1e6 / reps)
        if d > 0.3:
            rounds = 3
        r += 1
    out[name, n] = min(best, out.get((name, n), 1e18))


def sizes(*all):
    return [n for n in all if (n >= 300 if LARGE else n <= 1000)]


def numpy_side(out):
    g = np.random.default_rng(1)
    la = np.linalg
    for n in sizes(4, 10, 30, 100, 300, 1000, 2000):
        a, b = g.random((n, n)) - 0.5, g.random((n, n)) - 0.5
        bench(out, "matmul", n, lambda: a @ b)
    for n in () if LARGE else (100, 1000, 100000):
        x, y = g.random(n), g.random(n)
        bench(out, "dot", n, lambda: np.dot(x, y))
    for n in sizes(4, 30, 100, 300, 1000, 2000):
        a, b = g.random((n, n)) - 0.5, g.random(n)
        bench(out, "solve", n, lambda: la.solve(a, b))
    for n in sizes(30, 100, 300, 1000):
        a = g.random((n, n)) - 0.5
        s, p = a + a.T, a.T @ a
        tall, right = g.random((4 * n, n)) - 0.5, g.random(4 * n)
        bench(out, "solve_mat", n, lambda: la.solve(a, s))
        bench(out, "inv", n, lambda: la.inv(a))
        bench(out, "cholesky", n, lambda: la.cholesky(p))
        bench(out, "qr", n, lambda: la.qr(a))
        bench(out, "lstsq", n, lambda: la.lstsq(tall, right, rcond=None))
        bench(out, "eigh", n, lambda: la.eigh(s))
        bench(out, "svd", n, lambda: la.svd(a, full_matrices=False))
        bench(out, "eigvals", n, lambda: la.eigvals(a))
        bench(out, "eig", n, lambda: la.eig(a))


def main():
    rounds = next((int(a) for a in sys.argv[1:] if a.isdigit()), 3)
    exe = ROOT / "target" / ("linalg_bench" + EXE)
    subprocess.run([str(ROOT / "target" / "release" / ("lychee" + EXE)), "build", str(HERE / "linalg.lych"), "-o", str(exe)], check=True)
    ly, py = {}, {}
    for _ in range(rounds):
        for line in subprocess.run([str(exe)] + ["large"] * LARGE, capture_output=True, text=True, check=True).stdout.splitlines():
            name, n, us = line.split()
            ly[name, int(n)] = min(float(us), ly.get((name, int(n)), 1e18))
        numpy_side(py)
    print("NumPy", np.__version__)
    print("| Operation | Size | Lychee | NumPy | Lychee / NumPy |\n|---|---|---|---|---|")
    for k, v in ly.items():
        print(f"| {k[0]} | {k[1]} | {v:.4g} us | {py[k]:.4g} us | {v / py[k]:.2f} |")


main()
