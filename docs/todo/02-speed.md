# 2. Speed

Current position (pinned to one core): Lychee is faster than Rust on allocation-heavy (`trees`) and text-and-map (`words`) programs. It is 1.25 times slower on pure calls and arithmetic (`numbers`) and 2.3 times slower on a pipeline of function literals. (After 0.12, on another machine: 1.2 and 1.5 times.)

## 2.1 Loop optimizations (P1, L)

**Now** (after 0.14): invariant values, running sums and rows leave the innermost loops that count up. Unrolling checked sums made them slower, and vectors would save at most 19 of the 129 ms of `numbers`. Open: loops that count down, and loops with calls or `append`.

**In short:** the compiler translates loops almost literally. Rust's compiler (LLVM) rewrites them to do less work.

**Underneath:** the missing passes are these.
- **Loop-invariant code motion:** compute once, before the loop, what does not change inside it.
- **Strength reduction:** replace `i * 8` by a running sum.
- **Induction variable simplification.**
- **Unrolling:** do several iterations per jump.

The IR in `compiler/ir.lych` and the passes in `compiler/opt.lych` are where they belong. Loops must first be recognized in the control flow graph, using dominators and back edges.

**Why:** this is most of the remaining gap on `numbers`.

**Done so far** (after 0.11): division and remainder by a power of two of a value the range pass shows is never negative are one shift and one mask (a loop of `i % 8` and `i / 16` went from 399 to 145 ms). Division by other constants was already a multiplication. After 0.12: lengths and element addresses, multiplications and float operations that do not change leave the loop (`opt::hoist`), and values at hand are reused (`opt::reuse`). Still missing: checked operations such as `i * n` in the inner loop of a matrix product, running sums in place of `k * n`, and unrolling.

## 2.2 Bounds check removal (P1, M)

**Now** (after 0.14): one look before the loop replaces the checks inside it, also for `make([]bool, n + 1)` with `j <= n`. Open: `[]bool` in bytes instead of words, which is what the sieve lacks against C.

**In short:** every `xs[i]` checks that `i` is inside the list. When the compiler can prove it, the check is wasted work.

**Underneath:** in `for i in 0..len(xs)` the index is always valid, as long as the list's length does not change inside the loop. A range analysis can track the known minimum and maximum of each integer and drop the check when it is proven safe. A check can also be hoisted out of a loop by checking the largest index once.

**Done** (0.13) for an index bounded by a loop or an `if` against the length of the same list, also through additions, subtractions and halving (`Ranges::below` in `compiler/opt.lych`). Not yet: a list whose length the loop may change through a call or `append`, a length kept in another variable than the list was made with (`make([]bool, n + 1)` and `j <= n`), and checking the largest index once before the loop.

## 2.3 Function literals without overhead (P1, M)

**In short:** `map(xs, x => x * 2)` is already compiled into a plain loop. A literal that captures variables still allocates an environment object each time it is created, and calls through function values are indirect.

**Underneath:**
- Escape analysis: a literal that never outlives the call that receives it can keep its environment on the stack.
- Inlining of small functions called through a known value.

**Measured** (0.13): the literals of `pipeline` are already copied into the loops of `map`, `filter` and `best`; its remaining gap (86 against 66 ms) is reference counts, objects of their own for each struct (item 3.3) and page faults, not calls. What is left here are the literals that are not copied: large ones, and those kept in variables.

## 2.4 Vector instructions (SIMD) (P2, L)

**In short:** modern processors can add 4 to 16 numbers in one instruction. Lychee uses one number per instruction.

**Underneath:** the cheapest wins come first. Byte searches (`find`, `split`, `contains`), copies and comparisons of strings can use SSE2 and AVX2 in the runtime, written by hand through new intrinsics. Then simple loop vectorization: loops with no dependency between iterations, over lists of int or float.

**Done in the runtime, without SIMD** (after 0.11): one-byte search tests 8 bytes per step with word arithmetic, longer patterns use Horspool's skip table with a linear fallback, and comparison, `upper` and `lower` work a word at a time. `find` of a byte in 7 MB went from 8.3 to 0.45 ms, of a 23-byte pattern from 14 to 2.1 ms. SSE2 would roughly double these again.

## 2.5 Faster cryptography (P2, M)

**In short:** the ciphers and the checks of the handshake are now within 1.7 times of OpenSSL, except RSA (4 times).

**How:**
- `mulx` and `adx`, a squaring of its own for RSA, SHA-512 with AVX2.

## 2.6 Better register allocation and instruction choice (P3, M)

**In short:** the allocator is a linear scan, which is fast to run but leaves some values in memory that could stay in registers.

**Underneath:**
- Live range splitting.
- Coalescing of copies.
- Better use of x86 addressing modes (`[base + index*8 + disp]`) and of `lea`.
- Measure with a profiler before choosing what to do.
