"""Differential test of std/sparse against SciPy.

    python tests/tools/diff_sparse.py [--seed N] [--cases N]

Random matrices of every shape and density, grids, and singular ones: the lists that csr makes,
products, transposing, and the residual of spsolve, cg and gmres. A matrix that spsolve calls
singular must have a condition number beyond 1e11, and one that is singular must be refused.
"""
import random

import lychdiff
import numpy as np
import scipy.sparse as sp

EPS = 2.0 ** -52

PROGRAM = r'''
import "std/fs"
import "std/sparse"

fn nums(xs []float) str {
	return join(xs, " ")
}

fn ints(s str) ![]int {
	out := make([]int, 0)
	for w in split(s, " ") { if w != "" { append(out, parse_int(w)?) } }
	return out
}

fn floats(s str) ![]float {
	out := make([]float, 0)
	for w in split(s, " ") { if w != "" { append(out, parse_float(w)?) } }
	return out
}

fn reply(c str, a Csr, b []float) !str {
	if c == "csr" { return join(a.indptr, " ") + "|" + join(a.indices, " ") + "|" + nums(a.data) }
	if c == "turn" {
		t := sp_transpose(a)
		return join(t.indptr, " ") + "|" + join(t.indices, " ") + "|" + nums(t.data)
	}
	if c == "spmv" { return nums(spmv(a, b)) }
	if c == "cg" { return nums(cg(a, b, 1e-10)?) }
	if c == "gmres" { return nums(gmres(a, b, 1e-10)?) }
	return nums(spsolve(a, b)?)
}

fn main() ! {
	for line in split(read_file(args()[0])?, "\n") {
		p := split(line, ";")
		a := csr(parse_int(p[1])?, parse_int(p[2])?, ints(p[3])?, ints(p[4])?, floats(p[5])?)
		println(reply(p[0], a, floats(p[6])?) catch e { "error " + e })
	}
}
'''


def main():
    args = lychdiff.parser(__doc__.splitlines()[0], 300).parse_args()
    rng = random.Random(args.seed)
    g = np.random.default_rng(args.seed)
    rep = lychdiff.Report("std/sparse")
    lines, checks, worst = [], [], {}

    def add(kind, a, b, check):
        a = a.tocoo()
        lines.append(";".join([kind, str(a.shape[0]), str(a.shape[1])] + [" ".join(repr(v) for v in x.tolist()) for x in (a.row, a.col, a.data, np.asarray(b, float))]))
        checks.append((kind, lines[-1][:200], check))

    def near(kind, text, error, bound):
        worst[kind] = max(worst.get(kind, 0), error / bound)
        rep.check(kind, text, bool(error <= bound) or "error %g" % error, True)

    def lists(want):
        want = want.tocsr()
        want.sum_duplicates()

        def check(kind, text, got):
            p = [x.split() for x in got.split("|")]
            rep.check(kind, text, (list(map(int, p[0])), list(map(int, p[1]))), (want.indptr.tolist(), want.indices.tolist()))
            near(kind, text, abs(np.array(p[2], float) - want.data).max(initial=0), 1e-13)
        return check

    def product(a, b):
        def check(kind, text, got):
            near(kind, text, abs(np.array(got.split(), float) - a @ b).max(initial=0), 1e-13 * (1 + abs(a).sum()))
        return check

    def residual(a, b, bound, must):
        """must: True, a solution; False, an error; None, whichever, but no wrong solution."""
        def check(kind, text, got):
            if got.startswith("error"):
                ok = not must
                if must is None and kind == "spsolve":
                    ok = np.linalg.cond(a.toarray()) > 1e11
                return rep.check(kind, text, ok or got, True)
            if must is False:
                return rep.check(kind, text, "a solution", "an error")
            x = np.array(got.split(), float)
            near(kind, text, np.linalg.norm(a @ x - b), bound(x))
        return check

    for i in range(args.cases):
        m, n = (rng.choice([1, 2, 3, 5, 8, 20, 45]) for _ in range(2))
        k = rng.randint(0, 3 * m)
        a = sp.coo_matrix((g.standard_normal(k), (g.integers(0, m, k), g.integers(0, n, k))), shape=(m, n))
        add("csr", a, [], lists(a))
        add("turn", a, [], lists(a.T))
        x = g.standard_normal(n)
        add("spmv", a, x, product(a, x))

        n = rng.choice([1, 2, 4, 9, 30, 80])
        k = rng.randint(n, 5 * n)
        a = sp.coo_matrix((g.standard_normal(k), (g.integers(0, n, k), g.integers(0, n, k))), shape=(n, n)).tocsr()
        b = g.standard_normal(n)
        size = lambda x, a=a, b=b: 100 * EPS * (np.linalg.norm(b) + sp.linalg.norm(a) * np.linalg.norm(x))
        add("spsolve", a, b, residual(a, b, size, False if np.linalg.matrix_rank(a.toarray()) < n and not abs(a).sum(axis=1).all() else None))
        d = (a + sp.eye(n) * (1.5 * abs(a).sum(axis=1).max())).tocsr()
        size = lambda x, a=d, b=b: 100 * EPS * (np.linalg.norm(b) + sp.linalg.norm(a) * np.linalg.norm(x))
        add("spsolve", d, b, residual(d, b, size, True))
        goal = lambda x, b=b: 1.000001e-10 * np.linalg.norm(b)
        add("gmres", d, b, residual(d, b, goal, True))
        add("gmres", a, b, residual(a, b, goal, None))
        s = (a @ a.T + sp.eye(n) * 10.0 ** rng.randint(-4, 0)).tocsr()
        s = ((s + s.T) / 2).tocsr()
        add("cg", s, b, residual(s, b, goal, True))
        # The same with rows in very different units.
        r = 10.0 ** g.integers(-40, 40, n)
        e = (sp.diags(r) @ d).tocsr()
        size = lambda x, a=d, b=b: 1000 * EPS * n * (np.linalg.norm(b) + sp.linalg.norm(a) * np.linalg.norm(x))

        def scaled(kind, text, got, d=d, b=b, size=size):
            x = np.array(got.split(), float)
            near("scaled", text, np.linalg.norm(d @ x - b), size(x))
        add("spsolve", e, r * b, scaled)

    got = lychdiff.run_lychee(args.lychee, "sparse", PROGRAM, lines)
    rep.check("lines", "all", len(got), len(lines))
    for (kind, text, check), line in zip(checks, got):
        check(kind, text, line)
    rep.note("largest error, as a part of what is allowed: " + ", ".join("%s %.2g" % kv for kv in sorted(worst.items())))
    rep.finish()


import scipy.sparse.linalg  # noqa: E402  sp.linalg

main()
