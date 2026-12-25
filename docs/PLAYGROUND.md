# The playground and the interpreter

The [playground](https://martindevbr.github.io/lychee/play/) runs Lychee in the browser with nothing installed and no server. It runs the compiler written in Lychee ([SELFHOST.md](SELFHOST.md)), compiled to WebAssembly by itself. For each press of Run the compiler turns the program into a WebAssembly module ([WASM.md](WASM.md)), and the browser runs that.

A program that needs what a page does not have (sockets, other programs, functions of a DLL) gets the compile error `E051` with the place.

This page is also about the interpreter of the compiler ([compiler/interp/interp.lych](../compiler/interp/interp.lych)), which runs the optimized intermediate form on a computer. It is only for tests: [checking the interpreter](#checking-the-interpreter) and [checking memory](#checking-memory).

## What runs the same as a native program

- Every diagnostic, with its code and its fix, is that of `lychee check`. Where `lychee check --json` gives the edit, the page has a button that makes it and runs the program again.
- Objects have the same layout in memory as in a native program, so the allocator, the reference counts and the leak report of `lychee test` are the code of the prelude.
- Runtime errors stop the program with the same report: the message, the line, and the calls that led there. Integer overflow, bounds, division, a missing map key, `assert` and stack overflow are all caught.
- Threads and channels work, and threads run at the same time, each in a worker of its own ([WASM.md](WASM.md#threads)). In a program that uses `std/fs` as well they take turns, because the files are in the memory of one worker.
- `std/fs` works on files kept in memory for one run, in a directory `/home/lychee`. `std/db` works on them too, crash recovery aside.

## What does not

- **No network and no other programs.** `http_get`, `http_serve`, `run`, `start` and what builds on them are compile errors.
- **No environment variables**, and `args()` is empty.
- **No `std/js`**: a link to the playground could otherwise run JavaScript on this site.
- `sleep` in a program without threads waits by spinning, which keeps one processor core busy.
- The stack is that of a Web Worker, several thousand calls deep.
- Standard input is the text of the Input box, given in full when the program starts; a program cannot wait for typing.

## Speed

Milliseconds from the press of Run to the end, compilation included, in Edge on a laptop, measured with 0.14 and, for the programs with threads, 0.15; "before" is the page that interpreted every program:

| Program | Before | Now |
|---|---|---|
| `docs/bench/numbers.lych` | 16,922 | 363 |
| `docs/bench/trees.lych` | 4,311 | 214 |
| `docs/bench/words.lych` | 10,470 | 280 |
| `docs/bench/pipeline.lych` | 4,860 | 331 |
| the examples of the page | 33 to 72 | 30 to 170 |

A small program takes longer than before, because it is optimized and encoded instead of interpreted.

The first visit downloads about 1,250 KB compressed, 1,170 KB of them the compiler, and nothing more is loaded later. The interpreter that threads needed before was another 1,100 KB. In Edge, from the press of Run:

| Program with threads | In the interpreter | Now |
|---|---|---|
| the example of the page | 416 ms | 63 ms |
| `docs/bench/parallel.lych` | 82,853 ms | 431 ms |

## Checking the interpreter

`LYCHEE_INTERP=1` makes `lychee run` and `lychee test` interpret on any system, which is how the interpreter is compared with the native code. A program takes 25 to 75 times as long as the native one that way:

```
LYCHEE_INTERP=1 lychee test tests/core.lych
```

The language and library suites give the same result as the native programs, except the tests that need the network or start other programs: `http_client`, `http_serve`, `web`, `proc`, the tests of `errors` and `threads` that run the compiler as a child process, and one test of `library` that reads environment variables.

## Checking memory

The standard library is written with raw memory intrinsics (`__ld`, `__st`, `__copy` and others), which nothing checks in a native program. `LYCHEE_INTERP=check` interprets the same program with every access looked up first in a map of what may be touched ([compiler/interp/shadow.lych](../compiler/interp/shadow.lych)):

```
LYCHEE_INTERP=check lychee test tests/db.lych
```

- A block has exactly the bytes that were asked for, with unusable bytes around it. In a native program sizes are rounded up, so an access just past the end goes unnoticed.
- A freed block stays unusable until 64 MB more have been freed, which catches use after free, a second free, and a block given to the wrong free function. The heap of a thread that ended is freed with it.
- Two functions of the prelude read more than they are given, on purpose: `__tail` and `__tail_up` load the whole aligned word that holds 1 to 7 bytes of a text and mask the rest away. No block ends inside such a word, since blocks start at a multiple of 8 and their real sizes are multiples of 8 (a test in `compiler/interp_tests.lych` holds that). This mode runs both itself. It looks at the bytes that were asked for as at any others and returns nothing else, wants the alignment that `__tail` promises, refuses a word that reaches a header or freed memory, and carries secrets through. The same load written with `__ld` is refused.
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

It does not check the machine code routines for AES, SHA-256, ChaCha20 and matrices (`compiler/x64/crypto_code.lych`): the interpreter runs the versions written in Lychee instead. Nor does it reach `std/os_windows.lych` and `std/tls_windows.lych`, which only a native Windows program runs.

A program whose first line is `// raw memory: LYCHEE_INTERP=check` may use the intrinsics itself, in this mode only. `tests/tools/memory_check.lych` uses that to plant one bug at a time and see that each is caught.

## How it is built

```
lychee run tools/build.lych
lychee run site/build.lych
node tests/tools/play.mjs _site
```

`site/build.lych` builds the module `compiler.wasm` from [compiler/playground.lych](../compiler/playground.lych). The last command opens the built page in a browser without a window and runs every example, endless loops with Stop, also in a thread, and pages whose files fail to load or stop in the middle.

| File of `site/static/` | What it does |
|---|---|
| `play.js`, `output.js` | the page of the playground, and what shows the output of a program, which the home page uses too |
| `lychee.js` | the editor, and `Runner`, which loads the modules once and gives them to the worker. A file that fails, or is not there after 8 seconds, is asked for again; after some tries the output says so |
| `worker.js` | runs in a Web Worker, so that an endless loop holds up nothing on the page: compiles, runs, and sends the output in batches. Stop ends the worker |
| `files.js` | files in memory, as calls of WASI |
| `loader.js` | [std/os_wasm_threads.js](../std/os_wasm_threads.js) and [std/os_wasm.js](../std/os_wasm.js), which run any program made with `--target wasm` |

The site itself, documentation included, is made by `site/build.lych`, a program in Lychee, from the Markdown files of the repository, the templates of `site/templates/` and the programs of `site/home/`, and published to GitHub Pages by `.github/workflows/pages.yml` on every push to `main`.
