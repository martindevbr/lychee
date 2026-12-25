# std/linalg

Vectors and matrices of floats, and linear systems. The names are NumPy's. A vector is a `[]float`; a matrix is a `Mat`, one flat list stored row by row.

```
struct Mat { rows int, cols int, data []float }      element (i, j) is data[i * cols + j]
mat(rows [][]float) Mat                 mat([[1, 2], [3, 4]]); to_rows(m) is the inverse
zeros(rows int, cols int) Mat           eye(n int) Mat, the identity
get(m, i, j) float    set(m, i, j, v)   also a.get(i, j) and a.set(i, j, v)
row(m, i) []float     col(m, j) []float      copies

matmul(a Mat, b Mat) Mat                matvec(a Mat, x []float) []float
transpose(m Mat) Mat                    det(a Mat) float
mat_add(a, b)  mat_sub(a, b)  mat_scale(a, s)      element by element, into a new Mat
vec_add(x, y)  vec_sub(x, y)  vec_scale(x, s)      the same for []float
dot(x []float, y []float) float         norm(x []float) float; norm(m.data) is the Frobenius norm

solve(a Mat, b []float) ![]float        the x with a x = b
solve_mat(a Mat, b Mat) !Mat            the same for each column of b
inv(a Mat) !Mat
lstsq(a Mat, b []float) ![]float        least squares: more equations than unknowns
lu(a Mat) !Lu                           struct Lu { l Mat, u Mat, perm []int, rcond float }: row i of l u is row perm[i] of a
lu_solve(f Lu, b []float) ![]float      many systems with the same matrix, one after the other
cholesky(a Mat) !Mat                    the lower l with a = l transpose(l); fails unless a is positive definite
qr(a Mat) Qr                            struct Qr { q Mat, r Mat }, reduced: q has min(rows, cols) columns
eigh(a Mat) !Eigh                       symmetric a: struct Eigh { values []float, vectors Mat }, values going up,
                                        column i of vectors for values[i]
eig(a Mat) !Eig                         any square a: struct Eig { values []Complex, re Mat, im Mat }; column i of re and
                                        im is the vector of values[i], of length 1; Complex { re float, im float }
eigvals(a Mat) ![]Complex               the values alone, twice as fast; both sort them by re, then by im
svd(a Mat) !Svd                         struct Svd { u Mat, s []float, vt Mat }, reduced, s going down
matrix_rank(a Mat) !int                 cond(a Mat) !float, the largest singular value over the smallest
pinv(a Mat) !Mat                        the pseudo-inverse: matvec(pinv(a)?, b) is the shortest least squares solution
null_space(a Mat) !Mat                  orthonormal columns that span the x with a x = 0
expm(a Mat) !Mat                        e to the power of a: y' = a y has y(t) = matvec(expm(mat_scale(a, t))?, y0)
lsq_linear(a, b, lo, hi) ![]float       least squares with lo <= x <= hi; [] in place of one is no limit on that side
```

```
import "std/linalg"

fn main() ! {
	xs := [0, 1, 2, 3, 4]
	ys := [1.1, 2.9, 5.2, 7.1, 8.8]
	c := lstsq(mat(map(xs, x => [1.0, x])), ys)?      // a line through points
	println("y = ${fmt(c[0], 2)} + ${fmt(c[1], 2)} x")
}
```

**Errors.** What depends on the numbers returns an error that names the function, the sizes or the place, and what to do: a singular matrix, one that is not symmetric or not positive definite, nan or infinity in the input. Sizes that do not match are an error in the functions that return one, and stop the program in the others, like an index out of range: `trap: matmul: a is 2x2 and b is 1x3; a needs as many columns as b has rows`. A `Mat` whose `data` does not have rows * cols numbers stops the program in every function that computes with it.

**Singular matrices.** Rounding almost always hides a zero pivot: NumPy answers `solve([[1, 2, 3], [4, 5, 6], [5, 7, 9]], [1, 2, 4])`, which has no solution, with numbers around 10^15. `solve`, `solve_mat`, `inv` and `lu_solve` estimate the condition number and fail when no digit of the answer could be right (`rcond` below 4.4e-16). The estimate compares each row and column in its own units, so `[[1, 0], [0, 1e-20]]` is not called singular. In a test of 2,000 random singular matrices of 2 to 400 rows each had `rcond` below 1.6e-16; the Hilbert matrix of 11 rows, which still leaves one or two digits, has 3e-15 and is solved, that of 13 rows is refused. `lstsq` fails when the columns depend on each other, where NumPy returns the smallest of the many answers.

**Weights and limits.** For least squares with weights multiply each row of `a` and each number of `b` by the root of its weight. An `x` without negative numbers (SciPy's `nnls`) is `lsq_linear(a, b, make([]float, a.cols), [])?`.

**Methods and accuracy.** LU with partial pivoting and Cholesky in recursive halves, with iterative refinement in `solve`; reflections of Householder in blocks for `qr` and `lstsq`; tridiagonal form and divide and conquer for `eigh` (implicit QL up to 128 rows); bidiagonal form and divide and conquer for `svd` (the QR method of Demmel and Kahan up to 128 rows); balancing, Hessenberg form and shifted QR with many small bulges for `eig`; a quotient of polynomials of degree 13 with squaring for `expm`. `tests/tools/diff_linalg.py` compares them with exact fractions and with NumPy; errors stay below 10 n units in the last place times the condition number.

**Eigenvalues of matrices that are not symmetric.** The residual of `eig` is that of LAPACK, 2 to 9 roundings of the size of the matrix. That does not make every eigenvalue exact: those of a defective matrix, which has fewer vectors than values, such as `[[1, 1], [0, 1]]`, move by the square root of a rounding, or a higher root, in every library, and their vectors come out nearly equal.

**Zero or not.** `matrix_rank`, `pinv` and `null_space` take singular values up to `s[0] * max(rows, cols) * 2.2e-16` for zero, as NumPy does. `cond` is infinite for a singular matrix when rounding leaves an exact zero, and above 1e15 otherwise. A small singular value is as exact as the largest one, not to its own last digit.

**Speed.** Products, dot products, rotations and row operations use AVX2 and FMA when the processor has both, and Lychee code otherwise. Fused operations round once instead of twice and sums are taken in another order, so **the last digits of a result can differ from one processor to another**: ARM64, WebAssembly, the chips, the interpreter and x86-64 without FMA give the same ones, x86-64 with FMA others. `solve(mat([[5, 1], [1, 3]]), [1, 2])?` is `[0.07142857142857142, 0.6428571428571429]` with it and `[0.07142857142857145, 0.6428571428571428]` elsewhere. Compare such results with a tolerance. Products of 16 million multiplications (250 rows) and more, also those inside the other functions, run on all processors on Windows and Linux; the result has the same bits as on one. Nothing is copied for that. See [Measurements](../measurements/linalg.md).
