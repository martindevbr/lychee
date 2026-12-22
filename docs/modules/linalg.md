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

**Methods and accuracy.** LU with partial pivoting, in recursive halves, with iterative refinement in `solve`; Householder reflections for `qr` and `lstsq`; tridiagonal form and implicit QL for `eigh`; balancing, Hessenberg form and shifted QR with many small bulges for `eig`, one-sided Jacobi for `svd`, which is slower than LAPACK's method and more exact on small singular values. `tests/tools/diff_linalg.py` compares them with exact fractions and with NumPy; errors stay below 10 n units in the last place times the condition number.

**Eigenvalues of matrices that are not symmetric.** The residual of `eig` is that of LAPACK, 2 to 9 roundings of the size of the matrix. That does not make every eigenvalue exact: those of a defective matrix, which has fewer vectors than values, such as `[[1, 1], [0, 1]]`, move by the square root of a rounding, or a higher root, in every library, and their vectors come out nearly equal.

**Speed.** Products, dot products and row operations use AVX2 and FMA when the processor has both, and Lychee code otherwise. Fused operations round once instead of twice and sums are taken in another order, so **the last digits of a result can differ from one processor to another**, and in the playground. Everything runs on one thread; `matmul` is as fast as OpenBLAS on one thread. See [Measurements](../measurements/linalg.md).
