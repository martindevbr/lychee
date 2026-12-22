"""Differential test of std/linalg and std/solve against exact fractions, NumPy and SciPy.

    python tests/tools/diff_linalg.py [--seed N] [--cases N]

  - solve and det on small systems of whole numbers against fractions.Fraction: a system
    that is singular must be an error, and no other may be one;
  - with NumPy: products, inv, cholesky, qr, eigh, svd and lstsq on matrices of every shape,
    with condition numbers up to 1e13, badly scaled rows and columns, and rank deficiency;
  - roots against polynomials with known roots, computed with fractions;
  - with SciPy: brentq, quad, solve_ivp and minimize on a list of functions that both
    programs contain;
  - the message and exit status of the mistakes that stop the program.

The bounds are errors that rounding explains, in units of 2^-52 times the condition number.
"""
import math
import os
import random
import subprocess
from fractions import Fraction

import lychdiff

try:
    import numpy as np
except ImportError:
    np = None
try:
    import scipy.integrate
    import scipy.optimize
except ImportError:
    scipy = None

EPS = 2.0 ** -52

# name: (Lychee, Python, a, b)
ROOTS = {
    "cos": ("cos(x) - x", lambda x: math.cos(x) - x, 0, 1),
    "cubic": ("x * x * x - 2 * x - 5", lambda x: x ** 3 - 2 * x - 5, 2, 3),
    "kepler": ("x - 0.9 * sin(x) - 1", lambda x: x - 0.9 * math.sin(x) - 1, 0, 3),
    "steep": ("exp(20 * x) - 1000", lambda x: math.exp(20 * x) - 1000, 0, 1),
    "slow": ("pow(x, 3) - 1e-9", lambda x: x ** 3 - 1e-9, -1, 4),
}
QUADS = {
    "gauss": ("exp(-x * x)", lambda x: math.exp(-x * x), 0, 2),
    "tail": ("x * exp(-x)", lambda x: x * math.exp(-x), 0, math.inf),
    "bell": ("exp(-x * x / 2)", lambda x: math.exp(-x * x / 2), -math.inf, math.inf),
    "waves": ("sin(30 * x) * x", lambda x: math.sin(30 * x) * x, -1, 3),
    "root": ("sqrt(x)", lambda x: math.sqrt(x), 0, 1),
    "peak": ("1 / (x * x + 1e-4)", lambda x: 1 / (x * x + 1e-4), -1, 2),
}
ODES = {
    "lorenz": ("[10 * (y[1] - y[0]), y[0] * (28 - y[2]) - y[1], y[0] * y[1] - 8.0 / 3.0 * y[2]]",
               lambda t, y: [10 * (y[1] - y[0]), y[0] * (28 - y[2]) - y[1], y[0] * y[1] - 8 / 3 * y[2]], [0, 1, 2], [1, 1, 1], 1e-6),
    "vdp": ("[y[1], 5 * (1 - y[0] * y[0]) * y[1] - y[0]]", lambda t, y: [y[1], 5 * (1 - y[0] ** 2) * y[1] - y[0]], [0, 3, 11], [2, 0], 1e-6),
    "prey": ("[y[0] * (1.5 - y[1]), y[1] * (y[0] - 3)]", lambda t, y: [y[0] * (1.5 - y[1]), y[1] * (y[0] - 3)], [0, 4, 9.5], [10, 5], 1e-6),
    "back": ("[cos(t) * y[0]]", lambda t, y: [math.cos(t) * y[0]], [6, 2, -3], [2], 1e-8),
}
MINS = {
    "booth": ("pow(v[0] + 2 * v[1] - 7, 2) + pow(2 * v[0] + v[1] - 5, 2)", [0, 0], [1, 3]),
    "rosen": ("100 * pow(v[1] - v[0] * v[0], 2) + pow(1 - v[0], 2)", [-3, -4], [1, 1]),
    "log": ("v[0] - 2 * ln(v[0]) + pow(v[1] - v[0], 2)", [1, 1], [2, 2]),
}


def num(x):
    return "1.0 / 0.0" if x == math.inf else "-1.0 / 0.0" if x == -math.inf else repr(float(x))


