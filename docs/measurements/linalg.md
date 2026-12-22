# Linear algebra and solvers

On a Ryzen 5 5600GT with Windows 11 and NumPy 2.4.6 (OpenBLAS), 22 December 2026, **while other programs kept the processors busy**. So the table for one thread counts the cycles that each process got, in millions (`python docs/bench/linalg_cycles.py`): the same numbers come back within some 15%, where those of the clock differ by up to half.

| Operation | Size | std/linalg | NumPy | Lychee / NumPy |
|---|---|---|---|---|
| matmul | 100 | 0.179 | 0.202 | 0.89 |
| solve | 100 | 0.396 | 0.32 | 1.24 |
| solve_mat | 100 | 0.727 | 0.801 | 0.91 |
| cholesky | 100 | 0.277 | 0.173 | 1.61 |
| qr | 100 | 1 | 1.52 | 0.66 |
| eigh | 100 | 4.15 | 3.5 | 1.19 |
| svd | 100 | 6.79 | 5.64 | 1.20 |
| eigvals | 100 | 19.6 | 14 | 1.39 |
| eig | 100 | 25.1 | 23.9 | 1.05 |
| matmul | 300 | 4.59 | 5.03 | 0.91 |
| solve | 300 | 4.09 | 3.28 | 1.25 |
| solve_mat | 300 | 10.4 | 12.4 | 0.83 |
| cholesky | 300 | 2.96 | 3.13 | 0.94 |
| qr | 300 | 12.7 | 19.2 | 0.66 |
| eigh | 300 | 36.6 | 34.3 | 1.07 |
| svd | 300 | 89.5 | 63.3 | 1.41 |
| eigvals | 300 | 179 | 156 | 1.15 |
| eig | 300 | 250 | 207 | 1.21 |
| matmul | 1000 | 161 | 155 | 1.04 |
| solve | 1000 | 86.3 | 80 | 1.08 |
| solve_mat | 1000 | 276 | 286 | 0.97 |
| cholesky | 1000 | 57.4 | 54.8 | 1.05 |
| qr | 1000 | 372 | 368 | 1.01 |
| eigh | 1000 | 732 | 633 | 1.16 |
| svd | 1000 | 2210 | 1300 | 1.71 |
| eigvals | 1000 | 2600 | 2270 | 1.14 |
| eig | 1000 | 4470 | 3120 | 1.43 |

Where std/linalg loses: `svd` from 300 rows on, by 1.4 to 1.7, because LAPACK gets the vectors by divide and conquer and std/linalg by rotations; `cholesky` and `eigvals` of 100 rows; `eig` of 1000. Before December 2026 `svd` took 9.5 times as long as NumPy for 300 rows and `eigh` 3.2 times for 500. `lstsq` with four rows for each column takes 0.2 to 0.9 of the time of NumPy, which solves it through singular values: that is more work and gives an answer for dependent columns too.

Small sizes, by the clock (`python docs/bench/linalg.py`):

| Operation | Size | std/linalg | NumPy | Lychee / NumPy |
|---|---|---|---|---|
| matmul | 4 | 0.126 us | 2.07 us | 0.06 |
| matmul | 10 | 0.748 us | 2.31 us | 0.32 |
| matmul | 30 | 2.87 us | 5.18 us | 0.55 |
| dot | 100000 | 16.6 us | 17.5 us | 0.95 |
| solve | 4 | 2.99 us | 6.75 us | 0.44 |
| solve | 30 | 19.3 us | 17.2 us | 1.12 |
| solve_mat | 30 | 23.4 us | 26.6 us | 0.88 |
| inv | 30 | 22.5 us | 26.7 us | 0.84 |
| cholesky | 30 | 8.3 us | 10.5 us | 0.79 |
| qr | 30 | 25.4 us | 57.6 us | 0.44 |
| lstsq | 30 | 32.2 us | 202 us | 0.16 |
| eigh | 30 | 94.7 us | 102 us | 0.93 |
| svd | 30 | 160 us | 165 us | 0.97 |
| eigvals | 30 | 156 us | 204 us | 0.77 |
| eig | 30 | 277 us | 325 us | 0.85 |

With all 12 threads of the 6 cores (`python docs/bench/linalg.py threads`), 1000 rows, by the clock and with other programs running. There is no column for NumPy: its threads wait in a loop for each other, and beside other programs that made it up to a hundred times slower than on one thread, which says nothing about a free machine. **That comparison is still to be made.**

| Operation | One thread | All | Times faster |
|---|---|---|---|
| matmul | 59 ms | 16 ms | 3.6 |
| solve | 43 ms | 26 ms | 1.7 |
| solve_mat | 163 ms | 71 ms | 2.3 |
| inv | 144 ms | 63 ms | 2.3 |
| cholesky | 29 ms | 22 ms | 1.3 |
| qr | 89 ms | 97 ms | 0.9 |
| lstsq | 496 ms | 261 ms | 1.9 |
| eigh | 292 ms | 221 ms | 1.3 |
| svd | 1,164 ms | 566 ms | 2.1 |
| eigvals | 1,287 ms | 1,160 ms | 1.1 |
| eig | 1,494 ms | 1,317 ms | 1.1 |

