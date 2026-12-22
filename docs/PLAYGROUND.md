# The playground and the interpreter

The [playground](https://martindevbr.github.io/lychee/play/) runs Lychee in the browser with nothing installed and no server. It runs the compiler written in Lychee ([SELFHOST.md](SELFHOST.md)), compiled to WebAssembly by itself. For each press of Run the compiler turns the program into a WebAssembly module ([WASM.md](WASM.md)), and the browser runs that.

A program that starts threads, or that needs anything else WebAssembly lacks, goes to a second one: the compiler in Rust, which interprets the optimized intermediate form ([src/interp.rs](../src/interp.rs)). The page loads it only for such a program, and the last line of the output then says `interpreted`.

## What runs the same as a native program

- Every diagnostic, with its code and its fix, is that of `lychee check`.
- Objects have the same layout in memory as in a native program, so the allocator, the reference counts, `__free` and the leak report of `lychee test` are the code of the prelude, run as written.
- Runtime errors stop the program with the same report: the message, the line, and the calls that led there. Integer overflow, bounds, division, a missing map key, `assert` and stack overflow are all caught.
- Threads, channels and `spawn` work, in the interpreter. The threads are green threads that take turns on one core, switching every 20,000 instructions and whenever one waits on a futex, so a program with threads gives the right result but no speed-up.
- `std/fs` works on files kept in memory for one run, in a directory `/home/lychee`. `std/db` works on them too, crash recovery aside.

## What does not

- **No network.** `std/http`, `std/web` and the HTTP client fail when they open a socket: the browser gives a page no sockets.
- **No other programs.** `run`, `start` and friends fail.
- **No environment variables**, and `args()` is empty.
- **No `std/js`**: a link to the playground could otherwise run JavaScript on this site.
- `sleep` waits by spinning, which keeps one processor core busy.
- The stack is that of a Web Worker, several thousand calls deep.
- Standard input is the text of the stdin box, given in full when the program starts; a program cannot wait for typing.

## Speed

Milliseconds from the press of Run to the end, compilation included, in Edge on the same laptop; "before" is the page that interpreted every program:

| Program | Before | Now |
|---|---|---|
| `docs/bench/numbers.lych` | 16,922 | 363 |
| `docs/bench/trees.lych` | 4,311 | 214 |
| `docs/bench/words.lych` | 10,470 | 280 |
| `docs/bench/pipeline.lych` | 4,860 | 331 |
| the examples of the page | 33 to 72 | 30 to 170 |

A small program takes longer than before, because it is optimized and encoded instead of interpreted. The first visit downloads 553 KB compressed instead of 1,023; a program with threads adds 1,000 KB for the interpreter.

## Checking the interpreter

`LYCHEE_INTERP=1` makes `lychee run` and `lychee test` interpret on any system, which is how the interpreter is compared with the native code. A program takes 25 to 75 times as long as the native one that way:

```
LYCHEE_INTERP=1 lychee test tests/core.lych
```

On version 0.12, the language and library suites give the same result as the native programs, except the tests that need the network or start other programs: `http_client`, `http_serve`, `web`, `proc`, the tests of `errors` and `threads` that run the compiler as a child process, and one test of `library` that reads environment variables.

## Checking memory

The standard library is written with raw memory intrinsics (`__ld`, `__st`, `__copy` and others), which nothing checks in a native program. `LYCHEE_INTERP=check` interprets the same program with every access looked up first in a map of what may be touched ([compiler/interp_shadow.lych](../compiler/interp_shadow.lych)):

```
LYCHEE_INTERP=check lychee test tests/db.lych
```

- A block has exactly the bytes that were asked for, with unusable bytes around it. In a native program sizes are rounded up, so an access just past the end goes unnoticed.
- A freed block stays unusable until 64 MB more have been freed, which catches use after free, a second free, and a block given to the wrong free function. The heap of a thread that ended is freed with it.
- Two functions of the prelude read more than they are given, on purpose: `__tail` and `__piece` load the whole aligned words that hold 1 to 7 bytes of a text and mask the rest away. No block ends inside such a word, since blocks start at a multiple of 8 and their real sizes are multiples of 8 (a test in `compiler/interp_tests.lych` holds that). This mode runs both itself. It looks at the bytes that were asked for as at any others and returns nothing else, wants the alignment that `__tail` promises, refuses a word that reaches a header or freed memory, and carries secrets through. The same load written with `__ld` is refused.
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
cargo build --release
cargo build --release --target wasm32-wasip1
python site/build.py --wasm target/wasm32-wasip1/release/lychee.wasm
node tests/tools/play.mjs _site
```

`site/build.py` builds `lyc` with `lychee`, and with `lyc` the module `compiler.wasm` from [compiler/playground.lych](../compiler/playground.lych). The second command makes the interpreter. The last one opens the built page in a browser without a window and runs every example, an endless loop and Stop.

| File of `site/static/` | What it does |
|---|---|
| `lychee.js` | the editor, and `Runner`, which loads the modules once and gives them to the worker |
| `worker.js` | runs in a Web Worker, so that an endless loop holds up nothing on the page: compiles, runs, and sends the output in batches. Stop ends the worker |
| `files.js` | files in memory, as calls of WASI |
| `loader.js` | a copy of [std/os_wasm.js](../std/os_wasm.js), which runs any program made with `--target wasm` |
| `interpreter.js` | the calls of WASI for the interpreter |

The site itself, documentation included, is made by `site/build.py` from the Markdown files of the repository and published to GitHub Pages by `.github/workflows/pages.yml` on every push to `main`.
