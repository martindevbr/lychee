# 18. Math and heavy computation

**Goal:** solving equations, simulations, statistics and other number-heavy work should be short to write and close to C with tuned libraries. `std/math`, `std/linalg`, `std/sparse`, `std/solve`, `std/stats`, `std/fourier`, `std/special`, `std/big` and `std/decimal` exist ([modules](../MODULES.md)).

## 18.1 Float arithmetic: what is left (P3, M)

**In short:** `fma` is one instruction, `floor`, `ceil` and `round` have no jumps, and simple loops use vectors. `docs/bench/floats.lych` took 1.3 times the time of Rust with 0.13 and was not measured as a whole since.

**What is missing:** float registers that survive calls, and numbers side by side when they are fields of structs (items 2.4 and 3.3).

## 18.2 Larger matrices (P3, S)

**In short:** level with NumPy on one thread for most of it, and `std/sparse` exists.

**What is missing:** `eig` of 1,000 rows (1.5 times NumPy's time), `cholesky` and `eigvals` of 100 rows, a comparison on all threads on a quiet machine, products of two sparse matrices, and `cg`, `spsolve` and `csr` (1.7, 2 and 5 times SciPy's time).

## 18.3 Equations: what is left (P3, S)

**In short:** whole-number variables and sparse tables in `linprog`.

## 18.4 Exact derivatives (P3, M)

**In short:** `minimize_grad` and `curve_fit_grad` take the derivatives that the program gives, and check them. Missing is `gradient(f, x)`, where the compiler writes the derivative of a named function, as it writes the reader for `json_decode[T]`: some 500 to 800 lines, a guess.

## 18.8 Parallel loops (P3, M)

**In short:** a loop marked as independent splits over the cores, and the compiler checks that its turns do not write to the same data. Threads share nothing, so today each worker needs copies and a channel. Needs item 5.5.

## 18.9 The same last digits of std/linalg everywhere (P3, S)

**In short:** `solve(mat([[5, 1], [1, 3]]), [1, 2])` differs in the last digit between x86-64 with FMA and everything else, since `__la_dot` fuses there (documented in [linalg](../modules/linalg.md)). One order of rounding for all would cost native 1.5 to 2 times in `solve` and up to 3 times in `matmul` from 100 rows on, or need the fused loops on ARM64 too.
