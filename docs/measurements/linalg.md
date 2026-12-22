# Linear algebra and solvers

`python docs/bench/linalg.py` runs std/linalg and NumPy 2.4.6 (OpenBLAS held to one thread) in turns; the best of 3 rounds, on a Ryzen 5 5600GT with Windows 11 while other programs were running. The clock of the Lychee side counts milliseconds, so the largest sizes are rounded.

| Operation | Size | std/linalg | NumPy | Lychee / NumPy |
|---|---|---|---|---|
| matmul | 4 | 0.072 us | 1.12 us | 0.06 |
| matmul | 10 | 0.458 us | 1.28 us | 0.36 |
| matmul | 30 | 1.95 us | 3 us | 0.65 |
| matmul | 100 | 37.1 us | 38.4 us | 0.97 |
| matmul | 300 | 906 us | 915 us | 0.99 |
| matmul | 1000 | 35,000 us | 32,600 us | 1.07 |
| dot | 100 | 0.012 us | 0.639 us | 0.02 |
| dot | 1000 | 0.106 us | 0.726 us | 0.15 |
| dot | 100000 | 13.7 us | 14.3 us | 0.95 |
| solve | 4 | 1.53 us | 4.01 us | 0.38 |
| solve | 30 | 12.2 us | 9.66 us | 1.26 |
| solve | 100 | 102 us | 49.1 us | 2.09 |
| solve | 300 | 1,078 us | 583 us | 1.85 |
| solve | 1000 | 20,500 us | 15,340 us | 1.34 |
| inv | 100 | 172 us | 122 us | 1.41 |
| cholesky | 100 | 73.2 us | 29.1 us | 2.52 |
| qr | 100 | 242 us | 260 us | 0.93 |
| eigh | 100 | 719 us | 624 us | 1.15 |
| inv | 500 | 8,500 us | 8,140 us | 1.04 |
| cholesky | 500 | 4,188 us | 1,779 us | 2.35 |
| qr | 500 | 25,000 us | 11,370 us | 2.20 |
| eigh | 500 | 70,000 us | 22,140 us | 3.16 |
| svd | 30 | 234 us | 97.1 us | 2.41 |
| svd | 100 | 4,875 us | 1,047 us | 4.66 |
| svd | 300 | 116,000 us | 12,240 us | 9.48 |

Without the machine code (as on a processor without FMA) `matmul` of 1000 rows takes 228 ms and `solve` 116 ms. The plain triple loop written in Lychee takes 900 ms.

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
