# 1. Speed of the generated code

**State before:** a tree-walking generator, every value through `rax`, temporaries on the machine stack, all locals in memory.

**Findings**

- Most of the gain between an unoptimized and an optimized build comes from keeping values in registers. zeux's study of Proebsting's law measured 2x to 4.2x between `-O0` and `-O2`.
- Small compilers with an SSA intermediate form and linear scan allocation get close to the big ones: QBE reports about 63% of the speed of `gcc -O2` on CoreMark, and Cranelift about 14% slower than LLVM while compiling about ten times faster. Poletto and Sarkar measured linear scan within 12% of graph coloring.
- Bounds checks account for about half of Rust's overhead against C in one measurement (arXiv 2611.33490), and hoisting them out of loops is cheap when the language guarantees a list cannot shrink under the loop.
- A language like this one can legitimately beat Rust or C in specific cases: allocation-heavy programs, whole-program removal of checks, startup time, executable size and build time. It cannot in general, because safe Rust gives LLVM the same aliasing guarantees.

**Done in 0.3**

- The most used locals of each function live in callee-saved registers. No local can have its address taken, so a register is always a valid home.
- Conditions compile to compare-and-branch instead of materializing a boolean.
- Constants and locals are used as direct operands, without a round trip through the stack.
- Arguments travel in registers end to end, and the last argument computed is never stored.
- Division by a constant skips the zero and overflow checks.

Measured effect on the repository benchmark: 0.41 s to 0.31 s. Optimized Rust takes 0.16 s.

**Next, in order of expected gain per line of compiler** (estimates): inlining of small functions such as the fast path of `append`; removing bounds checks in `for i in 0..len(xs)`; a stack of temporary registers; scalar replacement of structs that do not escape; then an SSA form with linear scan if the numbers stall. Estimated ceiling after all of it: 1.15x to 1.5x of optimized Rust on general code.
