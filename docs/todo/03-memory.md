# 3. Memory

## 3.1 Remove most reference count operations (P1, L)

**Done** (0.14), except values from maps and globals, and fields that the same function may assign: borrowed locals, lent arguments and moves (`compiler/borrow.lych`, `compiler/borrow.lych`). `pipeline` got only about 1% faster, so counts were not what separates it from Rust; the likely cause, not measured, is that each struct is a heap block of its own (item 3.3).

**In short:** every time a reference is copied, a counter goes up and later goes down. Most of these operations can be proven useless.

**Underneath:**
- **Borrowing:** a parameter that the function never stores does not need its count raised.
- **Move at last use:** the last use of a variable can hand over its reference instead of copying it.
- **Fusion:** cancel an increment followed by a decrement on the same value.

Research such as Perceus (Koka) and Lean 4 shows this removes most count traffic. See `docs/RESEARCH.md`.

**Progress** (0.13): parameters were already borrowed, and a returned local already moves. Loop variables and `b := xs[i]` now borrow from the list when no reachable code takes elements out of lists (`body_keeps` and `droppers` in `compiler/lower.lych`). Still missing: a local taken from a field (`n := node.next`) or a map, functions that change lists of another type than the one read, move at last use for arguments and for `append(xs, v)` of a new object, and calls through function values, which count as able to do anything.

**Why:** it speeds up almost every program and helps reach Rust on `numbers`.

## 3.2 Cycles (P2, L)

**In short:** two values that point to each other are never freed, so a long-running server can slowly leak.

**Underneath:** reference counting cannot see cycles. There are three options:
- **(a)** A cycle collector that runs from time to time on suspect objects (trial deletion, as in Python and Swift's research).
- **(b)** Weak references, written explicitly by the programmer.
- **(c)** Compile-time rules that forbid more cycle patterns.

Option (a) keeps the language simple for models. Its cost is a pause, so it should be measured.

## 3.3 Value structs and stack allocation (P2, L)

**Measured** (0.14): memory layout is what separated `pipeline` from Rust; the same Rust program with each struct in an `Rc` takes 252 ms, against 73 with plain structs and 96 for Lychee then. A header of one word closed about half of the gap. Structs stored inside lists would gain about 8 of the remaining 75 ms, for structs that no code ever changes, and cost the lead in `filter` and `sort`: designed in docs/BACKEND.md, not built.

**In short:** today every struct lives in the heap, even a small `Point { x, y }`.

**Underneath:** small structs that never escape could live in registers or on the stack and be copied instead of counted. This needs escape analysis and a second struct representation in the backend. The behavior a program sees must not change: today structs are references, so a value struct must not be changed through two names.

## 3.4 Return memory to the system (P3, S)

**In short:** freed memory is reused by the program but never given back to the operating system.

**Underneath:** release large empty regions with `munmap` or `VirtualFree` when a size class stays empty long enough.
