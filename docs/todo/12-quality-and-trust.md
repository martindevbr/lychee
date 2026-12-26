# 12. Quality and trust

## 12.1 Much more code through the compiler (P1, M)

**In short:** the compiler has seen only the programs in this repository and a few model trials. Real users will find bugs: 0.11 and 0.12 stopped other programs of the user on Linux, and all versions to 0.15.0 could count wrong in WebAssembly.

**What there is:** damaged programs against recorded answers, random loops, floats and shared lists with and without each pass and on each target, planted errors, the checking mode.

**What is missing:** larger applications. The examples are small, and only the compiler itself is a large program. Whole random programs that mix features run in every way since 0.27 (`tests/tools/fuzz_programs.py`); they do not yet have `select`, `recv` with a time limit, `import ... as`, NaN and infinity. For everything that keeps data: errors of the system injected at each call, with the program going on afterwards.

## 12.3 Windows thread pointer risk (P2, S)

**In short:** thread-local globals on Windows use a reserved slot in the thread's system block (`gs:[0x28]`), which the Windows loader borrows while it maps a DLL. A test that loads DLLs from many threads would show whether it is safe. The fallback, `TlsAlloc`, costs about 4% on `trees`.

**One case that may belong here:** on 26 December 2026 a program in CI that read a forbidden address inside a DLL, in a thread, ended with 0xC0000005 and without its report. 99,000 runs of the same program on the same kind of machine, and 96,000 of 0.46.0, all reported it, so the cause is unknown. The report asks the system for the name of the DLL, which may load another one, and the handler also runs on threads that the system made. A test should fault in threads while others load and free DLLs.

## 12.4 Stable language version (P3, S)

**In short:** the language changes every version, so code written today may need edits later. At 1.0, freeze the syntax and the core library, and let `lychee` rewrite old code for every later change.
