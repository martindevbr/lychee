# 14. Inputs that break a function, found without a test

**Problem.** Who writes a function writes the tests for the inputs they thought of, and a model does both in one breath, with the same blind spot. A program in Lychee stops with a line when an index, a sum or a missing key goes wrong, but only once somebody meets the input.

**Idea.** `lychee probe FILE [function]` makes the inputs from the types of the parameters, runs the machine code, keeps what reached a new statement, and prints the smallest input that stops the program as a `test` block to paste.

## What exists

| Tool | What it does | What it needs |
|---|---|---|
| QuickCheck, Hypothesis | values from types or strategies, a smaller input at the end; Hypothesis shrinks the choices and not the value, which is taken over here | a property for each function, written by hand |
| Pex (IntelliTest) | paths of .NET methods by a constraint solver, inputs as unit tests | a solver, an instrumented runtime; assumptions by hand |
| KLEE | the same for LLVM code | a harness, models of the environment |
| libFuzzer, AFL | bytes steered by coverage, values of comparisons | a harness that turns bytes into arguments |
| Go's fuzzing | the same inside `go test`; keeps failing inputs as files | a fuzz function; only basic types and `[]byte` as arguments |

Of these Pex comes closest. What differs here: there is nothing to write or install, structs, enums, lists, function values and types with functions that make them are covered, and the pairs that undo each other are found by name and type. None of the parts is new.

## Decisions

- **Choices, not values.** An input is a list of ints, and every value is read from it. Changing, joining and shrinking the list works for every type at once.
- **Native code.** The program is compiled as `lychee test` does, with a mark before each statement; a runtime error is caught by the recover points that servers use. The interpreter would be some 50 times slower.
- **Whose fault is it?** `fn nth(xs []int, i int) int { return xs[i] }` stops for a wrong `i`, and that is the caller's mistake. Asserts that a function starts with say what it needs, and inputs against them do not count. What else looks like the caller's mistake is counted in one line, and shown with `--all`.
- **Types with an inside.** A value of a type whose file has functions that make one comes from those and is then changed by the functions that take it, so no impossible value is made.

## What decides

Mistakes planted in copies of `examples/`, `std/` and `tests/apps`, 40 of them, 10 seconds each: how many are found, against the same values without steering. Given up when fewer than half are found, or when more than one report in four over the unchanged files is a false alarm.
