# 12. Quality and trust

## 12.1 Much more code through the compiler (P1, M)

**In short:** the compiler has seen only the programs in this repository and a few model trials. Real users will find bugs: 0.11 and 0.12 stopped other programs of the user on Linux, and all versions to 0.15.0 could count wrong in WebAssembly.

**What there is:** damaged programs against recorded answers, random loops, floats and shared lists with and without each pass and on each target, planted errors, the checking mode.

**What is missing:** larger applications. Each library of [the plan](PLAN.md) brings one real program that uses it, kept under `examples/` and run on both systems in CI. Whole random programs that mix features run in every way since 0.27 (`tests/tools/fuzz_programs.py`); they do not yet have `select`, `recv` with a time limit, `import ... as`, NaN and infinity. For everything that keeps data: errors of the system injected at each call, with the program going on afterwards.

## 12.3 Windows thread pointer risk (P3, S)

**In short:** thread-local globals on Windows use a reserved slot in the thread's system block (`gs:[0x28]`), which the Windows loader borrows while it maps a DLL. A test that loads DLLs from many threads would show whether it is safe. The fallback, `TlsAlloc`, costs about 4% on `trees`.

## 12.4 Stable language version (P3, S)

**In short:** the language changes every version, so code written today may need edits later. At 1.0, freeze the syntax and the core library, and let `lychee` rewrite old code for every later change.
