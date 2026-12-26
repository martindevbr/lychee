# Measurements

Every number of the [README](../README.md) chart, with how it was taken and its limits. All numbers below can be reproduced: the programs in Lychee are in this repository, and those in other languages, with the scripts that run both, in [lychee-comparisons](https://github.com/martindevbr/lychee-comparisons), under the same paths. They were taken on a desktop or a laptop, which each section names, and are indications, not a benchmark suite.

## Scoreboard

Where Lychee stands against other languages, updated at each version. The rows on speed, network, cryptography and the database are from version 0.35.0, taken on 24 December 2026 on one desktop with nothing else running. Older are those on JSON (0.20), on the handshake with a server in Lychee, on tokens and on numbers; their sections name the version or the day. Every number is measured with files in this repository; the sections below explain each one and its limits.

| Measure | Lychee | Python | Rust | Verdict |
|---|---|---|---|---|
| **Written by a model** | | | | |
| Tokens of the finished programs, average per session | 3,414 | 4,336 | not measured | 21% shorter than Python |
| Runs with an error or failing test, per session | 0.7 | 1.4 | not measured | half of Python |
| Sessions finished with no failed run | 4 of 6 | 0 of 5 | not measured | ahead |
| Cost of a whole session against Python, eleven small tasks | 1.5 (five tasks), 2.0 (six new ones) | 1 | not measured | **goal not met** ([details](measurements/models.md#whole-sessions-of-a-model)) |
| Programs that pass every hidden test, same sessions | 108 of 108 | 36 of 36 | not measured | the same |
| **Written by hand** | | | | |
| Tokens of the same small program | 296 | 344 | 441 | shortest of eight languages (JavaScript 377, Java 415, Go 444, C 753) |
| Tokens of a blog backend with a database | 643 | 676 (sqlite3) | not written | 5% shorter than Python (621 with untyped rows) |
| Tokens of a data report (group, sort by key, filter) | 272 | 286 | 388 | shortest of eight languages; 387 without function literals |
| Tokens of an API client decoding nested JSON | 338 | 227 (dicts, unchecked) | not written | 20% fewer than with the Json tree (422), **50% more than Python** |
| Tokens of a web app: accounts, sessions, CSRF, uploads, static files, database | 1,380 | 2,934 (standard library only) | not written | half of Python |
| **Speed** (Windows, one core; C and more languages in the table below) | | | | |
| Calls and arithmetic | 0.091 s | 7.2 s | 0.118 s | 1.3 times faster than Rust; on Linux level with gcc |
| Allocation (building trees) | 0.038 s | 0.93 s | 0.25 s | 6.6 times faster than Rust, 1.7 times faster than Go |
| Text and maps | 0.044 s | 0.29 s | 0.16 s | 3.6 times faster than Rust, 2.6 times faster than Go; on Linux level with C |
| JSON into structs, 5.3 MB | 0.010 s | 0.134 s (json + dataclasses) | not measured | 13 times faster than Python, 7 times faster than the Json tree |
| Closures and generics (filter, map, fold, sort by key) | 0.067 s | 2.2 s | 0.067 s | level with Rust on Windows, 0.89 of its time on Linux ([0.72 without pauses](#a-pause-before-a-program)) |
| HTTP server, 64 keep-alive connections, Windows | 86,800 requests/s | 10,400 | 87,000 | level with Rust; [Windows is the limit for both](measurements/http-server.md) |
| HTTP server, same, Linux (WSL 2) | 157,000 requests/s | 1,400 | 136,000 | 1.16 times Rust |
| CPU-parallel (primes, 12 threads) | 0.21 s | 9.9 s (processes) | 0.22 s | level with Rust on both systems |
| Build of a small program, Windows, with 0.21 | 16 to 21 ms | none | 0.4 s | the whole process, by [build_time.py](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/bench/build_time.py); 11 ms on Linux for hello |
| Hello world executable, Windows | 1,024 bytes, the floor of the format in its normal form | none | 130 KB | 23 KB in 0.17; [how the others were built](measurements/size.md) |
| Safety cost: overflow checks on `+ - *` | 0 to 1% on four benchmarks, 3 to 4% on calls and arithmetic | | | Rust release builds do not check; **goal of under 2% not met on one program** |
| **Numbers** | | | | |
| Largest error of the math functions, in units of the last place | 0.5 to 0.9; 1.3 for `atan2`, 2.0 for `sinh` and `tanh` | 0.5 to 1 (C library) | 0.5 to 1 | level; it was up to 4, and wrong on large arguments |
| Random expressions and programs giving the result of a Python model | 400,000 of 400,000 | | not measured | after the fixes listed under [Numbers and algorithms](measurements/numbers.md) |
| Ten math and logic problems, tokens of the solutions | 5,139 | 4,719 | not written | 9% more than Python, 4% more than Python with types (4,952); **goal not met**, and not to be met without giving up types or braces |
| The same ten problems, run time | 0.22 s | 2.7 s | not written | 12 times faster than Python |
| **Network** | | | | |
| HTTP GET on a kept local connection, Linux | 55.1 us | 290 us (Windows, older) | 52.2 us | 1.06 times the Rust time |
| HTTPS request with a new TLS 1.3 handshake, Linux, local OpenSSL server | 0.70 ms | 1.09 ms | not measured | 1.6 times faster than Python with OpenSSL |
| The same with a server in Lychee | 0.49 ms | | not measured | [how it was taken](measurements/crypto.md) |
| ChaCha20-Poly1305, messages of 16 KB, Linux | 3,800 MB/s | 2,990 MB/s (OpenSSL) | none in std | 1.27 times faster than OpenSSL 3.5 |
| AES-128-GCM, the same | 9,240 MB/s | 5,870 MB/s (OpenSSL) | none in std | 1.6 times faster than OpenSSL on this processor, which has VAES |
| **Database** (std/db against SQLite, called from Python and from C: [Database](measurements/database.md)) | | | | |
| 100,000 inserts in one transaction | 0.091 s | 0.29 s | not measured | 3.2 times faster than from Python, 1.1 times than from C with the same cache |
| 100,000 point reads | 0.034 s | 0.29 s | not measured | 8.6 times faster than from Python, 1.6 times than from C |
| Commits per second, each synced to disk | 2,050 | 2,080 (WAL), 460 (default) | not measured | level with SQLite's WAL mode, [in a file that has grown](measurements/database.md) |
| Rows with an indexed field, inserted in one transaction | 0.117 s | 0.156 s | not measured | 1.3 times faster than from Python; SQLite from C takes 0.110 s |
| 1,000 queries through an index, 100 rows each | 0.040 s | 0.073 s | not measured | 1.8 times faster than from Python; SQLite from C takes 0.034 s |
| **Reach** | | | | |
| Systems | Windows, Linux (x86-64, ARM64), WebAssembly, two ESP32 chips | many | many | behind |
| Language tests | the numbers of each run are in the [CI](https://github.com/martindevbr/lychee/actions) | | | |
| Compiler written in Lychee itself | the whole compiler, with its commands and the language server; it builds itself | | | met; each release is built by the one before |

The model figures come from eleven sessions of one model (Claude Haiku) on six tasks, which is a small sample. The speed figures are single programs on one desktop. The database figures are medians of five runs in turns on the same desktop, Linux; [Database](measurements/database.md) has the details.

**Speed against more languages.** The same five programs in every language available on one desktop, as median times of 21 runs of the whole process on one core (start-up included); the fastest of each row is in bold. Windows has no C compiler here and the Linux side (WSL 2) has no Go, so those cells are empty. [Speed against more languages](measurements/speed.md#speed-against-more-languages) has the method.

| Program | System | Lychee | C (gcc) | C (clang) | Rust | Go | Java | JavaScript | Python |
|---|---|---|---|---|---|---|---|---|---|
| hello (ms) | Windows | **5.0** |  |  | 6.4 | 9.3 | 71 | 46 | 26.8 |
| hello (ms) | Linux | **1.7** | 2.1 | 2.0 | 2.3 |  | 24.4 | 80 | 12.7 |
| numbers (ms) | Windows | **91** |  |  | 118 | 213 | 227 | 521 | 7,231 |
| numbers (ms) | Linux | **93** | 94 | 123 | 138 |  | 200 | 601 | 5,347 |
| trees (ms) | Windows | **38** |  |  | 251 | 64 | 154 | 126 | 930 |
| trees (ms) | Linux | **34** | 41 | 45 | 79 |  | 83 | 173 | 678 |
| words (ms) | Windows | **44** |  |  | 156 | 116 | 326 | 246 | 292 |
| words (ms) | Linux | **40** | 42 | 42 | 76 |  | 312 | 246 | 204 |
| pipeline (ms) | Windows | 67 |  |  | **67** | 292 | 667 | 463 | 2,194 |
| pipeline (ms) | Linux | **68** | 175 | 171 | 77 |  | 542 | 624 | 1,865 |
| parallel, 12 threads | Windows | **0.21 s** |  |  | 0.22 s | 0.25 s | 0.31 s | 0.33 s | 9.93 s |
| parallel, 12 threads | Linux | 0.21 s | 0.24 s | 0.21 s | **0.21 s** |  | 0.29 s | 0.36 s | 7.12 s |

Measured with 0.35.0 on 24 December 2026, on Linux with a pause of two seconds before each run on one core (`--pause 2`), for the reason of the next section. Against Rust, Lychee is ahead in all rows but three that are level: `pipeline` on Windows and `parallel` on both systems. Against C on Linux it is ahead on allocation (1.2 times gcc) and level, within 10%, on calls and arithmetic and on text. Start-up is 0.3 ms ahead of C with the pause and level without it (1.27 against 1.34 ms). It is far ahead of C on `pipeline` only because the C program sorts with `qsort`, which calls a function for each comparison; Rust is the fair neighbour there.

### A pause before a program

On this Linux it costs Lychee time. `pipeline` takes 54 to 57 ms when it runs at once after another program and 68 to 72 ms after a pause of two seconds; side by side, 0.35.0 is 4% faster than 0.29.2 in both cases. Rust (77 ms) and C take the same time in both cases. Lychee takes its memory in pages of 2 MB. The likely reason is that WSL 2 gives such free pages back to Windows while nothing runs, and has to ask for them again; small pages stay. We have not measured a Linux without a virtual machine. The table has the slower figure.

### Charts

Each chart is drawn from the result files in this repository by [docs/charts/make_charts.py](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/charts/make_charts.py); a language that was not measured is left out, never estimated. How each figure was taken is under [Measurements](#measurements).

![Where Lychee stands](charts/summary.svg)

How many times better or worse Lychee does than the best other language measured, for each speed test, token count and other measurement; bars to the left are where it loses.

![Calls and arithmetic](charts/numbers.svg)

Recursive calls and a loop over a list: Lychee is 1.3 to 1.5 times faster than Rust, and level with C built by gcc.

![Allocation](charts/trees.svg)

Building and dropping millions of small tree nodes: Lychee is 1.2 times faster than C with `malloc` built by gcc, 1.6 times faster than Go, and 2.3 to 6.6 times faster than Rust with `Box`.

![Text and maps](charts/words.svg)

Formatting, splitting and counting strings in a hash map: Lychee is ahead of every other language on Windows; on Linux it is level with C.

![Closures and generics](charts/pipeline.svg)

Filter, map, fold and sort with function literals: level with Rust on Windows (5% behind) and 1.1 times faster on Linux; the C program sorts with `qsort`, which costs it most of its time.

![Start-up](charts/hello.svg)

The time to run a program that prints one line, which every other speed figure includes: on Linux native programs take about a millisecond, most of it the script that starts them ([size.md](measurements/size.md#time-to-start)), Java 24 and Node 82.

![CPU-parallel](charts/parallel.svg)

Counting primes on 1 and 12 threads: with 12, Lychee, Rust and C are level, within 10%.

![Tokens](charts/tokens.svg)

Tokens of the same three programs in eight languages: Lychee is the shortest in each, Python is next on two of them.

![HTTP server](charts/http.svg)

Requests per second of a small HTTP server: Lychee is ahead of a Rust server written with the standard library on both systems.

![Database](charts/database.svg)

std/db against SQLite: faster on most operations; SQLite called from C is still ahead in queries through an index, by about a fifth, and level with it where rows go into an indexed table.


## Tried and given up

- Small maps as one block that is filled with zeros as a whole (25 December 2026): the fill took all the time that the three saved blocks gave. Only the header and the table are cleared now.
- The HTTP client against a minimal one in Rust, 2% behind (26 December 2026, on a busy machine; 10% before a third of its instructions went). The rest is the URL, the map of the headers and the offer of gzip, which the Rust program leaves out.
- The HTTP server on small answers: a server in C that does nothing is 5 to 15% faster, all of it kernel time and 2 us of our own. On Windows the loopback connection is the limit for every server.
- Five bodies in `floats`, 1.7 times as long as in Rust: there the compiler sees that there are always five, writes out all ten pairs and takes two square roots at once. With the number of bodies hidden from it, Rust is 5 to 12% ahead. The rest of `floats`, the Mandelbrot set and the matrix product, is within 5%.
- Loops of whole numbers against gcc: the sieve (1.41 against 1.28 ns for each step) and the matrix product of ints (0.42 against 0.35). The loop of the sieve is a store, a step and a comparison; what is over is the check that the step does not overflow, which C leaves out. `find_near`, a search that ends after ten bytes, takes 2 ns longer in all.

## Parts

Each part is a file of `docs/measurements/`; open only the one you need.

| Section | |
|---|---|
| [Tokens](measurements/tokens.md) | The same programs were written in Lychee and in seven popular languages, each in its usual style and using only its standard library. |
| [Programs written by models that had never seen the language](measurements/models.md#programs-written-by-models-that-had-never-seen-the-language) | Two fresh agent sessions received only the output of `lychee spec` and the compiler, with the repository off limits. |
| [The same tasks in Lychee and in Python](measurements/models.md#the-same-tasks-in-lychee-and-in-python) | Three tasks (a log analyzer, an expression evaluator and an HTTP key-value store) were given to fresh sessions of the same model, some writing Lychee from the specification alone and some writing Python. |
| [Whole sessions of a model](measurements/models.md#whole-sessions-of-a-model) | The totals of the trials above came from a harness whose own instructions were most of the number, so they hid the difference |
| [Typed JSON](measurements/typed-json.md) | Floats are read with correct rounding and written with the fewest digits that read back exactly; on 20,000 random doubles over the whole range the output matched Python's `repr`. |
| [Threads and the HTTP server](measurements/http-server.md) | **HTTP throughput.** The same small server (`/` answers `hello`) in Lychee (server.lych, `http_serve`), Rust with the standard library only (server.rs, a pool of 128 threads accepting on one socket, built with `rustc -C opt-level=3`) and Python (server.py, `ThreadingHTTPServer`). |
| [Speed, build time and size](measurements/speed.md#speed-build-time-and-size) | Four programs, each also written in Rust and built with `rustc -C opt-level=3`. |
| [Speed against more languages](measurements/speed.md#speed-against-more-languages) | The four programs above, the primes of CPU-parallel work and a hello world were also written in C, Go, Java, JavaScript and Python, next to the Rust versions, all in docs/bench |
| [HTTP client](measurements/http-client.md) | A local server (docs/bench/http_server.lych) answers each GET with 1 KB. |
| [HTTPS and cryptography](measurements/crypto.md) | The https server against nginx, the client against Python, the ciphers against OpenSSL. |
| [Numbers and algorithms](measurements/numbers.md) | After 0.11 the numbers and the algorithms of the library were checked against Python and measured. |
| [Big integers, fractions, decimals and time zones](measurements/exact-numbers.md) | std/big, std/decimal and std/time against Python: differences found, speed, tokens. |
| [Linear algebra and solvers](measurements/linalg.md) | std/linalg and std/solve against NumPy and SciPy: cycles, accuracy, tokens. |
| [Size of small programs](measurements/size.md) | Hello world and larger programs in bytes, and the time to start, against C, Rust and Go. |
| [Database](measurements/database.md) | std/db against SQLite, by operation. |
