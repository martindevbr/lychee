# std/sparse

Matrices with so many zeros that only the other numbers are kept: networks, meshes, equations on a grid. The names are SciPy's; those of [std/linalg](linalg.md) come with the module.

```
csr(rows int, cols int, row []int, col []int, data []float) Csr      data[k] in row row[k] and column col[k];
                                        numbers for the same place are added
struct Csr { rows int, cols int, indptr []int, indices []int, data []float }      as SciPy's csr_matrix
to_sparse(m Mat) Csr                    to_dense(a Csr) Mat
spmv(a Csr, x []float) []float          a times x
sp_transpose(a Csr) Csr

cg(a Csr, b []float, rtol float) ![]float         a x = b, for a symmetric positive definite a
gmres(a Csr, b []float, rtol float) ![]float      for any other square a
spsolve(a Csr, b []float) ![]float                by elimination, without a tolerance
```

```
import "std/sparse"

// Temperatures along a rod of 1,000 points between 0 and 100 degrees.
fn main() ! {
	n := 1000
	row := make([]int, 0)
	col := make([]int, 0)
	data := make([]float, 0)
	for i in 0..n {
		for j in max(i - 1, 0)..min(i + 2, n) {
			append(row, i)
			append(col, j)
			if i == j { append(data, 2) } else { append(data, -1) }
		}
	}
	b := make([]float, n)
	b[n - 1] = 100
	x := cg(csr(n, n, row, col, data), b, 1e-10)?
	println(fmt(x[499], 3))      // 49.950
}
```

**Which one.** `spsolve` is the safe choice up to some 100,000 unknowns of a flat problem. A solid one (30 x 30 x 30 points) fills its factors with so many numbers that `cg` and `gmres` are a hundred times faster. These two end when `norm(b - a x) <= rtol * norm(b)`, computed from the `x` that they return and not from the sums of the method.

**Errors.** `cg` checks that the matrix is symmetric, and says when it is not positive definite; `gmres` fails when it comes no closer, and `spsolve` when the matrix is singular or so nearly that nothing would be right. All of them end: an `rtol` that rounding does not allow is an error that names the residual reached. Sizes that do not match are errors there and stop the program in `csr` and `spmv`.

**Methods.** `cg` and `gmres` (starting again every 50 steps) use the factors of the matrix without the numbers that fill in, ILU(0), or its diagonal where those do not exist. `spsolve` is the elimination of Gilbert and Peierls in the order of nested dissection, with pivots, and refinement of the result. `tests/tools/diff_sparse.py` compares with SciPy. Everything runs on one thread; results are the same on every system except for the last digits on processors without FMA.

**Speed**, `python docs/bench/sparse.py`, on a Ryzen 5 5600GT: the heat equation on grids, for `gmres` and `spsolve` with a wind that makes the matrix not symmetric. SciPy's `cg` runs without an approximation of the matrix and its `gmres` with that of `spilu`, whose making is part of the time.

| Operation | Grid | std/sparse | SciPy | Residual | SciPy's |
|---|---|---|---|---|---|
| csr | 100x100 | 2 ms | 0.3 ms |  | |
| spmv, 100 times | 100x100 | 3 ms | 5.5 ms |  | |
| cg | 100x100 | 15 ms | 11.5 ms | 9.2e-11 | 7.5e-11 |
| gmres | 100x100 | 17 ms | 77.1 ms | 6.6e-11 | 7.9e-11 |
| spsolve | 100x100 | 39 ms | 19.4 ms | 1.6e-14 | 3.2e-14 |
| csr | 300x300 | 16 ms | 3.3 ms |  | |
| spmv, 100 times | 300x300 | 32 ms | 37.7 ms |  | |
| cg | 300x300 | 450 ms | 272.4 ms | 9.3e-11 | 1.0e-10 |
| gmres | 300x300 | 1723 ms | 4493.7 ms | 9.8e-11 | 9.5e-11 |
| spsolve | 300x300 | 762 ms | 390.6 ms | 5.3e-14 | 1.0e-13 |
| csr | 30x30x30 | 6 ms | 1.4 ms |  | |
| spmv, 100 times | 30x30x30 | 8 ms | 18.0 ms |  | |
| cg | 30x30x30 | 19 ms | 22.3 ms | 8.1e-11 | 7.5e-11 |
| gmres | 30x30x30 | 24 ms | 1021.1 ms | 9.7e-11 | 6.8e-11 |
| spsolve | 30x30x30 | 3535 ms | 3271.4 ms | 7.3e-15 | 3.0e-14 |
