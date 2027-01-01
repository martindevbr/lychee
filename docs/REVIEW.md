# `lychee review`: what a change needs a look at

For who has to approve a change that somebody else has made, an agent or a person. A diff shows what is there; this says what is easily overlooked in it, in at most 40 lines:

```
$ lychee review 9c9ee338~1 compiler/lyc.lych
since 9c9ee338~1: 3 source files, +22 -7
can reach: nothing new (compiler/lyc.lych)
tests: 0 new, 1 altered, 0 removed
  altered  "nesting and program size limits"  // tests/regex.lych:465
ran tests/regex.lych: 42 passed, 0 failed; tests/parallel.lych: 2 passed, 0 failed; examples/start/files.lych: 1 passed, 0 failed
  __rx_only_letters: 45 tests; __rx_parse_alt: 45 tests; __rx_either: 44 tests
  8 more tests in 4 files reach the change: lychee test --changed 9c9ee338~1
not looked at: CHANGELOG.md, docs/FILES.md, docs/modules/regex.md
```

This is a change of our own library, looked at in 16 seconds. Every changed line ran; what is left for the reader is the altered test. Of another commit it said `_close 225-229: no test calls it`: the new function had a test, and its only call had none.

It compares the files as they lie here, also those that git does not know yet, with a commit, a tag or a branch. The file with `main` may be left out where it is clear. The repository and its index stay as they are.

- **can reach:** the lines of [`lychee can --since`](CAPABILITIES.md). `named only now` is what a `*` covered before. With files for one system beside the program the other systems are compared too, and one for which it does not compile is named: `windows: does not compile, not compared`.
- **packages and limits:** new, changed and dropped packages of `lychee.lock` with what each can do, and `allow` lines of `lychee.mod` that came or went.
- **interface:** functions, structs, enums, constants and globals that other files see and that are new, gone or of another type. `T` that became `!T` is one of them. Of a changed one, how often its name stands elsewhere.
- **tests:** those that are altered or removed, by name. A wrong change passes most easily where its test was altered with it.
- **ran:** tests that reach the change, see below. Behind each changed function, how many of them ran it.
- **changed lines that no test ran:** lines with code of their own in changed functions. A line that ran is not a line that was checked.
- **not looked at:** changed files that are no Lychee.

The exit code is 0 when nothing of this is there, 1 when something is new in reach, among the packages, altered in the tests, failed, kept from running or without a test, and 2 when it cannot be told: no such commit, or a program that does not compile. `lychee review --json HEAD` gives all lines, without the limit of 40.

## Which tests

New and altered tests run first. Then come, for each changed function, constant or embedded file, the tests that reach it by the names in the sources: a few of the nearest at a time, and more while changed lines have not run. When every line has run, it goes on with others for up to half of the time (`--within`, 30 seconds). What is left is counted (`22 more tests in 16 files reach the change`) and is no reason for exit code 1. When one fails, all tests of its file run, since it may need another one of them; what fails then too has failed. A function whose tests had no time is one, and so is one that no test reaches.

`lychee test --changed COMMIT [file|dir...]` chooses in the same way and only runs the tests, for up to 60 seconds, without asking what they can reach: it is for your own changes.

The names lead to a few tests too many, where two functions have the same one, and miss those that get to a function in another way, such as a program that a test starts. So this is for the time while you work; the whole suite still has to run somewhere.

In the repository of Lychee itself the library is read from `std/`, and its changed lines count too. Files for another system or for a chip are left out.

## What it runs

Tests are programs, and those of a stranger's change do what the stranger wrote. So they run unasked only when neither the program nor its changed tests can reach anything that they could not at the commit, and each other file of tests only when that holds for it too. Else the new powers are listed, nothing runs, and `--run` runs the tests all the same. Reading a file below the directory where the tests run does not count as new. `--no-run` never runs any.

For a change of the library itself in the repository of Lychee, its functions are followed down to the layer below them, and a change of that layer (`std/os_*`), or a line that calls the system by itself, keeps the tests from running.

This is a comparison, not a wall. Tests that could already run any program, or write any file, can do that in new ways without a new line here. Look at a change that you do not trust at all with `--no-run`, or on a machine that has nothing to lose.

Names, titles of tests and messages come from the change and are printed on one line, cut, and without control characters or the characters that turn and hide text. They are still words that somebody else wrote: no orders to an agent that reads them.
