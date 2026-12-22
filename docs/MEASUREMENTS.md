# Measurements

Every number of the [README](../README.md) chart, with how it was taken and its limits. All numbers below come from this repository and can be reproduced. They were taken on one laptop and are indications, not a benchmark suite.

## Scoreboard

Where Lychee stands against other languages, updated at each version. This table is for version 0.15; a section names the version where a number is older. Every number is measured with files in this repository; the sections below explain each one and its limits.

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
| Calls and arithmetic | 0.14 s | 8.0 s | 0.13 s | 1.08 times the Rust time |
| Allocation (building trees) | 0.04 s | 0.99 s | 0.26 s | 6 times faster than Rust, 1.6 times faster than Go |
| Text and maps | 0.10 s | 0.31 s | 0.17 s | 1.7 times faster than Rust, 1.2 times faster than Go |
| JSON into structs, 5.3 MB | 0.04 s | 0.83 s (json + dataclasses) | not measured | 20 times faster than Python, 6 times faster than the Json tree |
| Closures and generics (filter, map, fold, sort by key) | 0.08 s | 2.6 s | 0.07 s | 1.1 times the Rust time on Windows, 1.5 times on Linux, 31 times faster than Python |
| HTTP server, 64 keep-alive connections, Windows | 176k to 244k requests/s | 16k | 134k to 213k | ahead of Rust in every paired run |
| HTTP server, same, Linux (WSL 2) | 81k to 92k requests/s | 1.4k | 75k to 81k | ahead of Rust, load generator is the limit |
| CPU-parallel (primes, 12 threads) | 0.31 s | 14 s (processes) | 0.25 s | 1.24 times the Rust time on Windows, 1.5 times on Linux; level on one thread |
| Build of a small program | 0.05 to 0.2 s | none | 0.4 s | faster than Rust |
| Hello world executable | 16 KB | none | 130 KB | 8 times smaller than Rust; 5.5 KB before stack traces and overflow reports |
| Safety cost: overflow checks on `+ - *` | 0 to 1% on four benchmarks, 3 to 4% on calls and arithmetic | | | Rust release builds do not check; **goal of under 2% not met on one program** |
| **Numbers** | | | | |
| Largest error of the math functions, in units of the last place | 0.5 to 0.9; 1.3 for `atan2`, 2.0 for `sinh` and `tanh` | 0.5 to 1 (C library) | 0.5 to 1 | level; it was up to 4, and wrong on large arguments |
| Random expressions and programs giving the result of a Python model | 400,000 of 400,000 | | not measured | after the fixes listed under [Numbers and algorithms](measurements/numbers.md) |
| Ten math and logic problems, tokens of the solutions | 5,243 | 4,719 | not written | 11% more than Python, **goal not met** |
| The same ten problems, run time | 0.22 s | 2.7 s | not written | 12 times faster than Python |
| **Network** | | | | |
| HTTP GET on a kept local connection | 60 us | 290 us | 53 us | 1.1 times the Rust time, 5 times faster than Python |
| HTTPS request with a new TLS 1.3 handshake, Linux, local server | 0.88 ms | 1.34 ms | not measured | 1.5 times faster than Python with OpenSSL; it was 3 times slower |
| ChaCha20-Poly1305, Linux | 1,950 MB/s | 2,990 MB/s | none in std | raw OpenSSL 1.5 times faster, **behind**; it was 5.5 times before the AVX2 code |
| AES-128-GCM, Linux | 3,230 MB/s | 5,440 MB/s | none in std | raw OpenSSL 1.7 times faster, **behind**; it was 30 times before the AES instructions |
| **Database** (std/db against SQLite called from Python) | | | | |
| 100,000 inserts in one transaction | 0.31 s | 1.5 s | not measured | 5 times faster |
| 100,000 point reads | 0.11 s | 1.7 s | not measured | much faster, but Python's cost per call is included |
| Commits per second, each synced to disk | 1,000 | 1,100 (WAL), 320 (default) | not measured | same as SQLite's WAL mode |
| Rows with an indexed field, inserted in one transaction | 0.58 s | 0.48 s | not measured | 1.2 times slower |
| **Reach** | | | | |
| Systems | Windows, Linux | many | many | behind |
| Language tests passing | 411 on each system (386 language and library, 25 of the compiler in Lychee) | | | |
| Compiler written in Lychee itself | the whole compiler, with its commands and the language server; it builds itself | | | met; releases are still built from Rust |

The model figures come from eleven sessions of one model (Claude Haiku) on six tasks, which is a small sample. The speed figures are single programs on one desktop. The database figures are medians of three runs on a laptop that was busy with other work; [Database](measurements/database.md) has the details.