def fn_lines():
    o = []
    for n, (ly, _, a, b) in ROOTS.items():
        o.append('\tprintln(brentq(x => %s, %s, %s)?)' % (ly, a, b))
    for n, (ly, _, a, b) in QUADS.items():
        o.append('\tprintln(quad(x => %s, %s, %s)?)' % (ly, num(a), num(b)))
    for n, (ly, _, ts, y0, tol) in ODES.items():
        o.append('\tprintln(flat(solve_ivp((t, y) => %s, %s, %s, 1e-12)?))' % (ly, ts, y0))
    for n, (ly, x0, _) in MINS.items():
        o.append('\tprintln(nums(minimize(v => %s, %s)?))' % (ly, x0))
    return "\n".join(o)


PROGRAM = r'''
import "std/fs"
import "std/solve"

fn nums(xs []float) str {
	return join(xs, " ")
}

fn flat(rows [][]float) str {
	out := make([]float, 0)
	for r in rows { for x in r { append(out, x) } }
	return nums(out)
}

fn floats(s str) ![]float {
	out := make([]float, 0)
	if s == "" { return out }
	for w in split(s, " ") { append(out, parse_float(w)?) }
	return out
}

fn reply(c str, a Mat, b Mat) !str {
	if c == "solve" { return nums(solve(a, b.data)?) }
	if c == "det" { return "${det(a)}" }
	if c == "matmul" { return nums(matmul(a, b).data) }
	if c == "matvec" { return nums(matvec(a, b.data)) }
	if c == "solve_mat" { return nums(solve_mat(a, b)?.data) }
	if c == "inv" { return nums(inv(a)?.data) }
	if c == "cholesky" { return nums(cholesky(a)?.data) }
	if c == "qr" {
		f := qr(a)
		return nums(f.q.data) + "|" + nums(f.r.data)
	}
	if c == "eigh" {
		f := eigh(a)?
		return nums(f.values) + "|" + nums(f.vectors.data)
	}
	if c == "eig" {
		f := eig(a)?
		return nums(map(f.values, z => z.re)) + "|" + nums(map(f.values, z => z.im)) + "|" + nums(f.re.data) + "|" + nums(f.im.data)
	}
	if c == "svd" {
		f := svd(a)?
		return nums(f.u.data) + "|" + nums(f.s) + "|" + nums(f.vt.data)
	}
	if c == "rank" { return "${matrix_rank(a)?} ${cond(a)?}" }
	if c == "pinv" { return nums(pinv(a)?.data) + "|" + nums(null_space(a)?.data) }
	if c == "expm" { return nums(expm(a)?.data) }
	if c == "nnls" { return nums(lsq_linear(a, b.data, make([]float, a.cols), [])?) }
	if c == "lstsq" { return nums(lstsq(a, b.data)?) }
	if c == "roots" {
		out := make([]float, 0)
		for z in roots(a.data)? {
			append(out, z.re)
			append(out, z.im)
		}
		return nums(out)
	}
	fail "unknown case"
}

fn main() ! {
	for line in split(read_file(args()[0])?, "\n") {
		p := split(line, ";")
		a := Mat{rows: parse_int(p[1])?, cols: parse_int(p[2])?, data: floats(p[3])?}
		b := Mat{rows: parse_int(p[4])?, cols: parse_int(p[5])?, data: floats(p[6])?}
		println(reply(p[0], a, b) catch e { "error " + e })
	}
FUNCTIONS
}
'''

TRAPS = [
    ("matmul(mat([[1, 2]]), mat([[1, 2]]))", "matmul: a is 1x2 and b is 1x2; a needs as many columns as b has rows"),
    ("matvec(mat([[1, 2]]), [1])", "matvec: a is 1x2 and x has 1 numbers; it needs one per column of a"),
    ("mat_add(eye(2), eye(3))", "mat_add: a is 2x2 and b is 3x3; they need the same size"),
    ("dot([1], [1, 2])", "dot: the vectors have 1 and 2 numbers; they need the same length"),
    ("mat([[1, 2], [3]])", "mat: row 0 has 2 numbers and row 1 has 1"),
    ("get(eye(2), 0, 2)", "get: (0, 2) is outside a 2x2 matrix"),
    ("set(eye(2), -1, 0, 1)", "set: (-1, 0) is outside a 2x2 matrix"),
    ("row(eye(2), 2)", "row: 2 is outside a 2x2 matrix"),
    ("col(eye(2), 2)", "col: 2 is outside a 2x2 matrix"),
    ("det(zeros(2, 3))", "det: a is 2x3; only a square matrix has a determinant"),
    ("zeros(-1, 2)", "zeros: negative size -1x2"),
    ("matmul(Mat{rows: 4, cols: 4, data: [1]}, eye(4))", "matmul: a Mat of 4 rows and 4 columns has 1 numbers in data; it needs rows * cols"),
    ("qr(Mat{rows: -1, cols: -1, data: [1]})", "qr: a Mat of -1 rows and -1 columns has 1 numbers in data; it needs rows * cols"),
    ("transpose(Mat{rows: 2, cols: 2, data: []})", "transpose: a Mat of 2 rows and 2 columns has 0 numbers in data; it needs rows * cols"),
]


