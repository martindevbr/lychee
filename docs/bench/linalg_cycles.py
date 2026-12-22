"""std/linalg (linalg_cycles.lych) next to NumPy on one thread, in cycles of the processor that
each process got: unlike the clock of linalg.py they do not count the time that other programs
had it. Windows only.

    python docs/bench/linalg_cycles.py [rounds]
"""
import ctypes
import os
import pathlib
import subprocess
import sys

os.environ["OPENBLAS_NUM_THREADS"] = "1"
k = ctypes.WinDLL("kernel32")
k.GetCurrentProcess.restype = ctypes.c_void_p
ME = ctypes.c_void_p(k.GetCurrentProcess())
# One processor; the programs started from here inherit it, and std/linalg then starts no threads.
k.SetProcessAffinityMask(ME, ctypes.c_size_t(1 << (os.cpu_count() - 3)))
import numpy as np

HERE = pathlib.Path(__file__).parent
ROOT = HERE.parent.parent
EXE = ROOT / "target" / "linalg_cycles.exe"
RUNS = {"matmul": 0.0004, "solve": 0.0006, "solve_mat": 0.002, "cholesky": 0.0004, "qr": 0.002, "eigh": 0.01, "svd": 0.02, "eigvals": 0.03, "eig": 0.05}


def cycles(process):
    v = ctypes.c_ulonglong()
    k.QueryProcessCycleTime(process, ctypes.byref(v))
    return v.value


def ours(op, n, times):
    def run(r):
        p = subprocess.Popen([str(EXE), op, str(n), str(r)], stdout=subprocess.DEVNULL)
        if p.wait() != 0:
            sys.exit("%s %d failed" % (op, n))
        return cycles(ctypes.c_void_p(int(p._handle)))
    return (run(times) - run(0)) / times


def theirs(op, n, times):
    la = np.linalg
    a = np.random.default_rng(1).random((n, n)) - 0.5
    s, p, b = a + a.T, a.T @ a, a[0]
    f = {"matmul": lambda: a @ a, "solve": lambda: la.solve(a, b), "solve_mat": lambda: la.solve(a, s), "cholesky": lambda: la.cholesky(p),
         "qr": lambda: la.qr(a), "eigh": lambda: la.eigh(s), "svd": lambda: la.svd(a), "eigvals": lambda: la.eigvals(a), "eig": lambda: la.eig(a)}[op]
    f()
    t = cycles(ME)
    for _ in range(times):
        f()
    return (cycles(ME) - t) / times


rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 5
subprocess.run([str(ROOT / "target" / "release" / "lychee.exe"), "build", str(HERE / "linalg_cycles.lych"), "-o", str(EXE)], check=True)
print("Millions of cycles\n\n| Operation | Size | std/linalg | NumPy | Lychee / NumPy |\n|---|---|---|---|---|")
for n in (100, 300, 1000):
    for op, cost in RUNS.items():
        times = max(1, round(0.4 / (cost * (n / 100) ** 2.7)))
        o = min(ours(op, n, times) for _ in range(rounds))
        t = min(theirs(op, n, times) for _ in range(rounds))
        print("| %s | %d | %.3g | %.3g | %.2f |" % (op, n, o / 1e6, t / 1e6, o / t), flush=True)
