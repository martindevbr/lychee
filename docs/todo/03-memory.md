# 3. Memory

## 3.1 The reference counts that are left (P3, M)

**In short:** most are gone since 0.14: borrowed locals, lent arguments, moves at the last use (`compiler/lower/borrow.lych`). Left are values from maps and globals, fields that the same function may assign, and calls through function values.

`pipeline` got only about 1% faster from the last step, so this waits until a program shows that counts cost it something. The research is in [RESEARCH.md](../RESEARCH.md).

## 3.2 Cycles (P2, L)

**In short:** two values that point to each other are never freed, so a long-running server can slowly leak. `lychee test` reports them, and `log_metrics` shows the paths of a server whose requests leave values behind.

**Underneath:** reference counting cannot see cycles. There are three options:
- **(a)** A cycle collector that runs from time to time on suspect objects (trial deletion, as in Python).
- **(b)** Weak references, written by the programmer.
- **(c)** Compile-time rules that forbid more cycle patterns.

Option (a) keeps the language simple for models. Its cost is a pause, so it should be measured.

## 3.3 Structs inside lists (P3, L)

**In short:** every struct is a heap block of its own. Storing structs inside lists would gain about 8 of 75 ms of `pipeline` as it was with 0.14, for structs that no code ever changes, and cost the lead in `filter` and `sort`. Designed in [BACKEND.md](../BACKEND.md), not built. It would also give small vectors for graphics.

## 3.4 Return memory to the system (P3, S)

**In short:** freed large blocks go back to the system. The memory of small objects is reused by the program and never given back: release the regions of a size that stay empty.

**Also seen (23 December 2026):** `docs/bench/pipeline.lych` needs 139 MB on Linux at its peak, the same program in Rust 89 MB: a list that grows is copied while the old one is still there. After a pause WSL 2 has to fetch those pages from Windows again, which costs about 15 ms ([MEASUREMENTS.md](../MEASUREMENTS.md#a-pause-before-a-program)). A list that grows in place where the memory behind it is free (`mremap`, or the end of the heap) would help both.
