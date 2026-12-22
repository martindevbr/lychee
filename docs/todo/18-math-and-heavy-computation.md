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

## 18.2 Larger matrices (P2, M)

**In short:** `std/linalg` has dense matrices, with a product in machine code (AVX2 and FMA), linear systems, QR, eigenvalues and SVD. The larger decompositions are 2 to 10 times slower than NumPy.

**What is missing:**
- a faster SVD and blocked QR;
- eigenvalues of matrices that are not symmetric;
- sparse matrices, with conjugate gradient for systems such as physics meshes;
- small fixed vectors (`Vec2`, `Vec3`, `Vec4`) stored inline, for graphics and physics (item 3.3);
- large operations divided over the cores, which needs shared read-only data (item 5.5).

## 18.3 Stiff equations and linear programming (P2, M)

**In short:** `std/solve` has roots, systems, polynomials, integrals, ordinary differential equations and minima.

**What is missing:**
- an implicit method for stiff differential equations, such as chemistry and circuits;
- linear programming with simplex, for planning and scheduling;
- splines and other interpolation.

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