Without the machine code (as on a processor without FMA) `matmul` of 1000 rows takes 228 ms on one thread and `solve` 116 ms. The plain triple loop written in Lychee takes 900 ms.

**Size.** The program `println(matmul(eye(3), eye(3)).data)` has 57,344 bytes on Windows and 55,016 on Linux; it had 55,296 and 54,248 before products ran on several threads. The threads of std/linalg have no heap and no globals, so none of what `spawn` needs comes with them.

**Accuracy** of std/linalg / LAPACK, in units of 2^-52 times the size of the matrix (Frobenius norm): how far the factors multiplied together are from the matrix, and how far the vectors are from orthogonal, added up over all of them. For `eig` it is the worst residual of a vector. The rotations of `svd` cost three times the error of LAPACK at 1000 rows.

| Matrix | svd | its vectors | qr | its vectors | eigh | its vectors | eig | cholesky |
|---|---|---|---|---|---|---|---|---|
| random 100 | 17 / 9.9 | 120 / 86 | 3.3 / 2.8 | 38 / 35 | 13 / 8 | 140 / 87 | 4.9 / 2.6 | 0.66 / 0.74 |
| random 500 | 32 / 13 | 550 / 280 | 4.9 / 3.8 | 120 / 110 | 13 / 8.6 | 330 / 250 | 2.3 / 2.7 | 2.1 / 0.5 |
| random 1000 | 45 / 15 | 1000 / 470 | 5.3 / 4 | 180 / 160 | 15 / 9.3 | 540 / 420 | 2.8 / 2.2 | 2.2 / 0.54 |
| Hilbert 200 | 7 / 8.2 | 200 / 64 | 3.7 / 2.7 | 59 / 58 | 7.6 / 5.3 | 140 / 100 | 2.8 / 9.3 | 1.8 / 0.41 |
| graded 200 | 11 / 13 | 130 / 110 | 0.88 / 0.9 | 58 / 57 | 11 / 8.2 | 160 / 120 | 0.93 / 0.78 | 1.4 / 0.56 |
| rank 50 of 300 | 14 / 8.2 | 290 / 110 | 3.4 / 3.1 | 79 / 76 | 9.9 / 7.4 | 180 / 130 | 1.4 / 1.4 | 1.6 / 0.44 |
| integers 300 | 26 / 12 | 330 / 180 | 4.3 / 3.5 | 80 / 76 | 11 / 8.3 | 210 / 180 | 2.6 / 3.1 | 0.77 / 0.51 |

`expm` against the exponential in fractions of 2^-400, on 15 matrices with norms of 0.3 to 108: at most 25 units; SciPy 1.17.1 lost 10,142 on one of them.

`docs/bench/solve.lych` and `solve.py`, microseconds per call, the rows after `minimize` measured later, while other programs ran; the functions given to SciPy are Python, which is most of its time:

| Call | std/solve | SciPy 1.17.1 |
|---|---|---|
| `solve_ivp`, Lorenz system from 0 to 20, tolerance 1e-9 | 2,000 | 110,000 |
| `quad(exp(-x * x), 0, 2)` | 1.1 | 4.1 |
| `brentq(cos(x) - x, 0, 1)` | 0.2 | 9.1 |
| `fsolve`, two equations | 4.4 | 23 |
| `roots`, degree 20 | 24 | 67 |
| `minimize`, Rosenbrock's function | 17 | 5,300 |
| `minimize_bounds`, the same with bounds | 17 | 7,700 |
| `solve_ivp_stiff` and `Radau`, Robertson's reaction to 4e10, tolerance 1e-8 | 2,000 | 171,000 |
| the same, van der Pol's oscillator to 3000, tolerance 1e-6 | 4,600 | 418,000 |
| `linprog`, 20 variables and 10 limits | 18 | 3,400 |
| 100 and 50 | 600 | 6,100 |
| 300 and 150 | 11,000 | 36,300 |
| `cubic_spline` through 1,000 points | 24 | 290 |
| its value at 1,000 places | 24 | 32 |
| `curve_fit`, 1,000 points and 2 parameters (SciPy's function works on the whole array) | 1,700 | 625 |
| `dblquad(exp(-x * x - y * y))` over a square | 10 | 208 |

Tokens (o200k_base) of the same small program:

| Program | Lychee | Python |
|---|---|---|
| Solve a 3x3 system, print x, the determinant and the residual | 80 | 77 |
| Fit a line to five points | 95 | 97 |
| A pendulum at three times | 72 | 92 |
| A root, an integral and a minimum | 89 | 103 |
