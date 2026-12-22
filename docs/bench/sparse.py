"""std/sparse (sparse.lych) next to SciPy, both on one thread: python docs/bench/sparse.py

std/sparse looks for an approximation of the matrix by itself. SciPy's cg runs without one, as it
is mostly called, since spilu gives factors that are not symmetric; its gmres gets those of spilu
as it comes, and the time includes making them. The last two columns are norm(a x - b) / norm(b).
"""
import os
import pathlib
import subprocess
import time

os.environ["OPENBLAS_NUM_THREADS"] = "1"
import numpy as np
import scipy
import scipy.sparse as sp
import scipy.sparse.linalg as sl

HERE = pathlib.Path(__file__).parent
ROOT = HERE.parent.parent
EXE = ".exe" if os.name == "nt" else ""


def grid(n, deep, wind):
    def line(k, w=0.0):
        return sp.diags([(-1 - w) * np.ones(k - 1), 2 * np.ones(k), (w - 1) * np.ones(k - 1)], [-1, 0, 1])
    i = sp.identity
    a = sp.kron(i(n), line(n, wind)) + sp.kron(line(n), i(n))
    if deep > 1:
        a = sp.kron(i(deep), a) + sp.kron(line(deep), i(n * n))
    return a.tocsr()


def best(rounds, f):
    t, x = 1e9, None
    for _ in range(rounds):
        s = time.perf_counter()
        x = f()
        t = min(t, time.perf_counter() - s)
    return t * 1e3, x


def near(a):
    lu = sl.spilu(a.tocsc())
    return sl.LinearOperator(a.shape, lu.solve)


exe = ROOT / "target" / ("sparse_bench" + EXE)
subprocess.run([str(ROOT / "target" / "release" / ("lychee" + EXE)), "build", str(HERE / "sparse.lych"), "-o", str(exe)], check=True)
print("SciPy", scipy.__version__)
print("| Operation | Grid | std/sparse | SciPy | Residual | SciPy's |\n|---|---|---|---|---|---|")
for text in subprocess.run([str(exe)], capture_output=True, text=True, check=True).stdout.splitlines():
    name, what, ms, off = text.split(";")
    n = [int(x) for x in what.split("x")]
    deep = n[2] if len(n) == 3 else 1
    a = grid(n[0], deep, 0 if name in ("cg", "csr", "spmv, 100 times") else 0.5)
    b = np.ones(a.shape[0])
    if name == "csr":
        c = a.tocoo()
        t, _ = best(3, lambda: sp.csr_matrix((c.data, (c.row, c.col)), shape=c.shape))
    elif name.startswith("spmv"):
        t, _ = best(3, lambda: [a @ b for _ in range(100)])
    elif name == "spsolve":
        t, x = best(2, lambda: sl.spsolve(a.tocsc(), b))
    else:
        f = getattr(sl, name)
        more = {"restart": 50} if name == "gmres" else {}
        m = (lambda: near(a)) if name == "gmres" else (lambda: None)
        t, x = best(2, lambda: f(a, b, rtol=1e-10, M=m(), maxiter=3000, **more)[0])
    line = "| %s | %s | %s ms | %.1f ms | " % (name, what, ms, t)
    print(line + ("%.1e | %.1e |" % (float(off), np.linalg.norm(a @ x - b) / np.linalg.norm(b)) if name in ("cg", "gmres", "spsolve") else " | |"), flush=True)
