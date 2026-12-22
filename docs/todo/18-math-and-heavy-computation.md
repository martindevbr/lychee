# 18. Math and heavy computation

**Goal:** solving equations, simulations, statistics and other number-heavy work should be short to write and close to C with tuned libraries. `std/math`, `std/linalg`, `std/solve`, `std/big` and `std/decimal` exist ([modules](../MODULES.md)).

## 18.1 Fast float arithmetic in the compiler (P2, M)

**In short:** floats stay in the registers of the processor and a comparison jumps directly; `docs/bench/floats.lych` takes 1.3 times the time of Rust.

**What is missing:** fused multiply-add, `floor`, `ceil` and `round` as one instruction, float registers that survive calls, constants kept in registers inside loops. Vectors are item 2.4.

## 18.2 Larger matrices (P3, S)

**In short:** products, factors and solving are near NumPy on one thread, and `std/sparse` exists.

**What is missing:** svd by divide and conquer (1.4 to 1.7 times NumPy's time from 300 rows), eig of 1,000 rows (1.4), a comparison on all threads on a quiet machine, `cg`, `spsolve` and `csr` (1.7, 2 and 5 times SciPy's time), products of two sparse matrices.

## 18.3 Stiff equations and linear programming (P3, M)

**In short:** `std/solve` lacks an implicit method for stiff differential equations, linear programming with simplex, and splines.

## 18.4 Automatic differentiation (P3, M)

**In short:** exact derivatives of a function written in normal code. In doubt: it serves optimizers and machine learning, which people will not leave Python for.

## 18.8 Parallel loops (P3, M)

**In short:** a loop marked as independent splits over the cores, and the compiler checks that its turns do not write to the same data. Threads share nothing, so today each worker needs copies and a channel. Needs item 5.5.
