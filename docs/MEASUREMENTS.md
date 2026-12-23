# Measurements

Every number of the [README](../README.md) chart, with how it was taken and its limits. All numbers below come from this repository and can be reproduced. They were taken on a desktop or a laptop, which each section names, and are indications, not a benchmark suite.

## Scoreboard

Where Lychee stands against other languages, updated at each version. The rows on speed are from version 0.29.2, taken on 23 December 2026, those on JSON, network and the database from 0.20, taken the day before, all on one desktop with nothing else running; where a row names a laptop, or gives tokens, it is older, and its section names the version or the day. Every number is measured with files in this repository; the sections below explain each one and its limits.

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
| Calls and arithmetic | 0.090 s | 7.1 s | 0.118 s | 1.3 times faster than Rust; on Linux level with gcc |
| Allocation (building trees) | 0.038 s | 0.92 s | 0.25 s | 6.6 times faster than Rust, 1.7 times faster than Go |
| Text and maps | 0.046 s | 0.29 s | 0.16 s | 3.4 times faster than Rust, 2.5 times faster than Go; on Linux level with C |
| JSON into structs, 5.3 MB | 0.010 s | 0.134 s (json + dataclasses) | not measured | 13 times faster than Python, 7 times faster than the Json tree |
| Closures and generics (filter, map, fold, sort by key) | 0.070 s | 2.2 s | 0.066 s | 1.05 times the Rust time on Windows, 0.89 on Linux ([0.73 without pauses](#a-pause-before-a-program)) |
| HTTP server, 64 keep-alive connections, Windows, on a laptop (i5-12450HX) | 176k to 244k requests/s | 16k | 134k to 213k | ahead of Rust in every paired run; [the ceiling of a desktop](measurements/http-server.md) |
| HTTP server, same, Linux (WSL 2) | 81k to 92k requests/s | 1.4k | 75k to 81k | ahead of Rust, load generator is the limit |
| CPU-parallel (primes, 12 threads) | 0.21 s | 9.8 s (processes) | 0.21 s | level with Rust on both systems |
| Build of a small program, Windows, with 0.21 | 16 to 21 ms | none | 0.4 s | the whole process, by [build_time.py](bench/build_time.py); 11 ms on Linux for hello |
| Hello world executable, Windows | 1,024 bytes, the floor of the format in its normal form | none | 130 KB | 23 KB in 0.17; [how the others were built](measurements/size.md) |
| Safety cost: overflow checks on `+ - *` | 0 to 1% on four benchmarks, 3 to 4% on calls and arithmetic | | | Rust release builds do not check; **goal of under 2% not met on one program** |
| **Numbers** | | | | |
| Largest error of the math functions, in units of the last place | 0.5 to 0.9; 1.3 for `atan2`, 2.0 for `sinh` and `tanh` | 0.5 to 1 (C library) | 0.5 to 1 | level; it was up to 4, and wrong on large arguments |
| Random expressions and programs giving the result of a Python model | 400,000 of 400,000 | | not measured | after the fixes listed under [Numbers and algorithms](measurements/numbers.md) |
| Ten math and logic problems, tokens of the solutions | 5,243 | 4,719 | not written | 11% more than Python, **goal not met** |
| The same ten problems, run time | 0.22 s | 2.7 s | not written | 12 times faster than Python |
| **Network** | | | | |
| HTTP GET on a kept local connection, Linux | 56.6 us | 290 us (Windows) | 53.6 us | 1.06 times the Rust time |
| HTTPS request with a new TLS 1.3 handshake, Linux, local OpenSSL server | 0.78 ms | 1.27 ms | not measured | 1.6 times faster than Python with OpenSSL |
| The same with a server in Lychee | 0.49 ms | | not measured | [how it was taken](measurements/crypto.md) |
| ChaCha20-Poly1305, messages of 16 KB, Windows and Linux | 3,800 MB/s | 3,010 MB/s (OpenSSL) | none in std | 1.26 times faster than OpenSSL 3.5 |
| AES-128-GCM, the same | 9,200 MB/s | 5,850 MB/s (OpenSSL) | none in std | 1.6 times faster than OpenSSL on this processor, which has VAES |
| **Database** (std/db against SQLite called from Python) | | | | |
| 100,000 inserts in one transaction | 0.095 s | 0.30 s | not measured | 3.1 times faster |
| 100,000 point reads | 0.039 s | 0.30 s | not measured | 7 times faster, but Python's cost per call is included |
| Commits per second, each synced to disk, with 0.21 | 2,010 | 2,020 (WAL), 445 (default) | not measured | level with SQLite's WAL mode; 0.20 was 1.24 times slower |
| Rows with an indexed field, inserted in one transaction | 0.143 s | 0.161 s | not measured | 1.13 times faster |
| **Reach** | | | | |
| Systems | Windows, Linux (x86-64, ARM64), WebAssembly, two ESP32 chips | many | many | behind |
| Language tests | the numbers of each run are in the [CI](https://github.com/martindevbr/lychee/actions) | | | |
| Compiler written in Lychee itself | the whole compiler, with its commands and the language server; it builds itself | | | met; each release is built by the one before |

The model figures come from eleven sessions of one model (Claude Haiku) on six tasks, which is a small sample. The speed figures are single programs on one desktop. The database figures are medians of five runs in turns on the same desktop, Linux; [Database](measurements/database.md) has the details.

**Speed against more languages.** The same five programs in every language available on one desktop, as median times of 21 runs of the whole process on one core (start-up included); the fastest of each row is in bold. Windows has no C compiler here and the Linux side (WSL 2) has no Go, so those cells are empty. [Speed against more languages](measurements/speed.md#speed-against-more-languages) has the method.

| Program | System | Lychee | C (gcc) | C (clang) | Rust | Go | Java | JavaScript | Python |
|---|---|---|---|---|---|---|---|---|---|
| hello (ms) | Windows | **4.4** |  |  | 5.8 | 8.4 | 70 | 46 | 28.4 |
| hello (ms) | Linux | **1.3** | 1.4 | 1.3 | 1.5 |  | 23.8 | 80 | 12.2 |
| numbers (ms) | Windows | **90** |  |  | 118 | 212 | 225 | 519 | 7,109 |
| numbers (ms) | Linux | 93 | **90** | 123 | 136 |  | 199 | 604 | 5,357 |
| trees (ms) | Windows | **38** |  |  | 251 | 65 | 154 | 124 | 923 |
| trees (ms) | Linux | **34** | 40 | 45 | 79 |  | 83 | 176 | 678 |
| words (ms) | Windows | **46** |  |  | 156 | 117 | 326 | 245 | 290 |
| words (ms) | Linux | **41** | 42 | 42 | 75 |  | 311 | 246 | 204 |
| pipeline (ms) | Windows | 70 |  |  | **66** | 293 | 673 | 449 | 2,196 |
| pipeline (ms) | Linux | **69** | 175 | 170 | 77 |  | 539 | 599 | 1,869 |
| parallel, 12 threads | Windows | **0.21 s** |  |  | 0.21 s | 0.25 s | 0.30 s | 0.32 s | 9.75 s |
| parallel, 12 threads | Linux | 0.22 s | 0.25 s | 0.22 s | **0.22 s** |  | 0.28 s | 0.36 s | 7.08 s |

Measured with 0.29.2 on 23 December 2026. Against Rust, Lychee is ahead in all rows but three: `pipeline` on Windows, 5% behind, and `parallel`, level on both systems. Against C on Linux it is ahead on allocation (1.2 times gcc) and level, within 10%, on start-up, calls and arithmetic (4% behind gcc) and text (3% ahead). It is far ahead of C on `pipeline` only because the C program sorts with `qsort`, which calls a function for each comparison; Rust is the fair neighbour there.

### A pause before a program

On this Linux it costs Lychee time. `pipeline` takes 57 ms when it runs at once after another program and 69 to 72 ms after a pause of two seconds, as here, where Python runs before it; 0.20 to 0.29.2 build equally fast programs. Rust (76 ms) and C take the same time in both cases. Lychee takes its memory in pages of 2 MB. The likely reason is that WSL 2 gives such free pages back to Windows while nothing runs, and has to ask for them again; small pages stay. We have not measured a Linux without a virtual machine. The table has the slower figure.

### Charts

Each chart is drawn from the result files in this repository by [docs/charts/make_charts.py](charts/make_charts.py); a language that was not measured is left out, never estimated. How each figure was taken is under [Measurements](#measurements).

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

std/db against SQLite driven from Python: faster on most operations, level on commits one by one.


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
