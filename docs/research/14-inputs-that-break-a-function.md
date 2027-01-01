# 14. Inputs that break a function, found without a test

**Problem.** Who writes a function writes the tests for the inputs they thought of, and a model does both in one breath, with the same blind spot. A program in Lychee stops with a line when an index, a sum or a missing key goes wrong, but only once somebody meets the input.

**State: tried and left out.** There is no command `lychee probe`: three of four stops that it showed in unchanged files were false alarms ([result](#result)). The program is kept on the branch `research/probe`, and its rules can be read there.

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

## What was to decide

Mistakes planted in copies of `examples/`, `std/` and `tests/apps`, 40 of them, 10 seconds each: how many are found, against the same values without steering. Given up when fewer than half are found, or when more than one report in four over the unchanged files is a false alarm.

## Result

Windows, one core below normal priority, a machine with other work on it (25 December 2026, `tests/tools/probe_plants.py`). Found means that the printed test passes without the mistake and fails with it.

| Mistakes | Steered | Random values alone |
|---|---|---|
| 40 planted by hand | **29**, 4.5 a minute | 20, 2.8 a minute |
| 3 more each | shown with `--all` only | shown with `--all` only |
| 20 made by a program, first set | 5 | 4 |
| 20 made by a program, second set | 2 | 2 |

The rules were made with the 40 in view, and the mistakes made by a program were not looked at before: a check that is gone, a bound that is one off, in larger modules. Steering gained nothing there, and most were missed. Reading them says why: nearly all give a wrong answer and stop nothing, such as a function of the spreadsheet that is no longer known. A few would stop and were missed, for the input has to be a well-formed template or table first.

Unchanged files, 2,069 functions:

| Files | Functions | Stops shown | Real | False alarms |
|---|---|---|---|---|
| `examples/`, `docs/problems/`, three of `tests/apps` | 253 | 5 | 2 | 3 |
| `std/`, 39 modules | 477 | 3 | 0 | 3 |
| a desktop program of 1,339 functions, 60 s | 1,339 | 4 | 1 | 3 |

**Nine of twelve are false alarms: the limit of one in four is missed by far.** All nine are inputs that nobody means to give: a matrix that is not square, a chain that leads back to itself, a heap whose two lists differ in length. What a function needs stands nowhere in its text, so no rule can tell. An `assert` at its start does, and is worth having anyway.

So the first condition holds and the second does not. For a function just written, probed by its name, the answer is short and one false alarm costs one `assert`. As a gate over a whole program, such as in a build, it is not good enough. On the branch it is therefore a command that is asked for, nothing runs it by itself, and its answer says that a stop may be impossible for the real callers; it did not come into the language.

After this measurement stops of private functions that no public one leads to were moved to those that are only counted, unless the function is named. That takes away two of the nine, and with them the real one of the desktop program, which is found when its function is named. The table was not taken again.

## Tried and dropped

- **One pass with the same time for each function.** Most are exhausted within a second; the time left now goes to those that still reach new statements.
- **Showing every stop.** Some 270 more in the desktop program, nearly all of them wrong indexes and huge numbers.
- **A caller that stops at the same line as proof.** A parser hands the same impossible list of tokens from function to function. What counts now is where the chain of callers starts.

## Limits

- What stops is found, not what is wrong, but for pairs that undo each other.
- Ten internal parts of the library are only reached through the modules that use them, and the core library not at all, since the made program runs on it.
- A minute for a program of a thousand functions leaves some of them too little: one stop that is found each time when its function is named was missed there.
