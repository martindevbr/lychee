# Lychee as WebAssembly

`lychee` builds programs for the browser and for WASI:

```
lychee build --target wasm app.lych        writes app.wasm and app.js, its loader
node app.js a b                         runs it on a computer, with arguments and files
<script src="app.js"></script>          runs it in a page
lychee run --target wasm app.lych a b      builds and runs it in node
lychee test --target wasm app.lych         runs its test blocks in node
```

Nothing else is needed to build: the module is encoded by [compiler/wasm/wasm.lych](../compiler/wasm/wasm.lych). It needs an engine with multi-value functions, bulk memory and BigInt: Chrome 85, Firefox 79, Safari 15, node 16. Tested here: node 24 on Windows, node 20 on Linux, Edge 159. Not tested: Firefox, Safari, and WASI hosts without JavaScript such as Wasmtime.

## What is the same

Results, output, exit codes, integer overflow, bounds checks, reference counts and leak reports are those of the native program, and so is the report of an error, with the calls that led to it. The prelude and the standard library run unchanged on the same memory layout; only the system layer is another one, [std/os_wasm.lych](../std/os_wasm.lych), over WASI preview 1. `os_name()` is `wasm`.

## What is not

- **No other programs, no sockets.** `run`, `exec`, `start`, `http_serve`, `http_get` and what builds on them are compile errors that name the place: `app.lych:4:7 E051 'run' needs other programs, which a program for WebAssembly does not have | fix: ...`.
- **[Threads](#threads)** work, at a higher price for each message. When every thread waits for another one, the program stops and says so.
- **Files** go through the directories that the host gives. In node those are the current directory, and `/`, or on Windows the drives of the current directory, the temporary directory, the home directory and the arguments. A relative path cannot leave the current directory with `..`. In a page there are no files, unless the page gives some (option `wasi`, as the playground does): opening one fails like a missing file. `db_open` locks a file only against the same program. `chmod` always fails, and `full_path` only takes the `.` and `..` out of a path. `copy_dir` fails at a link. `last_error()` has the words and numbers of Linux.
- **The stack is smaller.** A native program recurses some 500,000 calls deep, one in node about 10,000 (`node --stack-size=3900 app.js`, which `lychee run` uses, gives four times that). A page has what the browser gives. Going over it reads the same, `stack overflow in f`, but `__try`, the recover point of `http_serve`, does not catch it. A page with a loader of its own must not call the module again after that `RangeError`: it may have ended the program in the middle of a change of its memory.
- `exe_path()` is empty, `stopping()` is always false, `cpus()` is 1. `sleep` in a page blocks the page; use a timer.
- The trace of an error needs the loader. Another WASI host prints the message and the line, not the calls.
- `LYCHEE_OVF=log` has no effect.

## Threads

`spawn`, `wait`, channels, `select` and `sleep` give what they give in a native program. Each thread is an instance of the module with its own memory, which fits the language: threads share nothing. The instances run in Web Workers (worker threads in node), so they really run at the same time, and a page needs no special headers, because no memory is shared.

- The most workers are one less than the processor has cores; more threads than that take turns. `LYCHEE = { threads: n }` before the loader sets another number. With `threads: 0`, or when the page gives files (option `wasi`) or functions of its own (`imports`), all threads take turns in one place.
- Threads that take turns change only when one waits (`recv`, `send` to a full channel, `select`, `wait`, `sleep`, reading input). One that computes without end holds up the others in its worker.
- A message to another worker and the answer take about 40 microseconds, 4 when both threads are in one place, 1 in a native program: give threads large pieces of work. A program that sends a great many small messages can be faster with `threads: 0`.
- While `main` waits, the page goes on, and functions given to `js_on` run. Such a function can wait itself only when `main` is over.
- A thread that cannot start ends the program with `error: a thread cannot run` and exit code 1, also when the browser never starts its worker: then after 30 seconds in which `main` waits.
- `js` in a thread runs in its worker, which has no `document`.
- A trap or an `exit` in a thread ends the program as soon as `main` waits or ends. A `send` to a closed channel in another worker is reported with its line but without the calls.

The same work in 11 threads, `docs/bench/parallel.lych`: native 1,402 ms with one thread and 294 with 11; WebAssembly in node 1,711 and 475, start included.

Programs that never call `spawn` have none of this: their modules are the same, byte for byte, as before there were threads, and so is their loader's work.

## JavaScript

For interactive pages there is [std/ui](modules/ui.md), which needs none. Such a program gets a smaller loader (`std/ui_load.js`), short code (`compiler/wasm/keeps.lych`, `texts.lych`, `std/ui_short.lych`) and its names and lines in a file apart, `name.trace.js`. This section is for calls of the browser by hand.

`import "std/js"` has two functions:

```
js(code, args) str          runs JavaScript, the body of a function in which `a` is the list of texts args;
                            what it returns comes back as text ("" for nothing, JSON for an object)
js_on(code, args, f) str    the same, and `back(text)` in the code, now or later, calls f(text)
```

That is enough for text on the page, events, timers and requests:

```
js("document.getElementById(a[0]).textContent = a[1]", ["count", "3 tasks"])
js_on("document.getElementById('add').onclick = () => back('')", [], _ => add(app))
js_on("setInterval(() => back(''), 1000)", [], _ => tick(app))
js_on("fetch(a[0]).then(r => r.text()).then(back)", ["/tasks"], text => show(app, text))
```

- Give values through `args`, never inside the code: the code is compiled once for each different text, and a value in it could be read as code. `${` in a Lychee string is an interpolation, so write JavaScript templates with `+`.
- State shared by several functions goes in a struct, as with any function literal.
- After `main` returns the program stays, as long as `js_on` was called. `exit` ends it.
- An exception in the code stops the program with its text and the trace.
- The code runs through `new Function`, which a page with a Content-Security-Policy without `unsafe-eval` forbids.

[examples/browser](../examples/browser) is a page with a form, a timer and a request. An `extern "module" "name" fn f(x int) int` of any module that is not a DLL or a `.so` is an import: an `int` is a BigInt, a `ptr` (a number, or the address of a text's bytes) and an `i32` are numbers.

Before the loader, a page or a worker may set `LYCHEE = { wasm, args, env, stdin, write, exit, imports }`: the address or the bytes of the module, a list, an object, a text, `write(fd, text)` for output (else it goes to the element with the id `output`, or the console), `exit(code)`, and the functions for `extern`. `wasi`, a function of `{ mem, bytes, base }`, returns calls of WASI that take the place of the ones in the loader; `site/static/files.js` is one, for files in memory. With `LYCHEE = { library: true }` the loader runs nothing by itself, and `LYCHEE.start(options)` runs a program, any number of times.

### The search of the website

The [website](https://martindevbr.github.io/lychee/) searches its documentation with a program in Lychee, [site/browser](../site/browser), which took the place of one in JavaScript. A script of 47 lines opens the box and loads the program. What a visitor paid on 24 December 2026, compressed, and in Edge with a processor slowed four times and a connection of 1.6 Mbit/s (median of 9 visits to each, in turns, on a computer that was busy with other work: compare the columns, not the milliseconds):

| | JavaScript | Lychee |
|---|---|---|
| on every page | 2.5 KB | 1.1 KB |
| when the search is first opened | 122.0 KB | 122.7 KB |
| from opening it to the first result | 1,061 ms | 1,101 ms |
| each letter typed | 82 to 100 ms | 72 to 88 ms |

The code is larger, since every program brings the memory and the texts of the language and the loader; the index is smaller, because the program that reads it can unpack it. A small part does not earn that back: the colours of the editor in the playground stay in JavaScript, where they are 1.0 KB and there at once, against 17 KB and 0.7 seconds later in Lychee, although Lychee colours a long program in 3.9 ms and JavaScript in 6.4.

## Size and speed

Bytes of the module, with function names and the table for traces, against the Windows executable:

| Program | WebAssembly | gzip | Native |
|---|---|---|---|
| `docs/bench/hello.lych` | 349 | 297 | 1,024 |
| `docs/bench/trees.lych` | 10,348 | 5,126 | 22,016 |
| `docs/bench/words.lych` | 26,251 | 11,620 | 36,352 |
| the compiler of the playground, with the library as text | 4,795,054 | 1,298,854 | not built |

Time of the whole process in ms, before version 0.15, best of 9 runs taken in turns (2 for the interpreter) on a laptop that was not idle (Windows 11, node 24). Starting node takes 46 of them:

| Program | Native | WebAssembly | Less node's start | Interpreter (`LYCHEE_INTERP=1`) |
|---|---|---|---|---|
| `numbers.lych` | 143 | 271 | 225 | 8,872 |
| `trees.lych` | 54 | 135 | 89 | 3,075 |
| `words.lych` | 104 | 172 | 126 | 8,144 |
| `pipeline.lych` | 88 | 164 | 118 | 2,374 |
| `floats.lych` | 175 | 470 | 424 | 13,215 |

Less the start, that is 1.2 to 1.7 times native, and 2.4 for `floats.lych`, whose matrix product pays for the overflow check of each index; the interpreter is 27 to 78 times slower than native. The loader is 15 KB, 5 KB compressed, the same for every program.

## How the code is made

[docs/BACKEND.md](BACKEND.md#webassembly) describes the generator and what another target would need.

**Waiting.** JavaScript hears nothing from other workers until the program has returned to it. So the compiler finds the functions that may wait, through all calls (`compiler/wasm/waits.lych`), and adds to them the code to leave in the middle, with their registers saved, and to come back: when the answer is there, `main` is called again, and each function jumps to the call where it left. The other functions are as they were. Channels are kept by `std/os_wasm_threads.js`, which goes before the loader.

There were other ways. Shared memory (`SharedArrayBuffer`) would make a message ten times cheaper, but a page gets it only with two headers, which GitHub Pages and many other servers cannot send. The stack switching of WebAssembly (JSPI) waits without any code in the program, 0.16 microseconds a time, but not every browser has it:

| | Chrome and Edge | Firefox | Safari |
|---|---|---|---|
| What threads use here: workers, messages, multi-value functions | yes; tested in Edge 159 | should work since 79; not tested | should work since 15.5 (a worker that starts workers); not tested |
| JSPI | since 137; tested in Edge 159 | to our knowledge not in every current version; not tested | to our knowledge not in every current version; not tested |
| Shared memory without headers | no; tested in Edge 159 | no | no |

## Tests

```
lychee test compiler/wasm_tests.lych          encoding, random graphs of blocks, missing features, std/js, threads
python tests/tools/wasm.py                    test suites, examples and benchmarks against native programs
python tests/tools/wasm.py --graphs 1000      more random graphs, many with loops that have several entries
python tests/tools/wasm.py --plant            22 errors planted in the generator, each of which must be found
lychee run tests/tools/fuzz_loops.lych --against wasm and fuzz_floats.lych, fuzz_refs.lych: random programs
lychee run tests/tools/fuzz_waits.lych        random programs that wait for a thread anywhere, in turns and in workers
python tests/tools/wasm_browser.py            the example page, an error and threads, in a browser without a window
```
