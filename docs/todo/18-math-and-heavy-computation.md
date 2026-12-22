# 18. Math and heavy computation

**Goal:** solving equations, simulations, statistics and other number-heavy work should be short to write and as fast as C with tuned libraries. Today `std/math` has the basic functions, floats print with up to six decimals, and there is no vector, matrix or solver type.

**Done** (after 0.11): `std/math` follows fdlibm and is within 1 unit in the last place on every function (2 on `sinh` and `tanh`), with `tests/tools/math_accuracy.py` measuring it against mpmath; floats print as the shortest text that reads back and parse to the nearest float; the rules of every number operation are written down in docs/REFERENCE.md and tested against Python by `tests/tools/difftest.py`. Whole-number helpers (`ipow isqrt pow_mod inv_mod is_prime choose`), a priority queue and a deque exist. A call of `sin` or `exp` costs 35 to 55 ns, several times C, because of item 18.1.

## 18.1 Fast float arithmetic in the compiler (P1, M)

**In short:** before any math library, the compiler itself must make float code fast.

**Underneath:**
- Keep floats in SSE/AVX registers across whole loops, and use fused multiply-add (FMA), which does `a * b + c` in one step and with one rounding.
- Inline `sqrt`, `abs`, `floor`, `min` and `max` as single instructions.
- An opt-in "fast math" block that allows reordering of float operations (which changes the last digits of results), so sums and dot products can be vectorized.
- Vectorized `sin`, `cos`, `exp` and `log` with known error bounds, written in Lychee.

**Progress** (0.13): floats live in xmm registers unless they are live across a call, `sqrt` is one instruction, and comparisons branch directly. `docs/bench/floats.lych` takes 1.3 times the time of Rust; it was 3.8. Still missing: FMA, `floor` and the others as instructions, float registers that survive calls, constants kept in registers inside loops, and everything vectorized.

## 18.2 Vectors and matrices (P1, L)

**In short:** a matrix type with the usual operations, so `c := a * b` is one line and runs at the speed of tuned libraries such as OpenBLAS or Intel MKL.

**Underneath:**
- **Storage:** a dense `Mat` type with flat storage (one block of memory, rows and columns, a stride), plus small fixed vectors (`Vec2`, `Vec3`, `Vec4`) stored inline for graphics and physics.
- **Operators:** this needs operator overloading for library types, or a few built-in operators on these types.
- **Matrix multiply speed** comes from three techniques that libraries like OpenBLAS use:
  - blocking the work into tiles that fit the processor caches;
  - packing the tiles into contiguous memory;
  - a hand-tuned inner kernel with SIMD and FMA.
  This is about 30 times faster than the naive triple loop on large matrices.
- **Threads:** large operations split across cores automatically, using the shared-nothing threads with read-only sharing (item 5.5).

**Done** (0.13) in `std/linalg`, with a kernel in machine code (AVX2 and FMA). Left: a faster SVD and blocked QR (2 to 10 times behind NumPy), eigenvalues of non-symmetric and sparse matrices.

## 18.3 Equation solvers (P1, L)

**In short:** ready, fast functions to solve equations, so a model calls `solve(a, b)` instead of writing (and getting wrong) a numerical method.

**Underneath:**
- **Linear systems:** LU decomposition with pivoting (`solve`, `inverse`, `det`), Cholesky for symmetric positive matrices, QR and least squares for fitting data. Sparse matrices with conjugate gradient for large systems such as physics meshes.
- **Eigenvalues and SVD:** for statistics, principal component analysis, vibration analysis and recommendation systems.
- **Nonlinear equations:**
  - roots of one function: bisection, Brent, Newton;
  - systems of equations: Newton with a line search;
  - polynomial roots.
- **Differential equations:** Runge-Kutta 4 and adaptive Dormand-Prince for ordinary differential equations, and an implicit method for stiff problems such as chemistry and circuits.
- **Optimization:**
  - minimizing a function: gradient descent, L-BFGS, Nelder-Mead;
  - linear programming with simplex, for planning and scheduling problems.
- **Integration and interpolation:** adaptive quadrature, splines.

Each solver should report failure through `!` (a singular matrix, no convergence) instead of returning wrong numbers.

**Done** (0.13) in `std/solve`. Left: stiff differential equations and linear programming.

## 18.4 Automatic differentiation (P2, M)

**In short:** compute exact derivatives of a function written in normal code, without doing calculus by hand. Optimizers, physics and machine learning all need this.

**Underneath:** forward mode with dual numbers is simple and works through generics: run the same function with a number type that carries its derivative. Reverse mode, which is what neural networks use, records operations and replays them backwards, and fits large problems better. Because the compiler sees the whole program, it could also generate derivative code at compile time, as Enzyme does for LLVM.

## 18.5 Exact and big numbers (P2, M)

**In short:** some problems need numbers larger than 64 bits or results without rounding: money, cryptography, number theory, exact fractions.

**Underneath:**
- `BigInt`, an arbitrary-precision integer with fast multiplication (Karatsuba, then FFT-based for huge numbers). The crypto module already has big-number code to start from.
- `Rational` for exact fractions.
- `Decimal` for money, with exact decimal rounding rules, so that `0.1 + 0.2` is exactly `0.3`.

## 18.6 Symbolic math (P3, L)

**In short:** work with formulas as formulas: simplify `2x + 3x` to `5x`, differentiate, solve `x^2 - 4 = 0` exactly to get `x = 2` or `x = -2`.

**Underneath:** an expression tree with rewrite rules, polynomial arithmetic, and exact solving of linear and polynomial equations. A model can use it to check its own algebra. A smaller first step: a function that compiles a formula given as text into fast code at run time.

## 18.7 Signals, statistics and random numbers (P2, M)

**In short:** common building blocks of data and engineering work.

**Underneath:**
- **FFT** (fast Fourier transform) for audio, images and fast convolution. It is also used by big-number multiplication.
- **Statistics:**
  - mean, variance, percentiles, correlation and linear regression;
  - histograms;
  - common distributions (normal, Poisson, binomial), with sampling and their probability functions.
- **Random numbers:** a fast, good generator such as xoshiro or PCG, separate from the cryptographic one, with seeds for reproducible results. Partly done: `random(n)` is unbiased, `random_seed(n)` repeats a sequence and `random_float()` exists; the generator is still xorshift64*, and there are no distributions.

## 18.8 The compiler helping with heavy computation (P2, L)

**In short:** beyond libraries, the compiler can speed up math code that people write themselves.

**Underneath:**
- **Parallel loops:** a `for` marked as independent (`par for i in 0..n`) splits across cores. The compiler checks that iterations do not write to the same data.
- **Memoization:** remember the results of a pure function for repeated arguments, as an opt-in marker.
- **Tail calls:** recursive algorithms run without growing the stack.
- **Specialization by constant:** a function called with a constant size (a 3x3 matrix, for example) is compiled for that size, with loops fully unrolled.
- **GPU offload** for large array math, using the GPU backend of item 10.6.

## 18.9 Measuring it (P1, S)

**In short:** each piece above needs proof that it is fast and correct.

**Underneath:**
- Benchmarks against C with OpenBLAS, NumPy, Julia and Rust (nalgebra and ndarray) on matrix multiply, solve, FFT and an ODE.
- Accuracy tests against known solutions and reference results, such as the NIST statistical reference datasets.
- Results go to the Scoreboard like every other measurement.

---