def exact_solve(a, b):
    """x and the determinant, with fractions; x is None when a is singular."""
    n = len(a)
    m = [[Fraction(v) for v in r] + [Fraction(b[i])] for i, r in enumerate(a)]
    d = Fraction(1)
    for j in range(n):
        p = next((i for i in range(j, n) if m[i][j] != 0), None)
        if p is None:
            return None, Fraction(0)
        if p != j:
            m[p], m[j] = m[j], m[p]
            d = -d
        d *= m[j][j]
        m[j] = [v / m[j][j] for v in m[j]]
        for i in range(n):
            if i != j and m[i][j] != 0:
                f = m[i][j]
                m[i] = [u - f * v for u, v in zip(m[i], m[j])]
    return [r[n] for r in m], d


def exact_expm(a):
    """The series in fractions of 2^-400, after 20 halvings."""
    n, bits, k = len(a), 400, 20
    one = 1 << bits

    def mul(x, y):
        return [[sum(x[i][q] * y[q][j] for q in range(n)) >> bits for j in range(n)] for i in range(n)]

    x = [[int(Fraction(v) * one / 2 ** k) for v in r] for r in a]
    term = total = [[one * (i == j) for j in range(n)] for i in range(n)]
    for q in range(1, 25):
        term = [[v // q for v in r] for r in mul(term, x)]
        total = [[u + v for u, v in zip(r, t)] for r, t in zip(total, term)]
    for _ in range(k):
        total = mul(total, total)
    return [[float(Fraction(v, one)) for v in r] for r in total]


def floats(s):
    return [float(x) for x in s.split()]


def line(c, a, b=((),)):
    rows = [";".join([str(len(m)), str(len(m[0]) if len(m) else 0), " ".join(repr(float(v)) for r in m for v in r)]) for m in (a, b)]
    return c + ";" + ";".join(rows)


def main():
    args = lychdiff.parser(__doc__.splitlines()[0], 400).parse_args()
    rng = random.Random(args.seed)
    rep = lychdiff.Report("std/linalg and std/solve")
    lines, checks = [], []
    worst = {}

    def add(kind, text, check):
        lines.append(text)
        checks.append((kind, check))

    def close(kind, text, got, want, bound):
        """Records the largest error in units of its bound, and whether it is below."""
        if len(got) != len(want):
            return rep.check(kind, text[:200], "%d numbers" % len(got), "%d numbers" % len(want))
        e = max([abs(g - w) for g, w in zip(got, want)] or [0.0])
        worst[kind] = max(worst.get(kind, 0.0), e / bound if e else 0.0)
        return rep.check(kind, text[:200], e <= bound or "error %g" % e, True)

    def small(a, b):
        text = line("solve", a, [[v] for v in b])
        x, d = exact_solve(a, b)
        n = len(a)

        def check(got):
            if x is None:
                rep.check("singular", text, got.startswith("error solve: the matrix is singular") or got, True)
            elif got.startswith("error"):
                rep.check("solve", text, got, "a solution")
            else:
                # The exact condition number from the inverse.
                inv = [exact_solve(a, [int(i == j) for i in range(n)])[0] for j in range(n)]
                cond = max(sum(abs(inv[j][i]) * sum(abs(v) for v in a[j]) for j in range(n)) for i in range(n))
                size = max(abs(float(v)) for v in x) or 1.0
                close("solve", text, floats(got), [float(v) for v in x], 4 * EPS * float(cond) * size)
        add("solve", text, check)
        bound = 8 * n * EPS * math.prod(sum(abs(v) for v in r) or 1 for r in a)
        dt = line("det", a)
        add("det", dt, lambda got: close("det", dt, floats(got), [float(d)], float(bound)))

    for _ in range(args.cases * 4):
        n = rng.randint(1, 6)
        top = rng.choice([1, 2, 3, 9, 1000])
        a = [[rng.randint(-top, top) for _ in range(n)] for _ in range(n)]
        if n > 1 and rng.random() < 0.3:
            # One row a combination of the others.
            i = rng.randrange(n)
            w = [rng.randint(-2, 2) for _ in range(n)]
            a[i] = [sum(w[k] * a[k][j] for k in range(n) if k != i) for j in range(n)]
        small(a, [rng.randint(-top, top) for _ in range(n)])

    for _ in range(args.cases):
        # Real roots that are whole numbers, and pairs with whole parts.
        rs, c = [], [Fraction(1)]
        for _ in range(rng.randint(1, 5)):
            if rng.random() < 0.6:
                r = rng.choice([v for v in range(-12, 13) if (v, 0) not in rs])
                rs.append((r, 0))
                f = [1, -r]
            else:
                r, m = rng.choice([(r, m) for r in range(-6, 7) for m in range(1, 7) if (r, m) not in rs])
                rs += [(r, m), (r, -m)]
                f = [1, -2 * r, r * r + m * m]
            c = [sum(c[i - j] * f[j] for j in range(len(f)) if 0 <= i - j < len(c)) for i in range(len(c) + len(f) - 1)]
        rs.sort()
        text = line("roots", [c])
        # What a change of every coefficient by its rounding does to each root.
        z = [complex(*r) for r in rs]
        amp = max(sum(abs(float(v)) * abs(x) ** (len(c) - 1 - i) for i, v in enumerate(c)) / math.prod(abs(x - y) for y in z if y != x) for x in z)

        def check(got, text=text, rs=rs, bound=4 * len(c) * EPS * amp + 1e-300):
            if got.startswith("error"):
                return rep.check("roots", text, got, "roots")
            x = floats(got)
            left = [complex(*r) for r in rs]
            want = []
            for z in map(complex, x[::2], x[1::2]):
                # Roots with the same real part come in any order.
                w = min(left, key=lambda r: abs(r - z), default=0j)
                if w in left:
                    left.remove(w)
                want += [w.real, w.imag]
            close("roots", text, x, want, bound)
        add("roots", text, check)

    if np is not None:
        g = np.random.default_rng(args.seed)
        la = np.linalg

        def shaped(m, n, cond=1.0):
            """A random matrix with singular values from 1 down to 1 / cond."""
            k = min(m, n)
            q1, q2 = la.qr(g.standard_normal((m, k)))[0], la.qr(g.standard_normal((n, k)))[0]
            s = np.logspace(0, -math.log10(cond), k) if k > 1 else np.ones(k)
            return (q1 * s) @ q2.T

        def mats(kind, text, want, bound):
            def check(got):
                if got.startswith("error"):
                    return rep.check(kind, text[:200], got, "a result")
                got = [np.array(floats(p)) for p in got.split("|")]
                want(got, lambda name, a, b, k=1.0: close(name, text, np.ravel(a).tolist(), np.ravel(b).tolist(), bound * k))
            add(kind, text, check)

        for i in range(args.cases):
            m, n, k = (int(rng.choice([1, 2, 3, 4, 5, 8, 11, 12, 13, 25, 30, 47])) for _ in range(3))
            a, b = g.standard_normal((m, k)), g.standard_normal((k, n))
            mats("matmul", line("matmul", a, b), lambda got, near, w=a @ b: near("matmul", got[0], w), 10 * k * EPS)
            v = g.standard_normal((k, 1))
            mats("matvec", line("matvec", a, v), lambda got, near, w=a @ v: near("matvec", got[0], w), 10 * k * EPS)

            cond = 10.0 ** rng.randint(0, 13)
            a = shaped(n, n, cond) if n > 1 else g.standard_normal((1, 1))
            cond = la.cond(a)
            b = g.standard_normal((n, 3))
            x = la.solve(a, b)
            mats("solve", line("solve", a, b[:, :1]), lambda got, near, w=x[:, 0]: near("solve cond", got[0], w), 10 * n * EPS * cond * abs(x).max())
            mats("solve_mat", line("solve_mat", a, b), lambda got, near, w=x: near("solve_mat", got[0], w), 10 * n * EPS * cond * abs(x).max())
            w = la.inv(a)
            mats("inv", line("inv", a), lambda got, near, w=w: near("inv", got[0], w), 10 * n * EPS * cond * abs(w).max())
            # The same system with its rows and columns in other units has the same digits.
            r, c = 10.0 ** g.integers(-60, 60, n), 10.0 ** g.integers(-60, 60, n)
            y = la.solve(a, b[:, 0])
            mats("scaled", line("solve", a * r[:, None] * c, (b[:, 0] * r)[:, None]),
                 lambda got, near, c=c, y=y: near("solve scaled", got[0] * c, y), 10 * n * EPS * cond * abs(y).max())

            p = a @ a.T + np.eye(n) * 1e-3
            p = (p + p.T) / 2
            mats("cholesky", line("cholesky", p), lambda got, near, w=la.cholesky(p): near("cholesky", got[0], w), 10 * n * EPS * la.cond(p) * abs(p).max())
            s = g.standard_normal((n, n))
            s = s + s.T
            if i % 5 == 0:
                s = np.round(s)
            w = la.eigvalsh(s)

            def eig(got, near, s=s, w=w, n=n):
                v = got[1].reshape(n, n)
                near("eigh values", got[0], w)
                near("eigh vectors", s @ v, v * got[0])
                near("eigh vectors", v.T @ v, np.eye(n))
            mats("eigh", line("eigh", s), eig, 8 * n * EPS * max(abs(w).max(), 1))
            # Any square matrix: random, badly scaled, of whole numbers, and defective ones.
            e = g.standard_normal((n, n))
            if i % 4 == 1:
                e = e * r[:, None] / r
            elif i % 4 == 2:
                e = np.round(e)
            elif i % 4 == 3:
                e = np.triu(np.round(e)) if i % 8 == 3 else np.triu(np.ones((n, n)), 1) + 2 * np.eye(n)

            def general(got, near, e=e, n=n, i=i):
                w = got[0] + 1j * got[1]
                v = got[2].reshape(n, n) + 1j * got[3].reshape(n, n)
                left, right = e @ v, v * w
                # Every number beside the sizes that went into it.
                size = np.linalg.norm(e, axis=1)[:, None] * np.linalg.norm(v, axis=0) + abs(right) + 1e-300
                if i % 4 != 1:
                    size = np.linalg.norm(e) + 1e-300
                for part in (np.real, np.imag):
                    near("eig", part((left - right) / size), np.zeros((n, n)))
                near("eig lengths", np.linalg.norm(v, axis=0), np.ones(n))
                size = abs(np.diag(e)).sum() + np.linalg.norm(e) + 1e-300
                near("eig trace", [w.sum().real / size], [np.trace(e) / size])
            mats("eig", line("eig", e), general, 10 * n * EPS)

            a = shaped(m, n, 10.0 ** rng.randint(0, 13))
            if i % 6 == 0:
                a[:, n // 2] = 0
            h = min(m, n)
            q, r = la.qr(a)

            def qrc(got, near, a=a, m=m, n=n, h=h, r=r):
                q = got[0].reshape(m, h)
                near("qr", q @ got[1].reshape(h, n), a)
                near("qr", q.T @ q, np.eye(h))
                near("qr r", abs(la.norm(got[1].reshape(h, n), axis=0)), la.norm(r, axis=0))
            mats("qr", line("qr", a), qrc, 10 * (m + n) * EPS)
            w = la.svd(a, compute_uv=False)

            def svdc(got, near, a=a, m=m, n=n, h=h, w=w):
                u, vt = got[0].reshape(m, h), got[2].reshape(h, n)
                near("svd values", got[1], w)
                near("svd", (u * got[1]) @ vt, a)
                near("svd", u.T @ u, np.eye(h))
                near("svd", vt @ vt.T, np.eye(h))
            mats("svd", line("svd", a), svdc, 10 * (m + n) * EPS)
            a = a.copy()
            if n > 1 and i % 2:
                a[:, 0] = a[:, n // 2]
            w = la.svd(a, compute_uv=False)
            rank, wc = la.matrix_rank(a), la.cond(a)
            # Not the cases where rounding decides whether a value counts as zero.
            if not ((w > w[0] * 1e-16 * (m + n)) & (w < w[0] * 1e-14 * (m + n))).any():
                def ranked(got, near, rank=rank, wc=wc):
                    near("rank", got[0][:1], [rank])
                    if wc < 1e10:
                        near("cond", [got[0][1] / wc], [1], wc)
                mats("rank", line("rank", a), ranked, 10 * (m + n) * EPS)
                good = w[rank - 1] / w[0] if rank else 1.0

                def pinved(got, near, a=a, m=m, n=n, rank=rank, w=la.pinv(a), good=good):
                    top = abs(w).max() or 1.0
                    near("pinv", got[0] / top, w / top, 1 / good)
                    z = got[1].reshape(n, n - rank) if n > rank else np.zeros((n, 0))
                    near("null_space", z.T @ z, np.eye(n - rank))
                    near("null_space", a @ z, np.zeros((m, n - rank)))
                mats("pinv", line("pinv", a), pinved, 10 * (m + n) * EPS)
            k = min(n, 5)
            x = g.standard_normal((k, k)) * 10.0 ** rng.uniform(-3, 1)
            w = np.array(exact_expm(x.tolist()))
            # e^x for a normal x changes as much as x does; for others more.
            mats("expm", line("expm", x), lambda got, near, w=w, k=k, x=x: near("expm", got[0].reshape(k, k) / la.norm(w), w / la.norm(w)), 40 * EPS * (1 + la.norm(x, 2)))
            if scipy:
                if m >= n:
                    a, b = g.standard_normal((m, n)), g.standard_normal(m)
                    x = scipy.optimize.nnls(a, b)[0]
                    mats("nnls", line("nnls", a, b[:, None]), lambda got, near, w=x: near("nnls", got[0], w), 10 * (m + n) * EPS * la.cond(a) ** 2 * max(1, abs(x).max()))
                a = shaped(m, n, 10.0 ** rng.randint(0, 13))
            if m >= n and i % 6:
                cond = la.cond(a)
                b = g.standard_normal(m)
                x = la.lstsq(a, b, rcond=None)[0]
                if cond < 1e7:
                    # The error of a least squares solution grows with cond^2 times the residual.
                    mats("lstsq", line("lstsq", a, b[:, None]), lambda got, near, w=x: near("lstsq", got[0], w), 10 * (m + n) * EPS * (cond + cond ** 2) * max(1, abs(x).max()))
    else:
        rep.note("NumPy is not installed: only the exact cases ran")

    program = PROGRAM.replace("FUNCTIONS", fn_lines())
    got = lychdiff.run_lychee(args.lychee, "linalg", program, lines)
    if len(got) != len(lines) + len(ROOTS) + len(QUADS) + len(ODES) + len(MINS):
        rep.check("lines", "all", len(got), len(lines))
    for (kind, check), text in zip(checks, got):
        check(text)

    rest = iter(got[len(lines):])
    for n, (_, f, a, b) in ROOTS.items():
        x = float(next(rest))
        if scipy:
            close("brentq", n, [x], [scipy.optimize.brentq(f, a, b, xtol=1e-300, rtol=4 * EPS)], 8 * EPS * max(abs(x), 1e-3))
    for n, (_, f, a, b) in QUADS.items():
        x = float(next(rest))
        if scipy:
            close("quad", n, [x], [scipy.integrate.quad(f, a, b, epsabs=0, epsrel=1e-11, limit=500)[0]], 1e-10 * max(abs(x), 1))
    for n, (_, f, ts, y0, tol) in ODES.items():
        x = floats(next(rest))
        if scipy:
            want = list(y0)
            y = y0
            for t0, t1 in zip(ts, ts[1:]):
                y = scipy.integrate.solve_ivp(f, [t0, t1], y, method="DOP853", rtol=1e-13, atol=1e-13).y[:, -1].tolist()
                want += y
            close("solve_ivp", n, x, [float(v) for v in want], tol)
    for n, (_, _, want) in MINS.items():
        close("minimize", n, floats(next(rest)), [float(v) for v in want], 1e-6)
    if scipy is None:
        rep.note("SciPy is not installed: brentq, quad and solve_ivp were not compared")

    for call, want in TRAPS:
        path = os.path.join(lychdiff.WORK, "linalg_trap.lych")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write('import "std/linalg"\n\nfn main() {\n\t%s\n}\n' % call)
        r = subprocess.run([args.lychee, "run", path], capture_output=True, text=True)
        rep.check("stops", call, (r.returncode, r.stderr.split("\n")[0]), (2, "trap: %s at std/linalg" % want))

    rep.note("largest error, as a part of what is allowed: " + ", ".join("%s %.2g" % kv for kv in sorted(worst.items())))
    rep.finish()


main()
