# The playground and the interpreter

The [playground](https://martindevbr.github.io/lychee/play/) runs Lychee in the browser with nothing installed and no server. It runs the real compiler: the same lexer, parser, checker, lowering and optimizer as `lychee` on Windows and Linux, built for WebAssembly (`wasm32-wasip1`). Only the last step differs. A browser cannot run x86-64 code, so instead of writing machine code the compiler interprets the optimized intermediate form ([src/interp.rs](../src/interp.rs)).

## What runs the same as a native program

- Every diagnostic, with its code and its fix, comes from the same checker as `lychee check`.
- The standard library is the one of the Linux target, `std/os_linux.lych` included, unchanged. Its system calls are answered by the interpreter.
- Objects have the same layout in memory as in a native program, so the allocator, the reference counts, `__free` and the leak report of `lychee test` are the code of the prelude, run as written.
- Runtime errors stop the program with the same report: the message, the line, and the calls that led there. Integer overflow, bounds, division, a missing map key, `assert` and stack overflow are all caught.
- Threads, channels and `spawn` work. The threads are green threads that take turns on one core, switching every 20,000 instructions and whenever one waits on a futex, so a program with threads gives the right result but no speed-up.
- `std/fs` works on files kept in memory for one run, in a directory `/home/lychee`. `std/db` works on them too, crash recovery aside.

## What does not

- **No network.** `std/http`, `std/web` and the HTTP client fail when they open a socket: the browser gives a page no sockets.
- **No other programs.** `run`, `start` and friends fail.
- **No environment variables**, and `args()` is empty.
- **Slower.** On the benchmark programs of `docs/bench` the interpreter takes 25 to 70 times as long as the native executable (`numbers`: 8.6 s against 0.13 s; `pipeline`: 3.3 s against 0.13 s), which is slower than Python: about the same on `numbers`, 3 times slower on `trees` and 25 times on `words`. The output is the same. Most test files of the repository still finish in under a second, and checking takes as long as native.
- `sleep` waits by spinning, which keeps one processor core busy.
- Standard input is the text of the stdin box, given in full when the program starts; a program cannot wait for typing.

## Checking the interpreter

`LYCHEE_INTERP=1` makes `lychee run` and `lychee test` interpret on any system, which is how the interpreter is compared with the native code:

```
LYCHEE_INTERP=1 lychee test tests/core.lych
```

On version 0.12, the language and library suites give the same result as the native programs, except the tests that need the network or start other programs: `http_client`, `http_serve`, `web`, `proc`, the tests of `errors` and `threads` that run the compiler as a child process, and one test of `library` that reads environment variables.

## Checking memory

The standard library is written with raw memory intrinsics (`__ld`, `__st`, `__copy` and others), which nothing checks in a native program. `LYCHEE_INTERP=check` interprets the same program with every access looked up first in a map of what may be touched ([src/shadow.rs](../src/shadow.rs)):

```
LYCHEE_INTERP=check lychee test tests/db.lych
```

- A block has exactly the bytes that were asked for, with unusable bytes around it. In a native program sizes are rounded up, so an access just past the end goes unnoticed.
- A freed block stays unusable until 64 MB more have been freed, which catches use after free, a second free, and a block given to the wrong free function. The heap of a thread that ended is freed with it.
- Constant data can only be read. The words in front of an object (size, count, type) can only be reached one word at a time.
- The buffer of every system call is checked before the call.
- The checks run on the optimized form, so an index check that the optimizer removed by mistake shows up here too.

The first bad access stops the program with exit code 3, even inside an `http_serve` handler:

```
memory check: read of 8 bytes at 0x21308, where byte 0 is not allowed: 0 bytes after the end of a block of 40 bytes from __raw
  at sum (case.lych:5)
  at main (case.lych:10)
  the block was made in main < __entry
```

Functions of the runtime appear in this trace, and `LYCHEE_OPT=inline` turns inlining off for one that names every function.

On Linux the system calls of this mode go to the real system, so programs with files, sockets, threads and child processes run under it, and `exe_path()` gives a script that starts the same program in the same mode. On other systems it has the files in memory of the playground and no network. It takes about 1.5 to 2 times as long as the plain interpreter.

It does not check the machine code routines for AES, SHA-256, ChaCha20 and matrices (`src/stubs/`): the interpreter runs the versions written in Lychee instead. Nor does it reach `std/os_windows.lych` and `std/tls_windows.lych`, which only a native Windows program runs.

A program whose first line is `// raw memory: LYCHEE_INTERP=check` may use the intrinsics itself, in this mode only. `tests/tools/memory_check.py` uses that to plant one bug at a time and see that each is caught.

## How it is built

```
cargo build --release --target wasm32-wasip1
```

The page loads the resulting `lychee.wasm` (about 2.4 MB, 790 KB compressed) once and runs it in a Web Worker for each press of Run, Check or Test, with `main.lych` as the only file. `site/static/worker.js` supplies the WASI calls the compiler makes: arguments, clocks, random bytes, the standard streams and reading `main.lych`. Stop throws the worker away.

The site itself, documentation included, is made by `site/build.py` from the Markdown files of the repository and published to GitHub Pages by `.github/workflows/pages.yml` on every push to `main`.