**Speed against more languages.** The same five programs in every language available on one desktop, as median times of 21 runs of the whole process on one core (start-up included); the fastest of each row is in bold. Windows has no C compiler here and the Linux side (WSL 2) has no Go, so those cells are empty. [Speed against more languages](measurements/speed.md#speed-against-more-languages) has the method.

| Program | System | Lychee | C (gcc) | C (clang) | Rust | Go | Java | JavaScript | Python |
|---|---|---|---|---|---|---|---|---|---|
| hello (ms) | Windows | **4.7** |  |  | 6.1 | 8.4 | 76 | 43 | 28 |
| hello (ms) | Linux | **1.3** | 1.5 | 1.4 | 1.5 |  | 27 | 86 | 13 |
| numbers (ms) | Windows | 139 |  |  | **129** | 224 | 236 | 547 | 8,015 |
| numbers (ms) | Linux | 172 | **107** | 139 | 152 |  | 228 | 696 | 6,209 |
| trees (ms) | Windows | **43** |  |  | 259 | 67 | 161 | 132 | 994 |
| trees (ms) | Linux | 51 | **50** | 63 | 114 |  | 110 | 237 | 950 |
| words (ms) | Windows | **101** |  |  | 170 | 118 | 346 | 262 | 312 |
| words (ms) | Linux | 115 | **55** | 56 | 105 |  | 414 | 317 | 268 |
| pipeline (ms) | Windows | 83 |  |  | **75** | 353 | 813 | 579 | 2,599 |
| pipeline (ms) | Linux | 136 | 208 | 203 | **90** |  | 658 | 789 | 2,355 |
| parallel, 12 threads | Windows | 0.31 s |  |  | **0.25 s** | 0.28 s | 0.36 s | 0.37 s | 14.11 s |
| parallel, 12 threads | Linux | 0.40 s | 0.29 s | 0.27 s | **0.27 s** |  | 0.37 s | 0.51 s | 10.89 s |

Lychee is ahead of Rust on allocation on both systems and on text on Windows, and ahead of Go in 9 of the 12 rows. It is behind C on every Linux program but start-up, by 2.6 times on `words`, where it is now level with Go, and behind Rust on `numbers` and `pipeline` on both systems. The Lychee cells of `words` and `pipeline` were measured again after the work described under [Numbers and algorithms](measurements/numbers.md), in pairs against the compiler of 0.11 on the same core (Windows 132 to 108 ms and 198 to 153 ms, Linux 131 to 103 ms and 250 to 181 ms); the other languages and the charts are from the session of 20 December.

### Charts

Each chart is drawn from the result files in this repository by [docs/charts/make_charts.py](charts/make_charts.py); a language that was not measured is left out, never estimated. How each figure was taken is under [Measurements](#measurements).

![Where Lychee stands](charts/summary.svg)

How many times better or worse Lychee does than the best other language measured, for each speed test, token count and other measurement; bars to the left are where it loses.

![Calls and arithmetic](charts/numbers.svg)

Recursive calls and a loop over a list: Lychee takes 1.2 times the Rust time and twice the time of C built by gcc.

![Allocation](charts/trees.svg)

Building and dropping millions of small tree nodes: Lychee is level with Go, takes 1.5 times the time of C with `malloc`, and is 1.4 to 4.7 times faster than Rust with `Box`.

![Text and maps](charts/words.svg)

Formatting, splitting and counting strings in a hash map: Lychee beats Rust, Java, JavaScript and Python on Windows, and C is 3 times faster than Lychee on Linux.

![Closures and generics](charts/pipeline.svg)

Filter, map, fold and sort with function literals: Rust is 2.2 to 3.2 times faster than Lychee and C 1.5 times, while Lychee is ahead of Go, Java, JavaScript and Python.

![Start-up](charts/hello.svg)

The time to run a program that prints one line, which every other speed figure includes: native programs start in about a millisecond on Linux, while Java and Node take 75 to 145 ms.

![CPU-parallel](charts/parallel.svg)

Counting primes on 1 and 12 threads: Lychee, Rust and C built by clang are close; Go, Java and C built by gcc are slower, most likely because they use the 64-bit divide where LLVM and Lychee switch to the 32-bit one when the numbers fit.

![Tokens](charts/tokens.svg)

Tokens of the same three programs in eight languages: Lychee is the shortest in each, Python is next on two of them.

![HTTP server](charts/http.svg)

Requests per second of a small HTTP server: Lychee is ahead of a Rust server written with the standard library on both systems.

![Database](charts/database.svg)

std/db against SQLite driven from Python: faster on most operations, slower on commits one by one and on inserting indexed rows.


All numbers below come from this repository and can be reproduced. They were taken on one laptop and are indications, not a benchmark suite.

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
| [HTTPS and cryptography](measurements/crypto.md) | Ryzen 5 5600GT, 21 December 2026, while other programs used half of the machine or more, so rounds differ by up to a factor of 1.7 and only the direction is certain. |
| [Numbers and algorithms](measurements/numbers.md) | After 0.11 the numbers and the algorithms of the library were checked against Python and measured. |
| [Big integers, fractions, decimals and time zones](measurements/exact-numbers.md) | std/big, std/decimal and std/time against Python: differences found, speed, tokens. |
| [Linear algebra and solvers](measurements/linalg.md) | Without the machine code (as on a processor without FMA) `matmul` of 1000 rows takes 228 ms and `solve` 116 ms. |
| [Database](measurements/database.md) | With a million keys (one run each, WAL for SQLite) |
