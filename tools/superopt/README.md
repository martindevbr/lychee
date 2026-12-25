# Superoptimizer

Looks for cheaper forms of what the optimizer leaves, and proves rules and ranges for all 64-bit values. What it found and what that is worth is in [docs/research/14-superoptimizer.md](../../docs/research/14-superoptimizer.md). No build runs it.

```
lychee build tools/superopt/superopt.lych -o superopt
superopt prove "(and (sar a B) C) -> (shr a B) when (eq C (shr -1 B))"
superopt claims [NAME]                      what compiler/opt takes for granted; half a minute
superopt count FILE prog prog.counts        then run prog on Linux, which writes prog.counts
superopt harvest FILE prog.counts prog.seq
superopt search found.txt *.seq             minutes; found.txt grows while it runs
superopt provable FILE prog.counts          which of the checks that ran can never fire
```

**A new rule** is written by hand in `compiler/opt/found.lych`, with the size of its proof beside it, and as a line of `RULES` in `claims.lych`, which every test run proves again. Build programs with and without it and count instructions: one whose gain does not show on a real program stays out.

**A change to `compiler/opt/limits.lych`** needs no change here as long as its functions have no loops and make no lists: the claims follow the code itself, as the compiler lowers it.

A rule reads `(and (sar a B) C) -> (shr a B) when (eq C (shr -1 B))`: small letters are values, capital ones constants. `a:byte` says what must be known of it, `(add* a b)` that something else may read this step too, `%2` is what step 2 of the left side computed, counted from 0 with the inputs, and `?` before a rule that only the answer of a branch is meant.

Counts belong to the sources and to the compiler that made them: after changing either, count again. The std library comes from `LYCHEE_STD`, or from `std` in the current directory.

Tests: `lychee test tools/superopt/superopt_tests.lych` for the solver and the bits of each operation, `claims_tests.lych` for the claims.
