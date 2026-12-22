# Linear algebra and solvers

`python docs/bench/linalg.py` runs std/linalg and NumPy 2.4.6 (OpenBLAS) in turns, both held to one processor; the best of 2 rounds, on a Ryzen 5 5600GT with Windows 11, 22 December 2026, **while other programs kept all processors busy**, which costs both sides about a third and makes a repetition differ by up to a quarter. The clock of the Lychee side counts milliseconds.

| Operation | Size | std/linalg | NumPy | Lychee / NumPy |
|---|---|---|---|---|
| matmul | 4 | 0.126 us | 2.07 us | 0.06 |
| matmul | 10 | 0.748 us | 2.31 us | 0.32 |
| matmul | 30 | 2.87 us | 5.18 us | 0.55 |
| matmul | 100 | 49.8 us | 62.4 us | 0.80 |
| matmul | 300 | 1,453 us | 1,278 us | 1.14 |
| matmul | 1000 | 51,000 us | 41,760 us | 1.22 |
| dot | 100 | 0.018 us | 1.15 us | 0.02 |
| dot | 1000 | 0.126 us | 1.44 us | 0.09 |
| dot | 100000 | 16.6 us | 17.5 us | 0.95 |
| solve | 4 | 2.99 us | 6.75 us | 0.44 |
| solve | 30 | 19.3 us | 17.2 us | 1.12 |
| solve | 100 | 97.7 us | 82.8 us | 1.18 |
| solve | 300 | 1,078 us | 1,056 us | 1.02 |
| solve | 1000 | 28,000 us | 22,400 us | 1.25 |
| solve_mat | 30 | 23.4 us | 26.6 us | 0.88 |
| inv | 30 | 22.5 us | 26.7 us | 0.84 |
| cholesky | 30 | 8.3 us | 10.5 us | 0.79 |
| qr | 30 | 25.4 us | 57.6 us | 0.44 |
| lstsq | 30 | 32.2 us | 202 us | 0.16 |
| eigh | 30 | 94.7 us | 102 us | 0.93 |
| svd | 30 | 160 us | 165 us | 0.97 |
| eigvals | 30 | 156 us | 204 us | 0.77 |
| eig | 30 | 277 us | 325 us | 0.85 |
| solve_mat | 100 | 188 us | 239 us | 0.78 |
| inv | 100 | 203 us | 236 us | 0.86 |
| cholesky | 100 | 70.3 us | 45 us | 1.56 |
| qr | 100 | 250 us | 425 us | 0.59 |
| lstsq | 100 | 609 us | 2,336 us | 0.26 |
| eigh | 100 | 1,109 us | 924 us | 1.20 |
| svd | 100 | 1,750 us | 1,709 us | 1.02 |
| eigvals | 100 | 5,625 us | 3,987 us | 1.41 |
| eig | 100 | 8,000 us | 6,268 us | 1.28 |
| solve_mat | 300 | 2,812 us | 4,157 us | 0.68 |
| inv | 300 | 3,000 us | 3,353 us | 0.89 |
| cholesky | 300 | 859 us | 849 us | 1.01 |
| qr | 300 | 3,312 us | 5,662 us | 0.59 |
| lstsq | 300 | 10,000 us | 24,470 us | 0.41 |
| eigh | 300 | 14,750 us | 9,790 us | 1.51 |
| svd | 300 | 25,000 us | 17,560 us | 1.42 |
| eigvals | 300 | 53,000 us | 41,830 us | 1.27 |
| eig | 300 | 77,000 us | 60,150 us | 1.28 |
| solve_mat | 1000 | 89,000 us | 94,270 us | 0.94 |
| inv | 1000 | 86,000 us | 89,340 us | 0.96 |
| cholesky | 1000 | 17,000 us | 18,210 us | 0.93 |
| qr | 1000 | 98,000 us | 103,300 us | 0.95 |
| lstsq | 1000 | 399,000 us | 467,400 us | 0.85 |
| eigh | 1000 | 396,000 us | 200,500 us | 1.97 |
| svd | 1000 | 681,000 us | 471,400 us | 1.44 |
| eigvals | 1000 | 801,000 us | 719,200 us | 1.11 |
| eig | 1000 | 1,460,000 us | 1,057,000 us | 1.38 |

`lstsq` has four rows for each column. NumPy solves it, as SciPy does, through singular values, which is more work and gives an answer for dependent columns too.

Where std/linalg loses: `eigh` and `svd` from 300 rows on, by 1.4 to 2. LAPACK gets the vectors by divide and conquer, std/linalg by rotations. Before December 2026 `svd` took 9.5 times as long as NumPy for 300 rows and `eigh` 3.2 times for 500.

With all 12 threads of the 6 cores (`python docs/bench/linalg.py threads`). OpenBLAS keeps its threads waiting in a loop, which goes badly where other programs want the processors, as here: **on a machine without other work NumPy will do much better than in this table**.

| Operation | Size | std/linalg | NumPy | Lychee / NumPy |
|---|---|---|---|---|


Without the machine code (as on a processor without FMA) `matmul` of 1000 rows takes 228 ms on one thread and `solve` 116 ms. The plain triple loop written in Lychee takes 900 ms.

**Size.** The program `println(matmul(eye(3), eye(3)).data)` has 57,344 bytes on Windows and 55,016 on Linux; it had 55,296 and 54,248 before products ran on several threads. The threads of std/linalg have no heap and no globals, so none of what `spawn` needs comes with them.

**Accuracy** of std/linalg / LAPACK, in units of 2^-52 times the size of the matrix (Frobenius norm): how far the factors multiplied together are from the matrix, and how far the vectors are from orthogonal, added up over all of them. For `eig` it is the worst residual of a vector. The rotations of `svd` and `eigh` cost three to four times the error of LAPACK at 1000 rows.

| Matrix | svd | its vectors | qr | its vectors | eigh | its vectors | eig | cholesky |
|---|---|---|---|---|---|---|---|---|
| random 100 | 17 / 9.9 | 120 / 86 | 3.3 / 2.8 | 38 / 35 | 13 / 8 | 140 / 87 | 4.9 / 2.6 | 0.66 / 0.74 |
| random 500 | 32 / 13 | 550 / 280 | 4.9 / 3.8 | 120 / 110 | 27 / 8.6 | 630 / 250 | 2.3 / 2.7 | 2.1 / 0.5 |
| random 1000 | 45 / 15 | 1000 / 470 | 5.3 / 4 | 180 / 160 | 39 / 9.3 | 1300 / 420 | 2.8 / 2.2 | 2.2 / 0.54 |
| Hilbert 200 | 7 / 8.2 | 200 / 64 | 3.7 / 2.7 | 59 / 58 | 5.8 / 5.3 | 91 / 100 | 2.8 / 9.3 | 1.8 / 0.41 |
| graded 200 | 11 / 13 | 130 / 110 | 0.88 / 0.9 | 58 / 57 | 15 / 8.2 | 240 / 120 | 0.93 / 0.78 | 1.4 / 0.56 |
| rank 50 of 300 | 14 / 8.2 | 290 / 110 | 3.4 / 3.1 | 79 / 76 | 20 / 7.4 | 390 / 130 | 1.4 / 1.4 | 1.6 / 0.44 |
| integers 300 | 26 / 12 | 330 / 180 | 4.3 / 3.5 | 80 / 76 | 21 / 8.3 | 380 / 180 | 2.6 / 3.1 | 0.77 / 0.51 |

`expm` against the exponential in fractions of 2^-400, on 15 matrices with norms of 0.3 to 108: at most 25 units; SciPy 1.17.1 lost 10,142 on one of them.

`docs/bench/solve.lych` and `solve.py`, microseconds per call; the functions given to SciPy are Python, which is most of its time:

| Call | std/solve | SciPy 1.17.1 |
|---|---|---|
| `solve_ivp`, Lorenz system from 0 to 20, tolerance 1e-9 | 2,000 | 110,000 |
| `quad(exp(-x * x), 0, 2)` | 1.1 | 4.1 |
| `brentq(cos(x) - x, 0, 1)` | 0.2 | 9.1 |
| `fsolve`, two equations | 4.4 | 23 |
| `roots`, degree 20 | 24 | 67 |
| `minimize`, Rosenbrock's function | 17 | 5,300 |

Tokens (o200k_base) of the same small program:

| Program | Lychee | Python |
|---|---|---|
| Solve a 3x3 system, print x, the determinant and the residual | 80 | 77 |
| Fit a line to five points | 95 | 97 |
| A pendulum at three times | 72 | 92 |
| A root, an integral and a minimum | 89 | 103 |
